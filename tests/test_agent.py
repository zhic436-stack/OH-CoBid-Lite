"""Agent 实体测试：设备绑定、竞价确定性、校准档案初始化。"""

from __future__ import annotations

import pytest

from ohcobid.agents import Agent, CalibrationProfile
from ohcobid.llm import ScriptedMockLLM


def _agent(**kwargs) -> Agent:
    client = ScriptedMockLLM(answers={"问题": "42"}, skill=1.0)
    params = {"agent_id": "agent_A", "device_id": "device_A", "llm": client}
    params.update(kwargs)
    return Agent(**params)


def test_agent_binds_to_a_device():
    agent = _agent()
    assert agent.agent_id == "agent_A"
    assert agent.device_id == "device_A"


def test_agent_answer_delegates_to_llm():
    agent = _agent()
    response = agent.answer("问题")
    assert response.ok is True
    assert response.text == "42"
    assert agent.llm.call_count == 1


def test_agent_gets_neutral_calibration_profile_by_default():
    agent = _agent()
    assert isinstance(agent.profile, CalibrationProfile)
    assert agent.profile.agent_id == "agent_A"
    assert agent.profile.history_size == 0
    assert agent.profile.is_cold_start is True


def test_agent_keeps_explicit_calibration_profile():
    profile = CalibrationProfile(agent_id="agent_A", history_size=9, success_rate=0.9)
    agent = _agent(profile=profile)
    assert agent.profile is profile


def test_propose_bid_is_deterministic_for_same_inputs():
    agent = _agent()
    assert agent.propose_bid("task-1", seed=1) == agent.propose_bid("task-1", seed=1)


def test_propose_bid_varies_across_tasks():
    agent = _agent()
    assert agent.propose_bid("task-1", seed=1) != agent.propose_bid("task-2", seed=1)


def test_propose_bid_stays_within_range():
    agent = _agent(capability=0.9)
    for index in range(25):
        bid = agent.propose_bid(f"task-{index}", seed=index)
        assert 0.0 <= bid.bid <= 1.0
        assert 0.0 <= bid.confidence <= 1.0
        assert bid.estimated_cost >= 0.0
        assert bid.agent_id == "agent_A"


def test_agents_with_different_capability_bid_differently():
    strong = _agent(agent_id="agent_strong", capability=0.95)
    weak = _agent(agent_id="agent_weak", capability=0.4)
    assert strong.propose_bid("task-1").bid > weak.propose_bid("task-1").bid


def test_agent_rejects_invalid_capability():
    with pytest.raises(ValueError):
        _agent(capability=1.5)


def test_agent_rejects_empty_identifiers():
    with pytest.raises(ValueError):
        _agent(agent_id="")
    with pytest.raises(ValueError):
        _agent(device_id="")
