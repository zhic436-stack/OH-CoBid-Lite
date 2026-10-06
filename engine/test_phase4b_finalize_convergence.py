"""post-write 收敛门：FINALIZE 下同路径无限 polishing 必须被拦（通用，无 CLI 特判）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


def _finalize_governor():
    g = wr.ExecutionProgressGovernor(12, declared=("src/",))
    g.deliverable_progress = True
    return g


def test_two_writes_allowed_then_verification_required():
    """语义：同一路径最多写 2 次（首写 + 1 次合法修复）；第 3 次前必须先验证。"""
    g = _finalize_governor()
    g.note_write_intent("a.py")
    g.note("write_file")
    assert g.allow_action("write_file", path="a.py")[0] is True     # 允许第 2 次
    g.note_write_intent("a.py")
    g.note("write_file")
    ok, reason = g.allow_action("write_file", path="a.py")          # 第 3 次 ⇒ 拦
    assert ok is False and "FINALIZE_VERIFY_REQUIRED" in reason


def test_verification_resets_and_repair_still_allowed():
    g = _finalize_governor()
    for _ in range(4):
        g.note_write_intent("a.py")
        g.note("write_file")
    assert g.allow_action("write_file", path="a.py")[0] is False
    g.note("run_command")
    assert g.allow_action("write_file", path="a.py")[0] is True


def test_new_path_and_submit_never_blocked():
    g = _finalize_governor()
    for _ in range(4):
        g.note_write_intent("a.py")
        g.note("write_file")
    assert g.allow_action("write_file", path="b.py")[0] is True
    assert g.allow_action("submit")[0] is True


def test_commit_required_path_unchanged():
    g = wr.ExecutionProgressGovernor(12, declared=("src/",))
    g.focus_extra_action_used = True
    assert g.mode == "COMMIT_REQUIRED"
    assert g.allow_action("write_file", path="src/a.py")[0] is True
    assert g.allow_action("read_file")[0] is False


def test_gate_call_site_passes_real_path():
    import io
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "worker_runtime.py"), encoding="utf-8").read()
    assert 'self.governor.allow_action(kind, path=action.get("path"))' in src
