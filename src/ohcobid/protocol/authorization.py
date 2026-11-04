# -*- coding: utf-8 -*-
"""异议的**授权**：谁能对哪个任务提异议。

## 补的是什么（`docs/safety/THREAT-MODEL.md` §3.5）

原文：

> **没有「谁能对什么提出异议」的规则。** 任何 `source_agent` 都能对任何 `task_id` 提异议。

`Objection.source_agent` 是一个**自由字符串**。在当前实现里，异议是在本地由
`run_vdr` 从 `checkers` 列表构造的，所以它天然受限 —— **但模型本身没写下来**：

- 没有一处代码在说「这个来源无权对本任务提异议」；
- 于是只要哪天异议能从别处进来（网络、重放、第三方工具），它就没有防线。

**⇒ 把「谁有权」变成一条**可检查的规则**，而不是依赖「构造路径恰好只有一条」。

## 规则

1. **只有本任务指派的校验者**可以对本任务提异议；
2. **提议者不能对自己提异议**（自说自话）；
3. **合成来源**（目前只有 `transport`，用于 F5 对端不可达）**只允许用于它该用的类别** ——
   否则「传输层」会变成一个万能提异议入口；
4. 任务号必须对得上。

## 边界（必须一起说）

- 这是**应用层授权**，不是操作系统权限。它管「这条异议该不该被采信」，
  不管「这个进程能访问什么资源」。
- 它防不住**被授权的校验者说谎**（那要靠证据可重算 + 事后审计）。
- 它防不住**消息被丢弃**（沉默即通过是另一个设计取舍，见 THREAT-MODEL）。
"""

from __future__ import annotations

from dataclasses import dataclass

from .unreachable import F5_UNREACHABLE

#: 允许的**合成来源**（不是真实 Agent，由系统注入）。
#: 现在只有一个：`transport` —— 它在 F5（对端不可达）时注入一条异议。
SYNTHETIC_SOURCES: dict[str, frozenset[str]] = {
    "transport": frozenset({F5_UNREACHABLE}),
}


class UnauthorizedObjection(PermissionError):
    """这条异议没有权限对本任务提出 —— **拒绝采信**，不是忽略。"""


@dataclass(frozen=True)
class ObjectionPolicy:
    """一个任务的异议授权边界。

    :param task_id: 本任务。
    :param allowed_objectors: 本任务指派的校验者（通常 = 除提议者外的全部 Agent）。
    :param proposer: 提议者。**它不能对自己提异议。**
    """

    task_id: str
    allowed_objectors: frozenset[str]
    proposer: str = ""

    @classmethod
    def for_task(
        cls, task_id: str, proposer: str, agent_ids: list[str] | tuple[str, ...]
    ) -> "ObjectionPolicy":
        """按「除提议者外的全部 Agent」构造 —— 与 `run_vdr` 选 checkers 的规则一致。"""
        return cls(
            task_id=task_id,
            allowed_objectors=frozenset(a for a in agent_ids if a != proposer),
            proposer=proposer,
        )

    def permits(self, source_agent: str, category: str) -> bool:
        """这条来源能不能以这个类别对本任务提异议。"""
        # 合成来源：只允许它该用的类别
        if source_agent in SYNTHETIC_SOURCES:
            return category in SYNTHETIC_SOURCES[source_agent]
        if source_agent == self.proposer:
            return False
        return source_agent in self.allowed_objectors

    def check(self, task_id: str, source_agent: str, category: str) -> None:
        """:raises UnauthorizedObjection: 任何一条不成立。"""
        if task_id != self.task_id:
            raise UnauthorizedObjection(
                f"异议属于任务 {task_id!r}，本任务的授权边界是 {self.task_id!r}"
            )
        if not self.permits(source_agent, category):
            if source_agent in SYNTHETIC_SOURCES:
                raise UnauthorizedObjection(
                    f"合成来源 {source_agent!r} 只允许用于 "
                    f"{sorted(SYNTHETIC_SOURCES[source_agent])}，实际类别 {category!r}"
                )
            if source_agent == self.proposer:
                raise UnauthorizedObjection(
                    f"提议者 {source_agent!r} 不能对自己提异议"
                )
            raise UnauthorizedObjection(
                f"{source_agent!r} 不是本任务指派的校验者"
                f"（指派的是 {sorted(self.allowed_objectors)}）"
            )

    def snapshot(self) -> dict:
        """可审计快照（不含任何密钥）。"""
        return {
            "task_id": self.task_id,
            "proposer": self.proposer,
            "allowed_objectors": sorted(self.allowed_objectors),
            "synthetic_sources": {k: sorted(v) for k, v in SYNTHETIC_SOURCES.items()},
        }
