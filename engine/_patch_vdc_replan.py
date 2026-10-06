"""VDC 计划质量不合格 ⇒ 项目级有界重跑（冻结安全）。

事实约束：`test_planner_dispatch.py:122` 断言 `chat.calls == 1`（"分解最多 1 次模型调用"）
⇒ **不得重调 Decomposer**。因此重跑的是**整个 VDC 阶段**（新的 VDC run identity，
时间戳目录，`_find_vdc_run_dir` 取最新），每次尝试仍只调用 Decomposer 一次。

触发条件：VDC 阶段完成但 `execution_allowed != true`（计划质量不合格 / LOCK_DISPUTED 等）。
预算：`DSH_VDC_REPLAN_BUDGET`（默认 2）。耗尽 ⇒ 仍 fail-closed（不伪造 lock/terminal）。
provenance：`<run_dir>/vdc-replan-attempts.json`。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "project_pipeline.py")
s = io.open(P, encoding="utf-8").read()

ANCHOR = '''    vdc_result_digest = _sha(lock_path)
    vdc_calls = None'''
assert s.count(ANCHOR) == 1, "anchor not found"

BLOCK = '''    vdc_result_digest = _sha(lock_path)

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
    if _replan_tries:
        _write(os.path.join(run_dir, "vdc-replan-attempts.json"), {
            "attempts": _replan_tries, "budget": _replan_budget,
            "final_execution_allowed": execution_allowed,
            "decomposer_calls_per_attempt": 1,
            "note": ("plan-quality rejection ⇒ bounded VDC-stage re-run；"
                     "每次尝试仍只调用 Decomposer 一次（冻结契约 chat.calls == 1）；"
                     "不伪造 lock/terminal，耗尽即 fail-closed")})

    vdc_calls = None'''
s = s.replace(ANCHOR, BLOCK, 1)
ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] VDC bounded replan; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-200:] if r.returncode else ""))
assert r.returncode == 0
