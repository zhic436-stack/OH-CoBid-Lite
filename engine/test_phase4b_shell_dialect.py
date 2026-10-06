"""WORKER_SHELL_DIALECT_MISMATCH：方言可见 / 保留 / Unix-only 拒绝。"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


class _RT:
    allow = None
    deny = None
    command_timeout = 300

    def __init__(self):
        self.events = []

    def _emit(self, kind, payload, **kw):
        self.events.append((kind, payload))
        return {"event_id": "e"}

    def _run(self, cmd):
        return {"exit_code": 2, "stdout": "", "stderr": "boom: missing args"}


def test_model_visible_contract_declares_dialect_only_in_v3():
    assert "shell_dialect = cmd.exe" in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
    assert "shell_dialect = cmd.exe" not in wr.SYS_WORKER_V1
    assert "shell_dialect = cmd.exe" not in wr.SYS_WORKER_V2


def test_result_and_observation_carry_dialect_and_stderr():
    rt = _RT()
    out = wr.WorkerRuntime._exec(rt, {"action": "run_command", "command": "pytest -q"}, "p")
    assert out["shell_dialect"] == "cmd.exe"
    assert out["exit_code"] == 2 and out["ok"] is False
    assert out["stderr"] == "boom: missing args"
    ev = [e for e in rt.events if e[0] == "run_command"]
    assert ev and ev[0][1]["command"] == "pytest -q"


def test_successful_command_semantics():
    class _RT2(_RT):
        def _run(self, cmd):
            return {"exit_code": 0, "stdout": "ok", "stderr": ""}

    out = wr.WorkerRuntime._exec(_RT2(), {"action": "run_command", "command": "echo ok"}, "p")
    assert out["ok"] is True and out["exit_code"] == 0
    assert out["stdout"] == "ok" and out["stderr"] == ""


def test_unix_only_syntax_rejected_without_subprocess():
    for cmd in ("python -m src.cli --help; echo EXIT=$?", "echo ${HOME}", "x; y"):
        ok, why = wr.command_allowed(cmd)
        assert ok is False and "SHELL_DIALECT_UNSUPPORTED" in why, cmd
    rt = _RT()
    out = wr.WorkerRuntime._exec(rt, {"action": "run_command", "command": "a; b"}, "p")
    assert out["kind"] == "DENIED" and out["shell_dialect"] == "cmd.exe"
    assert all(e[0] != "run_command" for e in rt.events)


def test_plain_command_still_allowed():
    ok, _ = wr.command_allowed("python -m src.cli --help")
    assert ok is True
