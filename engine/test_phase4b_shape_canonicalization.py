"""Planner provider boundary：无损 shape 规范化（只覆盖 R3 实际摩擦）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner_dispatch as pd          # noqa: E402


def _task(**kw):
    t = {"task_id": "T1", "objective": "o", "deliverables": ["d"], "dependencies": [],
         "required_capabilities": ["coding"], "required_tools": [], "evidence": ["e"],
         "affected_resources": ["r"], "plan_refs": ["p"]}
    t.update(kw)
    return t


def test_string_evidence_becomes_singleton_list_losslessly():
    s = "在 workspace 中执行 pytest -q 并输出通过/失败摘要"
    tasks, log = pd.canonicalize_task_shapes([_task(evidence=s)])
    assert tasks[0]["evidence"] == [s]          # 逐字保留
    assert tasks[0]["evidence"][0] == s
    assert log and log[0]["semantic_mutation"] is False


def test_list_evidence_unchanged():
    tasks, log = pd.canonicalize_task_shapes([_task(evidence=["a", "b"])])
    assert tasks[0]["evidence"] == ["a", "b"] and log == []


def test_ambiguous_object_evidence_fails_closed_not_coerced():
    bad = {"nested": "x"}
    tasks, log = pd.canonicalize_task_shapes([_task(evidence=bad)])
    assert tasks[0]["evidence"] == bad          # 不 stringify、不塞 list
    assert any(e.get("reason") == "AMBIGUOUS_SHAPE_FAIL_CLOSED" for e in log)
    # object 不被 stringify、不被塞进 list ⇒ 交给下游严格校验 fail-closed
