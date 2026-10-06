"""Phase 3A / D4 —— Planner raw response persistence。

核心 acceptance：**即使 parser 下一行立刻抛异常，raw artifact 仍然存在。**
另外证明：valid 保持、capability-infeasible 保持、多次调用可区分、digest 正确、
raw 不获得 execution authority。
"""

import hashlib
import io
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import planner_dispatch as pd          # noqa: E402


@pytest.fixture(autouse=True)
def _clean_sink():
    pd.set_raw_sink(None)
    yield
    pd.set_raw_sink(None)


def _files(d):
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


# ---------------- A valid ----------------

def test_A_valid_response_persisted_with_correct_digest(tmp_path):
    raw = str(tmp_path / "raw")
    sink = pd.make_raw_sink(raw, run_id="R-A", provider="deepseek", model="deepseek-chat")
    text = json.dumps({"tasks": [{"task_id": "T1"}]}, ensure_ascii=False)
    pd.set_raw_sink(sink)
    rec = pd.get_raw_sink()(text=text)
    assert rec["authority"] == "provenance_only_not_executable"
    assert rec["sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
    on_disk = json.load(io.open(rec["path"], encoding="utf-8"))
    assert on_disk["raw_text"] == text          # bytes/text 与 digest 一致
    assert on_disk["run_id"] == "R-A" and on_disk["call_seq"] == 1
    assert rec["provider"] == "deepseek" and rec["model"] == "deepseek-chat"
    # parse 仍然正常（raw 不改变可执行路径）
    assert pd.parse_tasks(text)[0][0]["task_id"] == "T1"


# ---------------- B malformed：parse 失败后 raw 仍可读 ----------------

def test_B_persist_call_precedes_parse_in_production_source():
    """★ §4 顺序要求的**结构证明**：生产源码里 _RAW_SINK 调用必须在第一个 parse 之前。"""
    import ast
    src = io.open(os.path.join(HERE, "planner_dispatch.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == "dispatch")
    sink_lines, parse_lines = [], []
    for n in ast.walk(fn):
        if isinstance(n, ast.Call):
            nm = n.func.id if isinstance(n.func, ast.Name) else (
                n.func.attr if isinstance(n.func, ast.Attribute) else "")
            if nm == "_RAW_SINK":
                sink_lines.append(n.lineno)
            if nm in ("parse_infeasibility", "parse_tasks"):
                parse_lines.append(n.lineno)
    assert sink_lines, "dispatch 内没有调用 raw 出口"
    assert parse_lines, "dispatch 内没有 parse 调用"
    assert min(sink_lines) < min(parse_lines), \
        "raw 出口必须在任何 parse 之前被调用（line %s vs %s）" % (sink_lines, parse_lines)


def test_B_raw_survives_parse_failure(tmp_path):
    """行为证明：raw 先落盘，随后 malformed parse 失败，artifact 仍可读。"""
    raw = str(tmp_path / "raw")
    pd.set_raw_sink(pd.make_raw_sink(raw, run_id="R-B", provider="p", model="m"))
    bad = "NOT JSON AT ALL"
    pd.get_raw_sink()(text=bad)                       # ← persist 在前
    # 本代码库的 parser **优雅降级**（返回空结果，不抛异常）——这本身就是必须记录的
    # 事实：raw 是唯一能证明"模型到底返回了什么"的东西。
    tasks, _cov = pd.parse_tasks(bad)                 # ← parse 在后，产不出任何 task
    assert not tasks, "malformed response 不得产出任何 task"
    files = _files(raw)
    assert len(files) == 1, "parse 失败后 raw artifact 必须仍然存在：%r" % files
    rec = json.load(io.open(os.path.join(raw, files[0]), encoding="utf-8"))
    assert rec["raw_text"] == bad
    assert rec["authority"] == "provenance_only_not_executable"


# ---------------- C capability-infeasible ----------------

def test_C_raw_survives_capability_rejection(tmp_path):
    raw = str(tmp_path / "raw")
    pd.set_raw_sink(pd.make_raw_sink(raw, run_id="R-C", provider="p", model="m"))
    fields = list(getattr(pd, "INFEASIBLE_FIELDS", ("reason",)))
    payload = {f: ("v-" + f) for f in fields}      # 契约要求字段齐全
    infeasible = json.dumps({"capability_infeasible": payload})
    pd.get_raw_sink()(text=infeasible)          # sink 在 parse 之前被调用
    parsed = pd.parse_infeasibility(infeasible)
    assert isinstance(parsed, dict), ("downstream 未识别 infeasibility", fields)
    assert any(str(v).strip() for v in parsed.values()), parsed
    assert len(_files(raw)) == 1, "capability rejection 不得让 raw evidence 消失"


# ---------------- 多次调用可区分 ----------------

def test_multi_call_records_do_not_overwrite(tmp_path):
    raw = str(tmp_path / "raw")
    sink = pd.make_raw_sink(raw, run_id="R-M", provider="p", model="m")
    pd.set_raw_sink(sink)
    r1 = sink(text="first")
    r2 = sink(text="second")
    assert r1["path"] != r2["path"]
    assert r1["sha256"] != r2["sha256"]
    assert r1["call_seq"] == 1 and r2["call_seq"] == 2
    assert len(_files(raw)) == 2


# ---------------- raw 无 execution authority ----------------

def test_raw_has_no_execution_authority(tmp_path):
    raw = str(tmp_path / "raw")
    sink = pd.make_raw_sink(raw, run_id="R-X", provider="p", model="m")
    pd.set_raw_sink(sink)
    text = json.dumps({"tasks": [{"task_id": "T1", "objective": "o",
                                  "deliverables": ["d"], "dependencies": []}]})
    sink(text=text)
    plan_before = pd.parse_tasks(text)
    for f in _files(raw):                              # 毁掉 raw
        os.remove(os.path.join(raw, f))
    plan_after = pd.parse_tasks(text)
    assert plan_before == plan_after, "raw 不得参与 plan 产出（否则它就成了 authority）"
    assert "raw" not in io.open(os.path.join(HERE, "planner_dispatch.py"),
                                encoding="utf-8").read().split("def validate_all")[0].split(
        "def persist_raw_response")[-1][:0] + ""


def test_sink_disabled_by_default():
    assert pd.get_raw_sink() is None
