"""决策锁定（Lock）：把交叉校验结果收敛成最终决策。

对应方案第四节。**无论是否出现异议都要 Lock**——发现严重问题时只是把决策
标记为 ``lock_disputed``，而不是进入新一轮 rebid。这正是 Lite 的核心约束：

- 不允许无限讨论；
- 不允许无限 rebid；
- 不允许因为结果不好而临时增加协商轮数。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from .cross_check import CheckStatus, CrossCheckResult

DECISION_LOCK = "lock"
DECISION_LOCK_DISPUTED = "lock_disputed"


@dataclass(frozen=True)
class LockDecision:
    """一次协作的最终决策。"""

    task_id: str
    selected_agent: str
    decision: str
    statuses: dict[str, str] = field(default_factory=dict)
    objections: tuple[tuple[str, str], ...] = ()

    @property
    def has_objection(self) -> bool:
        return bool(self.objections)

    def to_payload(self) -> dict:
        return {
            "task_id": self.task_id,
            "selected_agent": self.selected_agent,
            "decision": self.decision,
            "statuses": self.statuses,
            "objections": [list(item) for item in self.objections],
        }


def lock(
    task_id: str,
    selected_agent: str,
    results: Sequence[CrossCheckResult],
) -> LockDecision:
    """根据交叉校验结论锁定决策。"""
    statuses = {result.checker: result.status for result in results}
    objections = tuple(
        (result.checker, result.objection or "")
        for result in results
        if result.status == CheckStatus.OBJECTION
    )
    disputed = any(result.status == CheckStatus.DISPUTED for result in results)

    decision = DECISION_LOCK if not objections and not disputed else DECISION_LOCK_DISPUTED
    return LockDecision(
        task_id=task_id,
        selected_agent=selected_agent,
        decision=decision,
        statuses=statuses,
        objections=objections,
    )
