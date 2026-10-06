"""Phase 4A — PROJECT RUNNER V1 targeted tests。"""

import io
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_builder as pb          # noqa: E402
import project_runner as pr           # noqa: E402


# ---------------- structured task routing（结构化 contract，非 prompt 文本） ----------------

_WB_N = {"i": 0}


def _wb(tmp_path, states):
    _WB_N["i"] += 1
    db = os.path.join(str(tmp_path), "wb-%d.db" % _WB_N["i"])
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE IF NOT EXISTS tasks (task_id TEXT, state TEXT)")
    for i, s in enumerate(states):
        con.execute("INSERT INTO tasks VALUES (?,?)", ("T%d" % (i + 1), s))
    con.commit(); con.close()
    return db


def test_routing_single_running_task(tmp_path):
    assert pb.route_from_workboard(_wb(tmp_path, ["RUNNING"])) == "T1"
    assert pb.route_from_workboard(_wb(tmp_path, ["DONE", "RUNNING"])) == "T2"
    assert pb.route_from_workboard(_wb(tmp_path, ["DONE", "DONE", "RUNNING"])) == "T3"


def test_routing_zero_running_fails_closed(tmp_path):
    with pytest.raises(pb.DeterministicTaskContextAmbiguous):
        pb.route_from_workboard(_wb(tmp_path, ["READY", "READY"]))


def test_routing_multiple_running_fails_closed(tmp_path):
    with pytest.raises(pb.DeterministicTaskContextAmbiguous):
        pb.route_from_workboard(_wb(tmp_path, ["RUNNING", "RUNNING"]))


# ---------------- workspace / baseline / diff ----------------

def _src(tmp_path):
    src = tmp_path / "source"
    (src).mkdir()
    (src / "input.txt").write_text("SEED\n", encoding="utf-8")
    return str(src)


def test_workspace_unique_per_run(tmp_path):
    src = _src(tmp_path)
    rr = str(tmp_path / "runs")
    w1 = pr.ProjectWorkspace(rr, "run-001"); w1.materialize(src)
    w2 = pr.ProjectWorkspace(rr, "run-002"); w2.materialize(src)
    assert w1.workspace != w2.workspace
    assert os.path.isfile(os.path.join(w1.workspace, "input.txt"))
    # run2 看不到 run1 新产生的文件
    io.open(os.path.join(w1.workspace, "artifact-a.txt"), "w").write("A\n")
    assert not os.path.exists(os.path.join(w2.workspace, "artifact-a.txt"))


def test_source_isolation_and_untouched(tmp_path):
    src = _src(tmp_path)
    before = pr.digest_tree(src)[1]
    ws = pr.ProjectWorkspace(str(tmp_path / "runs"), "run-001")
    ws.materialize(src)
    io.open(os.path.join(ws.workspace, "artifact-a.txt"), "w").write("A\n")
    assert pr.digest_tree(src)[1] == before
    assert os.listdir(src) == ["input.txt"]


def test_baseline_manifest_deterministic(tmp_path):
    src = _src(tmp_path)
    ws = pr.ProjectWorkspace(str(tmp_path / "runs"), "run-001")
    m1 = ws.materialize(src)
    m2 = ws.materialize(src)
    assert m1["baseline_digest"] == m2["baseline_digest"]
    assert m1["file_count"] == 1
    p = os.path.join(ws.artifacts, "baseline-manifest.json")
    assert os.path.isfile(p)


def test_diff_and_patch(tmp_path):
    src = _src(tmp_path)
    ws = pr.ProjectWorkspace(str(tmp_path / "runs"), "run-001")
    m = ws.materialize(src)
    io.open(os.path.join(ws.workspace, "artifact-a.txt"), "w").write("A\n")
    io.open(os.path.join(ws.workspace, "input.txt"), "w").write("SEED2\n")
    d = pr.compute_diff(m["files"], ws.workspace)
    assert d["created_files"] == ["artifact-a.txt"]
    assert d["modified_files"] == ["input.txt"]
    patch = pr.render_patch(m["files"], ws.workspace)
    assert "+ create artifact-a.txt" in patch and "~ modify input.txt" in patch


def test_auto_apply_to_source_is_false():
    assert pr.AUTO_APPLY_TO_SOURCE is False
    assert pr.MAX_ACTIVE_WORKERS == 1


# ---------------- canonical composition / authority ----------------

def test_builder_reuses_canonical_orchestrator(tmp_path):
    """builder 必须产出 canonical Orchestrator，且 fail-closed 校验 agent contract。"""
    doc, env, team, agents = pb.build_agents_or_raise()
    for mid, e in agents.items():
        for k in pb.AGENT_CONTRACT_FIELDS:
            assert k in e, (mid, k)
    assert team["planner"] in agents
