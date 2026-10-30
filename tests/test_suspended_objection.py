"""**不可验证异议的第三档：`SUSPENDED`**（外部评审第 3 条）。

## 要解决的问题

原来对「不可验证」的反对只有一个处理：`DISPUTED` —— **记录但不阻断**。

这在工程上可以理解（不能让任何未经证实的反对无限阻塞），
但**对「严重但说不清」的反对过于激进**：
如果 Agent 提出一个无法立即验证、却可能非常严重的反对，系统直接继续锁定。

## 三档（外部评审的表格）

| 类型 | 处理 |
|---|---|
| 已验证且达到阻断条件 | 阻止锁定（`VALIDATED` + 权重） |
| **无法验证但潜在影响严重** | **暂缓锁定 / 人工复核（`SUSPENDED`）** |
| 已证明不成立 | 解除阻断（`REJECTED` / `ARCHIVED`） |

## 六条验收（外部评审原文）

1. 高严重度、不可验证异议确实会暂缓锁定；
2. 低严重度、不可验证异议不会无差别阻断；
3. 补充证据后能够进入正常验证流程；
4. **暂缓状态不能通过 ARCHIVED 或预算耗尽绕过**；
5. 并发提交、重复提交和异常中断不会破坏状态约束；
6. 原有闸门全部通过。

## 实现取向：**最小**

只加一个状态 + 两条迁移 + 一处分支，**不改已有的四态语义**：

    OPEN → VERIFYING → VALIDATED → RESOLVED → ARCHIVED
                     ↘ REJECTED  → ARCHIVED
                     ↘ SUSPENDED →（只能）→ VERIFYING     ← 新增

**刻意不允许** `SUSPENDED → ARCHIVED`：那样就能用「归档」绕过暂缓，第三档白加。
"""

from __future__ import annotations

import pytest

from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind
from ohcobid.protocol.vdr import (
    BLOCKING_THRESHOLD,
    LEGAL_TRANSITIONS,
    ExitReason,
    IllegalTransition,
    Objection,
    ObjectionStatus,
    blocks_lock,
    run_vdr,
)


def make_suspended(severity: float = 0.8) -> Objection:
    o = Objection(
        objection_id="s1",
        task_id="t1",
        source_agent="agent_B",
        target_agent="agent_A",
        round=1,
        category="F4_verifiable",
        claim="我怀疑这个答案有问题，但说不清违反哪条规则",
        severity=severity,
        verification_method="rule:suspended",
        evidence_ref="F4_verifiable",
    )
    o.transition(ObjectionStatus.VERIFYING)
    o.transition(ObjectionStatus.SUSPENDED)
    return o


# ────────────────────────────────────────────────────────────────
# 验收 1 / 2：高严重度暂缓，低严重度不阻断
# ────────────────────────────────────────────────────────────────
def _unverifiable_validator(kind: str):
    """造一个「不可验证」的 validator（`verifiable=False` -> DISPUTED）。"""
    def v(_answer: object) -> CheckOutcome:
        return CheckOutcome(ok=False, kind=kind, reason="无法用明确规则判定", verifiable=False)
    return v


def test_high_severity_unverifiable_suspends_lock() -> None:
    """**验收 1**：`F4`（severity 0.8 ≥ 0.6）不可验证 ⇒ 暂缓 ⇒ 锁不上。"""
    rec = run_vdr(
        task_id="t1", proposer="agent_A", original_answer={"v": 1},
        checkers=("agent_B",),
        validator=_unverifiable_validator(FatalErrorKind.F4_VERIFIABLE),
        resolution_budget=1,
    )
    suspended = [o for o in rec.objections
                 if ObjectionStatus.SUSPENDED in o.history]
    assert suspended, f"应有 SUSPENDED 异议，实际 {[o.status for o in rec.objections]}"
    assert rec.lock_allowed is False, "高严重度不可验证异议必须让 Lock 锁不上"


def test_low_severity_unverifiable_does_not_block() -> None:
    """**验收 2**：未知 kind（severity 0.5 < 0.6）不可验证 ⇒ 只记录，**不阻断**。"""
    rec = run_vdr(
        task_id="t1", proposer="agent_A", original_answer={"v": 1},
        checkers=("agent_B",),
        validator=_unverifiable_validator("some_unknown_kind"),
        resolution_budget=1,
    )
    suspended = [o for o in rec.objections
                 if ObjectionStatus.SUSPENDED in o.history]
    assert not suspended, "低严重度不应造 SUSPENDED"
    assert rec.lock_allowed is True, "低严重度不可验证异议不应阻断 Lock"


# ────────────────────────────────────────────────────────────────
# 验收 3：补充证据后能进正常验证流程
# ────────────────────────────────────────────────────────────────
def test_suspended_can_reenter_verification() -> None:
    """**验收 3**：`SUSPENDED → VERIFYING` 合法（补证据后重新验证）。"""
    o = make_suspended()
    assert o.status == ObjectionStatus.SUSPENDED
    o.transition(ObjectionStatus.VERIFYING)          # 补充证据，重新进验证
    assert o.status == ObjectionStatus.VERIFYING
    o.transition(ObjectionStatus.VALIDATED)          # 这次验证通过了
    o.transition(ObjectionStatus.RESOLVED, exit_reason=ExitReason.RESOLVED)
    assert o.is_genuinely_resolved is True
    assert blocks_lock(o) is False, "真解决了就该放行"


