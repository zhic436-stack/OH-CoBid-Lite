"""对照方法测试：G0 / G1 / G3 与两个消融变体。

最关键的三条断言：

1. G3 的协作消息**真的经过传输层**（否则通信成本指标是假的）；
2. 校准会改变 G3 选中的 Agent（否则 Calibration 没有实证价值）；
3. Cross-check 能对答错的结果给出 OBJECTION（否则校验机制只是装饰）。
"""

from __future__ import annotations

import contextlib

import pytest

from ohcobid.agents import Agent, BidWeights, CalibrationProfile
from ohcobid.baselines import (
    FULL,
    NO_CALIBRATION,
    NO_CROSS_CHECK,
    CoBidMethod,
    IndependentMultiAgentMethod,
    SingleAgentMethod,
    cobid_variants,
    majority_vote,
)
from ohcobid.evaluation import build_answer_bank
from ohcobid.llm import ScriptedMockLLM
from ohcobid.protocol import CheckStatus
from ohcobid.tasks import build_dataset
from ohcobid.transport import LoopbackNetwork

TASKS = build_dataset()
BANK = build_answer_bank(TASKS)
ZERO_COST_WEIGHTS = BidWeights(alpha=1.0, beta=1.0, gamma=0.0)


def make_agent(agent_id: str, *, capability: float = 0.8, skill: float = 1.0, profile=None) -> Agent:
    return Agent(
        agent_id=agent_id,
        device_id=f"device_{agent_id}",
        llm=ScriptedMockLLM(answers=BANK, skill=skill, seed=1),
        capability=capability,
        profile=profile,
    )


@contextlib.contextmanager
def network(agents):
    """给一组 Agent 建立 loopback 网络（等价于同一局域网内的多台设备）。"""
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


def run_cobid(method: CoBidMethod, agents, task, *, seed: int = 1):
    """在新建的 loopback 网络上执行一次 OH-CoBid。

    返回 ``(结果, 各节点通信统计快照)``——统计在此处快照，
    避免后续操作影响读数。
    """
    with network(agents) as transports:
        result = method.run(task, agents, seed=seed, transports=transports)
        stats = {name: transport.stats() for name, transport in transports.items()}
    return result, stats


def _sent_total(stats) -> int:
    return sum(snapshot.messages_sent for snapshot in stats.values())


# --------------------------------------------------------------------- G0
def test_g0_returns_the_agent_own_answer():
    agent = make_agent("agent_A")
    result = SingleAgentMethod().run(TASKS[0], [agent], seed=1)

    assert result.method == "G0_single"
    assert result.selected_agent == "agent_A"
    assert result.answer_text != ""
    assert agent.llm.call_count == 1
    assert result.error is None


def test_g0_requires_at_least_one_agent():
    with pytest.raises(ValueError):
        SingleAgentMethod().run(TASKS[0], [], seed=1)


# --------------------------------------------------------------------- G1
def test_majority_vote_picks_most_common_answer():
    assert majority_vote(["3", "3", "5"]) == "3"


def test_majority_vote_tie_break_is_deterministic():
    assert majority_vote(["b", "a"]) == "a"
    assert majority_vote(["a", "b"]) == "a"


def test_majority_vote_on_empty_input():
    assert majority_vote([]) == ""


def test_g1_queries_every_agent_and_has_no_selected_agent():
    agents = [make_agent(name) for name in ("agent_A", "agent_B", "agent_C")]
    result = IndependentMultiAgentMethod().run(TASKS[0], agents, seed=1)

    assert result.method == "G1_independent"
    assert result.selected_agent is None
    assert all(agent.llm.call_count == 1 for agent in agents)


# --------------------------------------------------------------------- G3 结构
def test_g3_requires_transports():
    agent = make_agent("agent_A")
    with pytest.raises(ValueError):
        CoBidMethod().run(TASKS[0], [agent], seed=1)


def test_g3_requires_at_least_one_agent():
    with pytest.raises(ValueError):
        CoBidMethod().run(TASKS[0], [], seed=1, transports={})


def test_g3_collaboration_messages_travel_through_transport():
    agents = [make_agent(name) for name in ("agent_A", "agent_B", "agent_C")]
    result, stats = run_cobid(CoBidMethod(weights=ZERO_COST_WEIGHTS), agents, TASKS[0])

    assert _sent_total(stats) > 0, "G3 的协作消息必须经过传输层，否则通信成本指标不成立"
    assert result.selected_agent in {"agent_A", "agent_B", "agent_C"}
    assert result.decision in {"lock", "lock_disputed"}


