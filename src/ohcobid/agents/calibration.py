"""Bid Calibration：用历史表现修正 Agent 的自评能力。

对应方案第六、七节。LLM 说"我有 0.9 的把握"并不意味着它真有 90% 的正确率，
因此维护每个 Agent 的历史表现，并对原始 bid 做归一化修正：

    CalibratedBid = clip(RawBid * (SuccessRate + eps) / (MeanBid + eps), L, U)

**Cold start**：历史任务数 < ``min_history`` 时不做强校准，直接使用原始 bid
（neutral prior）。

**防止校准污染实验**（方案第七节）：正式主实验采用 task-isolated profile，
每个任务开始时把校准状态重置到统一初值，避免任务之间通过"学习"产生依赖。
Adaptive Calibration 只作为扩展实验，不污染主实验。
"""

from __future__ import annotations

from dataclasses import dataclass

from .bid import clip


@dataclass
class CalibrationProfile:
    """单个 Agent 的校准档案。"""

    agent_id: str
    success_rate: float = 0.5
    mean_bid: float = 0.5
    history_size: int = 0
    min_history: int = 5
    epsilon: float = 1e-6
    lower: float = 0.0
    upper: float = 1.0

    @property
    def is_cold_start(self) -> bool:
        """历史不足，不做强校准。"""
        return self.history_size < self.min_history

    def calibrate(self, raw_bid: float) -> float:
        """把原始 bid 校准为修正后的 bid。"""
        if self.is_cold_start:
            return clip(raw_bid, self.lower, self.upper)
        ratio = (self.success_rate + self.epsilon) / (self.mean_bid + self.epsilon)
        return clip(raw_bid * ratio, self.lower, self.upper)

    def observe(self, raw_bid: float, succeeded: bool) -> None:
        """记录一次真实结果，更新历史均值与成功率。"""
        count = self.history_size
        outcome = 1.0 if succeeded else 0.0
        self.mean_bid = (self.mean_bid * count + raw_bid) / (count + 1)
        self.success_rate = (self.success_rate * count + outcome) / (count + 1)
        self.history_size = count + 1

    def reset(self) -> None:
        """回到统一初始状态（task-isolated profile）。"""
        self.success_rate = 0.5
        self.mean_bid = 0.5
        self.history_size = 0

    @classmethod
    def neutral(cls, agent_id: str, **kwargs: object) -> "CalibrationProfile":
        """构造一个"无历史"的档案。"""
        return cls(agent_id=agent_id, **kwargs)  # type: ignore[arg-type]
