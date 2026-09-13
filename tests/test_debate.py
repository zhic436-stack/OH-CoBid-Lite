"""G2 Debate 测试：多轮结构、成本可预测、轮数固定。

最关键的两条：

1. **LLM 调用数必须等于 `Agent 数 × (1 + rounds)`**——Debate 的成本必须可预测，
   否则它作为对照组的成本数字不可信；
2. **Debate 的提示词以原任务开头**，离线 mock 因此仍能取到答案。
   若这条不成立，G2 会退化成"全员 fallback"，质量指标就毫无意义。
"""

from __future__ import annotations

import contextlib

import pytest

from ohcobid.agents import Agent
from ohcobid.baselines import DebateMethod, IndependentMultiAgentMethod
from ohcobid.evaluation import build_answer_bank
from ohcobid.llm import ScriptedMockLLM
from ohcobid.tasks import build_dataset
from ohcobid.transport import LoopbackNetwork

TASKS = build_dataset()
BANK = build_answer_bank(TASKS)
AGENT_IDS = ("agent_A", "agent_B", "agent_C")


def make_agent(agent_id: str, *, capability: float = 0.8, skill: float = 1.0) -> Agent:
    return Agent(
        agent_id=agent_id,
        device_id=f"device_{agent_id}",
        llm=ScriptedMockLLM(answers=BANK, skill=skill, seed=1),
        capability=capability,
    )


def make_agents() -> list[Agent]:
    return [make_agent(name) for name in AGENT_IDS]


@contextlib.contextmanager
def network(agents):
    loopback = LoopbackNetwork(seed=1234)
    transports = {
        agent.agent_id: loopback.node(agent.agent_id, ack_timeout=1.0, max_retries=2)
        for agent in agents
    }
    for transport in transports.values():
        transport.start()
    try:
        yield transports
    finally:
        for transport in transports.values():
            transport.stop()


def run_debate(method: DebateMethod, agents, task, *, seed: int = 1):
    with network(agents) as transports:
        result = method.run(task, agents, seed=seed, transports=transports)
        stats = {name: transport.stats() for name, transport in transports.items()}
    return result, stats


def _sent_total(stats) -> int:
    return sum(snapshot.messages_sent for snapshot in stats.values())


# --------------------------------------------------------------------- 输入校验
def test_debate_requires_transports():
    with pytest.raises(ValueError):
        DebateMethod().run(TASKS[0], [make_agent("agent_A")], seed=1)


def test_debate_requires_at_least_one_agent():
    with pytest.raises(ValueError):
        DebateMethod().run(TASKS[0], [], seed=1, transports={})


def test_debate_rejects_negative_rounds():
    with pytest.raises(ValueError):
        DebateMethod(rounds=-1)


# --------------------------------------------------------------------- 结构与成本
def test_debate_produces_an_answer():
    result, _ = run_debate(DebateMethod(), make_agents(), TASKS[0])
    assert result.method == "G2_debate"
    assert result.answer_text != ""
    assert result.selected_agent is None


def test_debate_llm_calls_match_formula():
    """成本必须可预测：调用数 = Agent 数 × (1 + rounds)。"""
    for rounds in (0, 1, 2):
        agents = make_agents()
        run_debate(DebateMethod(rounds=rounds), agents, TASKS[0])
        expected = len(agents) * (1 + rounds)
        assert sum(agent.llm.call_count for agent in agents) == expected


def test_debate_messages_travel_through_transport():
    _, stats = run_debate(DebateMethod(), make_agents(), TASKS[0])
    assert _sent_total(stats) > 0, "Debate 的答案交换必须经过传输层"


def test_more_rounds_cost_more_communication():
    _, one_round = run_debate(DebateMethod(rounds=1), make_agents(), TASKS[0])
    _, two_rounds = run_debate(DebateMethod(rounds=2), make_agents(), TASKS[0])
    assert _sent_total(two_rounds) > _sent_total(one_round)


def test_zero_round_debate_matches_independent_call_count():
    """rounds=0 时只各自作答一次，调用数应与 G1 相同。"""
    debate_agents = make_agents()
    run_debate(DebateMethod(rounds=0), debate_agents, TASKS[0])
    assert sum(agent.llm.call_count for agent in debate_agents) == len(debate_agents)

    independent_agents = make_agents()
    IndependentMultiAgentMethod().run(TASKS[0], independent_agents, seed=1)
    assert sum(agent.llm.call_count for agent in independent_agents) == len(
        independent_agents
    )


def test_debate_is_deterministic():
    first, _ = run_debate(DebateMethod(), make_agents(), TASKS[0])
    second, _ = run_debate(DebateMethod(), make_agents(), TASKS[0])
    assert first.answer_text == second.answer_text


# --------------------------------------------------------------------- mock 兼容性
def test_debate_prompt_keeps_task_prefix_so_mock_can_answer():
    agent = make_agent("agent_A")
    assert agent.llm.knows(TASKS[0].prompt) is True

    debate_prompt = DebateMethod._debate_prompt(TASKS[0].prompt, {"agent_B": "某个答案"})
    assert debate_prompt.startswith(TASKS[0].prompt)
    assert agent.llm.knows(debate_prompt) is True, (
        "Debate 的修正提示词必须仍能被 mock 识别，否则 G2 会全员 fallback"
    )


def test_debate_prompt_without_peers_is_unchanged():
    assert DebateMethod._debate_prompt(TASKS[0].prompt, {}) == TASKS[0].prompt