def test_g3_never_runs_more_than_one_round():
    """Lite 的定义性约束：不管结果好坏，轮数都是固定的。"""
    agents = [make_agent(name) for name in ("agent_A", "agent_B", "agent_C")]
    result, _ = run_cobid(CoBidMethod(weights=ZERO_COST_WEIGHTS), agents, TASKS[0])

    bid_lines = [line for line in result.trace if line.startswith("Bid ")]
    allocation_lines = [line for line in result.trace if line.startswith("Allocation ->")]
    lock_lines = [line for line in result.trace if line.startswith("Lock ->")]
    assert len(bid_lines) == len(agents)  # 每个 Agent 恰好竞价一次
    assert len(allocation_lines) == 1
    assert len(lock_lines) == 1


def test_g3_result_is_deterministic_across_runs():
    agents = [make_agent(name) for name in ("agent_A", "agent_B", "agent_C")]
    first, _ = run_cobid(CoBidMethod(weights=ZERO_COST_WEIGHTS), agents, TASKS[0])
    second, _ = run_cobid(CoBidMethod(weights=ZERO_COST_WEIGHTS), agents, TASKS[0])

    assert first.selected_agent == second.selected_agent
    assert first.answer_text == second.answer_text
    assert first.decision == second.decision


# --------------------------------------------------------------------- 消融
def test_calibration_changes_selection_and_its_ablation_reverts_it():
    overconfident = CalibrationProfile(
        agent_id="agent_A", success_rate=0.2, mean_bid=0.9, history_size=10
    )
    reliable = CalibrationProfile(
        agent_id="agent_B", success_rate=0.9, mean_bid=0.7, history_size=10
    )
    agents = [
        make_agent("agent_A", capability=0.9, profile=overconfident),
        make_agent("agent_B", capability=0.7, profile=reliable),
    ]

    full, _ = run_cobid(CoBidMethod(weights=ZERO_COST_WEIGHTS), agents, TASKS[0])
    without, _ = run_cobid(
        CoBidMethod(name=NO_CALIBRATION, use_calibration=False, weights=ZERO_COST_WEIGHTS),
        agents,
        TASKS[0],
    )

    assert full.selected_agent == "agent_B"      # 校准后，历史可靠的 Agent 胜出
    assert without.selected_agent == "agent_A"   # 不校准时，原始自评高者胜出


def test_cross_check_ablation_sends_fewer_messages_and_locks_plainly():
    agents = [make_agent(name) for name in ("agent_A", "agent_B", "agent_C")]

    _, full_stats = run_cobid(CoBidMethod(weights=ZERO_COST_WEIGHTS), agents, TASKS[0])
    ablated, ablated_stats = run_cobid(
        CoBidMethod(name=NO_CROSS_CHECK, use_cross_check=False, weights=ZERO_COST_WEIGHTS),
        agents,
        TASKS[0],
    )

    assert _sent_total(ablated_stats) < _sent_total(full_stats), "去掉 Cross-check 应减少通信量"
    assert ablated.statuses == {}
    assert ablated.decision == "lock"


def test_cobid_variants_returns_full_and_two_ablations():
    names = [variant.name for variant in cobid_variants()]
    assert names == [FULL, NO_CROSS_CHECK, NO_CALIBRATION]


# --------------------------------------------------------------------- 校验有效性
def test_cross_check_flags_a_wrong_answer():
    """能力最强但答错的 Agent 胜出后，必须被其他 Agent 标为异议。"""
    agents = [
        make_agent("agent_A", capability=0.95, skill=0.0),  # 总是答错
        make_agent("agent_B", capability=0.3, skill=1.0),
    ]

    result, _ = run_cobid(CoBidMethod(weights=ZERO_COST_WEIGHTS), agents, TASKS[0])

    assert result.selected_agent == "agent_A"
    assert result.statuses.get("agent_B") == CheckStatus.OBJECTION
    assert result.decision == "lock_disputed"


def test_cross_check_passes_when_answer_is_correct():
    agents = [
        make_agent("agent_A", capability=0.95, skill=1.0),
        make_agent("agent_B", capability=0.3, skill=1.0),
    ]

    result, _ = run_cobid(CoBidMethod(weights=ZERO_COST_WEIGHTS), agents, TASKS[0])

    assert result.statuses.get("agent_B") == CheckStatus.PASS
    assert result.decision == "lock"
