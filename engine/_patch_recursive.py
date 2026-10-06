"""RECURSIVE_MATERIALIZATION_ALLOWED 修复（R28 first false）。

R28 机械证据：`diff.created = 221535`、`workspace\\r\\workspace\\…`、`workspace\\r\\artifacts\\…`、45min 运行
⇒ 模型验证时真实调用自己写的 CLI，其 run_root 落在 workspace 内部 ⇒ ProjectRunner 把**整个仓库**
materialize 进自己的工作树 ⇒ 输出成为输入 ⇒ pathological expansion。

Invariant：
  ProjectRunner 的 materialization destination 不得落入它正在复制的 source tree 之内。

实现：canonical path（realpath）比较，fail-closed，无字符串猜测、无 workload/CLI 特判。
不改 Phase 4A 既有语义（只**新增**一次拒绝）；不改任何 authority。
"""

import ast
import io
import os
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "project_runner.py")
s = io.open(P, encoding="utf-8").read()

GUARD = '''

# ---- RECURSIVE_MATERIALIZATION_ALLOWED 修复（fail-closed，canonical path） ----

class RecursiveMaterializationRefused(RuntimeError):
    """run_root 落在 source tree 内部 ⇒ 拒绝（否则输出会成为自己的输入）。"""


def assert_materialization_not_recursive(source_project_path, run_root):
    """canonical path 判断：run_root 不得等于、也不得位于 source tree 之内。"""
    src = os.path.realpath(os.path.abspath(str(source_project_path or "")))
    dst = os.path.realpath(os.path.abspath(str(run_root or "")))
    if not src or not dst:
        raise RecursiveMaterializationRefused("EMPTY_PATH: source/run_root 必须非空")
    if dst == src or dst.startswith(src + os.sep):
        raise RecursiveMaterializationRefused(
            "RECURSIVE_MATERIALIZATION_REFUSED: run_root(%s) 位于 source(%s) 之内；"
            "materialize 会把输出变成输入" % (dst, src))
    return True


_run_project_unguarded = run_project


def run_project(*args, **kwargs):                       # noqa: F811
    """带 fail-closed 递归守卫的 canonical 入口（语义与原来一致，仅新增一次拒绝）。"""
    src = kwargs.get("source_project_path")
    rr = kwargs.get("run_root")
    if args:
        src = args[0] if len(args) > 0 else src
        rr = args[1] if len(args) > 1 else rr
    if src is not None and rr is not None:
        assert_materialization_not_recursive(src, rr)
    return _run_project_unguarded(*args, **kwargs)
'''

if "def assert_materialization_not_recursive" not in s:
    s = s.rstrip("\n") + GUARD

ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] recursive materialization guard; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import project_runner as pr

tmp = tempfile.mkdtemp(prefix="pr_guard_")
src = os.path.join(tmp, "src")
os.makedirs(os.path.join(src, "sub"), exist_ok=True)
inside = os.path.join(src, "runs")
outside = os.path.join(tmp, "runs")

try:
    pr.assert_materialization_not_recursive(src, inside)
    raise AssertionError("inside 必须被拒")
except pr.RecursiveMaterializationRefused as e:
    print("inside refused:", str(e)[:80])
assert pr.assert_materialization_not_recursive(src, outside) is True
try:
    pr.assert_materialization_not_recursive(src, src)
    raise AssertionError("equal 必须被拒")
except pr.RecursiveMaterializationRefused:
    print("equal refused")
try:
    pr.run_project(objective="o", source_project_path=src, run_root=inside, run_id="x",
                   env_builder=lambda **kw: {"orchestrator": None})
    raise AssertionError("public run_project 必须拒绝递归 run_root")
except pr.RecursiveMaterializationRefused:
    print("[check] public run_project refuses recursive materialization before copying")

io.open(os.path.join(BASE, "test_phase4b_recursive_materialization.py"), "w",
        encoding="utf-8", newline="\n").write('''"""RECURSIVE_MATERIALIZATION_ALLOWED：run_root 不得落入 source tree（canonical path）。"""

import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_runner as pr


def _paths():
    tmp = tempfile.mkdtemp(prefix="pr_guard_t_")
    src = os.path.join(tmp, "src")
    os.makedirs(os.path.join(src, "sub"), exist_ok=True)
    return src, os.path.join(src, "runs"), os.path.join(tmp, "runs")


def test_run_root_inside_source_is_refused():
    src, inside, _ = _paths()
    with pytest.raises(pr.RecursiveMaterializationRefused):
        pr.assert_materialization_not_recursive(src, inside)


def test_run_root_equal_to_source_is_refused():
    src, _, _ = _paths()
    with pytest.raises(pr.RecursiveMaterializationRefused):
        pr.assert_materialization_not_recursive(src, src)


def test_run_root_outside_source_is_allowed():
    src, _, outside = _paths()
    assert pr.assert_materialization_not_recursive(src, outside) is True


def test_public_run_project_refuses_before_copying():
    src, inside, _ = _paths()
    with pytest.raises(pr.RecursiveMaterializationRefused):
        pr.run_project(objective="o", source_project_path=src, run_root=inside, run_id="x",
                       env_builder=lambda **kw: {"orchestrator": None})


def test_sibling_prefix_is_not_falsely_refused():
    """`src` 与 `src-other` 前缀相同但不是子目录 ⇒ 必须允许（避免字符串前缀误判）。"""
    tmp = tempfile.mkdtemp(prefix="pr_guard_p_")
    src = os.path.join(tmp, "src")
    sibling = os.path.join(tmp, "src-other")
    os.makedirs(src, exist_ok=True)
    os.makedirs(sibling, exist_ok=True)
    assert pr.assert_materialization_not_recursive(src, sibling) is True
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
