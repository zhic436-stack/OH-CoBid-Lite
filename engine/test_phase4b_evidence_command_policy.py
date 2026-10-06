"""证据命令必须在提交期通过单一 capability 权威预检（R31 first false）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


def test_pipe_command_is_rejected_with_actionable_reason():
    probs = wr.evidence_command_problems({"action": "submit", "evidence_claims": [
        {"evidence": "比对", "command": "rg -n \"x|y\" -g \"!a\""}]})
    assert probs and wr.EVIDENCE_COMMAND_NOT_ALLOWED in probs[0]
    assert "单条可执行命令" in probs[0]


def test_allowed_single_command_passes():
    assert wr.evidence_command_problems({"action": "submit", "evidence_claims": [
        {"evidence": "比对", "command": "findstr /s /n /c:\"ProjectRunner\" *.py"}]}) == []


def test_fact_only_evidence_passes():
    assert wr.evidence_command_problems({"action": "submit", "evidence_claims": [
        {"evidence": "文件存在且非空"}]}) == []


def test_contract_declared_in_v3_only():
    assert "证据命令契约" in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
    assert "证据命令契约" not in wr.SYS_WORKER_V1
    assert "证据命令契约" not in wr.SYS_WORKER_V2


def test_submit_path_consults_evidence_policy():
    import io
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "worker_runtime.py"), encoding="utf-8").read()
    assert "evidence_command_problems(action)" in src
    assert "evidence_text_command_problems(action)" in src
