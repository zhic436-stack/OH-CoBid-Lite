"""Phase 4B — AUTONOMOUS PROJECT PIPELINE（决策 + 执行组合层）。

职责**只有阶段组合**：

    Human Objective
      ↓  canonical VDC（真实 provider）
    real result.json / locked scheme
      ↓  execution_allowed gate（canonical authority）
    existing frozen ProjectRunner（Phase 4A，未修改）
      ↓  Planner → dispatch → WorkerRuntime → ReviewGate
    canonical terminal（derive_run_status）

**不做**（永久边界）：
  - 不新增第二套 VDC / Planner / ReviewGate / terminal / execution_allowed authority；
  - 不合成 lock（禁止用 `write_lock()` 冒充 VDC 产物）；
  - 不修改已冻结的 Phase 4A `project_runner.py` / `project_builder.py`；
  - 不 auto-apply 回 source（AUTO_APPLY_TO_SOURCE = False）。
"""

import hashlib
import io
import json
import provider_policy as _pp_policy
import os
import time

CONTRACT_VERSION = "autonomous-project-pipeline@1"


class VDCFailClosed(Exception):
    """VDC 未放行 / 结果缺失或损坏 —— ProjectRunner **不得**被调用。"""


def _sha(path):
    try:
        with io.open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _find_vdc_run_dir(runs_root, expect_state=True):
    """定位 canonical VDC 产出的 run 目录（含 result.json）。

    与 canonical runner 一致：VDC 自己创建 `<runs_root>/<rid>/result.json`。
    这里只做**存在性定位**，不解释 state 语义之外的任何东西。
    """
    if not os.path.isdir(runs_root):
        return None, None
    found = None
    for rid in sorted(os.listdir(runs_root)):
        rj = os.path.join(runs_root, rid, "result.json")
        if os.path.exists(rj):
            found = (os.path.join(runs_root, rid), rj)
    return found if found else (None, None)


def read_vdc_result(run_dir):
    """读取并校验 canonical VDC 结果；缺失/不可解析 ⇒ fail closed。"""
    if not run_dir:
        raise VDCFailClosed("VDC result missing: run_dir is None")
    rj = os.path.join(run_dir, "result.json")
    if not os.path.exists(rj):
        raise VDCFailClosed("VDC result missing: " + rj)
    try:
        with io.open(rj, encoding="utf-8") as f:
            lock = json.load(f)
    except Exception as e:                                          # noqa: BLE001
        raise VDCFailClosed("VDC result corrupt: %s: %s" % (type(e).__name__, e))
    if not isinstance(lock, dict) or "execution_allowed" not in lock:
        raise VDCFailClosed("VDC result lacks execution_allowed")
    return lock, rj


