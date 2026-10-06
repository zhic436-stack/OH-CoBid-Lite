"""Phase 4B Repair Lifecycle：同一个 project lifecycle 内 BLOCKED → REPAIR → CONTINUE DAG。

设计（bounded / observable / fail-closed / auditable；不改动 ReviewGate 权威）：
  * ReviewGate 的每次 BLOCKED 裁决**原样保留**（本轮只 append attempt provenance，不改历史）
  * 若本轮 run 结束时有 BLOCKED task 且 repair_budget 未耗尽 ⇒ 把该 task 从 BLOCKED 复位为 READY，
    并在**同一个 run_root/run_id/workspace/VDC lock** 上重新驱动 canonical ProjectRunner
    （同一 project lifecycle；**不**重新 VDC、**不**重新 Planner、**不**新建 identity）
  * 每次 repair attempt 记录到 <run_dir>/repair-lifecycle.json（attempt/时间/复位的 task/终态）
  * 预算耗尽 ⇒ 保留全部 attempt history + 真实 terminal（fail-closed）
  * 若状态机不允许 BLOCKED→READY，则记录 REPAIR_BLOCKED_BY_STATE_MACHINE（不绕过状态机）
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "project_pipeline.py")
s = io.open(P, encoding="utf-8").read()

HELPER = '''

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
    for row in board.all_tasks():
        if row["state"] != wb.BLOCKED:
            continue
        try:
            board.transition(row["task_id"], wb.READY, reason="PHASE4B_REPAIR_ATTEMPT")
            reset.append(row["task_id"])
        except Exception:
            pass
    return reset, None


def record_repair_attempt(run_dir, rec):
    path = os.path.join(str(run_dir), "repair-lifecycle.json")
    hist = []
    if os.path.exists(path):
        with io.open(path, encoding="utf-8") as f:
            hist = json.load(f) or []
    hist.append(rec)
    _write(path, hist)
    return path
'''

if "def reset_blocked_tasks_for_repair" not in s:
    s = s.rstrip("\n") + HELPER

# 在 pr_fn 调用之后接入 repair 循环
OLD = """        res = pr_fn(objective=objective, source_project_path=source_project_path,
                    run_root=run_root, run_id=run_id, env_builder=_env_builder, steps=steps)
"""
assert s.count(OLD) == 1, "pr_fn call anchor"
NEW = OLD + '''
        # ---- Phase 4B Repair Lifecycle：同一 lifecycle 内 repair 并继续 DAG ----
        _budget = int(os.environ.get("DSH_REPAIR_BUDGET", str(PHASE4B_REPAIR_BUDGET)))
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
'''
s = s.replace(OLD, NEW, 1)

ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] Phase 4B repair lifecycle wired; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import project_pipeline as pp

print("repair budget default:", pp.PHASE4B_REPAIR_BUDGET)
reset, why = pp.reset_blocked_tasks_for_repair(os.path.join(BASE, "_no_such_run"))
print("no-workboard case ->", reset, why)
assert reset == [] and why == "NO_WORKBOARD"


def run(a):
    x = subprocess.run([sys.executable, "-m", "pytest"] + a, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    o = (x.stdout or "") + (x.stderr or "")
    ts = [l for l in o.strip().splitlines() if l.strip()]
    return x.returncode, (ts[-1] if ts else ""), o


rc, sm, o = run(["-q", "--tb=line"])
print("FULL REGRESSION rc=%d %s" % (rc, sm))
if rc:
    print("\n".join(l for l in o.splitlines() if l.startswith(("FAILED", "ERROR")))[:700])
