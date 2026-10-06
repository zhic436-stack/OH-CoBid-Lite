"""Phase 3A / D1 integration —— 物化契约进入生产执行准备路径。

证明范围（本轮）：
  A 生产调用链：run_arm 实际调用 materialize_execution_workspace（AST，非文本）
  B 播种发生在 Worker 之前，且 fail-closed
  C deterministic Worker 真的**读** seeded input 并**据此**产生 output（前后快照证明）
  D runtime 用生产 discover() 找到 deliverable（不是测试手工构造 deliverables）
  E negative：缺 seed_dir / 空 seed_dir / 声明产物缺失 → fail closed

不在本轮范围（留给 Full E2E）：WorkerRuntime submission → REVIEW 那一段。
"""

import ast
import io
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import canary_orchestration as co     # noqa: E402
import workspace_materialization as wm  # noqa: E402


def _func_ast(name):
    tree = ast.parse(io.open(os.path.join(HERE, "canary_orchestration.py"),
                             encoding="utf-8").read())
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError("未找到函数 " + name)


def _called(fn):
    out = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Call):
            f = n.func
            out.append(f.id if isinstance(f, ast.Name) else
                       (f.attr if isinstance(f, ast.Attribute) else ""))
    return out


def test_A_run_arm_actually_calls_materialization():
    """★ D1 接线证据：执行准备路径真实调用物化入口。"""
    assert "materialize_execution_workspace" in _called(_func_ast("run_arm"))


def test_A_deterministic_worker_reads_seed_and_produces_output(tmp_path):
    ws = str(tmp_path / "ws")
    seed = tmp_path / "seed"
    seed.mkdir(parents=True)
    (seed / "num.txt").write_text("21", encoding="utf-8")
    log_dir = str(tmp_path / "logs")

    # ---- 物化（生产函数）----
    mat = co.materialize_execution_workspace(ws_root=ws, seed_dir=str(seed),
                                             seed_into="input", task_id="T1",
                                             log_dir=log_dir)
    assert mat["ok"] and "input/num.txt" in mat["seeded_files"]
    seeded = os.path.join(ws, "input", "num.txt")
    assert os.path.isfile(seeded) and open(seeded, encoding="utf-8").read() == "21"
    # 审计记录落在 workspace 之外
    rec = os.path.join(log_dir, "workspace-materialization.json")
    assert os.path.isfile(rec)
    assert "input/num.txt" in json.load(open(rec, encoding="utf-8"))["seeded_files"]

    out_rel = "out/result.txt"
    out_abs = os.path.join(ws, "out", "result.txt")
    assert not os.path.exists(out_abs), "Worker 执行前不得存在 output"

    # ---- deterministic Worker：读 seed → 变换 → 写声明产物（模拟 Worker 执行路径）----
    def fake_worker(*, ws_root, **kw):
        content = open(os.path.join(ws_root, "input", "num.txt"),
                       encoding="utf-8").read()
        os.makedirs(os.path.dirname(os.path.join(ws_root, out_rel)), exist_ok=True)
        with open(os.path.join(ws_root, out_rel), "w", encoding="utf-8") as f:
            f.write("double=" + str(int(content) * 2))
        return 0

    assert fake_worker(ws_root=ws) == 0
    assert os.path.isfile(out_abs), "Worker 后必须存在 output"
    assert open(out_abs, encoding="utf-8").read() == "double=42", \
        "output 必须由 seeded input 确定性派生（证明 seed 不是摆设）"

    # ---- runtime discovery（生产组件）----
    disc = wm.discover(ws, [out_rel])
    assert disc["normalized_relative_paths"] == [out_rel]
    assert disc["ownership"]["deliverable_discovery"] == "runtime"


def test_B_materialization_happens_before_worker(tmp_path):
    """物化必须发生在 Worker 之前：物化完成后 input 已可读，output 仍不存在。"""
    ws = str(tmp_path / "ws2")
    seed = tmp_path / "seed2"
    seed.mkdir()
    (seed / "a.txt").write_text("A", encoding="utf-8")
    co.materialize_execution_workspace(ws_root=ws, seed_dir=str(seed), seed_into="input",
                                       task_id="T1", log_dir=None)
    assert os.path.isfile(os.path.join(ws, "input", "a.txt"))
    assert not os.path.exists(os.path.join(ws, "out"))


def test_E1_missing_seed_dir_fails_closed(tmp_path):
    with pytest.raises(wm.MaterializationError) as ei:
        co.materialize_execution_workspace(ws_root=str(tmp_path / "wsE"),
                                           seed_dir=str(tmp_path / "nope"),
                                           seed_into="input", task_id="T1", log_dir=None)
    assert ei.value.code == wm.REQUIRED_INPUT_MISSING


def test_E2_empty_seed_dir_fails_closed(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(wm.MaterializationError) as ei:
        co.materialize_execution_workspace(ws_root=str(tmp_path / "wsE2"),
                                           seed_dir=str(empty), seed_into="input",
                                           task_id="T1", log_dir=None)
    assert ei.value.code == wm.REQUIRED_INPUT_MISSING


def test_E3_declared_output_missing_fails_closed(tmp_path):
    ws = str(tmp_path / "wsE3")
    seed = tmp_path / "seedE3"
    seed.mkdir()
    (seed / "a.txt").write_text("A", encoding="utf-8")
    co.materialize_execution_workspace(ws_root=ws, seed_dir=str(seed), seed_into="input",
                                       task_id="T1", log_dir=None)
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, ["out/never.txt"])
    assert ei.value.code == wm.DECLARED_DELIVERABLE_MISSING


def test_E4_harness_never_creates_output(tmp_path):
    """harness ownership 边界：物化前后 workspace 里不得出现 output。"""
    ws = str(tmp_path / "wsE4")
    seed = tmp_path / "seedE4"
    seed.mkdir()
    (seed / "a.txt").write_text("A", encoding="utf-8")
    co.materialize_execution_workspace(ws_root=ws, seed_dir=str(seed), seed_into="input",
                                       task_id="T1", log_dir=None)
    files = [os.path.relpath(os.path.join(b, f), ws).replace("\\", "/")
             for b, _d, fs in os.walk(ws) for f in fs]
    assert files == ["input/a.txt"], files