def run_autonomous_project(*, objective, source_project_path, run_root, run_id,
                           vdc_runner=None, project_runner_fn=None,
                           vdc_forced_level=1, steps=12, pack="legacy"):
    """Human Objective → VDC → gate → ProjectRunner → canonical terminal。

    vdc_runner(run_dir, objective) 负责真正执行 canonical VDC
    （默认实现调用 `vdc_resumable.ResumableRun`，真实 provider）。
    project_runner_fn 默认是冻结的 `project_runner.run_project`。
    """
    import project_runner as pr
    import project_builder as pb

    run_dir = os.path.join(os.path.abspath(run_root), run_id)
    os.makedirs(run_dir, exist_ok=True)
    vdc_root = os.path.join(run_dir, "vdc")
    os.makedirs(vdc_root, exist_ok=True)

    # ---- 1. canonical VDC（真实 provider；不合成） ----
    if vdc_runner is None:
        vdc_runner = _default_vdc_runner
    log_lines = []
    vdc_err = None
    try:
        vdc_runner(runs_root=os.path.join(vdc_root, "run"), objective=objective,
                   forced_level=vdc_forced_level,
                   log=lambda m: (log_lines.append(str(m)), None))
    except Exception as e:                                          # noqa: BLE001
        vdc_err = "%s: %s" % (type(e).__name__, str(e)[:400])

    # ---- VDC 阶段级 bounded retry（外部瞬断不再作废整把 lifecycle） ----
    _vdc_tries = [{"attempt": 1, "error": vdc_err,
                   "classification": (classify_provider_failure(RuntimeError(vdc_err))[0]
                                      if vdc_err else None)}]
    _vdc_budget = int(os.environ.get("DSH_VDC_RETRY_BUDGET", "2"))
    _vdc_i = 0
    while (vdc_err is not None and _vdc_i < _vdc_budget
           and _vdc_tries[-1]["classification"] in ("transient", "ambiguous")):
        _vdc_i += 1
        time.sleep(2.0 * _vdc_i)
        vdc_err = None
        try:
            vdc_runner(runs_root=os.path.join(vdc_root, "run"), objective=objective,
                       forced_level=vdc_forced_level,
                       log=lambda m: (log_lines.append(str(m)), None))
        except Exception as e:                                      # noqa: BLE001
            vdc_err = "%s: %s" % (type(e).__name__, str(e)[:400])
        _vdc_tries.append({"attempt": _vdc_i + 1, "error": vdc_err,
                           "classification": (classify_provider_failure(RuntimeError(vdc_err))[0]
                                              if vdc_err else None)})
    if len(_vdc_tries) > 1:
        _write(os.path.join(run_dir, "vdc-stage-attempts.json"),
               {"attempts": _vdc_tries, "budget": _vdc_budget})

    # VDC 阶段失败 => fail closed 且保留真实原因；不得继续往下把 result.json 缺失
    # 误报成唯一症状（那会掩盖真正的失败）。不伪造 result.json / LOCK_* / terminal。
    if vdc_err is not None:
        # 起点失败也必须可审计：落盘 pipeline-result.json（**不伪造** terminal/lock/result）。
        try:
            _write(os.path.join(run_dir, "vdc-stage-failure.json"), {
                "phase": "PHASE4B-VDC-STAGE-FAILED", "run_id": run_id, "run_dir": run_dir,
                "note": "failure provenance only; canonical result NOT produced",
                "objective_digest": hashlib.sha256(objective.encode("utf-8")).hexdigest(),
                "vdc_error": vdc_err, "vdc_attempts": _vdc_tries,
                "vdc_retry_budget": _vdc_budget,
                "canonical_terminal": None, "project_runner_invocations": 0,
                "fail_closed": True,
                "reason": "VDC stage failed after bounded retries; no lock/result fabricated",
                "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")})
        except Exception:                                       # noqa: BLE001
            pass
        raise VDCFailClosed('VDC stage failed: ' + vdc_err)

    # ---- 2. 读取 VDC 真实产物 ----
    vdc_run_dir, _ = _find_vdc_run_dir(os.path.join(vdc_root, "run"))
    try:
        lock, lock_path = read_vdc_result(vdc_run_dir)                # 缺失 ⇒ fail closed
    except Exception as _re:                                          # noqa: BLE001
        # 失败必须可审计：写 pipeline-result.json + vdc-stage-failure.json，不伪造 lock/terminal
        _det = {}
        try:
            _rp = os.path.join(vdc_run_dir, "result.json") if vdc_run_dir else None
            if _rp and os.path.exists(_rp):
                _det = json.load(io.open(_rp, encoding="utf-8"))
        except Exception:                                             # noqa: BLE001
            _det = {}
        _err = "%s: %s" % (type(_re).__name__, str(_re)[:300])
        try:
            _write(os.path.join(run_dir, "pipeline-result.json"), {
                "contract": CONTRACT_VERSION, "phase": "PHASE4B-R2-REAL-PROJECT-001",
                "run_id": run_id, "run_dir": run_dir, "objective": objective,
                "vdc_stage_observed": True, "vdc_run_dir": vdc_run_dir,
                "vdc_result_error": _err,
                "vdc_result_state": _det.get("state"),
                "vdc_result_reason": _det.get("reason"),
                "vdc_critic_errors": _det.get("critic_errors"),
                "canonical_terminal": None, "project_runner_invocations": 0,
                "fail_closed": True,
                "reason": "VDC result unreadable/incomplete ⇒ fail closed; no lock/terminal fabricated",
                "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")})
            _write(os.path.join(run_dir, "vdc-stage-failure.json"), {
                "phase": "PHASE4B-VDC-RESULT-INVALID", "vdc_error": _err,
                "vdc_result": {k: _det.get(k) for k in ("state", "reason", "critic_errors")},
                "canonical_terminal": None, "fail_closed": True})
        except Exception:                                             # noqa: BLE001
            pass
        raise VDCFailClosed(_err)
    execution_allowed = lock.get("execution_allowed") is True
    final_scheme = lock.get("final_scheme") or ""
    vdc_result_digest = _sha(lock_path)

    # ---- VDC 计划质量不合格 ⇒ 项目级有界重跑（不重调 Decomposer：冻结契约 chat.calls == 1）----
    _replan_budget = int(os.environ.get("DSH_VDC_REPLAN_BUDGET", "2"))
    _replan_tries = []
    _replan_i = 0
    while (not execution_allowed) and _replan_i < _replan_budget:
        _replan_i += 1
        _replan_tries.append({"attempt": _replan_i,
                              "vdc_lock_state": lock.get("state"),
                              "execution_allowed_before": False,
                              "reason": "PLAN_QUALITY_REJECTION"})
        time.sleep(1.0 * _replan_i)
        # 异常安全：重跑阶段的任何异常都不得直接终止管线（原阶段是把异常收进 vdc_err）。
        # 失败 ⇒ 记录 provenance 并停止重跑；随后既有门禁统一 fail-closed。
        try:
            vdc_runner(runs_root=os.path.join(vdc_root, "run"), objective=objective,
                       forced_level=vdc_forced_level,
                       log=lambda m: (log_lines.append(str(m)), None))
            vdc_run_dir, _ = _find_vdc_run_dir(os.path.join(vdc_root, "run"))
            lock, lock_path = read_vdc_result(vdc_run_dir)
            execution_allowed = lock.get("execution_allowed") is True
            final_scheme = lock.get("final_scheme") or ""
            vdc_result_digest = _sha(lock_path)
            _replan_tries[-1]["execution_allowed_after"] = execution_allowed
            _replan_tries[-1]["vdc_lock_state_after"] = lock.get("state")
            _replan_tries[-1]["vdc_run_dir"] = vdc_run_dir
        except Exception as _e:                                      # noqa: BLE001
            _replan_tries[-1]["error"] = "%s: %s" % (type(_e).__name__, str(_e)[:300])
            vdc_err = _replan_tries[-1]["error"]
            execution_allowed = False
            break
    if _replan_tries:
        _write(os.path.join(run_dir, "vdc-replan-attempts.json"), {
            "attempts": _replan_tries, "budget": _replan_budget,
            "final_execution_allowed": execution_allowed,
            "decomposer_calls_per_attempt": 1,
            "note": ("plan-quality rejection ⇒ bounded VDC-stage re-run；"
                     "每次尝试仍只调用 Decomposer 一次（冻结契约 chat.calls == 1）；"
                     "不伪造 lock/terminal，耗尽即 fail-closed")})

    vdc_calls = None
    for name in ("real_provider_calls", "calls", "provider_calls"):
        if isinstance(lock.get(name), int):
            vdc_calls = lock[name]
            break

    base = {"contract": CONTRACT_VERSION, "phase": "PHASE4B-R2-REAL-PROJECT-001",
            "objective": objective,
            "objective_digest": hashlib.sha256(objective.encode("utf-8")).hexdigest(),
            "run_id": run_id, "run_dir": run_dir,
            "vdc_stage_observed": True,
            "vdc_run_dir": vdc_run_dir, "vdc_result_path": lock_path,
            "vdc_result_digest": vdc_result_digest,
            "vdc_lock_state": lock.get("state"),
            "vdc_execution_allowed": execution_allowed,
            "vdc_real_provider_calls": vdc_calls,
            "vdc_error": vdc_err,
            "final_scheme_chars": len(str(final_scheme)),
            "synthetic_lock_used": False,
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")}

    # ---- 3. execution_allowed gate（canonical authority；ProjectRunner 调用数为 0） ----
    if not execution_allowed:
        out = dict(base, project_runner_invocations=0, fail_closed=True,
                   reason="VDC execution_allowed != true ⇒ ProjectRunner NOT invoked",
                   canonical_terminal=None)
        _write(os.path.join(run_dir, "pipeline-result.json"), out)
        raise VDCFailClosed(out["reason"])

    # ---- 4. 交给**冻结的** ProjectRunner（不修改 4A） ----
    pr_fn = project_runner_fn or pr.run_project

    def _env_builder(*, workspace, run_dir, artifacts_dir):
        """用 **VDC 真实 run_dir** 作为 Orchestrator 的 run_dir —— 它读同一份 result.json。
        不写 lock、不合成 scheme。"""
        def chat(agent, messages, temperature=0.2):
            import vdc_run
            return call_with_bounded_retry(vdc_run.make_chat(), agent, messages, run_dir,
                                      temperature=temperature)
        # 沿用 **VDC 已锁定** 的 team（planner/critics/verifiers），
        # 不再让项目阶段静默回落到 project_builder 的默认常量（否则 planner 会被替换成别的模型）。
        _locked_team = (lock.get("team") or {}) if isinstance(lock, dict) else {}
        if not _locked_team:
            # VDC result.json 不含 team（team 在 manifest.meta.team）⇒ 从这里取，
            # 否则项目阶段会静默回落到 project_builder 的默认常量。
            try:
                with open(os.path.join(vdc_run_dir, "manifest.json"), encoding="utf-8") as _mf:
                    _locked_team = (json.load(_mf).get("meta") or {}).get("team") or {}
            except Exception:
                _locked_team = {}
        _orch = pb.build_project_orchestrator(
            run_dir=vdc_run_dir, workspace=workspace, planner_chat_fn=chat, steps=steps,
            pack=pack, team=(_locked_team or None))
        _orch.phase4b_repair = True      # Phase 4B: 同进程 repair attempt
        return {"orchestrator": _orch}

    src_before = pr.digest_tree(os.path.abspath(source_project_path))[1]
    try:
        res = pr_fn(objective=objective, source_project_path=source_project_path,
                    run_root=run_root, run_id=run_id, env_builder=_env_builder, steps=steps)

        # ---- Phase 4B Repair Lifecycle：同一 lifecycle 内 repair 并继续 DAG ----
        _budget = int(os.environ.get("DSH_PIPELINE_REPAIR_BUDGET", "0"))
        for _attempt in range(_budget):
            _term = (res or {}).get("canonical_terminal")
            if _term == "SUCCESS":
                break
            _reset, _why = reset_blocked_tasks_for_repair(vdc_run_dir)
            record_repair_attempt(run_dir, {
                "attempt": _attempt + 1, "max_attempts": _budget,
                "canonical_terminal_before": _term,
                "tasks_reset_to_ready": _reset, "blocked_reason": _why,
                "note": "ReviewGate 裁决保持不变；本记录仅为 attempt provenance",
                "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")})
            if not _reset:
                break                      # 无可修复对象（或状态机不允许）⇒ 不空转
            res = pr_fn(objective=objective, source_project_path=source_project_path,
                        run_root=run_root, run_id=run_id, env_builder=_env_builder, steps=steps)
    except BaseException:
        try:
            _after = pr.digest_tree(os.path.abspath(source_project_path))[1]
        except Exception:                                          # noqa: BLE001
            _after = None
        _write(os.path.join(run_dir, "pipeline-finalization.json"),
               dict(base, project_runner_invocations=1,
                    source_digest_before=src_before, source_digest_after=_after,
                    source_untouched=(_after == src_before), finalization="EXCEPTION_PATH"))
        raise
    src_after = pr.digest_tree(os.path.abspath(source_project_path))[1]
    out = dict(base, project_runner_invocations=1, fail_closed=False,
               source_digest_before=src_before, source_digest_after=src_after,
               source_untouched=(src_after == src_before),
               planner_received_vdc_output=bool(final_scheme),
               canonical_terminal=res.get("canonical_terminal"),
               project_result=res)
    _write(os.path.join(run_dir, "pipeline-result.json"), out)
    return out


