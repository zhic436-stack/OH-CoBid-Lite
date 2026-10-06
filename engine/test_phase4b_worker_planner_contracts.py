"""Phase4B B+C：Planner 交付契约 + Worker 预算感知（静态契约测试）。"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner_dispatch as pd
import worker_runtime as wr


def test_planner_contract_deliverable_oriented():
    """协议版本化后：@1 冻结、交付契约在 @2（由 test_phase4b_protocol_plumbing 覆盖 @1 不变）。"""
    t = pd.sys_decompose(pd.PLANNER_PROTOCOL_V2)
    assert "deliverable-oriented" in t and "acceptance-testable" in t
    assert "纯探索" in t
    assert "实现" in t and "测试" in t and "验证" in t


def test_worker_prompt_has_phases_and_exploration_rule():
    """同上：阶段协议/预算纪律属 @2。"""
    t = wr.sys_worker(wr.WORKER_PROTOCOL_V2)
    for ph in ("INSPECT", "MODIFY", "VERIFY", "SUBMIT"):
        assert ph in t, ph
    assert "探索不是 deliverable" in t
    assert "steps_remaining" in t


def test_worker_messages_inject_dynamic_budget():
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "worker_runtime.py"), encoding="utf-8").read()
    assert "_task_text_with_budget" in src
    assert "steps_used=" in src and "steps_remaining=" in src
