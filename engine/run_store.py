"""可恢复的 Run 持久化（P0）—— 只依赖 Python 标准库。

四个核心性质（用户 2026-09-23 拍板）：
  1. 每一步成功后才 commit：临时文件 + 原子替换；磁盘上任何时刻都只有完整状态，不会出现写了一半。
  2. Resume 必须确定：run_id -> 最后一个【校验通过】的 checkpoint -> 恢复 state；不重花模型钱。
  3. 已完成副作用不重复执行：模型调用与副作用都带 idempotency_key，命中即复用。
  4. 版本不同禁止偷偷 resume：workflow_fingerprint 不一致时抛 WorkflowFingerprintMismatch，要求人工迁移。

设计来源（只借鉴设计，未引入任何第三方依赖）：
  - Microsoft Agent Framework 的 WorkflowCheckpoint：图指纹 + 前一检查点链
  - LangGraph 的 checkpointer：每步快照 + thread_id 指针 + 从最后快照重放
  - CrewAI 的 FlowPersistence：每个步骤完成即落盘、可 resume
  - MetaGPT 的 Team.serialize：运行态整体存档
  - OpenHands 的 EventLog：一事件一文件、append-only、可回放

目录布局：
  <root>/<run_id>/manifest.json                  运行级清单
  <root>/<run_id>/steps/0001-<step_id>.json      每个状态转换一个文件（真相来源）
  <root>/<run_id>/calls/<key>.json               模型调用台账（幂等、防重复计费）
  <root>/<run_id>/side_effects/<key>.json        副作用台账（防重复执行）

注意：latest step 由 steps/ 目录扫描得出，不由 manifest 决定 —— 这样即使
"step 文件已落盘、manifest 还没来得及更新"时崩掉，也不会丢步或误读。
"""

import argparse
import hashlib
import json
import os
import sys
import time
import uuid

SCHEMA_VERSION = 1
RUNNING = "RUNNING"
DONE = "DONE"
FAILED = "FAILED"
ABORTED = "ABORTED"

_STEP_REQUIRED = ("schema_version", "run_id", "step_id", "seq", "workflow_fingerprint",
                  "state_before", "state_after", "status", "created_at", "checksum")


class RunStoreError(Exception):
    """RunStore 的基类异常。"""


class WorkflowFingerprintMismatch(RunStoreError):
    """工作流指纹与运行时不一致 —— 拒绝静默 resume（性质 4）。"""


class CorruptCheckpoint(RunStoreError):
    """checkpoint 半写 / 截断 / 校验和不符 —— 不能被当成有效状态（验收判据 6）。"""


class PersistError(RunStoreError):
    """持久化失败 —— 必须阻止 step commit，且【不允许被观察钩子吞掉】。

    约定：fatal = True 的异常一路向上抛。观察（telemetry）失败可以吞，
    但持久化失败吞掉就会变成「状态继续走了、checkpoint 却没写成功」。
    """
    fatal = True


# ---------- Context Pack 版本语义（0-2）----------
# 只依赖"版本协议"，不依赖任何模型输入变换；pack 的具体内容留给 1-1 Context Manager。
import context_pack as context_pack_mod


# ---------- 基础工具 ----------

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def atomic_write_json(path, obj):
    """原子提交：临时文件【强制与目标同目录同卷】-> fsync -> os.replace。

    调用返回时 path 要么是旧内容、要么是完整新内容；失败时抛 PersistError。

    ★ 这里【不做】EXDEV -> copy+delete 的降级：copy+delete 已经不是原子提交，
      极端断电时仍可能留下半文件，却让调用方以为提交成功了。
      同目录写临时文件本身就不会跨卷；真出现 EXDEV 说明前提被破坏，必须直接失败。
    """
    path = os.path.abspath(path)
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d or ".", ".tmp-" + uuid.uuid4().hex[:8] + "-" + os.path.basename(path))
    if os.path.dirname(os.path.abspath(tmp)) != d:
        raise PersistError("临时文件与目标不在同一目录，拒绝非原子写入: " + tmp)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        if isinstance(e, PersistError):
            raise
        raise PersistError("原子写入失败（不做降级）: " + path + " :: " + repr(e))


