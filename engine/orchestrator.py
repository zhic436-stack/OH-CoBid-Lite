"""2-1 Autonomous Execution Orchestrator —— deterministic 控制平面。

**它不是新的 Agent。** 它只是把已经存在的零件串起来：

    VDC result → execution permission → planner_dispatch → DAG validation
    → Workboard admission → deterministic scheduling → WorkerRuntime → ReviewGate
    → DONE/BLOCKED → dependency progression → run terminal derivation

## 权威边界（不新增任何判断权）

    执行许可   : run_dir/result.json 的 `execution_allowed`（本模块不重判 objection）
    DAG 合法性 : planner_dispatch 的输出，只有 DISPATCH_READY 才允许 admission（本模块不修 DAG）
    task 状态  : **Workboard DB**（本模块不复制第二套 task state 进 RunStore）
    task 验收  : **ReviewGate**（Worker 不得 DONE；本模块**不得** DONE task）
    run 终态   : `derive_run_status()`（纯程序；LLM 无权决定）

## 恢复原则（常量写死，不只是文档）

    EXACTLY_ONCE_CLAIM = False
    RECOVERY_PRINCIPLE = safe_boundary_resume + ambiguous_side_effect_fail_closed

`CLAIM`/`lease`/`resource lock` 解决 ownership / concurrency / takeover / stale-owner recovery，
**不解决**"副作用已发生但尚未持久化就崩溃"。故 `lease expiry != exactly-once`。

## 为什么由 Worker 自己 claim（而不是 orchestrator 先 claim）

`worker_runtime --db` 会 claim + 取锁 + 转 RUNNING/REVIEW，且**在资源拿不到时会显式 release 并返回 4**。
若 orchestrator 先 claim，worker 的 claim 会得到 `LEASE_HELD` 而失败（同一 owner 也算"有活租约"），
等于把既有安全路径打断。因此本模块对候选只做**只读可运行性探测**（谓词与 `claim` 完全一致，
并有等价性测试防止漂移），**claim 权威仍唯一属于 Worker**。

只做加法：不改 frozen core。
"""

import argparse
import hashlib
import json
import io
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import planner_dispatch as pd          # noqa: E402
import context_pack as cp              # noqa: E402
import registry                        # noqa: E402
import review_gate as rg               # noqa: E402
import run_store                       # noqa: E402
import vdc_run                         # noqa: E402
import workboard as wb_mod             # noqa: E402
import worker_runtime as wr            # noqa: E402

# ---------------- 结论边界（常量，不是文档） ----------------

EXACTLY_ONCE_CLAIM = False
RECOVERY_PRINCIPLE = "safe_boundary_resume + ambiguous_side_effect_fail_closed"

SUCCESS = "SUCCESS"
DISPUTED = "DISPUTED"
INVALID = "INVALID"
BLOCKED = "BLOCKED"
WAITING = "WAITING"                      # nonterminal：本次 invocation 等待，不 commit 终态
RECOVERY_REQUIRED = "RECOVERY_REQUIRED"
RUNNING = "RUNNING"                      # nonterminal：还有可运行任务

TERMINAL_OUTCOMES = (SUCCESS, DISPUTED, INVALID, BLOCKED, RECOVERY_REQUIRED)
NONTERMINAL_OUTCOMES = (WAITING, RUNNING)

MAX_ACTIVE_WORKERS = 1                   # 2-1 只做 sequential
ORCH_RUN_ID = "orchestration"            # RunStore 里的 phase-journal run id


class OrchestrationError(Exception):
    pass


class TaskMaterializationDrift(OrchestrationError):
    """board truth ≠ Worker 将读到的 task —— authority violation，fail closed。"""


class BoardDispatchDrift(OrchestrationError):
    """board 内容与 dispatch artifact 不一致（partial admission），fail closed。"""


def verify_journal_seq(store):
    """**纯断言**：确认已打开的 phase journal 的 seq 基线正确。不修改任何状态。

    ★ 2-1A D1 之后原先的 `_aligned()` workaround 已**删除**。
      理由：RunStore.open() 现在自己会从 durable steps 恢复 `_seq`（已修 P0 原语）。
      保留第二套修复机制会让将来 RunStore 再次损坏时被悄悄遮住、regression 仍显示 PASS。
      正确关系是：`RunStore.open()` 自己恢复正确；orchestrator 只用 public contract。
    """
    steps = store.valid_steps()
    want = max([int(r["seq"]) for r in steps]) if steps else 0
    got = int(getattr(store, "_seq", 0) or 0)
    if got != want:
        raise OrchestrationError(
            "phase journal 的 seq 基线不正确：RunStore._seq=%d，durable steps 最大 seq=%d"
            % (got, want))
    return {"durable_max_seq": want, "next_seq": want + 1,
            "seq_recovery": getattr(store, "seq_recovery", None)}


# ---------------- 路径 bundle（G-5） ----------------