def _default_vdc_runner(*, runs_root, objective, forced_level=1, log=None):
    """canonical VDC：复用 `vr.ResumableRun`，不重新实现。"""
    import vdc_resumable as vr
    rr = vr.ResumableRun(objective, forced_level=forced_level, runs_root=runs_root,
                         log=log or (lambda m: None))
    try:
        rr.run()
    except BaseException as e:
        # VDC 中途失败：保留原始 provenance（不伪造 result.json / LOCK_* / terminal），
        # 且**不得吞掉异常** —— caller 必须能观察到失败本身。RUNNING+checkpoint 保持可 resume。
        import traceback as _tb
        _write(os.path.join(runs_root, "_vdc-stage-failure.json"),
               {"stage": "VDC", "error_type": type(e).__name__, "error": str(e)[:2000],
                "traceback_tail": _tb.format_exc()[-2000:],
                "run_id": getattr(getattr(rr, "store", None), "run_id", None),
                "note": "canonical VDC terminal NOT produced; resumable RUNNING preserved"})
        raise
    return rr


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=str)
    return path

# ---------------- bounded provider-failure resilience（转发到单一权威 provider_policy） ----------------

MAX_TRANSIENT_RETRIES = _pp_policy.MAX_TRANSIENT_RETRIES
TRANSIENT_MARKERS = _pp_policy.TRANSIENT_MARKERS
PERMANENT_MARKERS = _pp_policy.PERMANENT_MARKERS


