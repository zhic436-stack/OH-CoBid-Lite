"""Agent：绑定设备的协作参与方。

对应方案第二十四节的数据结构：

    Agent:
      - agent_id
      - device_id        <- 强约束：Agent 与设备绑定
      - local_context
      - capability
      - bid / confidence
      - calibration_profile

``device_id`` 与 ``local_context`` 都不是装饰性字段。方案的核心主张是
"OpenHarmony 不是消息传输层，而是 Agent 的运行环境"——落到代码里就是：
Agent 的局部信息与协作状态都属于某台具体设备，Agent 之间要交换任何东西
都必须经过传输层。

**为什么必须真的用上 ``local_context``**（2026-09-13，来自真实模型实验的发现）

早期实现虽然定义了 ``local_context``，作答时却只传 ``task.prompt``——
于是**三个 Agent 用同一个模型、同一段提示词**，在 ``temperature=0`` 下
给出的是同一个答案。结果是：G1 的"三票投票"等于一次回答，G3 无论选谁
拿到的答案都一样，**"多 Agent 协作"在真实模型下完全是空的**。

现在 :meth:`Agent.build_prompt` 会把本机上下文拼进提示词。这是让
"局部信息绑定在各自设备上"这句话有实际后果的最低要求。
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from ..llm.base import LLMClient, LLMResponse
from .bid import Bid, clip
from .calibration import CalibrationProfile

_SEPARATOR = chr(10)


@dataclass
class Agent:
    """一个绑定到设备上的 Agent。"""

    agent_id: str
    device_id: str
    llm: LLMClient
    capability: float = 0.8
    base_cost: float = 1.0
    local_context: dict = field(default_factory=dict)
    profile: CalibrationProfile | None = None
    #: 是否把 ``local_context`` 拼进提示词。默认开启——关掉它就退化成
    #: "同模型同提示词"，也就没有多 Agent 可言。
    use_local_context: bool = True

    def __post_init__(self) -> None:
        if not 0.0 <= self.capability <= 1.0:
            raise ValueError(f"capability 必须位于 [0, 1]，实际为 {self.capability}")
        if not self.agent_id:
            raise ValueError("agent_id 不能为空")
        if not self.device_id:
            raise ValueError("device_id 不能为空")
        if self.profile is None:
            self.profile = CalibrationProfile.neutral(self.agent_id)

    # ------------------------------------------------------------------ 提示词
    def build_prompt(self, prompt: str) -> str:
        """把本机的局部上下文拼进提示词。

        注意拼接顺序：**任务原文放在最后**。这样即使换了模型，
        "要回答什么"依然是最靠近生成位置的信息，不会被上下文淹没。
        """
        if not self.use_local_context or not self.local_context:
            return prompt

        lines = [f"- {key}：{value}" for key, value in sorted(self.local_context.items())]
        header = (
            f"【本机上下文】你运行在设备 {self.device_id} 上。"
            "以下是本机可用的局部信息，它可能不完整，也可能是别的设备所没有的："
        )
        return (
            header
            + _SEPARATOR
            + _SEPARATOR.join(lines)
            + _SEPARATOR
            + _SEPARATOR
            + "任务："
            + prompt
        )

    def answer(self, prompt: str, *, system: str | None = None) -> LLMResponse:
        """独立作答（G0 / G1 / G3 都经由这里，因此都会带上本机上下文）。"""
        return self.llm.complete(self.build_prompt(prompt), system=system)

    # ------------------------------------------------------------------ 竞价
    def propose_bid(
        self, task_id: str, *, seed: int = 0, task_prompt: str | None = None
    ) -> Bid:
        """给出对当前任务的竞价。

        完全由 ``(seed, agent_id, task_id)`` 决定，因此可复现；加入轻微扰动
        是为了让不同 Agent 的自我评估不是简单等于 ``capability``。

        :param task_prompt: 任务内容。**本实现并不使用它**——自评完全由
            ``capability`` 与确定性扰动决定，所以 Bid 阶段不产生 LLM 调用，
            这正是 G3 成本优势的来源。该参数的存在是为了让子类
            （见 :class:`~ohcobid.agents.llm_bid.LLMBidAgent`）能看到任务内容，
            从而量出"Bid 也走 LLM"时的真实成本。
        """
        rng = random.Random(f"{seed}|{self.agent_id}|{task_id}")
        raw_bid = clip(self.capability + rng.uniform(-0.1, 0.1), 0.0, 1.0)
        confidence = clip(raw_bid + rng.uniform(-0.05, 0.05), 0.0, 1.0)
        return Bid(
            agent_id=self.agent_id,
            bid=round(raw_bid, 6),
            confidence=round(confidence, 6),
            estimated_cost=self.base_cost,
            reason=f"{self.device_id} 上的本地信息评估",
        )