class OrchestrationPaths:
    """一次解析、全链共享的 immutable 路径 bundle。**它不是新的 source of truth**，
    只是 resolved execution paths。"""

    __slots__ = ("run_dir", "workspace", "root", "db", "task_dir", "scheme_file",
                 "worker_log_root", "review_log_root", "journal_root", "dispatch_file")

    def __init__(self, run_dir, workspace):
        self.run_dir = os.path.abspath(run_dir)
        self.workspace = os.path.abspath(workspace)
        self.root = os.path.join(self.run_dir, "orchestration")
        self.db = os.path.join(self.root, "workboard.db")
        self.task_dir = os.path.join(self.root, "tasks")
        self.scheme_file = os.path.join(self.root, "scheme.txt")
        self.worker_log_root = os.path.join(self.root, "worker-logs")
        self.review_log_root = os.path.join(self.root, "review-logs")
        self.journal_root = os.path.join(self.root, "journal")
        self.dispatch_file = os.path.join(self.root, "dispatch.json")

    def mkdirs(self):
        for d in (self.root, self.task_dir, self.worker_log_root,
                  self.review_log_root, self.journal_root):
            os.makedirs(d, exist_ok=True)
        return self

    def validate(self):
        """启动时一致性校验：运行期控制文件必须在 workspace **之外**（沿用 P1-C 的卫生规则）。"""
        issues = []
        for name, p in (("db", self.db), ("worker_log_root", self.worker_log_root),
                        ("review_log_root", self.review_log_root),
                        ("journal_root", self.journal_root)):
            if wr._inside_workspace(p, self.workspace):
                issues.append(name + " 落在 workspace 内：" + p)
        if not os.path.isdir(self.run_dir):
            issues.append("run_dir 不存在：" + self.run_dir)
        return issues

    def worker_log(self, task_id):
        return os.path.join(self.worker_log_root, _safe_id(task_id))

    def review_log(self, task_id):
        return os.path.join(self.review_log_root, _safe_id(task_id))

    def worker_out(self, task_id):
        return os.path.join(self.worker_log(task_id), "worker-out.json")

    def review_out(self, task_id):
        return os.path.join(self.review_log(task_id), "review-out.json")

    def as_dict(self):
        return {k: getattr(self, k) for k in self.__slots__}


def _safe_id(task_id):
    """task_id 必须 path-safe：任何逃逸尝试都是 hard error。"""
    s = str(task_id or "")
    if not s or s in (".", ".."):
        raise OrchestrationError("非法 task_id：" + repr(task_id))
    if os.path.isabs(s) or "/" in s or "\\" in s or ":" in s or "\x00" in s:
        raise OrchestrationError("task_id 含路径分隔符/绝对路径，拒绝：" + repr(task_id))
    if s != os.path.basename(s):
        raise OrchestrationError("task_id 不是 basename，拒绝：" + repr(task_id))
    return s


# ---------------- task materialization（G-3） ----------------


