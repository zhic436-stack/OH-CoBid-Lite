"""验证 R23 修复 + 落盘永久 wiring 测试 + 全回归。"""

import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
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


def real_write(rt, path, ok=True):
    """复刻生产调用形态（worker_runtime.py:617-619）：action=整个 dict、ok=result['ok']。"""
    rt.governor.note_write_intent(path)
    wr.WorkerRuntime._push(rt, assistant="{}", user="u", kind="write_file", ok=ok,
                           result={"ok": ok},
                           action={"action": "write_file", "path": path})


rt = _RT()
real_write(rt, "src/cli/main.py")
print("target: dp=%s mode=%s class=%s ev=%s" % (
    rt.governor.deliverable_progress, rt.governor.mode, rt.governor.writes,
    [e for e in rt.events if e[0] == "governor_progress"]))
assert rt.governor.deliverable_progress is True and rt.governor.mode == "FINALIZE"
assert any(e[0] == "governor_progress" for e in rt.events)

rt2 = _RT()
real_write(rt2, "src/cli/main.py", ok=False)
assert rt2.governor.deliverable_progress is False
rt3 = _RT()
real_write(rt3, "_locate_scan.py")
assert rt3.governor.deliverable_progress is False and rt3.governor.writes[-1] == "SCRATCH_WRITE"
rt4 = _RT()
real_write(rt4, "tests/test_cli.py")
assert rt4.governor.deliverable_progress is True and rt4.governor.writes[-1] == "TEST_WRITE"
print("[check] success-boundary OK（target/test 点亮；failed/scratch 不点亮）")

io.open(os.path.join(BASE, "test_phase4b_write_progress_wiring.py"), "w",
        encoding="utf-8", newline="\n").write('''"""真实 wiring：成功写入边界 → note → classification → deliverable_progress → mode。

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