def read_checked_json(path):
    """读一个带 checksum 的 JSON；任何异常都转成 CorruptCheckpoint。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            obj = json.load(f)
    except Exception as e:
        raise CorruptCheckpoint(path + " 无法解析: " + repr(e))
    if not isinstance(obj, dict):
        raise CorruptCheckpoint(path + " 不是对象")
    got = obj.get("checksum")
    if not got:
        raise CorruptCheckpoint(path + " 缺少 checksum")
    body = dict(obj)
    body.pop("checksum", None)
    if _digest(body) != got:
        raise CorruptCheckpoint(path + " 校验和不符（疑似半写或被改动）")
    return obj


def workflow_fingerprint(module_paths, schema_version=SCHEMA_VERSION, context_pack=None):
    """由【代码文件内容 + schema + Context Pack 版本】算指纹：任何一项变都换指纹。

    这个指纹只回答一个门：**当前代码还能不能安全恢复这个 run？**
    它与 model-call memo 的 key **没有任何关系** —— memo 只看 prompt_semantics_fingerprint，
    否则改日志/注释/持久化实现都会一次性打穿全部历史 memo。

    ★ 不传 context_pack 时，喂给 sha256 的字节流与 0-2 之前**完全一致**（有黄金向量保证）。
    """
    h = hashlib.sha256()
    h.update(("schema=" + str(schema_version) + ";").encode("utf-8"))
    if context_pack is not None:
        h.update(("pack=" + context_pack_mod.component(context_pack) + ";").encode("utf-8"))
    for p in sorted(os.path.abspath(x) for x in module_paths):
        h.update(os.path.basename(p).encode("utf-8"))
        try:
            with open(p, "rb") as f:
                h.update(hashlib.sha256(f.read()).digest())
        except OSError:
            h.update(b"<unreadable>")
    return h.hexdigest()


def _with_checksum(obj):
    body = dict(obj)
    body.pop("checksum", None)
    body["checksum"] = _digest(body)
    return body


# ---------- RunStore ----------

class RunStore:
    def __init__(self, root, run_id=None, wf_fingerprint=None, allow_fingerprint_change=False,
                 context_pack=None):
        self.root = os.path.abspath(root)
        self.run_id = run_id
        self.wf_fingerprint = wf_fingerprint
        self.allow_fingerprint_change = bool(allow_fingerprint_change)
        # 新建 run 时显式带上 pack（默认 legacy）；resume 时会被 manifest 覆盖。
        self.context_pack = ({"id": context_pack["id"], "version": int(context_pack["version"])}
                             if isinstance(context_pack, dict) else context_pack_mod.legacy())
        self.context_pack_inferred = False
        self.corrupt = []          # 扫描时跳过的坏文件
        self._seq = 0
        self._manifest = None
        self.seq_recovery = None   # open() 时从 durable steps 恢复 seq 的证据（2-1A D1）

    # ---- 路径 ----
    @property
    def run_dir(self):
        if self.run_id is None:
            raise RunStoreError("run_id 未设置")
        return os.path.join(self.root, self.run_id)

    def _manifest_path(self):
        return os.path.join(self.run_dir, "manifest.json")

    def _steps_dir(self):
        return os.path.join(self.run_dir, "steps")

    def _calls_dir(self):
        return os.path.join(self.run_dir, "calls")

    def _effects_dir(self):
        return os.path.join(self.run_dir, "side_effects")

    # ---- 生命周期 ----
    def start(self, meta=None):
        if self.run_id is None:
            self.run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        for d in (self._steps_dir(), self._calls_dir(), self._effects_dir()):
            os.makedirs(d, exist_ok=True)
        now = time.time()
        self._manifest = {
            "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id,
            "workflow_fingerprint": self.wf_fingerprint,
            "context_pack": dict(self.context_pack),
            "status": RUNNING,
            "created_at": now,
            "updated_at": now,
            "step_count": 0,
            "latest_seq": 0,
            "latest_step_id": None,
            "meta": meta or {},
        }
        self._write_manifest()
        return self.run_id

    @classmethod
    def open(cls, root, run_id, wf_fingerprint=None, allow_fingerprint_change=False):
        s = cls(root, run_id=run_id, wf_fingerprint=wf_fingerprint,
                allow_fingerprint_change=allow_fingerprint_change)
        s._manifest = s._load_manifest()
        s._guard_fingerprint()
        s._resolve_pack_from_manifest()
        s._guard_pack()
        # ★ 2-1A D1：resume 后必须从 durable steps 恢复 `_seq`。
        #   原先 open() 不恢复 `_seq`（保持 __init__ 的 0）⇒ 下一次 commit 从 seq 1 重新编号，
        #   造成 seq 重复 / manifest 回退 / 同 step_id 时覆盖已有 checkpoint。
        s._recover_seq_from_steps(s._manifest)
        return s

    def _recover_seq_from_steps(self, manifest):
        """把 `_seq` 恢复到正确位置，**权威是 `steps/` 里已校验的 durable 记录**。

        P0 已确立：`steps/` 是 source of truth，manifest 只是 fast metadata。
        并且既有的 corruption 哲学是"坏文件**跳过**、绝不当作 valid state"
        （见 `valid_steps()`：坏文件只记进 `self.corrupt`）—— 本函数**遵从该哲学**，
        不把损坏升级成拒绝。为兼顾 RS-9 的安全要求（不得让坏文件妨碍正确性），
        `next_seq` 取 `1 + max(磁盘上**所有**已被占用的 seq)`，因此**任何**已存在文件
        （含损坏的）都不会被新 commit 覆盖。

          - manifest **落后** ⇒ 以 steps 为准（并记录；下一次 commit 的 `_write_manifest`
            会自然自愈。本函数**不回写** manifest，保持 open 的只读语义）；
          - manifest **超前** ⇒ 拒绝凭空前跳，`CorruptCheckpoint`（不制造不存在的 checkpoint）；
          - **合法记录之间**出现重复 seq ⇒ `CorruptCheckpoint`（无法唯一确定合法顺序，绝不按文件名猜）。

        正常连续历史下：`next_seq = max_existing_seq + 1`。
        """
        steps = self.valid_steps()                     # 坏文件只进 self.corrupt，不参与恢复
        seqs = [int(r["seq"]) for r in steps]
        dup = sorted({x for x in seqs if seqs.count(x) > 1})
        if dup:
            raise CorruptCheckpoint(
                "steps/ 出现重复 seq，无法唯一确定合法顺序，拒绝恢复：" + str(dup)
                + "（不按文件名排序猜）")
        valid_max = max(seqs) if seqs else 0
        occupied = self._occupied_seqs()               # 含损坏文件所占用的编号
        high = max([valid_max] + occupied) if occupied else valid_max
        declared = int((manifest or {}).get("latest_seq") or 0)
        if declared > high:
            raise CorruptCheckpoint(
                "manifest.latest_seq=%d 超过磁盘上已被占用的最大 seq=%d：拒绝凭空前跳"
                "（不制造不存在的 checkpoint）" % (declared, high))
        self._seq = high
        self.seq_recovery = {
            "source_of_truth": "steps/",
            "durable_max_seq": valid_max,
            "highest_occupied_seq": high,
            "manifest_latest_seq": declared,
            "manifest_behind": declared < valid_max,
            "manifest_ahead": declared > high,
            "reconciled_at_open": declared != high,
            "manifest_rewritten_at_open": False,
            "corrupt_excluded_from_recovery": [c.get("file") for c in self.corrupt],
            "corrupt_raises": False,
            "next_seq": high + 1,
            "note": "遵从既有 corruption 哲学：坏文件跳过、不升级为拒绝；"
                    "next_seq 避开所有已占用编号 ⇒ 不会覆盖任何既有文件。"
                    "manifest 落后时以 steps 为准，由下一次 commit 自愈。",
        }
        return self._seq

    def _occupied_seqs(self):
        """磁盘上**所有**文件名占用的 seq 编号（含损坏文件），用于避免编号撞车。"""
        d = self._steps_dir()
        out = []
        if not os.path.isdir(d):
            return out
        for name in sorted(os.listdir(d)):
            head = name.split("-", 1)[0]
            if head.isdigit():
                out.append(int(head))
        return out

    def _resolve_pack_from_manifest(self):
        """解释 run 自己的 pack。

        ★ 缺字段 ⇒ **historical legacy@1**，不是"当前默认 pack"：
          将来默认变成 layered-context@2 时，老 run 绝不能被悄悄按新语义解释。
        ★ 只在读取层解释，**不回写旧 checkpoint**。
        """
        decl, inferred = context_pack_mod.normalize_decl(self._manifest or {})
        self.context_pack = decl
        self.context_pack_inferred = inferred
        return decl

    def _guard_pack(self):
        """pack 门 —— **比代码指纹门更硬：不被 allow_fingerprint_change 放行**。

        代码差异可以由用户显式承担风险放行；pack 语义缺失不能放行。
        找不到精确实现就抛 PackVersionUnavailable，**禁止 fallback 到当前默认 pack**。
        """
        if self.context_pack_inferred:
            self._manifest.setdefault("context_pack_inferred_legacy", True)
        return context_pack_mod.resolve(self.context_pack)

    def _load_manifest(self):
        p = self._manifest_path()
        if not os.path.exists(p):
            raise RunStoreError("找不到 manifest: " + p)
        m = read_checked_json(p)
        if m.get("run_id") != self.run_id:
            raise CorruptCheckpoint("manifest.run_id 与目录名不一致")
        if m.get("schema_version") != SCHEMA_VERSION:
            raise CorruptCheckpoint("manifest schema_version 不认识: " + str(m.get("schema_version")))
        return m

    def _guard_fingerprint(self):
        want = self.wf_fingerprint
        got = (self._manifest or {}).get("workflow_fingerprint")
        if want is None or got is None or want == got:
            return
        if self.allow_fingerprint_change:
            return
        raise WorkflowFingerprintMismatch(
            "工作流指纹不一致，拒绝静默 resume：run 记录=" + str(got)[:16]
            + " 当前代码=" + str(want)[:16]
            + "。代码或 schema 已变，请显式迁移或另起一个 run。")

    # ---- 每一步 ----
    def commit_step(self, step_id, state_before, state_after, status="OK", extra=None,
                    parent_step_id=None):
        """把一个【已经成功】的状态转换落盘。返回 step 记录。"""
        if self._manifest is None:
            raise RunStoreError("RunStore 未 start/open")
        self._seq += 1
        rec = {
            "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id,
            "step_id": step_id,
            "seq": self._seq,
            "parent_step_id": parent_step_id,
            "workflow_fingerprint": self.wf_fingerprint,
            "context_pack": dict(self.context_pack),
            "state_before": state_before,
            "state_after": state_after,
            "status": status,
            "created_at": time.time(),
            "extra": extra or {},
        }
        rec = _with_checksum(rec)
        # 先落 step 文件（真相来源），再更新 manifest。任一步失败都必须抛出去，
        # 让调用方中止 —— 绝不返回一个"看起来提交成功"的 step。
        try:
            atomic_write_json(os.path.join(self._steps_dir(),
                                           "%04d-%s.json" % (self._seq, step_id)), rec)
            self._manifest.update({"updated_at": time.time(), "step_count": self._seq,
                                   "latest_seq": self._seq, "latest_step_id": step_id})
            self._write_manifest()
        except PersistError:
            raise
        except Exception as e:
            raise PersistError("commit_step 失败: " + repr(e))
        return rec

    def valid_steps(self):
        """按 seq 升序返回所有【校验通过】的 step；坏文件只记进 self.corrupt，不参与恢复。"""
        self.corrupt = []
        out = []
        d = self._steps_dir()
        if not os.path.isdir(d):
            return out
        for name in sorted(os.listdir(d)):
            if not name.endswith(".json"):
                if name.endswith(".tmp-" + name.split(".tmp-")[-1]) or ".tmp-" in name:
                    self.corrupt.append({"file": name, "reason": "半写临时文件，已忽略"})
                continue
            p = os.path.join(d, name)
            try:
                rec = read_checked_json(p)
                for k in _STEP_REQUIRED:
                    if k not in rec:
                        raise CorruptCheckpoint("缺少字段 " + k)
                out.append(rec)
            except CorruptCheckpoint as e:
                self.corrupt.append({"file": name, "reason": str(e)})
        out.sort(key=lambda r: r["seq"])
        return out

    def latest_step(self):
        steps = self.valid_steps()
        return steps[-1] if steps else None

    def resume(self):
        """返回恢复点。state = 最后一个完整 checkpoint 的 state_after。"""
        steps = self.valid_steps()
        last = steps[-1] if steps else None
        return {
            "run_id": self.run_id,
            "manifest": self._manifest,
            "resume_from_seq": last["seq"] if last else 0,
            "resume_from_step": last["step_id"] if last else None,
            "state": last["state_after"] if last else None,
            "valid_steps": len(steps),
            "corrupt": list(self.corrupt),
            "seq_recovery": self.seq_recovery,
        }

    def finish(self, status=DONE, extra=None):
        if self._manifest is None:
            raise RunStoreError("RunStore 未 start/open")
        self._manifest.update({"status": status, "updated_at": time.time(),
                               "finished_at": time.time(), "finish_extra": extra or {}})
        self._write_manifest()
        return self._manifest


    def _write_manifest(self):
        atomic_write_json(self._manifest_path(), _with_checksum(self._manifest))

    # ---- 模型调用台账（性质 3：不重复花钱）----
    @staticmethod
    def call_key(step_id, agent_id, model, family, messages, context_pack=None,
                 semantics_fingerprint=None):
        """模型调用幂等键（**同时就是台账文件名**）。

        ★ key 方案由 **pack** 决定，不由代码版本决定：
            pack = legacy-full-history@1 ⇒ scheme 1 = 下面这条公式，与 0-2 之前**逐字节相同**；
            pack ≠ legacy                ⇒ scheme 2 = 再并入 prompt_semantics_fingerprint + pack 身份。
        这样旧 run resume 时旧 key 依旧算得出来，不会"恢复时重新付钱"。
        """
        body = {"step": step_id, "agent": agent_id, "model": model,
                "family": family, "messages": messages}
        if context_pack is not None and context_pack_mod.memo_scheme(context_pack) == 2:
            if not semantics_fingerprint:
                raise RunStoreError("pack=" + context_pack_mod.component(context_pack)
                                    + " 使用 scheme 2，但调用方没有提供 prompt_semantics_fingerprint")
            body["context_pack"] = context_pack_mod.component(context_pack)
            body["prompt_semantics"] = semantics_fingerprint
        return _digest(body)[:32]

    @staticmethod
    def memo_scheme_of(context_pack):
        """当前生效的 key 方案（便于上层记录到调用台账里）。"""
        return context_pack_mod.memo_scheme(context_pack)

    @staticmethod
    def call_identity(context_pack, model, family, role_prompt_version=None,
                      protocol_version=None):
        """返回 `(semantics_fingerprint, renderer_id)` —— **算 key 与写台账必须用同一对值**。

        `call_key(..., semantics_fingerprint=sf)` 与
        `record_call(..., semantics_fingerprint=sf, renderer_id=r)` 只有用**同一对**
        才成立；把它们分行手写正是会漂移的地方（sf 进了 key、renderer 没进记录，或反之）。
        legacy 的 scheme 1 不用语义指纹 ⇒ sf 为 None（此时 renderer_id 也应为 None）。
        """
        if context_pack_mod.memo_scheme(context_pack) != context_pack_mod.MEMO_SCHEME_SEMANTIC:
            return None, None
        renderer_id = context_pack_mod.renderer(context_pack)
        sf = context_pack_mod.prompt_semantics_fingerprint(
            context_pack, role_prompt_version=role_prompt_version,
            protocol_version=protocol_version, model=model, family=family,
            renderer=renderer_id)
        return sf, renderer_id

    def _call_path(self, key):
        return os.path.join(self._calls_dir(), key + ".json")

    def lookup_call(self, key):
        p = self._call_path(key)
        if not os.path.exists(p):
            return None
        try:
            return read_checked_json(p)
        except CorruptCheckpoint:
            return None

    def record_call(self, key, step_id, agent_id, model, family, content,
                    request_id=None, usage=None, renderer_id=None,
                    semantics_fingerprint=None):
        """把一个**已成功**的模型调用写进台账（幂等：命中即不重复花钱）。

        ★ 2026-09-25（用户裁定）：台账增补两个**审计字段** —— `renderer_id` 与
          `semantics_fingerprint`。这不是优化，是把「这条调用当时到底由什么 pack、
          什么 renderer、什么 prompt 语义产生」写死在记录**里面**，让 canary readiness
          的 R1（四字段三处一致）能从日志事后核对，而不是只能拿当前注册表重新推导。

        三条纪律（**只做加法**：不改 key 算法、不改 memo body、不改 legacy 的 key 结构）：
          1. `renderer_id` = 调用方**实际喂给** `prompt_semantics_fingerprint(renderer=…)`
             的那个值（也就是进了 key body 的 `context_renderer_id`）。**不由本函数
             从注册表派生** —— 派生值可能与 key 里的值不一致（调用方可以给 sf 传别的
             renderer），那会把「记录」变成一句未被验证的声明。
          2. pack 要求 renderer（`renderer_required=True`，当前 = @3）却缺 `renderer_id`
             ⇒ **拒绝写入**。缺 renderer 的记录无法回答「当时是谁渲染的」。
          3. scheme 2 缺 `semantics_fingerprint` ⇒ **拒绝写入**；scheme 1（legacy）的
             key **不含**语义指纹，此时**禁止**写入非空 sf —— 记一个没参与 key 的指纹，
             比不记更糟：它看起来像「key 已绑定语义」，实际没有。

        兼容性：旧台账文件没有这两个字段，读取侧（`calls()` / `lookup_call()`）行为
        完全不变；本函数只影响**之后新写**的记录。`SCHEMA_VERSION` 不变（改它会让所有
        旧 manifest 无法加载）。
        """
        scheme = context_pack_mod.memo_scheme(self.context_pack)
        if scheme == context_pack_mod.MEMO_SCHEME_SEMANTIC:
            if not semantics_fingerprint:
                raise RunStoreError(
                    "pack=" + context_pack_mod.component(self.context_pack)
                    + " 使用 scheme 2，但台账写入没有给 semantics_fingerprint —— "
                    "这条记录将无法事后核对「当时是什么 prompt 语义」（R1），拒绝写入不完整审计记录。")
        elif semantics_fingerprint:
            raise RunStoreError(
                "pack=" + context_pack_mod.component(self.context_pack)
                + " 使用 scheme 1（key 不含语义指纹），却给了 semantics_fingerprint —— "
                "记录一个没参与 key 的指纹会误导审计，拒绝写入。")
        if context_pack_mod.renderer_required(self.context_pack) and not renderer_id:
            raise RunStoreError(
                "pack=" + context_pack_mod.component(self.context_pack)
                + " 要求声明 renderer（裁定 A），但台账写入没有给 renderer_id —— "
                "这条记录将无法回答「当时是谁把状态呈现给模型的」。")
        rec = _with_checksum({
            "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id,
            "key": key,
            "step_id": step_id,
            "agent_id": agent_id,
            "model": model,
            "family": family,
            "context_pack": dict(self.context_pack),
            "memo_scheme": scheme,
            # ★ 审计字段（加法）。legacy / @2 历史上没有 renderer 概念 ⇒ 写 None（而不是省略）：
            #   「这条记录诞生时该字段已存在，而该 pack 确实没有 renderer」是一个**结论**，
            #   「字段不存在」只说明记录早于该字段。「缺席」与「不适用」必须可区分。
            "renderer_id": renderer_id,
            "semantics_fingerprint": semantics_fingerprint,
            "request_id": request_id,
            "usage": usage or {},
            "content": content,
            "created_at": time.time(),
        })
        atomic_write_json(self._call_path(key), rec)
        return rec

    def calls(self):
        out = []
        d = self._calls_dir()
        if not os.path.isdir(d):
            return out
        for name in sorted(os.listdir(d)):
            if not name.endswith(".json"):
                continue
            try:
                out.append(read_checked_json(os.path.join(d, name)))
            except CorruptCheckpoint:
                continue
        out.sort(key=lambda r: r.get("created_at", 0))
        return out

    # ---- 副作用台账（性质 3：已完成的不再执行）----
    def _effect_path(self, key):
        # key 可能是任意字符串（含 ":" 等 Windows 非法文件名字符）→ 文件名用哈希，原 key 存在记录里
        return os.path.join(self._effects_dir(),
                            hashlib.sha256(key.encode("utf-8")).hexdigest()[:24] + ".json")

    def side_effect_done(self, key):
        p = self._effect_path(key)
        if not os.path.exists(p):
            return False
        try:
            return bool(read_checked_json(p).get("committed"))
        except CorruptCheckpoint:
            return False

    def mark_side_effect(self, key, step_id=None, meta=None):
        rec = _with_checksum({
            "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id,
            "key": key,
            "step_id": step_id,
            "committed": True,
            "meta": meta or {},
            "created_at": time.time(),
        })
        atomic_write_json(self._effect_path(key), rec)
        return rec

    # ---- 概览 ----
    def summary(self):
        m = self._manifest or {}
        steps = self.valid_steps()
        calls = self.calls()
        tin = sum(int((c.get("usage") or {}).get("prompt_tokens", 0) or 0) for c in calls)
        tout = sum(int((c.get("usage") or {}).get("completion_tokens", 0) or 0) for c in calls)
        return {
            "run_id": self.run_id,
            "status": m.get("status"),
            "steps": len(steps),
            "calls": len(calls),
            "tokens_in": tin,
            "tokens_out": tout,
            "corrupt": len(self.corrupt),
            "last_step": steps[-1]["step_id"] if steps else None,
        }


# ---------- 静态工具 ----------

def list_runs(root):
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return []
    out = []
    for name in sorted(os.listdir(root)):
        if os.path.exists(os.path.join(root, name, "manifest.json")):
            out.append(name)
    return out


def verify_run(root, run_id):
    """只读体检：能否恢复、有没有坏 checkpoint。"""
    s = RunStore(root, run_id=run_id)
    s._manifest = s._load_manifest()
    r = s.resume()
    r["summary"] = s.summary()
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description="可恢复 Run 持久化（P0）")
    ap.add_argument("cmd", choices=["list", "show", "verify"])
    ap.add_argument("--root", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "runs"))
    ap.add_argument("--run-id", default="")
    args = ap.parse_args(argv)

    if args.cmd == "list":
        for r in list_runs(args.root):
            s = RunStore(args.root, run_id=r)
            s._manifest = s._load_manifest()
            print(json.dumps(s.summary(), ensure_ascii=False))
        return 0

    if not args.run_id:
        print("需要 --run-id")
        return 2
    info = verify_run(args.root, args.run_id)
    print(json.dumps({k: v for k, v in info.items() if k != "manifest"},
                     ensure_ascii=False, indent=2))
    if args.cmd == "show":
        s = RunStore(args.root, run_id=args.run_id)
        for st in s.valid_steps():
            print("%04d %-24s %s" % (st["seq"], st["step_id"], st["status"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
