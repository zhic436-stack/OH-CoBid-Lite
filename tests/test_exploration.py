"""探索配额测试。

背景（WORKLOG 第 14 次会话）：真实模型实验里 agent_B 在 **30 次机会中一次都没被选中**。
分配完全依赖自评 Bid，于是形成死锁：

    自评低 → 不被选中 → 没有历史 → 校准无从提升它 → 自评继续低

探索配额用来打破它。但探索**必须保持确定性**——选择由 ``task_id`` 派生而不是随机数，
否则日志就失去复现价值。
"""

from __future__ import annotations

import pytest

from ohcobid.agents import Bid, CalibrationProfile
from ohcobid.baselines import CoBidMethod
from ohcobid.protocol import ExplorationPolicy, allocate, exploration_candidate
from ohcobid.protocol.allocator import stable_index


def _bid(agent_id: str, value: float) -> Bid:
    return Bid(agent_id=agent_id, bid=value, confidence=value, estimated_cost=1.0)


def _profile(agent_id: str, history: int) -> CalibrationProfile:
    return CalibrationProfile(
        agent_id=agent_id, history_size=history, success_rate=0.5, mean_bid=0.5
    )


def _probe(explore_every: int, *, should_trigger: bool) -> str:
    """确定性地找一个触发 / 不触发探索的 task_id。

    不靠运气——否则测试会因为换一个 task_id 就悄悄失效。
    """
    for index in range(1000):
        candidate = f"probe_{index:03d}"
        hits = stable_index(candidate) % explore_every == 0
        if hits == should_trigger:
            return candidate
    raise AssertionError("没找到符合要求的 task_id")


# --------------------------------------------------------------------- 派生函数
def test_stable_index_is_deterministic():
    assert stable_index("math_001") == stable_index("math_001")
    assert stable_index("math_001") != stable_index("math_002")


# --------------------------------------------------------------------- 触发条件
def test_exploration_skipped_when_policy_disabled():
    task_id = _probe(5, should_trigger=True)
    scores = {"agent_A": 0.9, "agent_B": 0.5}
    profiles = {"agent_A": _profile("agent_A", 10), "agent_B": _profile("agent_B", 0)}
    assert (
        exploration_candidate(task_id, scores, profiles, ExplorationPolicy(enabled=False))
        is None
    )


def test_exploration_skipped_on_quiet_task():
    task_id = _probe(5, should_trigger=False)
    scores = {"agent_A": 0.9, "agent_B": 0.5}
    profiles = {"agent_A": _profile("agent_A", 10), "agent_B": _profile("agent_B", 0)}
    assert exploration_candidate(task_id, scores, profiles, ExplorationPolicy()) is None


def test_exploration_picks_agent_without_history():
    task_id = _probe(5, should_trigger=True)
    scores = {"agent_A": 0.9, "agent_B": 0.5}
    profiles = {"agent_A": _profile("agent_A", 10), "agent_B": _profile("agent_B", 0)}
    assert exploration_candidate(task_id, scores, profiles, ExplorationPolicy()) == "agent_B"


def test_exploration_returns_none_when_everyone_has_history():
    task_id = _probe(5, should_trigger=True)
    scores = {"agent_A": 0.9, "agent_B": 0.5}
    profiles = {"agent_A": _profile("agent_A", 10), "agent_B": _profile("agent_B", 7)}
    assert exploration_candidate(task_id, scores, profiles, ExplorationPolicy()) is None


def test_exploration_ignores_agents_without_profiles():
    task_id = _probe(5, should_trigger=True)
    scores = {"agent_A": 0.9, "agent_B": 0.5}
    profiles = {"agent_A": _profile("agent_A", 10)}  # agent_B 没有档案
    assert exploration_candidate(task_id, scores, profiles, ExplorationPolicy()) is None


def test_exploration_is_deterministic():
    task_id = _probe(5, should_trigger=True)
    scores = {"agent_A": 0.9, "agent_B": 0.5, "agent_C": 0.3}
    profiles = {
        "agent_A": _profile("agent_A", 10),
        "agent_B": _profile("agent_B", 0),
        "agent_C": _profile("agent_C", 0),
    }
    first = exploration_candidate(task_id, scores, profiles, ExplorationPolicy())
    second = exploration_candidate(task_id, scores, profiles, ExplorationPolicy())
    assert first == second
    assert first in {"agent_B", "agent_C"}


def test_policy_rejects_invalid_interval():
    with pytest.raises(ValueError):
        ExplorationPolicy(explore_every=0)


# --------------------------------------------------------------------- 与 allocate 的配合
def test_allocate_without_policy_keeps_pure_score_selection():
    task_id = _probe(5, should_trigger=True)
    bids = [_bid("agent_A", 0.9), _bid("agent_B", 0.4)]
    profiles = {"agent_A": _profile("agent_A", 10), "agent_B": _profile("agent_B", 0)}

    result = allocate(task_id, bids, profiles=profiles)  # 不传 exploration
    assert result.selected_agent == "agent_A"
    assert result.explored is False


def test_allocate_with_policy_overrides_selection():
    task_id = _probe(5, should_trigger=True)
    bids = [_bid("agent_A", 0.9), _bid("agent_B", 0.4)]
    profiles = {"agent_A": _profile("agent_A", 10), "agent_B": _profile("agent_B", 0)}

    result = allocate(task_id, bids, profiles=profiles, exploration=ExplorationPolicy())
    assert result.selected_agent == "agent_B"
    assert result.explored is True
    assert "探索配额" in result.reason
    # 分数仍然如实记录，便于事后审计"本来会选谁"
    assert result.scores["agent_A"] > result.scores["agent_B"]


# --------------------------------------------------------------------- G3 接线
def test_cobid_method_enables_exploration_by_default():
    assert CoBidMethod().exploration.enabled is True


def test_cobid_method_can_disable_exploration():
    method = CoBidMethod(exploration=ExplorationPolicy(enabled=False))
    assert method.exploration.enabled is False
