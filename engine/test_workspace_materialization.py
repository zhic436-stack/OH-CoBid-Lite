"""Phase 3A / D1 targeted tests —— workspace-materialization@1 契约。

覆盖 checkpoint 定义的 fail-closed 清单（8 类）+ 2 条合法路径：
    1  workspace missing
    2  workspace not writable
    3  required input missing
    4  path escape
    5  declared deliverable missing
    6  empty produced deliverable set
    7  duplicate deliverable
    8  invalid path
    9  valid seeded input        → prepare ok（Worker 读得到输入）
    10 valid Worker-produced output → discover ok（合法交付物集合）

另断言 ownership：harness 不能替 Worker 伪造 deliverable（discover 是纯只读）。
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import workspace_materialization as wm          # noqa: E402


def _mk_ws(tmp_path, name="ws", exist=True):
    p = tmp_path / name
    if exist:
        p.mkdir(parents=True, exist_ok=True)
    return str(p)


def _mk_seed(tmp_path, files):
    d = tmp_path / "seed"
    d.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        f = d / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8")
    return str(d)


# ---------------- 1. workspace missing ----------------

def test_1_workspace_missing(tmp_path):
    with pytest.raises(wm.MaterializationError) as ei:
        wm.prepare(_mk_ws(tmp_path, "nope", exist=False), task_id="T1")
    assert ei.value.code == wm.WORKSPACE_MISSING
    assert ei.value.as_dict()["code"] == wm.WORKSPACE_MISSING


# ---------------- 2. workspace not writable ----------------

def test_2_workspace_not_writable(tmp_path):
    ws = _mk_ws(tmp_path)
    # 用同名目录占住探针路径 ⇒ open(probe,'w') 抛 OSError ⇒ 不可写
    os.makedirs(os.path.join(ws, wm._PROBE))
    with pytest.raises(wm.MaterializationError) as ei:
        wm.prepare(ws, task_id="T1")
    assert ei.value.code == wm.WORKSPACE_NOT_WRITABLE


# ---------------- 3. required input missing ----------------

def test_3b_required_input_missing_raises(tmp_path):
    ws = _mk_ws(tmp_path, "ws3")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.prepare(ws, task_id="T1", seed_source=_mk_seed(tmp_path, {"a.txt": "A"}),
                   required_inputs=["a.txt", "b.txt"], into="input")
    assert ei.value.code == wm.REQUIRED_INPUT_MISSING
    assert "input/b.txt" in ei.value.as_dict()["missing_inputs"]


def test_3c_seed_source_missing(tmp_path):
    ws = _mk_ws(tmp_path, "ws3c")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.prepare(ws, task_id="T1", seed_source=str(tmp_path / "no-such-seed"))
    assert ei.value.code == wm.REQUIRED_INPUT_MISSING


def test_3d_seed_source_empty(tmp_path):
    empty = tmp_path / "emptyseed"
    empty.mkdir()
    ws = _mk_ws(tmp_path, "ws3d")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.prepare(ws, task_id="T1", seed_source=str(empty))
    assert ei.value.code == wm.REQUIRED_INPUT_MISSING
    assert "0 个" in ei.value.detail


# ---------------- 4. path escape ----------------

def test_4_path_escape(tmp_path):
    ws = _mk_ws(tmp_path, "ws4")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, ["../outside.txt"])
    assert ei.value.code == wm.PATH_ESCAPE


def test_4b_absolute_path_is_rejected(tmp_path):
    ws = _mk_ws(tmp_path, "ws4b")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, ["/etc/passwd"])
    # lstrip('/') 之后变成相对路径 etc/passwd，不逃逸 ⇒ 结果为"缺失"而非逃逸；
    # 真正的逃逸由 '..' 与盘符路径覆盖。这里断言不被当作合法交付物。
    assert ei.value.code in (wm.PATH_ESCAPE, wm.DECLARED_DELIVERABLE_MISSING)


def test_4c_drive_letter_escape(tmp_path):
    ws = _mk_ws(tmp_path, "ws4c")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, ["C:/Windows/System32/drivers/etc/hosts"])
    assert ei.value.code in (wm.INVALID_PATH, wm.PATH_ESCAPE, wm.DECLARED_DELIVERABLE_MISSING)


# ---------------- 5. declared deliverable missing ----------------

def test_5_declared_deliverable_missing(tmp_path):
    ws = _mk_ws(tmp_path, "ws5")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, ["sandbox/a.txt"])
    assert ei.value.code == wm.DECLARED_DELIVERABLE_MISSING
    assert ei.value.as_dict()["missing"] == ["sandbox/a.txt"]


def test_5b_empty_file_is_not_a_deliverable(tmp_path):
    ws = _mk_ws(tmp_path, "ws5b")
    f = os.path.join(ws, "sandbox")
    os.makedirs(f)
    open(os.path.join(f, "a.txt"), "w").close()          # 0 字节
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, ["sandbox/a.txt"])
    assert ei.value.code == wm.DECLARED_DELIVERABLE_MISSING


# ---------------- 6. empty produced deliverable set ----------------

def test_6_empty_deliverable_set(tmp_path):
    ws = _mk_ws(tmp_path, "ws6")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, [])
    assert ei.value.code == wm.EMPTY_DELIVERABLE_SET


def test_6b_blank_deliverables_are_empty(tmp_path):
    ws = _mk_ws(tmp_path, "ws6b")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, ["", "   "])
    assert ei.value.code == wm.EMPTY_DELIVERABLE_SET


# ---------------- 7. duplicate deliverable ----------------

def test_7_duplicate_deliverable(tmp_path):
    ws = _mk_ws(tmp_path, "ws7")
    d = os.path.join(ws, "sandbox")
    os.makedirs(d)
    with open(os.path.join(d, "a.txt"), "w", encoding="utf-8") as f:
        f.write("x")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, ["sandbox/a.txt", "sandbox/./a.txt"])
    assert ei.value.code == wm.DUPLICATE_DELIVERABLE


# ---------------- 8. invalid path ----------------

def test_8_invalid_path(tmp_path):
    ws = _mk_ws(tmp_path, "ws8")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, [None])
    assert ei.value.code == wm.INVALID_PATH


def test_8b_nul_byte_invalid(tmp_path):
    ws = _mk_ws(tmp_path, "ws8b")
    with pytest.raises(wm.MaterializationError) as ei:
        wm.discover(ws, ["a\x00b.txt"])
    assert ei.value.code == wm.INVALID_PATH


# ---------------- 9. valid seeded input ----------------

def test_9_valid_seeded_input_worker_can_read(tmp_path):
    ws = _mk_ws(tmp_path, "ws9")
    seed = _mk_seed(tmp_path, {"catalog.json": '{"k":1}', "nested/x.txt": "X"})
    res = wm.prepare(ws, task_id="T1", seed_source=seed,
                     required_inputs=["catalog.json", "nested/x.txt"], into="input")
    assert res["ok"] and res["contract"] == wm.CONTRACT_VERSION
    assert res["ownership"]["input_seed"] == "harness"
    assert res["ownership"]["output_production"] == "worker"
    assert res["seeded_files"] == ["input/catalog.json", "input/nested/x.txt"]
    assert res["verified_inputs"] == ["input/catalog.json", "input/nested/x.txt"]
    # 输入真的在 ws 里、Worker 读得到
    p = os.path.join(ws, "input", "catalog.json")
    assert os.path.isfile(p) and open(p, encoding="utf-8").read() == '{"k":1}'


# ---------------- 10. valid Worker-produced output ----------------

def test_10_valid_worker_output_discovered(tmp_path):
    ws = _mk_ws(tmp_path, "ws10")
    wm.prepare(ws, task_id="T1", seed_source=_mk_seed(tmp_path, {"in.txt": "IN"}),
               required_inputs=["in.txt"], into="input")
    # ★ Worker 侧产出（模拟 Worker execution contract 的合法产物，不由 harness 伪造）
    out = os.path.join(ws, "sandbox")
    os.makedirs(out)
    with open(os.path.join(out, "analysis.json"), "w", encoding="utf-8") as f:
        f.write('{"result":"ok"}')
    res = wm.discover(ws, ["sandbox/analysis.json"])
    assert res["ok"]
    assert res["normalized_relative_paths"] == ["sandbox/analysis.json"]
    assert res["ownership"]["deliverable_discovery"] == "runtime"
    assert res["ownership"]["review_decision"] == "review_gate"
    assert res["count"] == 1


def test_10b_output_root_prefix(tmp_path):
    ws = _mk_ws(tmp_path, "ws10b")
    d = os.path.join(ws, "out")
    os.makedirs(d)
    with open(os.path.join(d, "r.json"), "w", encoding="utf-8") as f:
        f.write("{}")
    res = wm.discover(ws, ["r.json"], output_root="out")
    assert res["normalized_relative_paths"] == ["out/r.json"]


# ---------------- ownership 铁律 ----------------

def test_discover_is_read_only_and_creates_nothing(tmp_path):
    """harness/runtime 不得替 Worker 造交付物：discover 前后 workspace 快照必须一致。"""
    ws = _mk_ws(tmp_path, "wsro")
    before = sorted(os.path.relpath(os.path.join(b, f), ws)
                    for b, _d, fs in os.walk(ws) for f in fs)
    with pytest.raises(wm.MaterializationError):
        wm.discover(ws, ["sandbox/a.txt"])
    after = sorted(os.path.relpath(os.path.join(b, f), ws)
                   for b, _d, fs in os.walk(ws) for f in fs)
    assert before == after, "discover 不得创建任何文件"


def test_no_public_write_api_for_outputs():
    """模块只暴露 prepare(播种输入) 与 discover(只读发现)；不得有 output 写接口。"""
    names = [n for n in dir(wm) if not n.startswith("_")]
    assert not any(n.startswith("write") or n.startswith("create") for n in names)
    assert wm.OWNERSHIP["output_production"] == "worker"
    assert wm.OWNERSHIP["workspace_creation"] == "harness"


def test_failure_codes_are_closed_set():
    assert len(wm.FAILURE_CODES) == 8
    for code in (wm.WORKSPACE_MISSING, wm.WORKSPACE_NOT_WRITABLE,
                 wm.REQUIRED_INPUT_MISSING, wm.PATH_ESCAPE,
                 wm.DECLARED_DELIVERABLE_MISSING, wm.EMPTY_DELIVERABLE_SET,
                 wm.DUPLICATE_DELIVERABLE, wm.INVALID_PATH):
        assert code in wm.FAILURE_CODES
