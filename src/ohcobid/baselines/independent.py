"""G1：Independent Multi-Agent —— 有多个 Agent，但没有协作。

每个 Agent 独立回答，最后用**固定规则**汇总。这里刻意不引入协商：
G1 与 G3 的差别就是"协作"本身，把汇总规则做复杂会污染这组对照。

汇总规则：多数投票。平票时取字典序最小者，保证结果确定、可复现。
"""

from __future__ import annotations

from collections import Counter
from typing import Mapping, Sequence

from ..agents.agent import Agent
from ..tasks.schemas import TaskSpec
from ..transport.base import Transport
from .base import BaseMethod, MethodResult


def majority_vote(texts: Sequence[str]) -> str:
    """多数投票；平票时按字典序取最小，保证确定性。"""
    if not texts:
        return ""
    normalized = [text.strip() for text in texts]
    counts = Counter(normalized)
    highest = max(counts.values())
    winners = sorted(text for text, count in counts.items() if count == highest)
    return winners[0]


class IndependentMultiAgentMethod(BaseMethod):
    """独立多体 + 固定汇总规则。"""

    name = "G1_independent"

    def run(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        *,
        seed: int = 0,
        transports: Mapping[str, Transport] | None = None,
    ) -> MethodResult:
        if not agents:
            raise ValueError("G1 至少需要一个 Agent")

        texts: list[str] = []
        trace: list[str] = []
        error: str | None = None

        for agent in agents:
            response = agent.answer(task.prompt)
            texts.append(response.text)
            trace.append(f"{agent.agent_id}（设备 {agent.device_id}）独立作答")
            if response.error is not None and error is None:
                error = response.error

        answer = majority_vote(texts)
        distinct = len({text.strip() for text in texts})
        trace.append(f"汇总规则：多数投票，共 {distinct} 种不同答案")

        return MethodResult(
            method=self.name,
            task_id=task.task_id,
            answer_text=answer,
            selected_agent=None,
            trace=trace,
            error=error,
        )
