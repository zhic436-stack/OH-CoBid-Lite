"""worker_runtime：让一个真实 Worker Agent 第一次在受控 workspace 里完成一个真实任务。

四件事（用户 2026-09-23 拍板的 P1-C 范围）：
  1. **Workspace**：每个 task 一个工作目录，两重边界（物理在 root 内 / 只改声明过且持锁的资源）；
  2. **Worker Runtime**：给 Agent 任务书 + 锁定方案 + 允许资源，让它【真的】读/写/跑命令；
     **不把"模型输出了一段代码"当成"任务完成"**；
  3. **Event Log**：读、写、命令、结果、错误全部留痕；但 **event log 不是裁决权威**；
  4. **完成契约**：Worker 不能自己说"我做完了"，必须提交
     {deliverables, changed_resources, commands_run, evidence_results, unresolved_issues}，
     而且其中**事实类字段由程序从 event log / 磁盘推导**，模型只能声明意图类字段。
     过了才 RUNNING -> REVIEW（绝不直接 DONE）。

动作协议：模型每一步只输出一个 JSON 动作（我们的可用模型不保证 function-calling，
所以用文本 JSON 协议；程序解析、校验、执行、记账 —— 与 Evidence Gate 同一种权力结构）。

零新增第三方依赖。
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import context_manager as ctx_mod
import context_pack as context_pack_mod
import event_log
import gateway
import resource_locks
import run_store
import vdc_lite
import vdc_run
import workboard as wb_mod
import workspace as ws_mod

ACTION_KINDS = ("list_dir", "read_file", "write_file", "run_command", "submit")

SYS_WORKER_V1 = (
    "你是一个执行任务的 Worker Agent。你要在给定的工作目录里**真的把活干完**，"
    "而不是把代码贴出来就算完成。"
    "每一步只输出【一个】JSON 对象，不要输出别的任何文字："
    "{\"action\":\"list_dir\",\"path\":\".\"}"
    "{\"action\":\"read_file\",\"path\":\"相对路径\"}"
    "{\"action\":\"write_file\",\"path\":\"相对路径\",\"content\":\"文件的完整内容\"}"
    "{\"action\":\"run_command\",\"command\":\"命令行\"}"
    "{\"action\":\"submit\",\"deliverables\":[\"交付物说明\"],"
    "\"changed_resources\":[\"你确实改动过的相对路径\"],"
    "\"evidence_claims\":[{\"evidence\":\"验收命令\",\"result\":\"PASS 或 FAIL\"}],"
    "\"unresolved_issues\":[\"还没解决的问题\"]}"
    "硬规则："
    "① 你只能改【任务声明可改】的那些资源，改别的一律被程序拒绝；"
    "② 写文件时必须给出**完整**文件内容，不是补丁；"
    "③ 命令在 workspace 根目录下执行，只允许指定的前缀；"
    "④ 提交前你必须自己先把验收命令跑过；"
    "⑤ changed_resources 必须与你实际改动完全一致，否则会被程序打回；"
    "⑥ 没干完就说没干完，禁止把没做完的事情声称做完。"
)
SYS_WORKER_V2 = SYS_WORKER_V1 + (
    "【read_file 范围读取】read_file 支持可选 start_line / max_lines，"
    "可直接读大文件的指定行区间，无需整文件读取。"

    "【执行阶段协议 v2】INSPECT（只读了解现状）→ MODIFY（改目标代码／写测试）→ VERIFY（真的运行验证）→ SUBMIT。"
    "**探索不是 deliverable**：读文件、grep、list_dir 只是支撑 MODIFY 的手段。"
    "【预算纪律 v2】每轮都会告诉你 steps_used / steps_remaining。当 steps_remaining <= 4 时，"
    "禁止继续无目的横向扫读文件；必须二选一：(a) 已有足够信息 ⇒ 立刻 MODIFY / VERIFY / SUBMIT；"
    "(b) 信息不足且存在明确 blocker ⇒ 明确失败并写清 blocker，而不是把预算读干。"
    "禁止用临时扫描脚本代替真正的目标代码修改。"
)

WORKER_PROTOCOL_V1 = "worker-protocol@1"
WORKER_PROTOCOL_V2 = "worker-protocol@2"


_PIPELINE_PROVENANCE_PATHS = (
    "results/phase3a-engineering-closure/planner-raw-persistence-proof.json",
    "results/phase3a-engineering-closure/",
)


def _is_pipeline_provenance(rel):
    """canonical 管线自身写出的 provenance（程序写、非 worker 越界改动）。"""
    r = str(rel).replace("\\", "/")
    return any(r == p or r.startswith(p) for p in _PIPELINE_PROVENANCE_PATHS)


class UnknownWorkerProtocol(Exception):
    """未知 worker 协议版本 —— 必须 fail closed，禁止 silent fallback。"""


def worker_protocol_version(explicit=None):
    """显式协议选择：参数 > env(DSH_WORKER_PROTOCOL) > 默认 @1（历史回放契约）。

    显式传入未知版本 ⇒ **fail closed**（不静默回落到 @1，否则协议无法被机械证明）。
    """
    if explicit is None:
        explicit = os.environ.get("DSH_WORKER_PROTOCOL")
    if explicit is None:
        return WORKER_PROTOCOL_V1
    if explicit not in (WORKER_PROTOCOL_V1, WORKER_PROTOCOL_V2, WORKER_PROTOCOL_V3):
        raise UnknownWorkerProtocol("UNKNOWN_WORKER_PROTOCOL: %r" % (explicit,))
    return explicit


def sys_worker(protocol=None):
    v = worker_protocol_version(protocol)
    if v == WORKER_PROTOCOL_V3:
        return SYS_WORKER_V2 + SYS_WORKER_V3_FRAME
    if v == WORKER_PROTOCOL_V2:
        return SYS_WORKER_V2
    return SYS_WORKER_V1


SYS_WORKER = SYS_WORKER_V1        # 兼容别名（默认 = 冻结 v1）

# 运行命令会产生这些副产品，它们不是 Worker 的"改动"，也不该把它卡在契约上
# ⚠ 2026-09-25 卫生补丁："_log" 是**历史遗留**条目——旧默认曾把 event log 落在
#   workspace 内的 <ws>/_log，噪音名单是在给那个默认擦屁股。新默认已把运行期控制文件
#   移出 workspace（见 default_log_dir / resolve_control_paths），此处保留仅为让旧 run
#   的判定语义不变。**不得**再用"加进噪音名单"的方式掩盖任何新的控制文件泄漏。
NOISE_PARTS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git", "_log"}
NOISE_SUFFIX = (".pyc", ".pyo", ".pyd")

# ★ assistant 文本的**唯一**序列化路径（2026-09-25 裁定）：
#   replay 的原则是「从已记录的 request 确定性重新执行同一个 serialization path」，
#   而不是从执行结果反推请求。任何新增的 push 站点都必须走这个函数。
ASSISTANT_CHAR_LIMIT = 1500


def serialize_assistant(request):
    """把 request（解析出的动作字典）序列化成进入上下文的 assistant 文本。"""
    return json.dumps(request, ensure_ascii=False)[:ASSISTANT_CHAR_LIMIT]


def build_brief(task, declared, scheme, max_steps):
    """任务书（③ Task Context）的**唯一**构造点。

    2026-09-25 从 WorkerRuntime.brief() 抽出为纯函数，输出字节完全一致
    （仪器标定需要用录下来的哈希 oracle 反推"当时到底发了什么"，必须能独立调用）。
    """
    declared = [d["rel"] + ("/" if d["is_dir"] else "") for d in (declared or [])]
    return (
        "【任务】" + str((task or {}).get("objective") or "") + chr(10)
        + "【交付物要求】" + json.dumps((task or {}).get("deliverables") or [],
                                        ensure_ascii=False) + chr(10)
        + "【验收方式】" + json.dumps((task or {}).get("evidence") or [], ensure_ascii=False)
        + "（你必须在提交前亲自跑过）" + chr(10)
        + "【允许修改的资源】" + json.dumps(declared, ensure_ascii=False) + chr(10)
        + "【工作目录】workspace 根（你写路径时用相对路径）" + chr(10)
        + "【已经锁定、不可推翻的方案】" + chr(10) + (scheme or "(无)")[:3000] + chr(10)
        + "【步数预算】最多 " + str(max_steps) + " 步，超了就算没干完。"
    )


DEFAULT_ALLOW = ["python ", "python3 ", "pytest", "echo ", "dir", "type ", "findstr ",
                 "grep ", "rg ", "git grep ", "find "]   # R4 A 类修复：只读代码检索能力（管道 | 仍被黑名单拒绝）
DEFAULT_DENY = ["rm ", "del ", "rmdir", "format", ">", ">>", "|", "&", "curl", "wget",
                "Invoke-", "Remove-", "shutdown", "cd ", "powershell", "cmd ", "start "]


def is_noise(rel):
    parts = str(rel).replace("\\", "/").split("/")
    if any(p in NOISE_PARTS for p in parts):
        return True
    base = parts[-1]
    return base.endswith(NOISE_SUFFIX) or base.startswith(".tmp-")


# ---------------- 运行期控制文件的位置（2026-09-25 卫生补丁） ----------------
# 不变式：**event log 与 locks db 是运行期控制文件，不是被测产物，一律落在 workspace 之外。**
# 起因：2026-09-24 v1 的 A1 臂因 <ws>/locks.db-shm 被判"越界改动"、3 次 submit 被打回，
#       整臂重跑。默认值把装置自己的文件写进了被测目录。
# 纪律：推导不出安全位置就**拒绝运行**，绝不静默落进 workspace（也不靠噪音名单打补丁）。

CONTROL_DIRNAME = "_log"


def _inside_workspace(path, ws_root):
    """path 是否位于 ws_root 内部（path == ws_root 也算在内）。"""
    p = os.path.abspath(path)
    w = os.path.abspath(ws_root)
    if p == w:
        return True
    return p.startswith(w.rstrip("\\/") + os.sep)


def default_log_dir(ws_root):
    """log_dir 的默认位置：**workspace 的父目录**下 /_log/<workspace 名>。

    不用 <ws>/_log：那正是要被消灭的旧默认。
    """
    w = os.path.abspath(ws_root)
    parent = os.path.dirname(w) or os.path.dirname(os.path.abspath(os.sep))
    name = os.path.basename(w) or "workspace"
    return os.path.join(parent, CONTROL_DIRNAME, name)


def resolve_control_paths(ws_root, log_dir_arg, locks_db_arg):
    """返回 (log_dir, locks_db, error)。error 非空即必须拒绝运行。"""
    raw_log = str(log_dir_arg or "").strip()
    log_dir = os.path.abspath(raw_log) if raw_log else default_log_dir(ws_root)
    if _inside_workspace(log_dir, ws_root):
        return None, None, (
            "log_dir 落在 workspace 内：" + log_dir + chr(10)
            + "event log 与 locks db 属运行期控制文件，必须在 workspace 之外；"
            + "请显式传 --log-dir 指向 workspace 之外的目录。")
    raw_locks = str(locks_db_arg or "").strip()
    # 默认与 event log 同处一个目录：运行期控制文件集中在一个已知位置。
    locks_db = os.path.abspath(raw_locks) if raw_locks else os.path.join(log_dir, "locks.db")
    if _inside_workspace(locks_db, ws_root):
        return None, None, (
            "locks db 落在 workspace 内：" + locks_db + chr(10)
            + "它会被算进 changed_resources 并让 Worker 被判越界；"
            + "请把 --locks-db 指到 workspace 之外（或只传 --log-dir 用默认值）。")
    return log_dir, locks_db, None


def command_allowed(command, allow=None, deny=None):
    for _t in UNIX_ONLY_TOKENS:
        if _t in str(command):
            return False, ("SHELL_DIALECT_UNSUPPORTED: cmd.exe 不支持 %r；"
                            "请使用单条命令（或 cmd.exe 原生 `&&`）" % (_t,))
    c = " " + str(command).strip() + " "
    for d in (deny or DEFAULT_DENY):
        if d in c:
            return False, "命中黑名单: " + d
    if not any(str(command).strip().startswith(p) for p in (allow or DEFAULT_ALLOW)):
        return False, "命令不在允许前缀内"
    return True, ""


# ---- 证据/命令执行环境中和（run 旋钮不得污染被测仓库自身的 canonical 默认状态） ----
_RUN_ENV_KNOBS = (
    "DSH_PLANNER_PROTOCOL", "DSH_WORKER_PROTOCOL",
    "DSH_REPAIR_BUDGET", "DSH_REPLAN_BUDGET", "DSH_VDC_RETRY_BUDGET",
    "DSH_PIPELINE_REPAIR_BUDGET", "DSH_PROVIDER_CALL_TIMEOUT", "DSH_PROVIDER_TIMEOUT",
)


def _canonical_child_env(ws_root):
    """子进程 env：剔除 run 自身旋钮，保留 PATH/PYTHONPATH 等。"""
    env = {k: v for k, v in os.environ.items() if k not in _RUN_ENV_KNOBS}
    env["PYTHONPATH"] = str(ws_root) + os.pathsep + env.get("PYTHONPATH", "")
    return env


class WorkerRuntime:
    def __init__(self, task, scheme, ws, log, agent, chat_fn, board=None, task_id=None,
                 max_steps=10, command_timeout=300, allow=None, deny=None, log_fn=print,
                 call_hook=None, pack=None, policy=None, protocol_version=None):
        # 1-1：pack 决定"历史怎么表示"。legacy 逐字节等于 0-2 之前的行为。
        self.pack = pack if isinstance(pack, dict) else context_pack_mod.legacy()
        self.policy = policy if policy is not None else ctx_mod.load_policy()
        self.pairs = []          # 每步 (assistant, user) 对 + 结构化字段
        self._last_meta = {}
        self.task = task
        self.scheme = scheme or ""
        self.ws = ws
        self.log = log
        self.agent = agent
        self.chat_fn = chat_fn
        self.board = board
        self.task_id = task_id or task.get("task_id")
        self.max_steps = int(max_steps)
        self.command_timeout = command_timeout
        self.allow = allow
        self.deny = deny
        self.log_fn = log_fn
        self.call_hook = call_hook        # 用来把模型调用也记进调用台账（P0 复用）
        # ④ 台账接入：key 与记录（以及 model_call 事件）共用这一对值，构造时一次算定。
        #   legacy/@2 → renderer_id 为 None；legacy 的 sf 也是 None（scheme 1 不用语义指纹）。
        self.semantics_fingerprint, self.renderer_id = run_store.RunStore.call_identity(
            self.pack, self.agent.get("model"), self.agent.get("family"))
        self.memo_scheme = context_pack_mod.memo_scheme(self.pack)
        self.steps = 0
        self.governor = ExecutionProgressGovernor(
            self.max_steps, declared=[d["rel"] for d in self.ws.declared])
        self.protocol_version = worker_protocol_version(protocol_version)
        self.calls = 0
        self.tokens_in = 0
        self.tokens_out = 0

    # ---------- 记账 ----------
    def _say(self, msg):
        self.log_fn("   " + msg)

    def _emit(self, kind, payload, parent=None):
        return self.log.append(kind, payload, parent=parent)

    # ---------- 任务书 ----------
    def brief(self):
        return build_brief(self.task, self.ws.declared, self.scheme, self.max_steps)

    # ---------- 1-1 上下文装配 ----------
    def _build_messages(self):
        '''canonical message 构造 + runtime governor directive 注入
        （directive 是 runtime control message，不是 frozen system prompt）。'''
        messages, meta = self._build_messages_base()
        gov = getattr(self, 'governor', None)
        if gov is not None and self.protocol_version != WORKER_PROTOCOL_V1:
            # 调用模型**之前**就给出收窄后的动作空间（model-facing contraction）
            ctrl = ("[RUNTIME_ACTION_CONTRACT] mode=" + gov.mode
                    + " allowed_actions=" + repr(gov.allowed_actions))
            d = gov.directive()
            if d:
                ctrl = ctrl + chr(10) + d
            messages = list(messages) + [{'role': 'user', 'content': ctrl}]
        return messages, meta

    def _build_messages_base(self):
        return ctx_mod.build_messages(
            pack=self.pack, system_text=sys_worker(self.protocol_version), task_text=(self.brief() if self.protocol_version == WORKER_PROTOCOL_V1
                       else _task_text_with_budget(self)),
            pairs=self.pairs, step=self.steps, max_steps=self.max_steps, policy=self.policy)

    def _push(self, assistant, user, kind=None, ok=None, result=None, action=None, request=None):
        # action identity 可能由 request 承载（真实调用点传 request=action dict）——
        # governor 必须拿到真实 action 名，否则写入永远不会点亮 deliverable_progress（R20–R22 实证）。
        if isinstance(action, dict):
            action = action.get('action')
        if action is None and isinstance(request, dict):
            action = request.get('action')
        _gov_ev = self.governor.note(action, ok=ok, result=result)
        if _gov_ev:
            self._emit('governor_progress', _gov_ev)
        """记录一对 (assistant, user)，并**把这对原文原样写进事件日志**。

        ★ 2026-09-25 修复（B / 规范路径）：pair_pushed 事件是 replay 的**唯一**数据源。
          日志里存的是**实际进入 _push 的 assistant/user 原文**，所以 replay 不需要、
          也不允许从执行结果反推请求。v1 日志没有该事件 ⇒ 只能 historical recovery。
        这里存的 assistant/user 文本与 0-2 之前 append 的逐字节相同，所以 legacy pack
        装配出来与旧行为完全一致——单变量纪律由构造保证，而不是靠人眼比对。
        """
        result = result if isinstance(result, dict) else {}
        rec = {"assistant": assistant, "user": user, "kind": kind, "ok": ok,
               "path": result.get("path"), "sha256": result.get("sha256"),
               "command": result.get("command"), "exit_code": result.get("exit_code")}
        if kind == "read_file" and ok and isinstance(result.get("content"), str):
            # 模型实际看到的正文是截断后的，sha 就按它算
            rec["content_sha256"] = hashlib.sha256(
                result["content"].encode("utf-8")).hexdigest()
        rec["request"] = request
        rec["index"] = len(self.pairs)
        self.pairs.append(rec)
        # 机检不变式：request 走同一条序列化路径必须复现出记录下来的原文。
        # 若为 False，说明序列化路径变过——此时 replay 仍以**记录的原文**为准，
        # 但把这个偏差显式暴露出来，不允许静默。
        # ★ 三层证据（2026-09-25 裁定，schema v2 起长期固定）：
        #   raw text（下列 *_raw）      = 精确 replay 的 canonical source
        #   structured request          = 审计 / 分析 / 未来迁移（**不得**用于还原字节）
        #   hash / digest               = 快速一致性校验
        #   三者不得互相替代。字段名带 _raw 就是为了不让任何人把 request 当原文用。
        self._emit("pair_pushed", {
            "index": rec["index"], "kind": kind, "ok": ok,
            "assistant_raw": assistant, "user_raw": user,
            "request": request, "request_role": "semantic_evidence_only",
            "serialization": ("serialize_assistant" if request is not None else "verbatim"),
            "serialized_matches": (True if request is None
                                   else serialize_assistant(request) == assistant),
            "path": rec.get("path"), "sha256": rec.get("sha256"),
            "command": rec.get("command"), "exit_code": rec.get("exit_code"),
            "content_sha256": rec.get("content_sha256"),
        })
        return rec

    # ---------- 动作执行 ----------
    def _exec(self, action, parent):
        kind = str(action.get("action") or "").strip()
        if kind not in ACTION_KINDS:
            return {"ok": False, "kind": "BAD_ACTION",
                    "detail": "未知动作 " + kind + "，只允许 " + ", ".join(ACTION_KINDS)}
        try:
            if kind == "list_dir":
                rel = action.get("path") or "."
                items = self.ws.list_dir(rel)
                self._emit("list_dir", {"path": rel, "items": items}, parent=parent)
                return {"ok": True, "kind": kind, "path": rel, "items": items}

            if kind == "read_file":
                rel = str(action.get("path") or "")
                text = self.ws.read_text(rel)
                _sl, _ml = action.get("start_line"), action.get("max_lines")
                _rng = None
                if _sl is not None or _ml is not None:
                    _ls = text.splitlines(True)
                    try:
                        _s0 = max(1, int(_sl)) if _sl is not None else 1
                        _n = int(_ml) if _ml is not None else 200
                    except (TypeError, ValueError):
                        return {"ok": False, "kind": "BAD_RANGE",
                                "detail": "start_line/max_lines 必须是整数"}
                    _n = max(1, min(_n, 400))
                    _s0 = min(_s0, max(1, len(_ls)))
                    text = "".join(_ls[_s0 - 1:_s0 - 1 + _n])
                    _rng = {"start_line": _s0, "max_lines": _n, "total_lines": len(_ls)}
                else:
                    text = text[:6000]
                self._emit("read_file", {"path": rel, "chars": len(text),
                                         "sha256": ws_mod.sha256_file(self.ws.resolve(rel))},
                           parent=parent)
                _out = {"ok": True, "kind": kind, "path": rel, "content": text[:6000]}
                if _rng:
                    _out["range"] = _rng
                return _out

            if kind == "write_file":
                rel = str(action.get("path") or "")
                content = action.get("content")
                if not isinstance(content, str):
                    return {"ok": False, "kind": "BAD_CONTENT", "detail": "content 必须是字符串"}
                ok, why = self.ws.authorize_write(rel)
                if not ok:
                    self._emit("denied", {"action": "write_file", "path": rel, "reason": why},
                               parent=parent)
                    return {"ok": False, "kind": "DENIED", "path": rel, "reason": why}
                info = self.ws.write_text(rel, content)
                self._emit("write_file", {"path": info["path"], "bytes": info["bytes"],
                                          "sha256": info["sha256"], "created": info["created"]},
                           parent=parent)
                return {"ok": True, "kind": kind, "path": info["path"],
                        "bytes": info["bytes"], "sha256": info["sha256"]}

            if kind == "run_command":
                cmd = str(action.get("command") or "").strip()
                allowed, why = command_allowed(cmd, self.allow, self.deny)
                if not allowed:
                    self._emit("denied", {"action": "run_command", "command": cmd,
                                          "reason": why}, parent=parent)
                    return {"ok": False, "kind": "DENIED", "command": cmd,
                            "shell_dialect": SHELL_DIALECT, "reason": why}
                obs = self._run(cmd)
                self._emit("run_command", {"command": cmd, "observation": obs}, parent=parent)
                return {"ok": obs["exit_code"] == 0, "kind": kind, "command": cmd,
                        "shell_dialect": SHELL_DIALECT,
                        "timeout_seconds": self.command_timeout,
                        "exit_code": obs["exit_code"], "stdout": obs["stdout"][:2000],
                        "stderr": obs["stderr"][:800]}
        except ws_mod.OutOfBounds as e:
            self._emit("denied", {"action": kind, "reason": "OUT_OF_BOUNDS: " + str(e)},
                       parent=parent)
            return {"ok": False, "kind": "DENIED", "reason": "OUT_OF_BOUNDS: " + str(e)}
        except ws_mod.NotAuthorized as e:
            self._emit("denied", {"action": kind, "reason": str(e)}, parent=parent)
            return {"ok": False, "kind": "DENIED", "reason": str(e)}
        except FileNotFoundError as e:
            return {"ok": False, "kind": "NOT_FOUND", "detail": str(e)}
        except Exception as e:
            self._emit("error", {"action": kind, "error": repr(e)}, parent=parent)
            return {"ok": False, "kind": "ERROR", "detail": repr(e)}
        return {"ok": False, "kind": "UNREACHABLE"}

    def _run(self, command):
        """有界执行：超时必须杀掉**整棵进程树**并以有限等待收尾。

        Windows 上 shell=True 的孙进程会继承 stdout/stderr 管道；只 kill cmd.exe 时
        communicate() 会因管道未关而**永久阻塞**（实测：一个真实 run 因此挂住 20 分钟）。
        因此超时后按 PID 杀整棵树，再做有限等待，绝不让 worker 无限挂住。
        """
        kwargs = {}
        if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        p = subprocess.Popen(command, shell=True, cwd=self.ws.root,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=_canonical_child_env(self.ws.root), **kwargs)
        timed_out = False
        try:
            out, err = p.communicate(timeout=self.command_timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            self._kill_tree(p)
            try:
                out, err = p.communicate(timeout=15)
            except Exception:
                out, err = b"", b""
                for stream in (p.stdout, p.stderr):
                    try:
                        stream.close()
                    except Exception:
                        pass
                try:
                    p.wait(timeout=5)
                except Exception:
                    pass
        code = p.returncode if p.returncode is not None else (124 if timed_out else 1)
        return {"exit_code": code,
                "stdout": (out or b"").decode("utf-8", "replace"),
                "stderr": (err or b"").decode("utf-8", "replace"),
                "timed_out": timed_out}

    @staticmethod
    def _kill_tree(p):
        """按 PID 杀掉整棵进程树（Windows: taskkill /T；POSIX: killpg）。"""
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                               capture_output=True, timeout=20)
            else:
                import signal as _sig
                os.killpg(os.getpgid(p.pid), _sig.SIGKILL)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass

    # ---------- 完成契约 ----------
    def _verify_contract(self, claim, before):
        """事实类字段一律由程序推导；模型只能声明意图类字段。"""
        diff = self.ws.diff(before)
        raw = sorted(set(diff["created_or_modified"]) | set(diff["removed"]))
        # 声明范围内的真实改动才算"交付改动"；命令产生的 __pycache__ 等算噪音；
        # 其余（理论上写不出去，但命令有可能造出来）一律报"越界改动"。
        actual_changed = [r for r in raw
                          if self.ws._declared_ok(r) and not is_noise(r)]
        outside = [r for r in raw if not self.ws._declared_ok(r) and not is_noise(r)]
        # 程序控制的副作用收敛（不是 noise 豁免）：
        #   * 本次 run **新建**的未声明文件（不在 baseline）⇒ 可确定性归因 ⇒ 自动清理 + provenance
        #   * baseline 中**原本存在**的未声明文件被改/删 ⇒ 保持 fail-closed（不得当 noise）
        _pre = set(before.keys()) if isinstance(before, dict) else set()
        _cleaned, _remain = [], []
        # canonical 管线自身的 provenance 输出（程序写、非 worker 写）：
        # 只按**明确的 canonical provenance 路径模式**识别，留痕不算越界；
        # 其余越界改动仍 fail-closed（不做 results/** 全面豁免）。
        _PIPELINE_PROV = ("results/phase3a-engineering-closure/planner-raw-persistence-proof.json",
                          "results/phase3a-engineering-closure/")
        _prov_hit, _prov_rest = [], []
        for _r in outside:
            _rr = str(_r).replace("\\", "/")
            if any(_rr == pat or _rr.startswith(pat) for pat in _PIPELINE_PROV):
                _prov_hit.append(_r)
            else:
                _prov_rest.append(_r)
        if _prov_hit:
            self._emit("program_controlled_provenance_write", {
                "paths": _prov_hit,
                "reason": "CANONICAL_PIPELINE_PROVENANCE_OUTPUT",
                "note": "canonical 管线在证据命令中写入的 provenance；非 worker 越界改动"})
        outside = _prov_rest
        for _r in outside:
            if _r not in _pre:
                try:
                    os.remove(self.ws.resolve(_r))
                    _cleaned.append(_r)
                    self._emit("side_effect_cleaned", {"path": _r, "reason": "UNDECLARED_SIDE_EFFECT_CREATED_BY_RUN"})
                except Exception:
                    _remain.append(_r)
            else:
                _remain.append(_r)
        outside = _remain
        claimed_changed = sorted({str(x).strip().replace("\\", "/")
                                  for x in (claim.get("changed_resources") or [])})
        problems = []
        if not [d for d in (claim.get("deliverables") or []) if str(d).strip()]:
            problems.append("deliverables 为空")
        if outside:
            problems.append("出现了声明范围之外的改动：" + json.dumps(outside, ensure_ascii=False))
        if actual_changed != claimed_changed:
            # 完成契约的对象是**交付物**，不是"本轮增量"：若声明路径在 workspace 中**都已存在**
            # 且本轮无额外未声明改动，则"增量为空"（写入发生在更早 attempt / 修复轮内）
            # 不构成不一致；但仍对"声明路径缺失"与"未声明的额外改动"fail-closed。
            _missing = [c for c in claimed_changed
                        if not os.path.exists(self.ws.resolve(c))]
            _extra = [a for a in actual_changed if a not in claimed_changed]
            if _missing or _extra:
                problems.append(
                    "changed_resources 与实际交付改动不一致：实际=" + json.dumps(actual_changed, ensure_ascii=False)
                    + " 你声明=" + json.dumps(claimed_changed, ensure_ascii=False)
                    + " 缺失=" + json.dumps(_missing, ensure_ascii=False)
                    + " 未声明改动=" + json.dumps(_extra, ensure_ascii=False))
            elif not actual_changed:
                self._emit("changed_resources_delta_empty", {
                    "claimed": claimed_changed,
                    "reason": "DELIVERABLES_PREEXIST_IN_ATTEMPT",
                    "note": "交付物已存在且无未声明改动 ⇒ 增量口径不阻断提交"})

        # 验收命令由【程序】重跑一遍，这一份才是权威
        evidence_results = []
        for ev in (self.task.get("evidence") or []):
            ev = str(ev).strip()
            allowed, why = command_allowed(ev, self.allow, self.deny)
            if not allowed:
                evidence_results.append({"evidence": ev, "executed": False, "passed": None,
                                         "output": "证据命令不被允许执行: " + why})
                continue
            try:
                obs = self._run(ev)
                evidence_results.append({"evidence": ev, "executed": True,
                                         "passed": obs["exit_code"] == 0,
                                         "exit_code": obs["exit_code"],
                                         "output": (obs["stdout"] + obs["stderr"])[:1500]})
            except Exception as e:
                evidence_results.append({"evidence": ev, "executed": False, "passed": None,
                                         "output": "执行失败: " + repr(e)})

        claims = {str(c.get("evidence")).strip(): str(c.get("result") or "").upper()
                  for c in (claim.get("evidence_claims") or []) if isinstance(c, dict)}
        for r in evidence_results:
            said = claims.get(r["evidence"])
            if said is None:
                continue
            real = "PASS" if r["passed"] else ("FAIL" if r["executed"] else "UNKNOWN")
            if said in ("PASS", "FAIL") and said != real:
                problems.append("你对验收命令的声明与程序实跑结果矛盾：" + r["evidence"]
                                + " 你说 " + said + "，程序实跑 " + real)
        return {"problems": problems, "changed_resources": actual_changed,
                "removed": diff["removed"], "evidence_results": evidence_results}

    # ---------- 主循环 ----------
    def run(self):
        before = self.ws.snapshot()
        if self.board is not None and self.task_id:
            r = self.board.transition(self.task_id, wb_mod.RUNNING,
                                      agent_id=self.agent.get("agent_id"))
            if not r.get("ok") and r.get("reason") != "ILLEGAL_TRANSITION":
                self._emit("error", {"phase": "board", "detail": r})
            self._say("[board] RUNNING " + str(r.get("ok") or r.get("from")))
        self._emit("task_started", {"task_id": self.task_id, "objective": self.task.get("objective"),
                                    "declared": [d["rel"] for d in self.ws.declared],
                                    "evidence": self.task.get("evidence"),
                                    "owner": self.ws.owner, "workspace": self.ws.root})
        self._emit("worker_protocol", {
            "worker_protocol_version": self.protocol_version,
            "governor_version": GOVERNOR_VERSION,
            "governor_active": self.protocol_version != WORKER_PROTOCOL_V1})
        self.pairs = []
        self._last_meta = {}
        submitted = None
        forced = False

        while self.steps < self.max_steps:
            self.steps += 1
            # 每步**重新装配**，而不是"构造一次 + 每步 append"
            messages, self._last_meta = self._build_messages()
            try:
                txt, usage = self.chat_fn(self.agent, messages, temperature=0.2)
            except Exception as e:
                self._emit("error", {"phase": "model_call", "error": str(e)[:300]})
                return self._finish(False, "MODEL_ERROR", str(e)[:300], before, [])
            self.calls += 1
            self.tokens_in += int((usage or {}).get("prompt_tokens", 0) or 0)
            self.tokens_out += int((usage or {}).get("completion_tokens", 0) or 0)
            # 1-1 遥测：pack 身份 + 逐条消息哈希链 + canonical digest。
            # 只加字段，不改 prompt、不新增模型调用；让 estimated_prefix_stability
            # 从 unknown 变成可测，也让"第 1 层是否逐字恒定"第一次可以被机检。
            m = self._last_meta or {}
            ev = self._emit("model_call", {"step": self.steps, "chars": len(txt or ""),
                                           "usage": usage or {},
                                           "pack": m.get("pack"),
                                           "memo_scheme": self.memo_scheme,
                                           "renderer_id": self.renderer_id,
                                           "semantics_fingerprint": self.semantics_fingerprint,
                                           "prompt_prefix_hashes": m.get("prefix_hashes"),
                                           "canonical_digest": m.get("canonical_digest"),
                                           "immutable_prefix_hash": m.get("immutable_prefix_hash"),
                                           "kept_pairs": len(m.get("kept_pairs") or []),
                                           "dropped_pairs": len(m.get("dropped_pairs") or []),
                                           "estimated_prompt_tokens": m.get("estimated_prompt_tokens"),
                                           # 1-2：装配时产生的只读边界 provenance（纯 metadata）。
                                           # 它不参与 prompt 构造；memo key / semantics fingerprint
                                           # 都不看它 ⇒ 不会把"多了一个观测"伪装成语义变化。
                                           "context_boundary": m.get("context_boundary")})
            if self.call_hook is not None:
                self.call_hook("worker_s" + str(self.steps), self.agent, messages, txt,
                               {"prompt_tokens": int((usage or {}).get("prompt_tokens", 0) or 0),
                                "completion_tokens": int((usage or {}).get("completion_tokens", 0) or 0)})
            action = parse_worker_action(txt) or {}
            if isinstance(action, list):
                action = action[0] if action and isinstance(action[0], dict) else {}
            if isinstance(action, dict) and action.get("action"):
                self.governor.bad_json_count = 0
            if not isinstance(action, dict) or not action.get("action"):
                # R39：BAD_JSON 在**所有模式**下都计入同一 violation 配额（有界），
                # 否则高步数窗口会被协议层熵耗光预算（本枪 9 次）。
                if self.protocol_version != WORKER_PROTOCOL_V1:
                    # 有界但不过敏：格式打滑用**独立**计数器（阈值 4），
                    # 不与 commit 契约违规共用（否则一次打滑就丢整个任务，R69 在 16 步被杀）。
                    self.governor.bad_json_count += 1
                    self.governor.commit_violation_kind = "MALFORMED_ACTION"
                    if (self.governor.bad_json_count >= 4
                            and self.governor.steps_remaining <= 3):
                        self._emit("error", {"phase": "governor",
                                             "detail": "WORKER_NONCONVERGENT_AFTER_COMMIT_REQUIRED",
                                             "last_violation_kind": "MALFORMED_ACTION"})
                        return self._finish(False, "BLOCKED",
                                            "WORKER_NONCONVERGENT_AFTER_COMMIT_REQUIRED",
                                            before, [])
                    self._emit("observation", {"error": "MALFORMED_ACTION",
                                               "raw": (txt or "")[:400]}, parent=ev["event_id"])
                    self._push(assistant=(txt or "")[:2000], request=None,
                               user=("COMMIT_REQUIRED\n\nYour previous response did not satisfy "
                                     "the runtime action protocol.\n\nReturn exactly ONE valid "
                                     "JSON action.\n\nCurrent allowed actions:\n[\"write_file\"]\n\n"
                                     "Do not explain.\nDo not inspect further.\nDo not return prose.\n"
                                     "Do not submit.\n\nIf you can produce the task-relevant "
                                     "modification, return write_file using the canonical Worker "
                                     "action schema."),
                               kind="BAD_JSON", ok=False)
                    continue
                self._emit("observation", {"error": "没有解析出 JSON 动作", "raw": (txt or "")[:400]},
                           parent=ev["event_id"])
                # B 修复：这里存的**就是**当时进入上下文的截断后文本（txt[:2000]），
                # 也就是唯一能让未来逐字节重放的那段；诊断用的 raw[:400] 在 observation 里另存。
                self._push(assistant=(txt or "")[:2000], request=None,
                           user="上一步没有给出合法的 JSON 动作。请严格只输出一个 JSON 对象。",
                           kind="BAD_JSON", ok=False)
                continue

            kind = str(action.get("action")).strip()
            # governor gate 只在 @2 生产路径生效：@1/legacy 行为逐字节不变
            if self.protocol_version != WORKER_PROTOCOL_V1:
                _allowed, _reason = self.governor.allow_action(kind, path=action.get("path"))
                if not _allowed:
                    if self.governor.mode == "COMMIT_REQUIRED":
                        self.governor.commit_contract_violation_count += 1
                        if (self.governor.commit_contract_violation_count >= 2
                            and self.governor.steps_remaining <= 3):
                            self._emit("error", {"phase": "governor",
                                                 "detail": "WORKER_NONCONVERGENT_AFTER_COMMIT_REQUIRED"})
                            return self._finish(False, "BLOCKED",
                                                "WORKER_NONCONVERGENT_AFTER_COMMIT_REQUIRED",
                                                before, [])
                        _reason = ("COMMIT_CONTRACT_VIOLATION\n"
                                   "Inspection budget is exhausted.\n"
                                   "The previous action violated the runtime action contract.\n"
                                   "Produce a task-relevant modification now. Do not inspect further.")
                    self._emit("observation", {"action": kind, "governor": GOVERNOR_VERSION,
                                               "error": _reason}, parent=ev["event_id"])
                    self._push(assistant=(txt or "")[:2000], user=_reason,
                               kind="GOVERNOR_DENIED", ok=False, action=kind)
                    continue
            if kind == "write_file":
                self.governor.note_write_intent(action.get("path"))
            self._say("step " + str(self.steps) + " -> " + kind
                      + (" " + str(action.get("path") or action.get("command") or "")[:70]))

            if kind == "submit":
                contract = self._verify_contract(action, before)
                for _p in (evidence_command_problems(action)
                       + evidence_text_command_problems(action)
                       + evidence_target_problems(action, self.ws)):
                    contract.setdefault("problems", [])
                    if _p not in contract["problems"]:
                        contract["problems"].append(_p)
                self._emit("submit", {"claim": action, "contract": contract}, parent=ev["event_id"])
                if not contract["problems"]:
                    submitted = {"claim": action, "contract": contract}
                    break
                self._emit("submit_rejected", {"problems": contract["problems"]},
                           parent=ev["event_id"])
                self._say("提交被打回：" + "；".join(contract["problems"])[:300])
                self._push(assistant=serialize_assistant(action), request=action,
                           user=("你的提交被程序打回，原因："
                                 + json.dumps(contract["problems"], ensure_ascii=False)
                                 + "。请修正后重新提交。事实（实际改动 / 程序实跑的验收结果）以程序为准。"),
                           kind="submit_rejected", ok=False)
                continue

            result = self._exec(action, ev["event_id"])
            self._emit("observation", {"action": kind, "result": result}, parent=ev["event_id"])
            self._push(assistant=serialize_assistant(action), request=action,
                       user="观察结果：" + json.dumps(result, ensure_ascii=False)[:3000],
                       kind=kind, ok=bool(result.get("ok")), result=result, action=action)

        if submitted is None:
            forced = True
            self._emit("error", {"phase": "budget", "detail": "步数用尽仍未通过提交契约"})
            return self._finish(False, "UNRESOLVED",
                                "步数用尽（" + str(self.max_steps) + " 步）仍未通过完成契约",
                                before, [])
        return self._finish(True, "SUBMITTED", "", before, submitted)

    def _finish(self, ok, status, detail, before, submitted):
        diff = self.ws.diff(before)
        raw = sorted(set(diff["created_or_modified"]) | set(diff["removed"]))
        delivered = [r for r in raw if self.ws._declared_ok(r) and not is_noise(r)]
        summary = {"ok": ok, "status": status, "detail": detail,
                   "task_id": self.task_id, "agent": self.agent.get("agent_id"),
                   "steps": self.steps, "calls": self.calls,
                   "tokens_in": self.tokens_in, "tokens_out": self.tokens_out,
                   "changed_resources": delivered,
                   "unexpected_changes": [r for r in raw
                                          if not self.ws._declared_ok(r) and not is_noise(r)
                                          and not _is_pipeline_provenance(r)],
                   "evidence_results": (submitted or {}).get("contract", {}).get("evidence_results", []),
                   "deliverables": (submitted or {}).get("claim", {}).get("deliverables", []),
                   "unresolved_issues": (submitted or {}).get("claim", {}).get("unresolved_issues",
                                                                              [detail] if detail else []),
                   "workspace": self.ws.root, "log_dir": self.log.root}
        self._emit("task_finished", summary)
        run_store.atomic_write_json(os.path.join(self.log.root, "result.json"), summary)

        # 任务状态：过了契约也只到 REVIEW，绝不直接 DONE
        if self.board is not None and self.task_id:
            target = wb_mod.REVIEW if ok else wb_mod.BLOCKED
            r = self.board.transition(self.task_id, target,
                                      agent_id=self.agent.get("agent_id"),
                                      reason=None if ok else detail)
            summary["board_transition"] = r
        return summary


def resolve_pack_arg(text):
    """把 --pack 参数解释成 pack 声明（缺口1：@3 的 CLI 入口）。

    "" / "legacy" → legacy@1（默认，逐字节等于旧行为）；
    "layered"     → layered-context@2（向后兼容：旧行为就是这个）；
    其余按 "id@version" 解析（如 layered-context@3），解析成功后仍由 resolve 判可用性
    （找不到实现 ⇒ PackVersionUnavailable，禁止 fallback）。
    """
    raw = str(text or "").strip().lower()
    if raw in ("", "legacy"):
        return context_pack_mod.legacy()
    if raw == "layered":
        return context_pack_mod.make(context_pack_mod.LAYERED_ID, context_pack_mod.LAYERED_V2)
    return context_pack_mod.parse_decl(raw)


def open_journal(journal_root, run_id, pack):
    """打开（或新建）worker 的调用台账 run。与 review_gate 的 journal 同一模式。"""
    jid = "worker-" + str(run_id)
    if os.path.exists(os.path.join(journal_root, jid, "manifest.json")):
        s = run_store.RunStore.open(journal_root, jid)
    else:
        s = run_store.RunStore(journal_root, run_id=jid, context_pack=pack)
        s.start(meta={"kind": "P1-C worker", "task_id": run_id})
    return s


def make_call_hook(journal, pack):
    """返回把模型调用写进 calls/ 台账的 call_hook（main 与测试共用同一条路径）。

    ★ key 与记录必须用 call_identity 返回的**同一对** (sf, renderer_id) ——
      正是 2026-09-25 台账增补要堵的「两处手写漂移」。只记账，不做 replay 命中
      （worker 路径的 memo 复用不在本轮范围）。
    """
    def hook(step_id, agent, messages, content, usage, request_id=None):
        sf, renderer_id = run_store.RunStore.call_identity(pack, (agent.get("model_id") or agent.get("model")),
                                                           agent.get("family"))
        key = run_store.RunStore.call_key(step_id, agent.get("agent_id"), (agent.get("model_id") or agent.get("model")),
                                          agent.get("family"), messages, context_pack=pack,
                                          semantics_fingerprint=sf)
        journal.record_call(key, step_id, agent.get("agent_id"), agent.get("model"),
                            agent.get("family"), content, request_id=request_id,
                            usage=usage, renderer_id=renderer_id, semantics_fingerprint=sf)
        return key
    return hook


def main(argv=None):
    ap = argparse.ArgumentParser(description="Worker Runtime（P1-C）")
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--task", required=True, help="任务 JSON（含 objective/evidence/affected_resources）")
    ap.add_argument("--scheme-file", default="")
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--seed", default="")
    ap.add_argument("--seed-into", default="", help="种子落点前缀（必须与任务声明的资源路径对齐）")
    ap.add_argument("--log-dir", default="")
    ap.add_argument("--model", default="deepseek-chat")
    ap.add_argument("--db", default="", help="workboard 的 sqlite（给了就 claim + 走到 REVIEW）")
    ap.add_argument("--locks-db", default="", help="resource_locks 的 sqlite（默认与 workboard 同库）")
    ap.add_argument("--worker-protocol", default="",
                    help="worker-protocol@1（默认历史契约）| worker-protocol@2（Phase4B）；未知版本 fail closed")
    ap.add_argument("--steps", type=int, default=10)
    ap.add_argument("--pack", default="legacy",
                    help="上下文 pack：legacy（默认）/ layered（=@2，向后兼容）/ 显式 id@version"
                         "（如 layered-context@3）")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    with open(args.task, "r", encoding="utf-8") as f:
        task = json.load(f)
    scheme = ""
    if args.scheme_file and os.path.exists(args.scheme_file):
        with open(args.scheme_file, "r", encoding="utf-8") as f:
            scheme = f.read().strip()

    ws_root = os.path.abspath(args.workspace)
    log_dir, locks_db, ctrl_err = resolve_control_paths(ws_root, args.log_dir, args.locks_db)
    if ctrl_err:
        print("[控制文件位置拒绝] " + ctrl_err)
        return 5
    if args.seed:
        os.makedirs(ws_root, exist_ok=True)
        ws_mod.Workspace(ws_root, require_lock=False).seed(args.seed, into=args.seed_into or None)

    doc = __import__("registry").load()
    env = vdc_run.load_env()
    entry = None
    for m in doc["models"]:
        if m.get("model_id") == args.model:
            e = __import__("registry").enrich(m, env)
            # ⚠ 字段名必须和 gateway.call 的约定一致（base_url / api_key）；
            #   这里第一版写成了 base / key，于是 0 次调用就 HTTP_AUTH 失败。
            entry = {"model_id": m["model_id"], "agent_id": m["model_id"],
                     "model": e["model"], "family": e["family"],
                     "provider": e.get("provider"),
                     "base_url": e["base_url"], "api_key": e["api_key"]}
            _dialect = e.get("request_dialect") or m.get("request_dialect")
            if _dialect:                      # 仅在部署方言非空时加入，保持零网络 smoke 的精确载荷不变
                entry["request_dialect"] = _dialect
    if entry is None:
        print("注册表里没有模型 " + args.model)
        return 2

    board, locks = None, None
    declarations = task.get("affected_resources") or []
    if args.db:
        board = wb_mod.Workboard(args.db)
        locks = resource_locks.ResourceLocks(args.db, root=ws_root)
        c = board.claim(task["task_id"], args.model)
        print("[board] claim " + str(c))
        if not c["ok"]:
            return 3
        a = locks.acquire(args.model, declarations)
        print("[board] acquire " + str(a))
        if not a["ok"]:
            board.release(task["task_id"], args.model, reason="资源拿不到")
            return 4
        board.transition(task["task_id"], wb_mod.RUNNING, agent_id=args.model)
    else:
        # locks_db 已在 resolve_control_paths 里保证位于 workspace 之外（含显式传入的情形）。
        locks = resource_locks.ResourceLocks(locks_db, root=ws_root)
        locks.acquire(args.model, declarations)

    ws = ws_mod.Workspace(ws_root, task_id=task.get("task_id"), declared_resources=declarations,
                          locks=locks, owner=args.model, require_lock=True)
    log = event_log.EventLog(log_dir, stream_id=str(task.get("task_id")))

    def chat_fn(agent, messages, temperature=0.2):
        _cls, _retry, _maxr = _provider_retry_policy()
        res = _retry(lambda _a, _m, temperature=0.2: gateway.call(
            _a, _m, temperature=temperature, max_tokens=3000, retries=1),
            agent, messages, WORKER_PROVIDER_PROVENANCE, temperature=temperature)
        if not res["ok"]:
            raise RuntimeError(res["error"]["kind"] + ": " + res["error"]["message"][:200])
        u = res["usage"]
        return res["content"], {"prompt_tokens": u["input"], "completion_tokens": u["output"]}

    pack = resolve_pack_arg(args.pack)
    context_pack_mod.resolve(pack)      # 拿不到实现就直接抛（禁止 fallback）
    journal = open_journal(os.path.join(log_dir, "journal"), task.get("task_id"), pack)
    rt = WorkerRuntime(task, scheme, ws, log, entry, chat_fn, board=board,
                       protocol_version=(args.worker_protocol or None),
                       task_id=task.get("task_id"), max_steps=args.steps, pack=pack,
                       call_hook=make_call_hook(journal, pack))

    print("")
    print("=" * 74)
    print("P1-C Worker Runtime  task=" + str(task.get("task_id")) + "  model=" + args.model
          + "  pack=" + context_pack_mod.component(pack))
    print("workspace=" + ws_root)
    print("=" * 74)
    out = rt.run()
    print("")
    print("=" * 74)
    print("status=" + out["status"] + "  步数=" + str(out["steps"])
          + "  模型调用=" + str(out["calls"])
          + "  tokens " + str(out["tokens_in"]) + "/" + str(out["tokens_out"]))
    print("changed=" + json.dumps(out["changed_resources"], ensure_ascii=False))
    for r in out["evidence_results"]:
        print("  验收：" + str(r["evidence"]) + " -> "
              + ("PASS" if r["passed"] else ("FAIL" if r["executed"] else "未执行")))
    print("任务状态流转：" + json.dumps(out.get("board_transition"), ensure_ascii=False))
    print("=" * 74)
    if args.out:
        run_store.atomic_write_json(os.path.abspath(args.out), out)
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())


def _task_text_with_budget(rt):
    """v2 only：每轮动态注入预算（v1 路径不使用，故 v1 字节不变）。"""
    rem = max(0, int(getattr(rt, "max_steps", 0)) - int(getattr(rt, "steps", 0)))
    return (rt.brief() + chr(10) + "【本轮预算】steps_used=" + str(rt.steps)
            + "  steps_remaining=" + str(rem)
            + "（steps_remaining <= 4 时必须收敛到 MODIFY / VERIFY / SUBMIT 或明确失败）")

# ================= execution-progress-governor@1 =================
# 纯确定性执行预算机制：不是新 Agent，不是新 authority，不改 ReviewGate。
# 程序只管理"时间/阶段/交付纪律"；理解、设计、代码、验证判断仍归模型。

GOVERNOR_VERSION = "execution-progress-governor@1"
SHELL_DIALECT = "cmd.exe"          # Worker run_command 的真实执行方言（Windows）
UNIX_ONLY_TOKENS = (";", "$?", "${")   # cmd.exe 明确不支持、且本次真实踩到的语法
OBSERVATION_ACTIONS = ("list_dir", "read_file", "grep", "rg", "find", "search_text")

PROGRESS_CHECK_REQUIRED = (
    "PROGRESS_CHECK_REQUIRED\n"
    "You have consumed substantial execution budget without producing a deliverable.\n"
    "Choose exactly one:\n"
    "A. MODIFY — enough evidence exists; perform a deliverable-producing action.\n"
    "B. TARGETED_INSPECT — name the ONE missing fact required before modification.\n"
    "C. BLOCKER — state the concrete blocker that prevents modification."
)
DELIVERY_WINDOW = (
    "DELIVERY_WINDOW\n"
    "Budget is nearly exhausted. Priority order now: VERIFY an existing change / "
    "SUBMIT an acceptable change / perform ONE MODIFY if nothing has been changed yet / "
    "DECLARE a concrete blocker. Do not continue open-ended exploration."
)


class ExecutionProgressGovernor:
    """记录执行进度并在越界时给出**结构化提示**（不代替模型做决定）。"""

    def __init__(self, max_steps, declared=()):
        self.max_steps = int(max_steps)
        self.declared = tuple(declared or ())
        self.deliverable_progress = False
        self.pre_delivery_actions = 0
        self.focus_extra_action_used = False
        self.first_deliverable_step = None
        self.pending_path = None
        self.steps_used = 0
        self.observation_only_streak = 0
        self.write_count = 0
        self.verify_count = 0
        self.submit_count = 0
        self.targeted_inspect_used = 0
        self.phase = "INSPECT"
        self.writes = []

    # ---------- 记录 ----------
    def note(self, action, *, write_class=None, ok=None, result=None):
        self.steps_used += 1
        self.action_attempts += 1
        if isinstance(action, dict):
            action = action.get("action")
        a = str(action or "")
        _ev = None
        _OBS = ('list_dir', 'read_file', 'grep', 'rg', 'find', 'search_text')
        if self.deliverable_progress and a in _OBS:
            self.post_delivery_actions += 1
        if a == 'run_command' and self.deliverable_progress:
            _cmd = str((result or {}).get('command') or '')
            _touched = [p for p in (self.declared or ())
                        if p and p.replace('\\', '/') in _cmd.replace('\\', '/')]
            # verification coverage 必须**机械成立**：只有命令中**显式点名**的路径
            # （或命令本身引用了声明的交付物路径）所对应的 dirty 单元才算被验证。
            # 反例（必须保持 dirty）：`py_compile a.py` 不覆盖 `b.py`；
            # `pytest tests/foo.py` 不因此覆盖 src/ 下的未点名交付物。
            if ok is True:
                _named = [t.replace(chr(92), "/") for t in
                          re.findall(r"[A-Za-z0-9_][A-Za-z0-9_./" + chr(92) + r"-]*"
                                     r"\.(?:py|json|md|txt|cfg|ini)", _cmd)]
                _units = set(_touched)
                for _u in list(self.dirty_paths):
                    _us = str(_u).rstrip("/")
                    for _n in _named:
                        if _n == _us or _n.startswith(_us + "/") or _us in _n:
                            _units.add(_u)
                for _t in _units:
                    self.verified_paths.add(_t)
                    self.ever_verified.add(_t)
                    self.dirty_paths.discard(_t)
                if _units:
                    self.post_delivery_verify_seen = True
            elif _touched and ok is False:
                for _t in _touched:
                    self.verified_paths.discard(_t)
            self.verify_pressure = False
            self.post_delivery_actions = 0   # 验证后允许新一轮修复窗口
        if self.commit_required_entered_at_step is None and self.mode == "COMMIT_REQUIRED":
            self.commit_required_entered_at_step = self.steps_used
        was_focus = (self.pre_delivery_actions >= 4 and not self.deliverable_progress)
        if a == "submit":
            self.submit_count += 1          # 空 submit 不重置探索进度
        if self.verified_paths is None:
            self.verified_paths = set()
            self.dirty_paths = set()
            self.ever_verified = set()
        if a == "write_file":
            if ok is False:
                self.pending_path = None   # 失败写入：不点亮、不消耗
                return None
            self.write_count += 1
            self.writes_since_verify += 1
            _p = str(self.pending_path or "")
            if _p:
                # 脏标记与验证**同粒度**：以"声明资源"为单位（目录前缀或精确路径）
                _units = [d for d in (self.declared or ())
                          if _p == d or _p.startswith(str(d).rstrip("/") + "/")] or [_p]
                for _u in _units:
                    self.dirty_paths.add(_u)
                    self.verified_paths.discard(_u)
            if _p and _p == self.last_write_path:
                self.repeat_write_same_path += 1
            elif _p:
                self.repeat_write_same_path = 0
            if _p:
                self.last_write_path = _p
            cls = write_class or self.classify_write(self.pending_path, deliverables=self.declared)
            self.writes.append(cls)
            self.pending_path = None
            if cls in _DELIVERY_WRITE_CLASSES:
                if not self.deliverable_progress:
                    self.first_deliverable_step = self.steps_used
                self.deliverable_progress = True
                self.phase = "MODIFY"
                _ev = {"action": "write_file", "path": _p,
                       "write_classification": cls,
                       "deliverable_progress_before": False,
                       "deliverable_progress_after": True,
                       "governor_mode_before": "COMMIT_REQUIRED",
                       "governor_mode_after": self.mode}
                return _ev
        if a in ("run_command", "pytest"):
            self.verify_count += 1
            self.writes_since_verify = 0
            self.repeat_write_same_path = 0
            self.phase = "VERIFY" if self.deliverable_progress else self.phase
        if not self.deliverable_progress:
            self.pre_delivery_actions += 1
            if was_focus:
                self.focus_extra_action_used = True
        return _ev

    def note_write_intent(self, rel_path):
        self.pending_path = rel_path
        return rel_path

    # ---------- 分类（不靠文件名硬编码） ----------
    def classify_write(self, rel_path, *, deliverables=(), baseline_paths=()):
        p = str(rel_path or "").replace("\\", "/")
        dl = [str(d).replace("\\", "/").rstrip("/")
              for d in (deliverables or getattr(self, "declared", ()) or []) if str(d).strip()]
        bl = {str(b).replace("\\", "/") for b in (baseline_paths or [])}
        # 与 Workspace._declared_ok 同一语义：声明项既可以是精确路径，也可以是**目录前缀**。
        # 这样 Planner 声明的 `src/cli` / `tests` 能确定性授权并分类真实交付写入（无 fuzzy、无特判）。
        hit = False
        for d in dl:
            if p == d or p.startswith(d + "/"):
                hit = True
                break
        if not hit and p in bl:
            hit = True
        if not hit:
            return "SCRATCH_WRITE"
        last = p.rsplit("/", 1)[-1].lower()
        is_test = ("test" in last) or ("/tests/" in p.lower()) or p.lower().startswith("tests/")
        return "TEST_WRITE" if is_test else "TARGET_SOURCE_WRITE"

    def scratch_only(self):
        return bool(self.writes) and all(w == "SCRATCH_WRITE" for w in self.writes)

    # ---------- 指令 ----------
    @property
    def steps_remaining(self):
        return max(0, self.max_steps - self.steps_used)

    def directive(self):
        m = self.mode
        if m == "SUBMIT_REQUIRED":
            return SUBMIT_REQUIRED_AFTER_VERIFICATION
        if m == "FINALIZE":
            if self.verify_pressure:
                return VERIFY_PRESSURE_REQUIRED
            if (not self.post_delivery_verify_seen
                    and self.post_delivery_actions >= 3):
                return POST_DELIVERY_VERIFY_REQUIRED
            return ("FINALIZE_DELIVERY\nA task-relevant deliverable now exists.\n"
                    "Prioritize: 1. verify the deliverable 2. repair if verification fails "
                    "3. submit valid deliverables.\n"
                    "Do not resume broad repository exploration.")
        if m == "COMMIT_REQUIRED":
            return ("COMMIT_REQUIRED\nInspection budget is exhausted.\n"
                    "Produce a task-relevant modification now. Do not inspect further.")
        if m == "FOCUS":
            if self.targeted_inspect_used >= 1:
                return ("PROGRESS_CHECK_REQUIRED\n"
                        "TARGETED_INSPECT already used once. You must now choose "
                        "MODIFY or BLOCKER.")
            return PROGRESS_CHECK_REQUIRED
        return None

REVERIFY_REQUIRED = (
    "REVERIFY_REQUIRED\n"
    "Deliverables changed after the last successful verification, so that "
    "verification is invalid.\n"
    "Re-run a verification command that references the changed deliverables, "
    "then submit."
)
SUBMIT_REQUIRED_AFTER_VERIFICATION = (
    "SUBMIT_REQUIRED_AFTER_VERIFICATION\n"
    "The delivered artifacts have been verified by a command that references them, "
    "and nothing has changed since.\n"
    "Submit now."
)
VERIFY_PRESSURE_REQUIRED = (
    "VERIFY_PRESSURE_REQUIRED\n"
    "The post-delivery budget is exhausted. Only `run_command` (verification) "
    "or `submit` is accepted now.\n"
    "Run a real verification command for the delivered work, then you may write "
    "again to repair it if the verification fails."
)
POST_DELIVERY_VERIFY_REQUIRED = (
    "POST_DELIVERY_VERIFY_REQUIRED\n"
    "A deliverable exists and the post-delivery budget has been spent on "
    "inspection. Run a verification command now, or submit.\n"
    "Modifications remain allowed; further inspection does not."
)
FINALIZE_VERIFY_REQUIRED = (
    "FINALIZE_VERIFY_REQUIRED\n"
    "A deliverable already exists and this path has already been rewritten "
    "without any verification since the last write.\n"
    "Run a verification command for the current deliverable, or submit it.\n"
    "Do not keep polishing the same file."
)
GOVERNOR_DELIVERABLE_REQUIRED = (
    "PROGRESS_GOVERNOR_DELIVERABLE_REQUIRED\n"
    "The inspection budget is exhausted and no deliverable has been produced.\n"
    "Produce a task-relevant modification now, or declare a concrete blocker."
)
GOVERNOR_DENY_MESSAGE = GOVERNOR_DELIVERABLE_REQUIRED
GOVERNOR_DENY_MESSAGE_OLD = (
    "PROGRESS_GOVERNOR_OBSERVATION_BUDGET_EXHAUSTED\n"
    "Further general inspection is not allowed in this task phase.\n"
    "Choose a deliverable-producing modification or declare a concrete blocker."
)
SUBMISSION_REJECTED_EMPTY = (
    "SUBMISSION_REJECTED_EMPTY_DELIVERABLES\n"
    "No deliverable has been produced.\n"
    "Create a valid deliverable or declare a blocker."
)
_DELIVERY_WRITE_CLASSES = ("TARGET_SOURCE_WRITE", "TEST_WRITE", "DELIVERABLE_WRITE")


def _gov_mode(self):
    if self.deliverable_progress:
        if (self.verified_paths and not self.dirty_paths):
            return "SUBMIT_REQUIRED"
        return "FINALIZE"
    if self.steps_remaining <= 3 or self.focus_extra_action_used:
        return "COMMIT_REQUIRED"
    if self.pre_delivery_actions >= 4:
        return "FOCUS"
    return "NORMAL"


def _gov_allowed_actions(self):
    """调用模型**之前**就决定的动作空间（model-facing contraction）。"""
    m = self.mode
    if m == "COMMIT_REQUIRED":
        return ["write_file"]
    if m == "SUBMIT_REQUIRED":
        return ["submit"]
    if m == "FINALIZE":
        if self.verify_pressure:
            return ["run_command", "submit"]
        return ["read_file", "write_file", "run_command", "submit"]
    return ["list_dir", "read_file", "write_file", "run_command", "submit"]


def _gov_allow(self, kind, path=None):
    """确定性 action gate（runtime 硬门），与 model-facing contract 双层。"""
    a = str(kind or "")
    m = self.mode
    if m == "COMMIT_REQUIRED":
        return (True, None) if a == "write_file" else (False, GOVERNOR_DELIVERABLE_REQUIRED)
    if m == "SUBMIT_REQUIRED":
        return (True, None) if a == "submit" else (False, SUBMIT_REQUIRED_AFTER_VERIFICATION)
    if (a == "submit" and self.deliverable_progress and self.ever_verified
            and self.dirty_paths and not getattr(self, "_reverify_enforced", False)):
        # 曾验证通过 → 之后又改动 ⇒ 旧验证失效：**至多强制一次**重新验证。
        # 强制满一次后仍允许提交（验收与否由 ReviewGate 裁定，不在此处永久阻塞）。
        self._reverify_enforced = True
        return False, REVERIFY_REQUIRED
    if m == "FINALIZE":
        if self.verify_pressure and a not in ("run_command", "submit"):
            return False, VERIFY_PRESSURE_REQUIRED
        # 通用 post-delivery 收敛不变量：交付后必须给 VERIFY/SUBMIT 留执行空间。
        if (a in ('list_dir', 'read_file', 'grep', 'rg', 'find', 'search_text')
                and not self.post_delivery_verify_seen
                and self.post_delivery_actions >= 3):
            self.verify_pressure = True
            return False, POST_DELIVERY_VERIFY_REQUIRED
        p = str(path or "")
        if (a == "write_file" and p and p == self.last_write_path
                and self.repeat_write_same_path >= 1 and self.writes_since_verify >= 2):
            self.verify_pressure = True
            return False, FINALIZE_VERIFY_REQUIRED
        return True, None
    if m == "FOCUS" and self.focus_extra_action_used:
        return False, GOVERNOR_DELIVERABLE_REQUIRED
    return True, None


def _gov_mark(self, write_class):
    if write_class in _DELIVERY_WRITE_CLASSES:
        self.deliverable_progress = True
    return self.deliverable_progress


ExecutionProgressGovernor.mode = property(_gov_mode)
ExecutionProgressGovernor.allowed_actions = property(_gov_allowed_actions)
ExecutionProgressGovernor.allow_action = _gov_allow
ExecutionProgressGovernor.mark_write_class = _gov_mark
ExecutionProgressGovernor.deliverable_progress = False
ExecutionProgressGovernor.empty_submission_attempt = False
ExecutionProgressGovernor.commit_contract_violation_count = 0
ExecutionProgressGovernor.commit_violation_kind = None
ExecutionProgressGovernor.bad_json_count = 0
ExecutionProgressGovernor.commit_required_entered_at_step = None
ExecutionProgressGovernor.action_attempts = 0
ExecutionProgressGovernor.writes_since_verify = 0
ExecutionProgressGovernor.last_write_path = None
ExecutionProgressGovernor.repeat_write_same_path = 0
ExecutionProgressGovernor.post_delivery_actions = 0
ExecutionProgressGovernor.post_delivery_verify_seen = False
ExecutionProgressGovernor.verify_pressure = False
ExecutionProgressGovernor.verified_paths = None
ExecutionProgressGovernor.ever_verified = None
ExecutionProgressGovernor.dirty_paths = None

# ---------- Worker action 外壳无损修复（R17） ----------

_QUOTE = chr(34)
_BS = chr(92)
_NL = chr(10)


def escape_quote_runs_in_json_strings(text):
    """把 JSON 字符串字面量内部的**连续裸引号**逐字转义（lossless envelope repair）。

    判据（机械、非语义）：合法 JSON 的字符串内不可能出现连续 >= 2 个裸引号，
    因此这种写法唯一合法读法就是"多个字面引号"（模型写 Python docstring 时的典型外壳缺陷）。
    字符串外的结构字符原样不动；单引号仍按字符串结束处理。
    """
    if not text:
        return text
    out, in_str, esc, i, n = [], False, False, 0, len(text)
    while i < n:
        ch = text[i]
        if in_str:
            if esc:
                out.append(ch)
                esc = False
            elif ch == _BS:
                out.append(ch)
                esc = True
            elif ch == _QUOTE:
                j = i
                while j < n and text[j] == _QUOTE:
                    j += 1
                run = j - i
                if run >= 2:
                    out.append((_BS + _QUOTE) * run)
                    i = j
                    continue
                out.append(ch)
                in_str = False
            elif ch == _NL:
                out.append(_BS + "n")
            elif ch == chr(13):
                out.append(_BS + "r")
            elif ch == chr(9):
                out.append(_BS + "t")
            elif ord(ch) < 0x20:
                out.append(_BS + "u%04x" % ord(ch))
            else:
                out.append(ch)
        else:
            if ch == _QUOTE:
                in_str = True
            out.append(ch)
        i += 1
    return "".join(out)


def parse_worker_action(text):
    """Worker 动作解析：分帧动作 → 严格 JSON → 无损外壳修复（逐级降级，全部确定性）。"""
    if text and (FRAME_ACTION in text or FRAME_CONTENT in text or FRAME_END in text):
        # 出现任何分帧标记 ⇒ 只认分帧协议；分帧歧义即 fail closed，
        # 绝不回退到"从文本里抓一个 JSON"（那正是猜动作的风险来源）。
        return parse_framed_action(text)
    got = vdc_lite.parse_json(text)
    if isinstance(got, (dict, list)):
        return got
    repaired = vdc_lite.parse_json(escape_quote_runs_in_json_strings(text or ""))
    if isinstance(repaired, (dict, list)):
        return repaired
    return None

# ================= worker-protocol@3：分帧动作传输 =================

WORKER_PROTOCOL_V3 = "worker-protocol@3"

FRAME_ACTION = "@@COBID_ACTION@@"
FRAME_CONTENT = "@@COBID_CONTENT@@"
FRAME_END = "@@COBID_END@@"

SYS_WORKER_V3_FRAME = (
    "【验证职责边界】任务级验证只需证明**本任务 acceptance**（定向测试/命令即可）；"
    "**全量 canonical regression 属于 project closure 的职责**，不要在任务内反复尝试跑完整套件"
    "（那会耗尽预算且并非本任务判据）。run_command 有明确的 timeout_seconds（见观测结果），"
    "超时请改用更小的定向验证，而不是反复重试同一条全量命令。"

    "【证据命令契约】evidence_claims 若要以命令形式被执行，必须放在 "
    "`command` 字段里，且该命令必须落在 runtime capability policy 内"
    "（cmd.exe 语义；不允许 | > 2>&1 ; $?）。提交期会预检，不合规会被立刻打回。"

    "【隔离事实】ProjectRunner 的 run_root **必须在 source_project_path 之外**："
    "run_root 若等于或位于 source 之内，会被 canonical 守卫以 "
    "RECURSIVE_MATERIALIZATION_REFUSED 拒绝（fail-closed）——否则 materialize 会把输出"
    "变成自己的输入。做功能验证时请把 run_root 指向 workspace 之外的临时目录"
    "（或使用一份 tiny fixture 作为 source），不要用 source 内部路径。"

    "【run_command 执行方言】shell_dialect = cmd.exe（Windows）。"
    "run_command 使用 Windows cmd.exe 语义：不要使用 Unix shell 语法"
    "（例如 `;`、`$?`、`${...}`、`2>&1`、`|` 管道）。"
    "单条命令即可；需要串联时用 cmd.exe 原生支持的 `&&`。"

    "【动作传输协议 v3 —— 大文件写入不再需要 JSON 转义】"
    "需要写文件时，**不要**把源码放进 JSON 字符串里。改用分帧动作，逐行原样输出："
    + FRAME_ACTION + chr(10)
    + '{"action":"write_file","path":"相对路径"}' + chr(10)
    + FRAME_CONTENT + chr(10)
    + "<文件的完整内容，原样书写，不需要任何转义>" + chr(10)
    + FRAME_END + chr(10)
    + "规则：整个回复只能有一个分帧动作；" + FRAME_ACTION + " / " + FRAME_CONTENT
    + " / " + FRAME_END + " 各只能出现一次；文件内容中不得出现 "
    + FRAME_END + " 标记；写文件时必须给出**完整**内容，不是补丁。"
    "其他动作（list_dir / read_file / run_command / submit）仍然使用原来的单行 JSON。"
)


def parse_framed_action(text):
    """解析分帧动作；任何歧义返回 None（fail closed）。"""
    if not text or FRAME_ACTION not in text:
        return None
    if (text.count(FRAME_ACTION) != 1 or text.count(FRAME_CONTENT) != 1
            or text.count(FRAME_END) != 1):
        return None
    a = text.index(FRAME_ACTION) + len(FRAME_ACTION)
    c = text.index(FRAME_CONTENT)
    e = text.index(FRAME_END)
    if not (a <= c < e):
        return None
    header = text[a:c].strip()
    body = text[c + len(FRAME_CONTENT):e]
    if body.startswith(chr(13) + chr(10)):
        body = body[2:]
    elif body.startswith(chr(10)):
        body = body[1:]
    try:
        meta = json.loads(header)
    except Exception:
        return None
    if not isinstance(meta, dict) or not meta.get("action"):
        return None
    if str(meta.get("action")).strip() == "write_file":
        if "content" in meta:
            return None
        meta = dict(meta)
        meta["content"] = body
    return meta

# ---- EVIDENCE_COMMAND_CAPABILITY_MISMATCH: 提交期证据命令预检（单一 capability 权威） ----

EVIDENCE_COMMAND_NOT_ALLOWED = "EVIDENCE_COMMAND_NOT_ALLOWED"


def evidence_command_problems(action):
    """检查 submit 的 evidence_claims[].command 是否落在既有 capability policy 内。

    确定性：只看显式字段 `command`；不做自然语言分类。
    """
    problems = []
    claims = (action or {}).get("evidence_claims") or []
    for i, c in enumerate(claims):
        if not isinstance(c, dict):
            continue
        cmd = c.get("command")
        if cmd is None or not str(cmd).strip():
            continue
        allowed, why = command_allowed(str(cmd))
        if not allowed:
            problems.append(
                "%s: evidence_claims[%d].command 不被运行时允许（%s）。"
                "请改用单条可执行命令（cmd.exe 语义；不要使用 | > 2>&1 ; $?），"
                "或把该证据改写成不依赖命令执行的事实陈述。"
                % (EVIDENCE_COMMAND_NOT_ALLOWED, i, why))
    return problems

# ---- Worker provider 边界复用统一 retry policy（R32） ----

WORKER_PROVIDER_PROVENANCE = os.path.join(os.getcwd(), "worker-provider-retry-provenance.json")


def _provider_retry_policy():
    """从 **provider 边界 gateway.py** 取回 taxonomy + bounded retry（单一权威，已在分层白名单内）。"""
    return (gateway.classify_provider_failure, gateway.call_with_bounded_retry,
            gateway.MAX_TRANSIENT_RETRIES)

def _extract_backtick_commands(text):
    """确定性提取 markdown 行内代码（反引号）中的命令片段（不做自然语言分类）。"""
    out = []
    for m in re.finditer(r"`([^`]+)`", str(text or "")):
        frag = m.group(1).strip()
        # 只取"看起来是命令调用"的片段：以常见可执行名或 python/node 开头
        frag = _strip_cmd_wrapper(frag)
        if re.match(r"^(python|python3|node|npm|pytest|py_compile|findstr|dir|rg|grep|git|cat|type)\b", frag):
            out.append(frag)
    return out


EVIDENCE_COMMAND_PLACEHOLDER_UNRESOLVED = "EVIDENCE_COMMAND_PLACEHOLDER_UNRESOLVED"


def has_unresolved_placeholder(frag):
    """确定性判据：尖括号/美元花括号占位符（模板未被解析成真实命令）。"""
    f = str(frag or "")
    return bool(re.search(r"<[^<>]+>", f) or re.search(r"\$\{[^}]+\}", f))


def evidence_text_command_problems(action):
    """证据文本里被反引号标注的命令若落在 policy 之外 ⇒ 提交期即打回（actionable）。"""
    problems = []
    for i, c in enumerate((action or {}).get("evidence_claims") or []):
        if not isinstance(c, dict):
            continue
        for frag in _extract_backtick_commands(c.get("evidence")):
            if has_unresolved_placeholder(frag):
                problems.append(
                    "%s: evidence_claims[%d] 的命令 `%s` 含未解析占位符 —— 证据必须是**可原样执行**的"
                    "真实命令（不得保留 <...> / ${...} 模板），请填入具体路径/模块名。"
                    % (EVIDENCE_COMMAND_PLACEHOLDER_UNRESOLVED, i, frag[:60]))
                continue
            allowed, why = command_allowed(frag)
            if not allowed:
                problems.append(
                    "%s: evidence_claims[%d] 引用的命令 `%s` 不被运行时允许（%s）。"
                    "请改用单条可执行命令（cmd.exe 语义；不要使用 | > 2>&1 ; $?，"
                    "也不要使用会触发黑名单的选项），或改写成不依赖该命令的事实陈述。"
                    % (EVIDENCE_COMMAND_NOT_ALLOWED, i, frag[:60], why))
    return problems

def _strip_cmd_wrapper(text):
    """剥离 `cmd /c ` / `cmd.exe /c ` 外壳（不改变命令语义）。"""
    t = str(text or "").strip()
    low = t.lower()
    for pre in ("cmd.exe /c ", "cmd /c "):
        if low.startswith(pre):
            return t[len(pre):].strip()
    return t

EVIDENCE_TARGET_MISSING = "EVIDENCE_TARGET_MISSING"


def evidence_target_problems(action, ws):
    """提交期：证据命令引用的文件必须真实存在于 workspace（确定性；可行动）。"""
    problems = []
    for i, c in enumerate((action or {}).get("evidence_claims") or []):
        if not isinstance(c, dict):
            continue
        cmd = str(c.get("command") or "")
        for tok in re.findall(r"[A-Za-z0-9_][A-Za-z0-9_./\\-]*\.(?:py|json|md|txt|cfg|ini)",
                              cmd):
            try:
                ws.resolve(tok, must_exist=True)
            except Exception:                                   # noqa: BLE001
                problems.append(
                    "%s: evidence_claims[%d] 引用的 `%s` 在 workspace 中不存在；"
                    "请先真实交付该文件，或改用与交付物一致的证据命令。"
                    % (EVIDENCE_TARGET_MISSING, i, tok))
    return problems
