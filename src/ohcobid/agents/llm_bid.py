"""Bid 由模型生成的 Agent 变体：量出"Bid 也走 LLM"时的真实成本。

**为什么需要这个变体**（来自 WORKLOG 第 14/19 次会话的诚实交代）

G3 当前的 AI 成本优势（1 次调用，对比 G1 的 3 次）建立在
**"Bid 阶段不调用 LLM"**这一前提上——Bid 是由程序按 `capability` 生成的。
而方案第十九节的预算假设写的是 `G3 = 5 calls / task`，隐含 Bid 也要调模型。

评委一定会问："**如果 Bid 也要调模型，你的成本优势还剩多少？**"
这个变体就是为了正面回答它——把结论从"有前提的优势"升级为"**两种口径都量过**"。

**模型给的是原始维度，不是 Bid 本身**

模型只输出三个原始评估：``capability`` / ``confidence`` / ``cost``，
再由**系统**用与分配器**完全相同的权重**（:class:`BidWeights`）合成 Bid：

    Bid = alpha * capability + beta * confidence - gamma * cost

这样做的两个理由：

1. 让模型直接吐一个"bid=0.8"，看起来像是人为编好的数字；
   让它给出可解释的原始维度、由系统按公开公式合成，才是真实系统该有的样子，
   也经得起"这个 bid 怎么来的"这一问；
2. 自评的合成口径与后续**分配打分**的口径一致，避免"自评一套、打分另一套"。

其余设计约束：

- **确定性**：不引入随机源，配合 `temperature=0`；
- **解析失败必须回退**到程序 Bid 并留下痕迹，不能让一次格式错误毁掉整轮实验
  （对应 F1 Schema Error）；
- 解析出的数值做范围校验（clip 到 `[0, 1]`）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from .agent import Agent
from .bid import Bid, BidWeights, clip

BID_PROMPT = (
    "你是运行在设备 {device_id} 上的 Agent。请评估下面这项任务，"
    "只输出一个 JSON 对象，包含三个 0 到 1 之间的小数："
    '{{"capability": <你完成该任务的能力自评>, '
    '"confidence": <你对这个自评的置信度>, '
    '"cost": <预计消耗的相对成本>}}。'
    "不要输出任何其他内容。\n\n任务：{task}"
)


@dataclass
class LLMBidAgent(Agent):
    """把"能力自评"也交给模型的 Agent。

    每完成一个任务会比非 LLM 版多出**一次** LLM 调用（专门用于出价）。
    """

    #: 把三个原始维度合成 Bid 的权重。**与分配器使用同一套权重**，
    #: 保证"自评口径"与"打分口径"一致。
    weights: BidWeights = field(default_factory=BidWeights)
    #: 解析失败时回退到程序 Bid。默认开启——实验中途因格式问题全军覆没是不必要的损失
    fallback_on_parse_error: bool = True
    #: 统计：解析失败的次数（用于报告 F1 发生率）
    parse_failures: int = 0

    def propose_bid(
        self, task_id: str, *, seed: int = 0, task_prompt: str | None = None
    ) -> Bid:
        """让模型给出原始评估，再由系统合成 Bid；任何环节出问题都退回程序 Bid。"""
        if not task_prompt:
            # 看不到任务内容时，模型的自评没有依据，直接用程序 Bid
            return super().propose_bid(task_id, seed=seed)

        prompt = BID_PROMPT.format(device_id=self.device_id, task=task_prompt)
        response = self.llm.complete(prompt)
        if not response.ok:
            return self._fallback(task_id, seed=seed)

        parsed = self._parse(response.text)
        if parsed is None:
            if not self.fallback_on_parse_error:
                raise ValueError(
                    f"{self.agent_id} 的 Bid 输出无法解析: {response.text[:120]!r}"
                )
            self.parse_failures += 1
            return self._fallback(task_id, seed=seed)

        capability, confidence, cost = parsed
        composed = (
            self.weights.alpha * capability
            + self.weights.beta * confidence
            - self.weights.gamma * cost
        )
        return Bid(
            agent_id=self.agent_id,
            bid=round(clip(composed, 0.0, 1.0), 6),
            confidence=round(confidence, 6),
            estimated_cost=self.base_cost,
            reason=(
                f"{self.device_id} 上由模型给出的原始评估"
                f"（capability={capability:.2f}, confidence={confidence:.2f}, cost={cost:.2f}）"
            ),
        )

    def _fallback(self, task_id: str, *, seed: int) -> Bid:
        return super().propose_bid(task_id, seed=seed)

    @staticmethod
    def _parse(text: str) -> tuple[float, float, float] | None:
        """从模型输出里解析 ``(capability, confidence, cost)``；失败返回 ``None``。

        容错策略：允许模型在 JSON 前后夹带解释文字（只取第一个 ``{`` 到最后一个 ``}``），
        但字段缺失或不是数字就算失败——这属于 F1 Schema Error。
        """
        candidate = text.strip()
        start, end = candidate.find("{"), candidate.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(candidate[start : end + 1])
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        try:
            capability = float(data["capability"])
            confidence = float(data["confidence"])
            cost = float(data["cost"])
        except (KeyError, TypeError, ValueError):
            return None
        return (
            clip(capability, 0.0, 1.0),
            clip(confidence, 0.0, 1.0),
            clip(cost, 0.0, 1.0),
        )
