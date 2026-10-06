"""Governor 真实接线：runtime action contract 必须真实进入 model messages。"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


class _RT:
    def __init__(self, max_steps=12):
        self.max_steps = max_steps
        self.steps = 0
        self.protocol_version = wr.WORKER_PROTOCOL_V2
        self.governor = wr.ExecutionProgressGovernor(max_steps)

    def _build_messages_base(self):
        return [{"role": "system", "content": "SYS"},
                {"role": "user", "content": "TASK BRIEF"}], {"k": 1}


def _msgs(rt):
    msgs, _ = wr.WorkerRuntime._build_messages(rt)
    return msgs


def test_normal_mode_contract_in_messages():
    msgs = _msgs(_RT())
    assert "RUNTIME_ACTION_CONTRACT" in msgs[-1]["content"]
    assert "mode=NORMAL" in msgs[-1]["content"]


def test_commit_required_contract_is_contracted_in_messages():
    rt = _RT()
    for _ in range(4):
        rt.governor.note("read_file")
    rt.governor.focus_extra_action_used = True
    txt = _msgs(rt)[-1]["content"]
    assert "mode=COMMIT_REQUIRED" in txt
    assert "allowed_actions=['write_file']" in txt
    assert "COMMIT_REQUIRED" in txt


def test_finalize_contract_in_messages():
    rt = _RT()
    rt.governor.deliverable_progress = True
    txt = _msgs(rt)[-1]["content"]
    assert "mode=FINALIZE" in txt and "FINALIZE_DELIVERY" in txt


def test_runtime_hard_gate_present_in_real_loop():
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "worker_runtime.py"), encoding="utf-8").read()
    assert "self.governor.allow_action(kind, path=action.get(\"path\"))" in src
    assert "WORKER_NONCONVERGENT_AFTER_COMMIT_REQUIRED" in src
    assert "commit_contract_violation_count >= 2" in src
