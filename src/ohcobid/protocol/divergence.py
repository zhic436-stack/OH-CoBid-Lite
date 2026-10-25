"""跨节点决策分歧的检测（GPT #7「状态不一致确认无共识实现」）。

## 它做什么、不做什么

**做**：两端各有一份决策日志时，**自动比对**并检出分歧。
**不做**：**共识**。我们不会让两端协商出一个统一决策，也不会自动选一个「更可信」的。

为什么不做共识：那需要 Paxos/Raft 级别的协议，而本项目的协商流程是**一次性**的
（`Bid → Calibration → Allocation → Cross-check → Lock`，不重议、不加轮）。
引入共识层会把「一次性协商」变成「分布式共识」，那是另一个项目。

## 检出分歧之后怎么办

**给出 `unverifiable`，不替任何一方做主。**

这和 F5（对端不可达）的处理是同一个原则：
「**我们不知道哪边对**」和「**我们知道答案是对的**」是两件事，
不能因为需要一个结论就把前者当成后者。

原来的状态是：分歧**只能靠人工比对发现** —— `tests/test_transport_faults.py`
里那个 `detect()` 是写死在测试里的。现在它进了生产代码，并且给出了明确处置。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping

__all__ = ["UNVERIFIABLE", "Divergence", "DecisionRecord", "compare_decisions"]

#: 分歧、或无法判定时使用的决策词。与 F5（对端不可达）共用同一个词。
UNVERIFIABLE = "unverifiable"


@dataclass(frozen=True)
class DecisionRecord:
    """某一端对某个任务给出的决策。"""

    task_id: str
    decision: str


@dataclass
class Divergence:
    """一个任务上各端的决策不一致。"""

    task_id: str
    #: node_id -> 该端的决策
    decisions: dict[str, str] = field(default_factory=dict)

    @property
    def nodes(self) -> list[str]:
        return sorted(self.decisions)

    @property
    def is_unanimous(self) -> bool:
        return len(set(self.decisions.values())) == 1

    @property
    def effective_decision(self) -> str:
        """分歧时一律 `unverifiable`。

        **刻意不选多数**：全体一致才有资格沿用原决策；
        两端不一致时「选看起来更严的那个」也不对 —— 那等于替一方做主，
        而我们对「哪边更对」没有任何信息。
        """
        if self.is_unanimous:
            return next(iter(self.decisions.values()))
        return UNVERIFIABLE

    def to_payload(self) -> dict:
        return {
            "task_id": self.task_id,
            "decisions": dict(self.decisions),
            "is_unanimous": self.is_unanimous,
            "effective_decision": self.effective_decision,
        }


def compare_decisions(
    per_node: Mapping[str, Iterable[DecisionRecord]],
) -> list[Divergence]:
    """比对多端的决策日志，返回**所有不一致的任务**。

    - 只比对**多方都有记录**的任务；只有一方有记录的任务不算分歧
      （那是覆盖不全，不是决策冲突）；
    - 返回按 `task_id` 排序，便于断言与复现；
    - 同一端对同一任务出现重复记录 ⇒ 取**最后一条**。
      重复日志在断线重连后是常见现象，这里不抛错，由调用方负责语义。

    :param per_node: node_id -> 该端的所有决策记录
    :return: 不一致任务的列表；全体一致或没有共同任务时返回空列表
    """
    maps: dict[str, dict[str, str]] = {}
    for node, records in per_node.items():
        m: dict[str, str] = {}
        for r in records:
            m[r.task_id] = r.decision
        maps[node] = m

    if len(maps) < 2:
        return []

    nodes = sorted(maps)
    common = set(maps[nodes[0]])
    for n in nodes[1:]:
        common &= set(maps[n])

    out: list[Divergence] = []
    for task_id in sorted(common):
        decisions = {n: maps[n][task_id] for n in nodes}
        div = Divergence(task_id=task_id, decisions=decisions)
        if not div.is_unanimous:
            out.append(div)
    return out
