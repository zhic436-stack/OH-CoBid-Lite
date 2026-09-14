"""校准死锁的回归测试。

**这不是假设出来的问题，是真实模型实验中观测到的**：

    agent_A: history=28, mean_bid=0.943   → 每次都被选中
    agent_B: history=1,  mean_bid=0.611   → 60/60 次一次没上过场

两把锁互相咬合：

① **校准门槛**：`history >= min_history(5)` 才做校准。B 只有 1 → **完全不校准**；
② **探索门槛**：默认策略只探索 `history == 0` 的 Agent。B 有 1 → **也不被探索选中**。

于是 B 被永久锁死：不被选中 → 没有新历史 → 永远够不到门槛。
而**一次热身就足以触发**（热身会给每个 Agent 留下 1 次历史）。

这些测试把两把锁分别钉住，防止将来"顺手改个默认值"又把死锁放回来。
"""

from __future__ import annotations

import pytest

from ohcobid.agents.calibration import CalibrationProfile
from ohcobid.protocol import ExplorationPolicy, exploration_candidate

MIN_HISTORY = 5
#: 足够多的 task_id，确保其中必然存在"命中探索周期"的那些
MANY_TASK_IDS = [f"task_{index:04d}" for index in range(400)]


def _deadlock_profiles() -> dict[str, CalibrationProfile]:
    """复刻真实实验里的档案形状：一个垄断者 + 一个被热身刷出 1 次历史的 Agent。"""
    dominant = CalibrationProfile("agent_A")
    dominant.history_size = 28
    dominant.success_rate = 0.964
    dominant.mean_bid = 0.943

    locked = CalibrationProfile("agent_B")
    locked.history_size = 1          # 热身留下的唯一一次
    locked.success_rate = 1.0
    locked.mean_bid = 0.611
    return {"agent_A": dominant, "agent_B": locked}


# --------------------------------------------------------------- 锁 ①：校准门槛
def test_cold_start_agent_is_not_calibrated():
    """历史不足 min_history 的 Agent 一点校准都不做——这是死锁的第一环。"""
    profile = CalibrationProfile("agent_B")
    profile.observe(0.6, succeeded=True)  # 热身留下的唯一一次观察

    assert profile.history_size == 1
    assert profile.is_cold_start is True
    # 原样返回：它明明"全成功"，本该被上调，却被门槛挡住
    assert profile.calibrate(0.6) == pytest.approx(0.6)


def test_calibration_kicks_in_after_enough_history():
    """补足历史后校准才生效——说明 B 缺的不是"能力证据"，而是"上场机会"。"""
    profile = CalibrationProfile("agent_B")
    for _ in range(MIN_HISTORY):
        profile.observe(0.6, succeeded=True)

    assert profile.is_cold_start is False
    assert profile.calibrate(0.6) > 0.6  # 全成功 → 上调，这才轮到它被考虑


# --------------------------------------------------------------- 锁 ②：探索门槛
def test_default_policy_cannot_see_the_locked_agent():
    """**默认策略对"只有一次历史"的 Agent 是完全盲的。**

    这是死锁的第二环，也是修复必须动的那一处：
    A 有 28 次历史、B 有 1 次，谁都不是"恰好零历史"，于是探索配额一个都选不出来。
    """
    profiles = _deadlock_profiles()
    scores = {"agent_A": 0.964, "agent_B": 0.611}
    policy = ExplorationPolicy(zero_history_only=True)

    picked = {
        exploration_candidate(task_id, scores, profiles, policy)
        for task_id in MANY_TASK_IDS
    }
    assert picked == {None}, "默认策略下谁都不是零历史，探索配额无对象可选"


def test_explore_cold_start_reaches_the_locked_agent():
    """`zero_history_only=False` 后，探索必须能覆盖 cold start 的 B。

    这是修复的核心断言：**给被锁死的 Agent 一条上场路径**。
    注意 A（28 次历史）不算 cold start，所以它不该被探索选中。
    """
    profiles = _deadlock_profiles()
    scores = {"agent_A": 0.964, "agent_B": 0.611}
    policy = ExplorationPolicy(zero_history_only=False)

    picked = {
        exploration_candidate(task_id, scores, profiles, policy)
        for task_id in MANY_TASK_IDS
    }
    assert "agent_B" in picked, "修复后 B 必须能获得上场机会"
    # 去掉 None：并非每个 task_id 都命中探索周期，未命中的正确返回值就是 None
    assert picked - {None} == {"agent_B"}, "有充足历史的 A 不应占用探索名额"


def test_exploration_still_respects_the_period():
    """修复不能把探索变成"每轮都探索"——周期必须仍然生效。"""
    profiles = _deadlock_profiles()
    scores = {"agent_A": 0.964, "agent_B": 0.611}
    policy = ExplorationPolicy(zero_history_only=False, explore_every=5)

    hits = sum(
        1
        for task_id in MANY_TASK_IDS
        if exploration_candidate(task_id, scores, profiles, policy) is not None
    )
    assert 0 < hits < len(MANY_TASK_IDS) / 2, "探索应当稀疏，而不是每轮都触发"


def test_disabled_policy_never_explores():
    profiles = _deadlock_profiles()
    scores = {"agent_A": 0.964, "agent_B": 0.611}
    policy = ExplorationPolicy(enabled=False, zero_history_only=False)

    assert all(
        exploration_candidate(task_id, scores, profiles, policy) is None
        for task_id in MANY_TASK_IDS
    )
