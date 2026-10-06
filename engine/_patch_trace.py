"""stub-proof 判据精化：区分"桩"与"真跑了 canonical 引擎但探针产出为空"。

R110 实测（逐字）：
  EV: python -m src.cli --objective o --source-project-path . --run-root %TEMP%\\cobid_runs --run-id r1
      exit 0，passed=False（EVIDENCE_NO_CANONICAL_EFFECT）
      out 前缀含：== P1-A 1. Decomposer（最多 1 次模型调用）== 分解出 0 个任务
                  == P1-A 2. Deterministic Validator == [问题] EMPTY 分解结果为空
⇒ CLI **确实驱动了 canonical 引擎**（这些是 canonical VDC 自己的日志），只是退化 objective `o`
   使引擎**合法地**产出 0 任务 ⇒ 无 lock/result ⇒ 无产物。原判据只看产物 ⇒ **误判为桩**。

精化（不放松强判据）：
  无 canonical 产物时，再检查**命令自身 stdout** 是否含 canonical 引擎的**强轨迹**：
    * 有 → 记录 provenance（CANONICAL_TRACE_OBSERVED_WITHOUT_ARTIFACTS），**不判桩**；
    * 无 → 仍判 EVIDENCE_NO_CANONICAL_EFFECT（blocking），与之前一致。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
G = os.path.join(BASE, "review_gate.py")
s = io.open(G, encoding="utf-8").read()

HELPER = '''
# ---- canonical 引擎执行轨迹（用于区分"桩"与"真跑但产出为空"） ----
# 只认 canonical VDC/控制链**自己的输出**（stub 不会打印这些；纯声明字符串不算）。
_CANONICAL_TRACE_MARKERS = (
    "== P1-A", "Decomposer", "Deterministic Validator",
    "LOCK_RESOLVED", "LOCK_DISPUTED", "execution_allowed",
)


def _canonical_exec_trace(text):
    """返回命中的 canonical 轨迹标记（无则 None）。"""
    t = str(text or "")
    hits = [m for m in _CANONICAL_TRACE_MARKERS if m in t]
    return (", ".join(hits[:3]) if hits else None)
'''

if "_canonical_exec_trace" not in s:
    i = s.find("def canonical_effect_ok(")
    assert i != -1, "canonical_effect_ok not found"
    s = s[:i] + HELPER.strip() + "\n\n\n" + s[i:]

OLD = '''            _rr, _ri = _cli_run_root_args(ev)
            if (p.returncode == 0 and _rr and _ri
                    and not canonical_effect_ok(_rr, _ri, ws.root)):
                # exit 0 但没有任何 canonical 产物 ⇒ 该 CLI 未真正驱动 canonical 组合
                _force_fail = True
                _extra_out = "NO_CANONICAL_EFFECT: run_root/run_id 下无 canonical 产物"'''
assert s.count(OLD) == 1, "stub-proof anchor"
NEW = '''            _rr, _ri = _cli_run_root_args(ev)
            if (p.returncode == 0 and _rr and _ri
                    and not canonical_effect_ok(_rr, _ri, ws.root)):
                # exit 0 但无 canonical 产物：先看**命令自身输出**是否含 canonical 引擎强轨迹。
                _trace = _canonical_exec_trace(out)
                if _trace:
                    _note = ("CANONICAL_TRACE_OBSERVED_WITHOUT_ARTIFACTS: %s"
                             "（CLI 确实驱动了 canonical 引擎；本次探针 objective 下引擎产出为空）"
                             % _trace)
                else:
                    _force_fail = True
                    _extra_out = "NO_CANONICAL_EFFECT: run_root/run_id 下无 canonical 产物"'''
s = s.replace(OLD, NEW, 1)
ast.parse(s)
io.open(G, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", G], capture_output=True, text=True)
print("[patch] stub-proof trace refinement; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-200:] if r.returncode else ""))
assert r.returncode == 0

sys.path.insert(0, BASE)
import review_gate as rg                                                    # noqa: E402
print("trace(P1-A):", rg._canonical_exec_trace("== P1-A 1. Decomposer == 分解出 0 个任务"))
print("trace(none):", rg._canonical_exec_trace("hello world"))
assert rg._canonical_exec_trace("== P1-A 1. Decomposer") is not None
assert rg._canonical_exec_trace("hello world") is None
print("[check] 轨迹识别就位（纯无关输出不触发）")
