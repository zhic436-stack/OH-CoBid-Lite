"""Bid：Agent 对当前任务的能力自评。

对应方案第五节。每个 Agent 给出 4 个字段：能力 bid、置信度 confidence、
预计成本 estimated_cost 与理由 reason。综合评分抽象为：

    Score_i = alpha * B_i + beta * C_i - gamma * Cost_i

**权重节奏（方案要求）**：W2 探索、W3 冻结、W4 不可修改。因此本模块只提供
数据结构与公式，默认权重是占位值，最终权重必须由实验配置冻结，
不允许"为了让某组结果好看"而临时调整。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class MalformedBid(ValueError):
    """Bid 字段非法（对应方案中的 F1 Schema Error）。"""


def clip(value: float, lower: float, upper: float) -> float:
    """把数值截断到 [lower, upper]。"""
    if lower > upper:
        raise ValueError(f"区间非法: lower={lower} > upper={upper}")
    return max(lower, min(upper, value))


@dataclass(frozen=True)
class Bid:
    """一次竞价。"""

    agent_id: str
    bid: float
    confidence: float
    estimated_cost: float = 1.0
    reason: str = ""

    def __post_init__(self) -> None:
        for name, value in (("bid", self.bid), ("confidence", self.confidence)):
            if not 0.0 <= value <= 1.0:
                raise MalformedBid(f"{name} 必须位于 [0, 1]，实际为 {value}")
        if self.estimated_cost < 0:
            raise MalformedBid(f"estimated_cost 不能为负，实际为 {self.estimated_cost}")

    def to_payload(self, *, include_reason: bool = False) -> dict[str, Any]:
        """序列化为消息 payload。

        ``reason`` 默认**不参与传输**：它只是本地的自然语言解释，长度却是结构化
        字段的数倍。通信成本是本项目的核心指标，不该被解释性文本主导。
        """
        payload: dict[str, Any] = {
            "agent_id": self.agent_id,
            "bid": self.bid,
            "confidence": self.confidence,
            "estimated_cost": self.estimated_cost,
        }
        if include_reason:
            payload["reason"] = self.reason
        return payload

    @classmethod
    def from_payload(cls, payload: Any) -> "Bid":
        """从消息 payload 还原 Bid；字段缺失或类型错误抛 :class:`MalformedBid`。"""
        if not isinstance(payload, dict):
            raise MalformedBid("Bid payload 必须是 JSON 对象")
        missing = [
            name for name in ("agent_id", "bid", "confidence") if name not in payload
        ]
        if missing:
            raise MalformedBid(f"Bid 缺少字段: {missing}")
        try:
            return cls(
                agent_id=str(payload["agent_id"]),
                bid=float(payload["bid"]),
                confidence=float(payload["confidence"]),
                estimated_cost=float(payload.get("estimated_cost", 1.0)),
                reason=str(payload.get("reason", "")),
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, MalformedBid):
                raise
            raise MalformedBid(f"Bid 字段类型错误: {exc}") from exc


@dataclass(frozen=True)
class BidWeights:
    """评分权重（占位默认值；正式实验必须由配置冻结）。"""

    alpha: float = 1.0
    beta: float = 1.0
    gamma: float = 0.3

    def score(self, bid: Bid, *, calibrated_bid: float | None = None) -> float:
        """计算综合分；``calibrated_bid`` 给定时用它替换原始 bid。"""
        effective_bid = bid.bid if calibrated_bid is None else calibrated_bid
        return (
            self.alpha * effective_bid
            + self.beta * bid.confidence
            - self.gamma * bid.estimated_cost
        )
