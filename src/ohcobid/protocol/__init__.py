"""OH-CoBid 协议层：分配、交叉校验与决策锁定。"""

from .allocator import (
    AllocationResult,
    ExplorationPolicy,
    allocate,
    exploration_candidate,
)
from .cross_check import (
    CheckOutcome,
    CheckStatus,
    CrossCheckResult,
    FatalErrorKind,
    Validator,
    cross_check,
    evaluate_answer,
)
from .locking import DECISION_LOCK, DECISION_LOCK_DISPUTED, LockDecision, lock

__all__ = [
    "AllocationResult",
    "ExplorationPolicy",
    "allocate",
    "exploration_candidate",
    "CheckOutcome",
    "CheckStatus",
    "CrossCheckResult",
    "FatalErrorKind",
    "Validator",
    "cross_check",
    "evaluate_answer",
    "DECISION_LOCK",
    "DECISION_LOCK_DISPUTED",
    "LockDecision",
    "lock",
]
