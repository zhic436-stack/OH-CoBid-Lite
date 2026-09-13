"""任务分配：把校准后的竞价变成"由谁负责"的确定性决策。

对应方案第四节。分配是 **rule-based** 的，不做额外一轮协商：
所有 Agent 的 bid 经过校准后按同一公式打分，取最高者；分数相同时按
``agent_id`` 字典序稳定排序，保证**完全可复现**。

**为什么还必须加探索配额**（2026-09-13，来自真实模型实验的发现）

纯按分数选会形成死锁：

    自评低 → 不被选中 → 没有历史 → 校准无从提升它 → 自评继续低

真实模型实验里，agent_B 在 **30 次机会中一次都没被选中**（history 恒为 0），
G3 实质退化成"几乎总是选 agent_A"。这不是实现 bug，是机制缺口。

因此加入一个**确定性的**探索配额：每 N 个任务，若存在"尚无历史"的 Agent，
就给它一次机会。探索同样必须可重放——选择由 ``task_id`` 派生，
**不使用随机数**，否则日志就失去复现价值。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Mapping, Sequence

from ..agents.bid import Bid, BidWeights
from ..agents.calibration import CalibrationProfile


@dataclass(frozen=True)
class ExplorationPolicy:
    """探索配额策略。"""

    enabled: bool = True
    #: 每多少个任务给一次探索机会
    explore_every: int = 5
    #: ``True`` 只探索"完全没有历史"的 Agent；``False`` 则包含所有 cold start 的
    zero_history_only: bool = True

    def __post_init__(self) -> None:
        if self.explore_every < 1:
            raise ValueError("explore_every 至少为 1")


def stable_index(text: str) -> int:
    """由文本派生稳定整数（跨进程一致，不受 PYTHONHASHSEED 影响）。"""
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16)


@dataclass(frozen=True)
class AllocationResult:
    """一次任务分配的结果。"""

    task_id: str
    selected_agent: str | None
    scores: dict[str, float] = field(default_factory=dict)
    calibrated_bids: dict[str, float] = field(default_factory=dict)
    reason: str = ""
    #: 本次是否由探索配额决定（便于统计探索占比）
    explored: bool = False

    def to_payload(self) -> dict:
        return {
            "task_id": self.task_id,
            "selected_agent": self.selected_agent,
            "scores": self.scores,
            "calibrated_bids": self.calibrated_bids,
            "reason": self.reason,
            "explored": self.explored,
        }


def exploration_candidate(
    task_id: str,
    scores: Mapping[str, float],
    profiles: Mapping[str, CalibrationProfile],
    policy: ExplorationPolicy | None,
) -> str | None:
    """判断本轮是否该探索，返回被探索的 agent_id（或 ``None``）。"""
    if policy is None or not policy.enabled or not scores:
        return None

    index = stable_index(task_id)
    if index % policy.explore_every != 0:
        return None

    candidates: list[str] = []
    for agent_id in sorted(scores):
        profile = profiles.get(agent_id)
        if profile is None:
            continue
        if policy.zero_history_only:
            if profile.history_size == 0:
                candidates.append(agent_id)
        elif profile.is_cold_start:
            candidates.append(agent_id)

    if not candidates:
        return None
    return candidates[index % len(candidates)]


def allocate(
    task_id: str,
    bids: Sequence[Bid],
    profiles: Mapping[str, CalibrationProfile] | None = None,
    weights: BidWeights | None = None,
    exploration: ExplorationPolicy | None = None,
) -> AllocationResult:
    """选出负责该任务的 Agent。

    :param bids: 各 Agent 的竞价（可含重复 agent_id，后者按顺序覆盖）
    :param profiles: agent_id -> 校准档案；缺失时视为无历史（不校准）
    :param weights: 评分权重；None 使用占位默认值
    :param exploration: 探索配额；``None`` 表示不做探索（纯按分数分配）
    """
    weights = weights or BidWeights()
    profiles = profiles or {}

    calibrated: dict[str, float] = {}
    scores: dict[str, float] = {}

    for bid in bids:
        profile = profiles.get(bid.agent_id)
        calibrated_bid = profile.calibrate(bid.bid) if profile is not None else bid.bid
        calibrated[bid.agent_id] = calibrated_bid
        scores[bid.agent_id] = weights.score(bid, calibrated_bid=calibrated_bid)

    if not scores:
        return AllocationResult(
            task_id=task_id,
            selected_agent=None,
            scores={},
            calibrated_bids={},
            reason="没有收到任何竞价",
        )

    # 先按分数降序，再按 agent_id 升序做稳定 tie-break
    selected = min(scores.items(), key=lambda item: (-item[1], item[0]))[0]
    reason = f"规则化分配：{selected} 综合分最高（{scores[selected]:.4f}）"
    explored = False

    candidate = exploration_candidate(task_id, scores, profiles, exploration)
    if candidate is not None:
        selected = candidate
        explored = True
        reason = f"探索配额：{candidate} 尚无历史表现，本轮给它一次机会"

    return AllocationResult(
        task_id=task_id,
        selected_agent=selected,
        scores=scores,
        calibrated_bids=calibrated,
        reason=reason,
        explored=explored,
    )
