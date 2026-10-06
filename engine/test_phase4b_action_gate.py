import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


def _fresh(max_steps=12, declared=()):
    return wr.ExecutionProgressGovernor(max_steps, declared=declared)


def test_a_all_non_deliverable_actions_consume_pre_delivery_budget():
    g = _fresh()
    for a in ("read_file", "list_dir", "run_command", "run_command"):
        g.note(a)
    assert g.pre_delivery_actions == 4 and g.deliverable_progress is False
    assert g.mode == "FOCUS"


def test_b_after_focus_extra_action_gate_denies_deterministically():
    g = _fresh()
    for a in ("read_file", "run_command", "run_command", "list_dir"):
        g.note(a)
    assert g.allow_action("run_command")[0] is True      # 唯一一次定向动作
    g.note("run_command")
    assert g.focus_extra_action_used is True
    ok, reason = g.allow_action("python -c inspect")
    assert ok is False and reason
    assert g.allow_action("write_file")[0] is True


def test_c_scratch_write_and_empty_submit_are_not_deliverable_progress():
    g = _fresh()
    g.note_write_intent("_locate_scan.py")
    g.note("write_file")
    assert g.deliverable_progress is False and g.writes == ["SCRATCH_WRITE"]
    g.note("submit")
    assert g.deliverable_progress is False
    assert g.pre_delivery_actions >= 2


def test_d_target_source_write_switches_to_verify_phase():
    g = _fresh(declared=("project_runner.py",))
    for a in ("read_file", "run_command", "run_command", "list_dir"):
        g.note(a)
    g.note_write_intent("project_runner.py")
    g.note("write_file")
    assert g.deliverable_progress is True
    assert g.first_deliverable_step == 5
    assert g.allow_action("read_file")[0] is True        # VERIFY/SUBMIT 阶段不再受限
    assert g.allow_action("submit")[0] is True
    g.steps_used = 10
    assert "FINALIZE_DELIVERY" in g.directive()
