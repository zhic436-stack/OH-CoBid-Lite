"""真实 wiring：成功写入边界 → note → classification → deliverable_progress → mode。

复刻生产调用形态（worker_runtime.py:617-619）：_push(..., ok=bool(result["ok"]),
action=<整个 action dict>)。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


class _WS:
    declared = [{"rel": "src/cli", "is_dir": True}, {"rel": "tests", "is_dir": True}]


class _RT:
    def __init__(self):
        self.ws = _WS()
        self.governor = wr.ExecutionProgressGovernor(
            12, declared=[d["rel"] for d in _WS.declared])
        self.pairs = []
        self.events = []

    def _emit(self, kind, payload, **kw):
        self.events.append((kind, payload))
        return {"event_id": "e"}


def _write(rt, path, ok=True):
    rt.governor.note_write_intent(path)
    wr.WorkerRuntime._push(rt, assistant="{}", user="u", kind="write_file", ok=ok,
                           result={"ok": ok},
                           action={"action": "write_file", "path": path})


def test_successful_target_write_lights_progress_and_enters_finalize():
    rt = _RT()
    _write(rt, "src/cli/main.py")
    assert rt.governor.writes[-1] == "TARGET_SOURCE_WRITE"
    assert rt.governor.deliverable_progress is True
    assert rt.governor.mode == "FINALIZE"
    ev = [e for e in rt.events if e[0] == "governor_progress"]
    assert ev and ev[0][1]["write_classification"] == "TARGET_SOURCE_WRITE"
    assert ev[0][1]["deliverable_progress_before"] is False
    assert ev[0][1]["deliverable_progress_after"] is True


def test_failed_write_does_not_light_progress():
    rt = _RT()
    _write(rt, "src/cli/main.py", ok=False)
    assert rt.governor.deliverable_progress is False


def test_scratch_write_does_not_light_progress():
    rt = _RT()
    _write(rt, "_locate_scan.py")
    assert rt.governor.writes[-1] == "SCRATCH_WRITE"
    assert rt.governor.deliverable_progress is False


def test_test_write_lights_progress():
    rt = _RT()
    _write(rt, "tests/test_cli.py")
    assert rt.governor.writes[-1] == "TEST_WRITE"
    assert rt.governor.deliverable_progress is True


def test_denied_write_never_reaches_note_as_write():
    rt = _RT()
    wr.WorkerRuntime._push(rt, assistant="{}", user="u", kind="GOVERNOR_DENIED", ok=False,
                           result={"ok": False, "kind": "DENIED"},
                           action={"action": "write_file", "path": "src/cli/main.py"})
    assert rt.governor.deliverable_progress is False
