"""execution-progress-governor@1 状态机（NORMAL/FOCUS/COMMIT_REQUIRED/FINALIZE）。"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


def _g(max_steps=12, declared=()):
    return wr.ExecutionProgressGovernor(max_steps, declared=declared)


def test_normal_then_focus_then_commit_required():
    g = _g()
    g.note("read_file")
    assert g.mode == "NORMAL"
    for _ in range(3):
        g.note("read_file")
    assert g.mode == "FOCUS"
    g.focus_extra_action_used = True
    assert g.mode == "COMMIT_REQUIRED"
    assert g.allowed_actions == ["write_file"]
    assert g.allow_action("read_file")[0] is False
    assert g.allow_action("write_file")[0] is True


def test_commit_required_directive_and_step_window():
    g = _g()
    for _ in range(9):
        g.note("read_file")
    assert g.mode == "COMMIT_REQUIRED"
    assert "COMMIT_REQUIRED" in g.directive()
    assert g.allow_action("submit")[0] is False      # 无交付物不得 submit


def test_deliverable_switches_to_finalize():
    g = _g(declared=("project_runner.py",))
    for _ in range(4):
        g.note("read_file")
    g.note_write_intent("project_runner.py")
    g.note("write_file")
    assert g.deliverable_progress is True
    assert g.mode == "FINALIZE"
    assert "FINALIZE_DELIVERY" in g.directive()
    assert g.allow_action("read_file")[0] is True
    assert g.allow_action("run_command")[0] is True
    assert g.allow_action("submit")[0] is True


def test_scratch_write_keeps_commit_required():
    g = _g()
    for _ in range(4):
        g.note("read_file")
    g.focus_extra_action_used = True
    g.note_write_intent("_scan.py")
    g.note("write_file")
    assert g.deliverable_progress is False
    assert g.mode == "COMMIT_REQUIRED"


def test_counters_are_distinct():
    g = _g()
    for _ in range(5):
        g.note("read_file")
    assert g.steps_used == 5 and g.action_attempts == 5
    g.note("submit")
    assert g.submit_count == 1


def test_governor_does_not_touch_authority():
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "worker_runtime.py"), encoding="utf-8").read()
    gov = src[src.index("class ExecutionProgressGovernor"):]
    for forbidden in ("board.", "derive_run_status", "review_gate"):
        assert forbidden not in gov, forbidden