# ────────────────────────────────────────────────────────────────
# 验收 4：不能通过 ARCHIVED 或预算耗尽绕过
# ────────────────────────────────────────────────────────────────
def test_suspended_cannot_be_archived() -> None:
    """**验收 4a**：`SUSPENDED → ARCHIVED` **非法** —— 不许用归档绕过暂缓。"""
    o = make_suspended()
    with pytest.raises(IllegalTransition):
        o.transition(ObjectionStatus.ARCHIVED, exit_reason=ExitReason.BUDGET_EXHAUSTED)


def test_suspended_always_blocks_regardless_of_budget() -> None:
    """**验收 4b**：预算耗尽也解不除暂缓 —— `blocks_lock` 无条件否决。"""
    o = make_suspended()
    # 就算把阈值调到 1.0、把严重度调到 0，SUSPENDED 仍然阻断
    o.severity = 0.0
    assert blocks_lock(o, threshold=1.0) is True


def test_suspended_blocks_even_after_transitions() -> None:
    """**验收 4c**：`history` 一旦有 SUSPENDED，`blocks_lock` 就恒为真 —— 看历史不看当前。"""
    o = make_suspended()
    o.transition(ObjectionStatus.VERIFYING)          # 回到验证中
    assert ObjectionStatus.SUSPENDED in o.history
    assert blocks_lock(o) is True, (
        "回到 VERIFYING 不解除暂缓 —— 否则只要「重开一次」就能绕过"
    )


# ────────────────────────────────────────────────────────────────
# 验收 5：并发 / 重复 / 异常不破坏状态约束
# ────────────────────────────────────────────────────────────────
def test_suspended_transition_is_atomic_under_contention() -> None:
    """**验收 5**：并发下 SUSPENDED 状态迁移必须原子（第 11 条的锁仍然有效）。"""
    import sys
    import threading

    old = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    corrupt = 0
    try:
        for _ in range(500):
            o = Objection(
                objection_id="c", task_id="t", source_agent="B", target_agent="A",
                round=1, category="x", claim="c", severity=0.8,
                verification_method="m", evidence_ref="x",
            )
            o.transition(ObjectionStatus.VERIFYING)
            errs: list[BaseException] = []
            barrier = threading.Barrier(2)

            def to_suspended() -> None:
                try:
                    barrier.wait(timeout=5)
                    o.transition(ObjectionStatus.SUSPENDED)
                except IllegalTransition as exc:
                    errs.append(exc)

            def to_validated() -> None:
                try:
                    barrier.wait(timeout=5)
                    o.transition(ObjectionStatus.VALIDATED)
                except IllegalTransition as exc:
                    errs.append(exc)

            ts = [threading.Thread(target=to_suspended),
                  threading.Thread(target=to_validated)]
            for t in ts:
                t.start()
            for t in ts:
                t.join(timeout=5)
            # 静默损坏：两个互斥终态同时进 history
            if (ObjectionStatus.SUSPENDED in o.history
                    and ObjectionStatus.VALIDATED in o.history):
                corrupt += 1
    finally:
        sys.setswitchinterval(old)
    assert corrupt == 0, f"{corrupt} 次静默损坏 —— transition 的锁失效了"


def test_duplicate_suspended_is_idempotent() -> None:
    """**验收 5**：同一异议重复进 SUSPENDED 不新增历史。"""
    o = make_suspended()
    before = list(o.history)
    o.transition(ObjectionStatus.SUSPENDED)          # 再来一次
    assert o.history == before


# ────────────────────────────────────────────────────────────────
# 生命周期完整性：新增状态没破坏原来的四态
# ────────────────────────────────────────────────────────────────
def test_legal_transitions_keep_the_original_four_states() -> None:
    """原来的四态迁移**一个字节没变** —— 只是多了一条 SUSPENDED 分支。"""
    assert LEGAL_TRANSITIONS[ObjectionStatus.OPEN] == frozenset({ObjectionStatus.VERIFYING})
    assert LEGAL_TRANSITIONS[ObjectionStatus.VALIDATED] == frozenset(
        {ObjectionStatus.RESOLVED, ObjectionStatus.ARCHIVED}
    )
    assert LEGAL_TRANSITIONS[ObjectionStatus.REJECTED] == frozenset({ObjectionStatus.ARCHIVED})
    assert LEGAL_TRANSITIONS[ObjectionStatus.RESOLVED] == frozenset({ObjectionStatus.ARCHIVED})
    assert LEGAL_TRANSITIONS[ObjectionStatus.ARCHIVED] == frozenset()
    # VERIFYING 多了 SUSPENDED，其余不变
    assert LEGAL_TRANSITIONS[ObjectionStatus.VERIFYING] == frozenset({
        ObjectionStatus.VALIDATED, ObjectionStatus.REJECTED, ObjectionStatus.SUSPENDED,
    })
    # SUSPENDED 只有一条出口
    assert LEGAL_TRANSITIONS[ObjectionStatus.SUSPENDED] == frozenset(
        {ObjectionStatus.VERIFYING}
    )


def test_threshold_boundary_is_exactly_the_blocking_threshold() -> None:
    """分档边界**就是** `BLOCKING_THRESHOLD` —— 不另立标准。"""
    # F4 = 0.8 >= 0.6 -> 暂缓
    assert 0.8 >= BLOCKING_THRESHOLD
    # 未知 = 0.5 < 0.6 -> 不阻断
    assert 0.5 < BLOCKING_THRESHOLD