def classify_provider_failure(exc):
    return _pp_policy.classify_provider_failure(exc)


def call_with_bounded_retry(chatfn, agent, messages, run_dir, temperature=0.3):
    path = os.path.join(str(run_dir), "provider-retry-provenance.json")
    return _pp_policy.call_with_bounded_retry(chatfn, agent, messages, path, temperature)

# ---------------- Phase 4B Repair Lifecycle ----------------

PHASE4B_REPAIR_BUDGET = int(os.environ.get("DSH_REPAIR_BUDGET", "2"))


def _board_db(vdc_run_dir):
    return os.path.join(str(vdc_run_dir), "orchestration", "workboard.db")


def reset_blocked_tasks_for_repair(vdc_run_dir):
    """把 BLOCKED task 复位为 READY（仅在状态机允许时）；返回被复位的 task_id 列表。"""
    import workboard as wb
    db = _board_db(vdc_run_dir)
    if not os.path.exists(db):
        return [], "NO_WORKBOARD"
    if not wb.can_transition(wb.BLOCKED, wb.READY):
        return [], "REPAIR_BLOCKED_BY_STATE_MACHINE"
    board = wb.Workboard(db)
    reset = []
    return_probe = []
    for row in board.all_tasks():
        if row["state"] != wb.BLOCKED:
            continue
        _tid = row["task_id"]
        _fb = inject_repair_feedback(vdc_run_dir, _tid)   # 注入上一次裁决的可行动反馈
        _rec = board.get(_tid) or {}
        _owner = _rec.get("owner")
        rel = {}
        # 先按**记录的真实 owner** 在可释放态释放 lease（READY 态会被拒 NOT_RELEASABLE），
        # 再转为 READY；两步都只用既有 API。
        if _owner:
            try:
                rel["release"] = board.release(_tid, _owner, reason="PHASE4B_REPAIR_LEASE_CLEAR")
            except Exception as e:                              # noqa: BLE001
                rel["release"] = "ERROR: %s" % str(e)[:80]
        try:
            board.transition(_tid, wb.READY, reason="PHASE4B_REPAIR_ATTEMPT")
        except Exception as e:                                  # noqa: BLE001
            rel["transition"] = "ERROR: %s" % str(e)[:80]
        row3 = board.get(_tid) or {}
        reset.append({"task_id": _tid, "feedback": _fb, "release": rel,
                      "state_after": row3.get("state"), "owner_after": row3.get("owner"),
                      "lease_after": row3.get("lease_expires_at"),
                      "deps": row3.get("deps")})
        return_probe.append({"task_id": row["task_id"],
                             "probe": probe_claim_shape(board, row["task_id"])})
    return reset, return_probe or None