def _atomic_write_bytes(path, data):
    """同目录 temp → write → flush → **fsync** → os.replace（不留半个 JSON）。"""
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, ".tmp-%d-%s" % (os.getpid(), os.path.basename(path)))
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def serialize_task(payload):
    """单一 deterministic serializer。方向永远 board payload → task file。"""
    return (json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n").encode("utf-8")


def materialize_task(paths, task_id, payload):
    """返回 {path, digest, reused}。digest 对**实际落盘字节**计算。

    已存在且 digest 一致 ⇒ reuse；不一致 ⇒ **禁止静默覆盖**，抛 `TASK_MATERIALIZATION_DRIFT`。
    """
    sid = _safe_id(task_id)
    path = os.path.join(paths.task_dir, sid + ".json")
    data = serialize_task(payload)
    digest = hashlib.sha256(data).hexdigest()
    if os.path.exists(path):
        with open(path, "rb") as f:
            have = hashlib.sha256(f.read()).hexdigest()
        if have != digest:
            raise TaskMaterializationDrift(
                "task %s 已存在但内容与 board payload 不一致：board=%s file=%s path=%s"
                % (sid, digest[:16], have[:16], path))
        return {"path": path, "digest": digest, "reused": True}
    _atomic_write_bytes(path, data)
    return {"path": path, "digest": digest, "reused": False}


# ---------------- 只读可运行性探测（谓词与 claim 一致；claim 权威仍属 Worker） ----------------


def probe_claim(board, task_id, now=None):
    """与 `Workboard.claim` 同谓词的**只读**探测，用于确定性调度，不做任何写入。"""
    now = time.time() if now is None else float(now)
    rows = {r["task_id"]: r for r in board.all_tasks()}
    row = rows.get(task_id)
    if row is None:
        return {"ok": False, "reason": "NOT_FOUND", "task_id": task_id}
    deps = json.loads(row.get("deps") or "[]")
    if deps:
        if any(rows.get(d, {}).get("state") != wb_mod.DONE for d in deps):
            return {"ok": False, "reason": "DEPS_NOT_DONE", "task_id": task_id,
                    "dependencies": deps}
    expired = (row.get("lease_expires_at") is not None
               and float(row["lease_expires_at"]) < now)
    live = (row.get("owner") is not None and row.get("lease_expires_at") is not None
            and not expired)
    if live:
        return {"ok": False, "reason": "LEASE_HELD", "task_id": task_id,
                "owner": row.get("owner")}
    if row.get("state") not in wb_mod.CLAIMABLE_FROM:
        return {"ok": False, "reason": "NOT_CLAIMABLE", "task_id": task_id,
                "state": row.get("state")}
    return {"ok": True, "reason": "CLAIMABLE", "task_id": task_id,
            "state": row.get("state"), "lease_expired": bool(expired)}


# ---------------- run 终态推导（G-2，纯函数） ----------------


def derive_run_status(*, vdc_result, dispatch_status, tasks, dangling_worker=(),
                      dangling_review=(), resource_blocked=(), now=None):
    """**纯程序**推导 run-level outcome。LLM 无权决定。

    区分 terminal 与 nonterminal：live lease / 未过期资源锁属于 WAITING，**不是** BLOCKED。
    `resource_blocked` 是**由 Worker 自己回报的事实**（`resource_locks` 取不到锁、rc=4），
    本函数不重新做资源键归一化，避免出现第二个 lock authority。
    """
    now = time.time() if now is None else float(now)

    # 1) VDC 执行许可
    if (vdc_result or {}).get("execution_allowed") is not True:
        return {"status": DISPUTED, "reason": "VDC execution_allowed != True，执行链未开始",
                "root_blockers": [], "causally_blocked": [], "waiting_on": []}

    # 2) DAG 合法性
    if dispatch_status != pd.DISPATCH_READY:
        return {"status": INVALID, "reason": "dispatch 不是 DISPATCH_READY：" + str(dispatch_status),
                "root_blockers": [], "causally_blocked": [], "waiting_on": []}

    # 3) ambiguous side-effect ⇒ 禁止自动重放
    if dangling_worker or dangling_review:
        return {"status": RECOVERY_REQUIRED,
                "reason": "存在 dangling intent，副作用是否已发生无法从 durable evidence 判定",
                "dangling_worker": sorted(dangling_worker),
                "dangling_review": sorted(dangling_review),
                "root_blockers": [], "causally_blocked": [], "waiting_on": []}

    states = {t["task_id"]: t.get("state") for t in tasks}
    deps = {t["task_id"]: json.loads(t.get("deps") or "[]") for t in tasks}
    done = {k for k, v in states.items() if v == wb_mod.DONE}

    # 4) 全部 DONE
    if states and all(v == wb_mod.DONE for v in states.values()):
        return {"status": SUCCESS, "reason": "所有 task DONE",
                "root_blockers": [], "causally_blocked": [], "waiting_on": []}

    # 5) 有可运行任务（资源被他人持锁的候选不算 runnable，而是 waiting）
    runnable, waiting_on = [], []
    for tid, st in states.items():
        if st != wb_mod.READY:
            continue
        if any(d not in done for d in deps[tid]):
            continue
        if tid in set(resource_blocked):
            waiting_on.append(tid)
            continue
        row = next(t for t in tasks if t["task_id"] == tid)
        exp = row.get("lease_expires_at")
        if row.get("owner") is not None and exp is not None and float(exp) >= now:
            waiting_on.append(tid)
            continue
        runnable.append(tid)
    if runnable:
        return {"status": RUNNING, "reason": "存在可运行 task",
                "runnable": sorted(runnable), "root_blockers": [],
                "causally_blocked": [], "waiting_on": sorted(waiting_on)}

    # 6) 只有 transient ownership 阻碍 ⇒ nonterminal
    live = [t["task_id"] for t in tasks if t.get("state") in
            (wb_mod.CLAIMED, wb_mod.RUNNING)
            and t.get("owner") is not None and t.get("lease_expires_at") is not None
            and float(t["lease_expires_at"]) >= now]
    if waiting_on or live:
        return {"status": WAITING, "reason": "唯一阻碍是未过期的 lease / 资源锁（transient ownership）",
                "waiting_on": sorted(set(waiting_on) | set(live)),
                "root_blockers": [], "causally_blocked": []}

    # 7) 阻塞分析：root blocker + causally blocked（**依赖可达性传递闭包**，D2）
    #
    #   修正前：causal 只看**直接**依赖 ⇒ T1(BLOCKED)→T2→T3 时 T3 不算因果阻塞，
    #   `unfinished <= covered` 为假 ⇒ 错误返回 WAITING（应为 BLOCKED）。
    #   现在：任何**祖先**（传递依赖）被阻塞 ⇒ 该任务不可达；task 物理 state 不动，
    #   只做 run-level 派生（保持 task state 与 run status 分离）。
    unfinished = {k for k, v in states.items() if v != wb_mod.DONE}
    blocked = {k for k in unfinished if states[k] == wb_mod.BLOCKED}
    roots = sorted(k for k in blocked if all(d in done for d in deps[k]))
    _memo = {}

    def _unreachable(tid, stack=()):
        """该任务是否已因依赖而不可达（传递闭包；成环时保守判为不可达）。"""
        if tid in _memo:
            return _memo[tid]
        if tid in stack:
            return True
        res = False
        if tid in blocked:
            res = True
        else:
            for d in deps.get(tid, []):
                if d in blocked or _unreachable(d, stack + (tid,)):
                    res = True
                    break
        _memo[tid] = res
        return res

    #   root_blockers 与 causally_blocked 语义上**互斥**（前者是根因，后者是被牵连的）。
    causal = sorted(k for k in unfinished - blocked if _unreachable(k))
    covered = set(blocked) | set(causal)
    if roots and (unfinished <= covered):
        return {"status": BLOCKED, "reason": "存在 root blocker，且没有合法前进路径（传递闭包）",
                "root_blockers": roots, "causally_blocked": causal,
                "waiting_on": []}
    return {"status": WAITING, "reason": "尚未出现合法前进路径，但也无已证实的 root blocker",
            "root_blockers": roots, "causally_blocked": causal, "waiting_on": []}


# ---------------- run 终态判定：单一权威（D3） ----------------

TERMINAL_RUN_STATUSES = (SUCCESS, BLOCKED, INVALID, DISPUTED, RECOVERY_REQUIRED)


def is_terminal_run_status(status):
    """run 是否已到终态。**runner/harness 必须只认这个 helper**，不得自建结束判断。"""
    return status in TERMINAL_RUN_STATUSES


# ---------------- 主控制平面 ----------------


class Orchestrator:
    def __init__(self, *, run_dir, workspace, doc=None, agents=None, planner_id=None,
                 planner_chat_fn=None, worker_model="deepseek-chat", reviewer_model="gpt-5.5",
                 pack="legacy", steps=12, owner="orchestrator", now_fn=time.time,
                 worker_runner=None, review_runner=None, max_passes=50, pass_hook=None):
        self.paths = OrchestrationPaths(run_dir, workspace).mkdirs()
        issues = self.paths.validate()
        if issues:
            raise OrchestrationError("路径一致性校验失败：" + "; ".join(issues))
        self.doc = doc if doc is not None else registry.load()
        self.agents = agents
        self.planner_id = planner_id
        # ★ D4：Planner raw response 出口（provenance only，不参与裁决）。
        #   落在 run_dir/planner-raw（run_dir 在 workspace 之外，符合控制文件卫生规则）。
        try:
            _pl = (self.agents or {}).get(self.planner_id) or {}
            _prov, _pmodel = _pl.get("provider", "UNKNOWN"), _pl.get("model", "UNKNOWN")
        except Exception:
            _prov, _pmodel = "UNKNOWN", "UNKNOWN"
        pd.set_raw_sink(pd.make_raw_sink(
            os.path.join(self.paths.run_dir, "planner-raw"), run_id=ORCH_RUN_ID,
            provider=_prov, model=_pmodel))
        self.planner_chat_fn = planner_chat_fn
        self.worker_model = worker_model
        self.reviewer_model = reviewer_model
        self.pack = pack
        self.steps = int(steps)
        self.owner = owner
        self.now_fn = now_fn
        self.max_passes = int(max_passes)
        # 执行相接缝：默认调用既有 CLI main（单 claim / 单 lock 权威），测试可注入
        self.worker_runner = worker_runner or (lambda argv: wr.main(argv))
        self.review_runner = review_runner or (lambda argv: rg.main(argv))
        # 测试接缝：在**每个 pass 安全边界之后**被调用（模拟"两次 pass 之间进程死掉"）
        self.pass_hook = pass_hook or (lambda _self: None)
        self.board = wb_mod.Workboard(self.paths.db)
        # phase journal 复用 P0 RunStore（open 已存在则续写；否则 start 一份新的）
        jdir = os.path.join(self.paths.journal_root, ORCH_RUN_ID)
        if os.path.exists(os.path.join(jdir, "manifest.json")):
            # 只用 public contract：RunStore.open() 自己恢复 seq（2-1A D1），
            # 这里只做**断言**，不修改任何内部状态。
            self.journal = run_store.RunStore.open(self.paths.journal_root, ORCH_RUN_ID)
            verify_journal_seq(self.journal)
        else:
            self.journal = run_store.RunStore(self.paths.journal_root, run_id=ORCH_RUN_ID,
                                             context_pack=cp.legacy())
            self.journal.start(meta={"kind": "2-1 orchestrator", "owner": owner})
        self.log = []
        self.resource_blocked = set()          # Worker 自己回报的"取不到锁"（rc=4）
        self.lock_release_attempts = []        # G-4 characterization/cleanup 记录

    # ---- phase journal（只记证据，不复制 task state） ----

    def _steps(self):
        return {s["step_id"]: s for s in self.journal.valid_steps()}

    def _j(self, step_id, before, after, extra=None):
        rec = self.journal.commit_step(step_id, before, after, extra=extra or {})
        self.log.append({"journal": step_id, "seq": rec["seq"]})
        return rec

    def _dangling(self):
        """dangling intent ⇒ 副作用是否已发生不可判定。

        ★ 必须按**每个任务最后一次事件**判断，不能用"存在性"：
          否则第二次 `worker_intent` 会被第一次的 `worker_returned` 掩盖。
        """
        last = {}
        for s in sorted(self.journal.valid_steps(), key=lambda x: x["seq"]):
            sid = str(s.get("step_id") or "")
            for pfx, mark in (("worker_intent-", "worker"), ("review_intent-", "review")):
                if sid.startswith(pfx):
                    last[mark + ":" + sid[len(pfx):]] = "intent"
            for pfx, mark in (("worker_returned-", "worker"), ("review_returned-", "review")):
                if sid.startswith(pfx):
                    last[mark + ":" + sid[len(pfx):]] = "returned"
        dw = {k.split(":", 1)[1] for k, v in last.items()
              if v == "intent" and k.startswith("worker:")}
        dr = {k.split(":", 1)[1] for k, v in last.items()
              if v == "intent" and k.startswith("review:")}
        return dw, dr

    # ---- Phase 0：VDC gate ----

    def _vdc_result(self):
        p = os.path.join(self.paths.run_dir, "result.json")
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)

    # ---- Phase 1：dispatch ----

    def _dispatch(self, lock_result):
        if os.path.exists(self.paths.dispatch_file):
            with open(self.paths.dispatch_file, "r", encoding="utf-8") as f:
                art = json.load(f)
            digest = hashlib.sha256(open(self.paths.dispatch_file, "rb").read()).hexdigest()
            self._j("dispatch_adopted", {}, {"digest": digest, "status": art.get("status")})
            return art, digest, True
        self._j("dispatch_intent", {}, {"planner_id": self.planner_id})
        res = pd.dispatch(lock_result, self.doc, self.agents, self.planner_chat_fn,
                          self.planner_id)
        data = (json.dumps({k: v for k, v in res.items() if k != "candidates"},
                           ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
        _atomic_write_bytes(self.paths.dispatch_file, data)
        digest = hashlib.sha256(data).hexdigest()
        self._j("dispatch_committed", {}, {"digest": digest, "status": res.get("status")})
        return res, digest, False

    # ---- Phase 2：admission ----

    def _admit(self, dispatch):
        want = {str(t.get("task_id")): t for t in (dispatch.get("tasks") or [])}
        have = {r["task_id"]: json.loads(r.get("payload") or "{}")
                for r in self.board.all_tasks()}
        if have:
            if set(have) == set(want) and all(have[k] == want[k] for k in want):
                self._j("admission_adopted", {}, {"tasks": sorted(have)})
                return "already_admitted"
            raise BoardDispatchDrift(
                "board 与 dispatch 不一致（partial/mismatch）：board=%s dispatch=%s"
                % (sorted(have), sorted(want)))
        self._j("admission_intent", {}, {"tasks": sorted(want)})
        n = self.board.load_dispatch(dispatch)          # 只接受 DISPATCH_READY
        self._j("admission_committed", {}, {"admitted": n})
        return "admitted"

    # ---- Phase 3：execution ----

    def _run_worker(self, task_id, task_file, task_digest):
        out = self.paths.worker_out(task_id)
        argv = ["run", "--task", task_file, "--workspace", self.paths.workspace,
        "--worker-protocol",
            (os.environ.get("DSH_WORKER_PROTOCOL") or "worker-protocol@1"),
                "--steps", str(self.steps), "--pack", self.pack, "--model", self.worker_model,
                "--db", self.paths.db, "--log-dir", self.paths.worker_log(task_id),
                "--out", out]
        if os.path.exists(self.paths.scheme_file):
            argv += ["--scheme-file", self.paths.scheme_file]
        self._j("worker_intent-" + task_id, {}, {"task_id": task_id,
                                                "task_digest": task_digest})
        rc = self.worker_runner(argv)
        self._j("worker_returned-" + task_id, {}, {"task_id": task_id, "rc": rc,
                                                  "out": out if os.path.exists(out) else None})
        return rc, out

    def _run_review(self, task_id, task_file, contract_path):
        out = self.paths.review_out(task_id)
        argv = ["run", "--task", task_file, "--contract", contract_path,
                "--workspace", self.paths.workspace,
                "--log-dir", self.paths.review_log(task_id), "--db", self.paths.db,
                "--worker", self.worker_model, "--reviewer", self.reviewer_model,
                "--out", out]
        self._j("review_intent-" + task_id, {}, {"task_id": task_id})
        rc = self.review_runner(argv)
        self._j("review_returned-" + task_id, {}, {"task_id": task_id, "rc": rc})
        return rc, out

    def _status(self, lock_result, dispatch_status):
        dw, dr = self._dangling()
        return derive_run_status(vdc_result=lock_result, dispatch_status=dispatch_status,
                                 tasks=self.board.all_tasks(), dangling_worker=dw,
                                 dangling_review=dr,
                                 resource_blocked=self.resource_blocked, now=self.now_fn())

    def run(self):
        lock_result = self._vdc_result()
        self._j("vdc_checked", {}, {"execution_allowed": lock_result.get("execution_allowed"),
                                    "state": lock_result.get("state")})

        # Phase 0 —— 没有执行许可：0 dispatch / 0 worker / 0 review
        if lock_result.get("execution_allowed") is not True:
            return self._finish(lock_result, None)

        dispatch, digest, adopted = self._dispatch(lock_result)
        if dispatch.get("status") != pd.DISPATCH_READY:
            return self._finish(lock_result, dispatch.get("status"))

        self._admit(dispatch)
        # repair/adoption 后：为**非活动**任务清理陈旧资源锁（复用既有 release API）。
        # 否则 re-drive 时 probe_claim 会因上一 attempt 遗留的 locks 失败 ⇒ 直接 WAITING。
        try:
            for _row in self.board.all_tasks():
                if _row["state"] in (wb_mod.DONE, wb_mod.RUNNING, wb_mod.CLAIMED):
                    continue
                self._release_after_blocked(_row["task_id"],
                                            json.loads(_row["payload"] or "{}"))
        except Exception:                                       # noqa: BLE001
            pass
        # 把 locked scheme 落盘，供 Worker/Reviewer 使用（board payload 之外的事实）
        scheme = str(lock_result.get("final_scheme") or "")
        if scheme and not os.path.exists(self.paths.scheme_file):
            _atomic_write_bytes(self.paths.scheme_file, scheme.encode("utf-8"))

        for _ in range(self.max_passes):
            st = self._status(lock_result, dispatch.get("status"))
            if is_terminal_run_status(st["status"]):
                return self._finish(lock_result, dispatch.get("status"), st)

            progressed = False

            # C7：REVIEW 但从未 invocation 过 ⇒ 可以安全地开始 Reviewer
            for row in self.board.all_tasks():
                if row["state"] != wb_mod.REVIEW:
                    continue
                sid = row["task_id"]
                if ("review_intent-" + sid) in self._steps():
                    # attempt-scoped 陈旧判定：review 结果若**不比当前 worker 输出新**，
                    # 说明这是 repair/re-drive 后的新一轮提交 ⇒ 旧 intent 不得阻止裁决
                    # （否则 run 会停在 WAITING 且永不产生 ReviewGate 裁决）。
                    try:
                        _wo = self.paths.worker_out(sid)
                        _ro = self.paths.review_out(sid)
                        if os.path.exists(_ro) and os.path.getmtime(_ro) >= os.path.getmtime(_wo):
                            continue
                    except Exception:                           # noqa: BLE001
                        continue
                m = materialize_task(self.paths, sid, json.loads(row["payload"] or "{}"))
                self._run_review(sid, m["path"], self.paths.worker_out(sid))
                progressed = True
            if progressed:
                continue

            # 确定性扫描 READY：DEPS_NOT_DONE / LEASE_HELD ⇒ skip，继续扫描
            picked = None
            for row in self.board.all_tasks():                  # 已按 (seq, task_id) 排序
                if row["state"] != wb_mod.READY:
                    continue
                if row["task_id"] in self.resource_blocked:
                    continue            # 本 invocation 内不重复撞同一把被占的锁（防重试风暴）
                probe = probe_claim(self.board, row["task_id"], now=self.now_fn())
                if probe["ok"]:
                    picked = (row, probe)
                    break
            if picked is None:
                st = self._status(lock_result, dispatch.get("status"))
                if is_terminal_run_status(st["status"]):
                    return self._finish(lock_result, dispatch.get("status"), st)
                # ★ D3：nonterminal 且当前无合法 action —— 不得自旋、不得伪造 SUCCESS、
                #   也不得私判 BLOCKED（BLOCKED 只能由 derive_run_status 得出）。
                #   明确回报"无可用 action"的非终态，由上层决定是否再进一次 pass。
                st = dict(st)
                st["no_action_available"] = True
                st["reason"] = (str(st.get("reason", ""))
                                + "；当前无合法 action（nonterminal，不自旋）")
                return self._finish(lock_result, dispatch.get("status"), st)

            row, probe = picked
            sid = row["task_id"]
            payload = json.loads(row["payload"] or "{}")
            m = materialize_task(self.paths, sid, payload)       # drift ⇒ 抛错 fail closed
            rc, _out = self._run_worker(sid, m["path"], m["digest"])

            after = self.board.get(sid) or {}
            state = after.get("state")
            if rc == 4:
                # Worker 自己回报取不到资源锁（既有语义：它已把 task release 回 READY）
                self.resource_blocked.add(sid)
            if state == wb_mod.BLOCKED:
                # G-4：任务已终结于 BLOCKED，却可能仍持着资源锁 ⇒ 只调用**既有** release API
                #      （不改 ResourceLocks 协议；owner 就是 Worker 自己用的 agent_id）
                self._release_after_blocked(sid, payload)
                # 产品语义：worker 阶段的普通工程失败同样属于"公司的工作"
                # ⇒ 同一 opt-in / 同一 budget / 同一 append-only attempt provenance。
                try:
                    self._repair_after_blocked(sid, source="worker")
                except Exception as _e:                          # noqa: BLE001
                    self._j("repair_error-" + sid, {}, {"error": str(_e)[:200]})
            if state == wb_mod.REVIEW:
                self._run_review(sid, m["path"], self.paths.worker_out(sid))
                # ReviewGate 判 BLOCKED 的 task 不会走上面的 state==BLOCKED 分支
                # （state 是在 review 之前读的）⇒ 资源锁会泄漏，导致 repair/re-drive
                # 时 probe_claim 失败而直接 WAITING。这里补上既有 release API 调用。
                _after_review = self.board.get(sid) or {}
                if _after_review.get("state") == wb_mod.BLOCKED:
                    self._release_after_blocked(sid, payload)
                    # 同进程 repair attempt：记录 + 注入反馈 + 复位（不重新 admission ⇒ 不触发 drift）
                    try:
                        self._repair_after_blocked(sid)
                    except Exception as _e:                      # noqa: BLE001
                        self._j("repair_error-" + sid, {}, {"error": str(_e)[:200]})
            elif state == wb_mod.READY:
                # 本 pass 没有推进（例如资源被他人持锁）⇒ 立刻收手，绝不打重试风暴
                self.log.append({"no_progress": sid, "rc": rc})
            self.pass_hook(self)            # ← 安全边界：测试可在此模拟进程死亡

        return self._finish(lock_result, dispatch.get("status"))

    # ---------------- Phase 4B：orchestrator 内置 repair attempt ----------------

    def _review_feedback(self, sid, limit=1200):
        """读取 canonical review-out / review_result，产出可行动反馈（只读，不改写裁决）。"""
        try:
            p = self.paths.review_out(sid)
        except Exception:                                       # noqa: BLE001
            return None
        if not os.path.exists(p):
            return None
        try:
            with io.open(p, encoding="utf-8") as f:
                j = json.load(f)
        except Exception:                                       # noqa: BLE001
            return None
        parts = []
        ids = [str(x.get("id") if isinstance(x, dict) else x)
               for x in (j.get("unresolved_blocking") or [])]
        try:
            with io.open(os.path.join(os.path.dirname(p), "review_result.json"),
                         encoding="utf-8") as f2:
                rr = json.load(f2)
        except Exception:                                       # noqa: BLE001
            rr = {}
        txt = []
        for src in ("ledger", "repair_tickets"):
            for it in (rr.get(src) or []):
                t = json.dumps(it, ensure_ascii=False)
                if (not ids) or any(i and i in t for i in ids):
                    # actionable feedback：必须让 worker 看到**完整**的 affected_part + claim，
                    # 否则它无从下手（R100：claim 被截断 ⇒ 三轮 repair 都在修另一条）。
                    if isinstance(it, dict):
                        txt.append("id=%s severity=%s status=%s affected_part=%s claim=%s evidence=%s"
                                   % (it.get("objection_id"), it.get("severity"), it.get("status"),
                                      str(it.get("affected_part"))[:200], str(it.get("claim"))[:600],
                                      json.dumps(it.get("evidence_result"), ensure_ascii=False)[:200]))
                    else:
                        txt.append(t[:800])
        if txt:
            parts.append("OBJECTIONS: " + " || ".join(txt[:4]))
        for b in (j.get("unresolved_blocking") or []):
            parts.append("BLOCKING: %s" % (b if not isinstance(b, dict) else b.get("detail")))
        for e in (j.get("evidence_results") or []):
            if isinstance(e, dict) and e.get("executed") and e.get("exit_code") not in (0, None):
                parts.append("EVIDENCE_FAILED(%s): %s" % (e.get("exit_code"),
                                                          str(e.get("evidence"))[:160]))
        return ("【上一次 ReviewGate 裁决为 BLOCKED，actionable feedback】\n"
                + "\n".join(parts))[:limit] if parts else None

    def _worker_feedback(self, sid, limit=1200):
        """worker 阶段失败的 provenance ⇒ 可行动反馈（只读，不改写任何裁决）。"""
        parts = []
        try:
            p = self.paths.worker_out(sid)
        except Exception:                                       # noqa: BLE001
            return None
        if not os.path.exists(p):
            return None
        try:
            with io.open(p, encoding="utf-8") as f:
                j = json.load(f)
        except Exception:                                       # noqa: BLE001
            return None
        for k in ("status", "detail", "error", "reason"):
            if j.get(k):
                parts.append("%s: %s" % (k.upper(), str(j.get(k))[:200]))
        for pr in (j.get("problems") or [])[:4]:
            parts.append("PROBLEM: %s" % str(pr)[:200])
        return ("【上一次执行在 Worker 阶段结束于 BLOCKED，provenance 如下】\n"
                + "\n".join(parts))[:limit] if parts else None


    def _repair_after_blocked(self, sid, source="review"):
        """review 判 BLOCKED 后、预算内 ⇒ 记录 attempt + 注入反馈 + 复位（同进程，不 re-admit）。"""
        # opt-in：只有 Phase 4B 组合层显式开启才允许 repair；默认关闭，
        # 以保持 Phase 3A/4A 冻结语义（BLOCKED 不被自动重开、reviewer 拒绝即终态）。
        if not getattr(self, "phase4b_repair", False):
            return False
        budget = int(os.environ.get("DSH_REPAIR_BUDGET", "2"))
        used = getattr(self, "_repair_used", None)
        if used is None:
            used = self._repair_used = {}
        n = int(used.get(sid, 0))
        if n >= budget:
            return False
        row = self.board.get(sid) or {}
        payload = json.loads(row.get("payload") or "{}")
        fb = (self._worker_feedback(sid) if source == "worker"
              else self._review_feedback(sid))
        payload["repair_attempt"] = n + 1
        hist = list(payload.get("repair_feedback_history") or [])
        hist.append({"attempt": n + 1, "feedback": fb})
        payload["repair_feedback_history"] = hist
        payload["repair_feedback"] = fb
        wrote = None
        try:
            import sqlite3
            con = sqlite3.connect(self.paths.db)
            con.execute("UPDATE tasks SET payload=? WHERE task_id=?",
                        (json.dumps(payload, ensure_ascii=False), sid))
            con.commit()
            con.close()
            wrote = True
        except Exception as e:                                  # noqa: BLE001
            wrote = "ERROR: %s" % str(e)[:100]
        # 合法重物化：payload 与磁盘任务文件**成对原子更新**（同一 attempt，_j 记录），
        # 使 board 与文件保持一致；materialize_task 的单边静默覆盖仍被禁止（drift 检查不变）。
        try:
            _data = serialize_task(payload)
            _atomic_write_bytes(
                os.path.join(self.paths.task_dir, _safe_id(sid) + ".json"), _data)
        except Exception as e:                                  # noqa: BLE001
            try:
                import sqlite3 as _s3
                _c = _s3.connect(self.paths.db)
                _c.execute("UPDATE tasks SET payload=? WHERE task_id=?",
                           (row.get("payload") or "{}", sid))
                _c.commit(); _c.close()
            except Exception:                                   # noqa: BLE001
                pass
            self._j("repair_attempt_refused-" + sid, {},
                    {"reason": "MATERIALIZE_DRIFT_ON_REPAIR", "error": str(e)[:200]})
            return False
        rel = None
        owner = row.get("owner")
        if owner:
            try:
                rel = self.board.release(sid, owner, reason="PHASE4B_REPAIR")
            except Exception as e:                              # noqa: BLE001
                rel = "ERROR: %s" % str(e)[:100]
        used[sid] = n + 1
        state_after = (self.board.get(sid) or {}).get("state")
        self._j("repair_attempt-" + sid, {},
                {"attempt": n + 1, "payload_written": wrote, "release": rel,
                 "feedback_chars": len(fb or ""), "state_after": state_after})
        return state_after == wb_mod.READY

    def _release_after_blocked(self, task_id, payload):
        """G-4 最小清理：**只用既有 release API**，协议不变。"""
        keys = list(payload.get("affected_resources") or [])
        if not keys:
            return
        try:
            import resource_locks
            locks = resource_locks.ResourceLocks(self.paths.db, root=self.paths.workspace)
            res = locks.release(self.worker_model, keys)
            self.lock_release_attempts.append({"task_id": task_id, "keys": keys,
                                               "result": res})
            self._j("locks_released_after_blocked-" + task_id, {}, {"keys": keys,
                                                                   "result": res})
        except Exception as e:                                  # noqa: BLE001
            self.lock_release_attempts.append({"task_id": task_id, "keys": keys,
                                               "error": repr(e)[:160]})

    def _finish(self, lock_result, dispatch_status, status=None):
        st = status or self._status(lock_result, dispatch_status or "")
        if st["status"] in TERMINAL_OUTCOMES:
            self.journal.finish(status=st["status"],
                                extra={"outcome": st, "owner": self.owner,
                                       "exactly_once_claim": EXACTLY_ONCE_CLAIM,
                                       "recovery_principle": RECOVERY_PRINCIPLE})
            self._j("run_terminal_committed", {}, {"status": st["status"]})
        return {"outcome": st, "paths": self.paths.as_dict(), "log": self.log,
                "journal_run_dir": self.journal.run_dir,
                "exactly_once_claim": EXACTLY_ONCE_CLAIM,
                "recovery_principle": RECOVERY_PRINCIPLE,
                "real_provider_calls": 0, "max_active_workers": MAX_ACTIVE_WORKERS}


def main(argv=None):
    ap = argparse.ArgumentParser(description="2-1 Autonomous Execution Orchestrator")
    ap.add_argument("run", nargs="?", default="run")
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--worker", default="deepseek-chat")
    ap.add_argument("--reviewer", default="gpt-5.5")
    ap.add_argument("--pack", default="legacy")
    ap.add_argument("--steps", type=int, default=12)
    a = ap.parse_args(argv)
    doc, env = registry.load(), vdc_run.load_env()
    agents = {m["model_id"]: registry.enrich(m, env) for m in doc["models"]}
    lock = json.load(open(os.path.join(a.run_dir, "result.json"), encoding="utf-8"))
    planner_id = (lock.get("team") or {}).get("planner")
    res = Orchestrator(run_dir=a.run_dir, workspace=a.workspace, doc=doc, agents=agents,
                       planner_id=planner_id, planner_chat_fn=None, worker_model=a.worker,
                       reviewer_model=a.reviewer, pack=a.pack, steps=a.steps).run()
    print(json.dumps(res["outcome"], ensure_ascii=False, indent=2))
    return 0 if res["outcome"]["status"] == SUCCESS else 1


if __name__ == "__main__":
    sys.exit(main())
