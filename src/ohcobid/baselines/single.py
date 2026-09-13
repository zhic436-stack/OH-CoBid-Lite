"""G0：Single Agent —— 最低基线。

一个 Agent 独立完成任务，不与其他 Agent 发生任何交互。
它的作用是给出"完全不协作"的下界。
"""

from __future__ import annotations

from typing import Mapping, Sequence

from ..agents.agent import Agent
from ..tasks.schemas import TaskSpec
from ..transport.base import Transport
from .base import BaseMethod, MethodResult


class SingleAgentMethod(BaseMethod):
    """单体基线。"""

    name = "G0_single"

    def run(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        *,
        seed: int = 0,
        transports: Mapping[str, Transport] | None = None,
    ) -> MethodResult:
        if not agents:
            raise ValueError("G0 至少需要一个 Agent")

        agent = agents[0]
        response = agent.answer(task.prompt)
        return MethodResult(
            method=self.name,
            task_id=task.task_id,
            answer_text=response.text,
            selected_agent=agent.agent_id,
            trace=[
                f"{agent.agent_id}（设备 {agent.device_id}）独立作答",
                f"LLM 调用耗时 {response.latency_ms:.1f} ms",
            ],
            error=response.error,
        )
