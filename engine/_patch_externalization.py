"""WORKSPACE_EXTERNALIZATION_CONTRACT_NOT_VISIBLE：把"run_root 必须在 source 之外"
作为**运行时事实**传播到真正该知道它的层（Worker@3 契约），不进 Planner。

R29 机械证据：step54 `python -m src.cli --objective o --source-project-path . --run-root r`
→ exit 2（ProjectRunner canonical 守卫 `RECURSIVE_MATERIALIZATION_REFUSED` 按设计拒绝），
模型因此拿不到"功能成功"的证据 ⇒ 靠负例凑出 submit ⇒ ReviewGate BLOCKED。
守卫**正确**，缺的是"模型在 action generation 前就知道这条事实"。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()

if "run_root 必须在 source_project_path 之外" not in s:
    s = s.replace("SYS_WORKER_V3_FRAME = (",
                  'SYS_WORKER_V3_FRAME = (\n'
                  '    "【隔离事实】ProjectRunner 的 run_root **必须在 source_project_path 之外**："\n'
                  '    "run_root 若等于或位于 source 之内，会被 canonical 守卫以 "\n'
                  '    "RECURSIVE_MATERIALIZATION_REFUSED 拒绝（fail-closed）——否则 materialize 会把输出"\n'
                  '    "变成自己的输入。做功能验证时请把 run_root 指向 workspace 之外的临时目录"\n'
                  '    "（或使用一份 tiny fixture 作为 source），不要用 source 内部路径。"\n', 1)

ast.parse(s)
io.open(W, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] externalization fact in @3 runtime contract; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

v3 = wr.sys_worker(wr.WORKER_PROTOCOL_V3)
assert "run_root 必须在 source_project_path 之外" in v3
assert "RECURSIVE_MATERIALIZATION_REFUSED" in v3
assert "run_root 必须在 source_project_path 之外" not in wr.SYS_WORKER_V1
assert "run_root 必须在 source_project_path 之外" not in wr.SYS_WORKER_V2
print("[check] fact visible只 in @3; @1/@2 bytes untouched")

io.open(os.path.join(BASE, "test_phase4b_externalization_contract.py"), "w",
        encoding="utf-8", newline="\n").write('''"""WORKSPACE_EXTERNALIZATION_CONTRACT_NOT_VISIBLE：运行期事实只传播到 @3。"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_runner as pr
import worker_runtime as wr

KEY = "run_root 必须在 source_project_path 之外"


def test_fact_is_worker_visible_in_v3_only():
    assert KEY in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
    assert KEY not in wr.SYS_WORKER_V1
    assert KEY not in wr.SYS_WORKER_V2


def test_guard_and_contract_agree_on_the_same_rule():
    """契约里写的事实必须与 ProjectRunner 守卫的实际行为一致（可行动、不空谈）。"""
    assert "RECURSIVE_MATERIALIZATION_REFUSED" in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
    import tempfile
    tmp = tempfile.mkdtemp(prefix="ext_")
    src = os.path.join(tmp, "src")
    os.makedirs(src, exist_ok=True)
    try:
        pr.assert_materialization_not_recursive(src, os.path.join(src, "r"))
        raise AssertionError("inside must be refused")
    except pr.RecursiveMaterializationRefused as e:
        assert "RECURSIVE_MATERIALIZATION_REFUSED" in str(e)
    assert pr.assert_materialization_not_recursive(src, os.path.join(tmp, "r")) is True


def test_fact_not_pushed_into_planner_prompt():
    """运行时事实不得污染 Planner 契约（归位校验）。"""
    import planner_dispatch as pd
    assert KEY not in pd.sys_decompose(pd.PLANNER_PROTOCOL_V2)
''')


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