def record_repair_attempt(run_dir, rec):
    path = os.path.join(str(run_dir), "repair-lifecycle.json")
    hist = []
    if os.path.exists(path):
        with io.open(path, encoding="utf-8") as f:
            hist = json.load(f) or []
    hist.append(rec)
    _write(path, hist)
    return path


def probe_claim_shape(board, task_id):
    """只读复现 probe_claim 的关键判据（用于 repair provenance 可观测性）。"""
    rows = {r["task_id"]: r for r in board.all_tasks()}
    row = rows.get(task_id) or {}
    import workboard as wb
    deps = json.loads(row.get("deps") or "[]")
    return {"state": row.get("state"), "owner": row.get("owner"),
            "lease_expires_at": row.get("lease_expires_at"),
            "deps": deps,
            "deps_all_done": all(rows.get(d, {}).get("state") == wb.DONE for d in deps),
            "claimable_from": row.get("state") in wb.CLAIMABLE_FROM}

# ---- repair attempt feedback：把 ReviewGate 的可行动反馈注入下一次执行 ----

def review_feedback_for(vdc_run_dir, task_id, limit=1200):
    """抽取 canonical review-out.json 的可行动反馈（只读，不改写裁决）。"""
    import io as _io
    p = os.path.join(str(vdc_run_dir), "orchestration", "review-logs",
                     str(task_id), "review-out.json")
    if not os.path.exists(p):
        return None
    try:
        with _io.open(p, encoding="utf-8") as f:
            j = json.load(f)
    except Exception:                                           # noqa: BLE001
        return None
    parts = []
    # 异议正文（unresolved_blocking 里通常只有 id）——从 ledger / repair_tickets 取真实内容
    _ids = [str(x.get("id") if isinstance(x, dict) else x)
            for x in (j.get("unresolved_blocking") or [])]
    try:
        with _io.open(os.path.join(os.path.dirname(p), "review_result.json"),
                      encoding="utf-8") as f2:
            rr = json.load(f2)
    except Exception:                                           # noqa: BLE001
        rr = {}
    _txt = []
    for src in ("ledger", "repair_tickets"):
        for it in (rr.get(src) or []):
            t = json.dumps(it, ensure_ascii=False)
            if (not _ids) or any(i and i in t for i in _ids):
                _txt.append(t[:220])
    if _txt:
        parts.append("OBJECTIONS: " + " || ".join(_txt[:4]))
    for b in (j.get("unresolved_blocking") or []):
        if isinstance(b, dict):
            parts.append("BLOCKING: %s | %s" % (b.get("kind"), b.get("detail")))
        else:
            parts.append("BLOCKING: %s" % b)
    for e in (j.get("evidence_results") or []):
        if isinstance(e, dict) and e.get("executed") and e.get("exit_code") not in (0, None):
            parts.append("EVIDENCE_FAILED(%s): %s" % (e.get("exit_code"),
                                                      str(e.get("evidence"))[:160]))
    for n in (j.get("carried_notes") or []):
        parts.append("NOTE: %s" % str(n)[:160])
    if not parts:
        return None
    return ("【上一次 ReviewGate 裁决为 BLOCKED，actionable feedback】\n"
            + "\n".join(parts))[:limit]


def inject_repair_feedback(vdc_run_dir, task_id):
    """把反馈写进该任务的 board payload（数据字段；状态机仍只经既有 API）。"""
    import sqlite3
    fb = review_feedback_for(vdc_run_dir, task_id)
    if not fb:
        return None
    db = os.path.join(str(vdc_run_dir), "orchestration", "workboard.db")
    if not os.path.exists(db):
        return None
    try:
        con = sqlite3.connect(db)
        row = con.execute("SELECT payload FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if not row:
            con.close()
            return None
        payload = json.loads(row[0] or "{}")
        n = int(payload.get("repair_attempt") or 0) + 1
        payload["repair_attempt"] = n
        hist = list(payload.get("repair_feedback_history") or [])
        hist.append({"attempt": n, "feedback": fb})
        payload["repair_feedback_history"] = hist
        payload["repair_feedback"] = fb
        con.execute("UPDATE tasks SET payload=? WHERE task_id=?",
                    (json.dumps(payload, ensure_ascii=False), task_id))
        con.commit()
        con.close()
        return {"attempt": n, "feedback_chars": len(fb)}
    except Exception as e:                                      # noqa: BLE001
        return {"error": str(e)[:120]}
