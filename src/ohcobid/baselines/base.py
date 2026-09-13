"""方法基类：G0 / G1 / G3 与消融变体共享的统一接口。

统一接口的意义：实验 runner 可以用同一段代码跑所有方法，
避免"每个方法各写一套指标采集"——那正是指标不可比的根源。
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Mapping, Sequence

from ..agents.agent import Agent
from ..tasks.schemas import TaskSpec
from ..transport.base import Transport


@dataclass
class MethodResult:
    """一次方法执行的产出。"""

    method: str
    task_id: str
    answer_text: str
    selected_agent: str | None = None
    decision: str | None = None
    statuses: dict[str, str] = field(default_factory=dict)
    trace: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "method": self.method,
            "task_id": self.task_id,
            "answer_text": self.answer_text,
            "selected_agent": self.selected_agent,
            "decision": self.decision,
            "statuses": dict(self.statuses),
            "trace": list(self.trace),
            "error": self.error,
        }


class BaseMethod(abc.ABC):
    """所有对照方法（含消融变体）的基类。"""

    name: str = "base"

    @abc.abstractmethod
    def run(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        *,
        seed: int = 0,
        transports: Mapping[str, Transport] | None = None,
    ) -> MethodResult:
        """执行一个任务。

        :param transports: ``agent_id -> Transport``；需要跨设备协作的方法
            （G3 及其消融）必须提供，纯单机方法可忽略。
        """

    def __repr__(self) -> str:
        return f"<{type(self).__name__} name={self.name}>"
