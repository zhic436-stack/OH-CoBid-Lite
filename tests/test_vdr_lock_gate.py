#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lock 门槛回归：**「放弃」不等于「解决」，放弃之后仍然锁不上**。

## 这组测试防的是什么

2026-10-28 修的一个缺陷，形状是：

    异议 VALIDATED（权重 0.8 > 阈值 0.6，挡住 Lock）
      → 修正失败 / 复验不通过 → transition(ARCHIVED)
      → 此刻 status 不再是 VALIDATED
      → `is_blocking()` 返回 False → `pending` 为空
      → **lock_allowed = True**

**⇒ 「放弃」被当成了「解决」。** 这直接否掉了本项目的核心主张
「有未解决的有效异议，结论只能降级为 `lock_disputed`，锁不上」——
因为只要修正失败一次就自动放行了。

## 为什么以前没被发现

`run_vdr` 的判定用的是 `is_blocking`（只看**当前** status）。要触发这个漏洞，
必须「**恰好只有一条**阻断性异议，且它被归档」。而现有实验数据里每个受影响的
case 都恰好还有**第二条**异议仍停在 `VALIDATED`，是靠运气挡住锁的：

    results/fault_injection_v1/verdict.json
    case_schema / case_empty / case_constraint 的 lock=False 行：
      仍 VALIDATED = 1，归档未解决 = 2    ← 靠那 1 条仍然生效

实测全仓：1926 个结果 json、69 条含 `lock_allowed` 的记录，
**没有一条**是被这个漏洞放行的 —— 所以修复不改变任何已有实验结论。

## 这组测试的写法

每条都**先把漏洞的形状摆出来**（单条阻断异议 + 修正失败），
再断言 Lock 被拒绝。若 `blocks_lock` 被改回 `is_blocking`，这里会立刻红。
"""

from __future__ import annotations

import pytest

from ohcobid.protocol import vdr
from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind
from ohcobid.protocol.unreachable import F5_UNREACHABLE
from ohcobid.protocol.vdr import (
    BLOCKING_THRESHOLD,
    ExitReason,
    ObjectionStatus,
    blocks_lock,
    is_blocking,
    run_vdr,
)

S = ObjectionStatus


def _validator_42(answer):
    """答案不是 42 就判 F4（可验证错误）⇒ 严重度 0.8 > 阈值 0.6。"""
    if answer == 42:
        return CheckOutcome(ok=True)
    return CheckOutcome(
        ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="答案不等于 42"
    )


def _low_severity_validator(answer):
    """判 F3（执行错误）⇒ 严重度 0.3 < 阈值 0.6，**不足以阻断**。"""
    if answer == 42:
        return CheckOutcome(ok=True)
    return CheckOutcome(
        ok=False, kind=FatalErrorKind.F3_EXECUTION, reason="执行失败", verifiable=True
    )


def _run(answer=41, revise=None, validator=_validator_42, checkers=("agent_B",)):
    return run_vdr(
        task_id="t-lock-gate",
        proposer="agent_A",
        original_answer=answer,
        checkers=list(checkers),
        validator=validator,
        revise=revise,
    )


# ---------------------------------------------------------------- 核心：三条路
def test_revise_returns_none_forbids_lock() -> None:
    """**主回归**：修正失败 ⇒ 归档 ⇒ **不许锁**（修复前：允许锁）。"""
    rec = _run(revise=lambda _o, _a: None)

    assert len(rec.objections) == 1, "这条用例必须是「只有一条异议」的形状"
    o = rec.objections[0]
    assert o.status == S.ARCHIVED, "修正失败后异议应归档"
    assert S.VALIDATED in o.history, "它确实成立过"
    assert S.RESOLVED not in o.history, "但从未解决"

    assert rec.lock_allowed is False, (
        "**核心回归**：一条成立过、从未解决的高权重异议，"
        "不能因为它被归档就放行 Lock"
    )
    assert rec.unresolved_at_lock == 1


def test_revalidation_failing_forbids_lock() -> None:
    """修正了但仍不通过 ⇒ 归档 ⇒ **不许锁**（修复前：允许锁）。"""
    rec = _run(revise=lambda _o, _a: 40)   # 改了，但还是错

    o = rec.objections[0]
    assert S.RESOLVED not in o.history
    assert o.exit_reason == ExitReason.REVISION_FAILED

    assert rec.lock_allowed is False, "复验不通过 ⇒ 问题没解决 ⇒ 不许锁"
    assert rec.unresolved_at_lock == 1


def test_successful_revision_allows_lock() -> None:
    """修正成功 ⇒ 真正解决 ⇒ **允许锁**（这是唯一该放行的那条路）。"""
    rec = _run(revise=lambda _o, _a: 42)

    o = rec.objections[0]
    assert S.RESOLVED in o.history
    assert o.exit_reason == ExitReason.RESOLVED
    assert o.is_genuinely_resolved is True, (
        "解决必须能被认出来 —— 否则 Lock 永远不放行"
    )

    assert rec.lock_allowed is True
    assert rec.unresolved_at_lock == 0


# ---------------------------------------------------------------- 两个判定的分工
def test_archived_but_unresolved_blocks_lock_though_not_blocking() -> None:
    """**两个判定必须分开**：在当前状态上不阻断，在 Lock 门槛上仍然否决。"""
    rec = _run(revise=lambda _o, _a: None)
    o = rec.objections[0]

    assert is_blocking(o) is False, "当前状态是 ARCHIVED，不再是「阻断态」"
    assert blocks_lock(o) is True, "但它从未被解决，所以仍然构成 Lock 的否决"


def test_archived_and_resolved_does_not_block_lock() -> None:
    """真解决过之后归档的，两处都不阻断。"""
    rec = _run(revise=lambda _o, _a: 42)
    o = rec.objections[0]

    assert is_blocking(o) is False
    assert blocks_lock(o) is False


def test_never_validated_never_blocks_lock() -> None:
    """无法指回证据的反对不算数 —— 这条既有原则不能被这次修复破坏。"""
    disputed = vdr.Objection(
        objection_id="Ox", task_id="t", source_agent="agent_B", target_agent="agent_A",
        round=1, category="unknown", claim="我觉得不好", severity=1.0,
        verification_method="human", evidence_ref="none",
    )
    assert blocks_lock(disputed) is False, "L1 状态的异议从未成立，不该否决 Lock"


def test_low_severity_abandoned_does_not_block_lock() -> None:
    """低于阈值的异议从不阻断，被归档也不阻断（否则 F3 会永久卡住 Lock）。"""
    rec = _run(revise=lambda _o, _a: None, validator=_low_severity_validator)

    o = rec.objections[0]
    assert o.severity < BLOCKING_THRESHOLD
    assert rec.lock_allowed is True, (
        "F3（执行错误，0.3）不足以阻断 Lock —— 我们本来就知道它没答案"
    )


# ---------------------------------------------------------------- 生命周期与审计
def test_exit_reason_is_recorded_on_both_terminal_paths() -> None:
    """两条终态路径都必须写明原因 —— 否则审计分不清「改好了」和「放弃了」。"""
    resolved = _run(revise=lambda _o, _a: 42).objections[0]
    abandoned = _run(revise=lambda _o, _a: None).objections[0]

    assert resolved.exit_reason == ExitReason.RESOLVED
    assert abandoned.exit_reason == ExitReason.REVISION_FAILED
    assert resolved.exit_reason != abandoned.exit_reason


def test_genuinely_resolved_survives_the_final_archival() -> None:
    """回归：`is_genuinely_resolved` 曾经**永远为假**。

    状态机里 `RESOLVED` 之后必然 `ARCHIVED`，而旧实现要求 `status == RESOLVED`——
    等记录生成时状态早已是 `ARCHIVED`，于是这个属性在整个项目里恒为假（死代码）。
    """
    o = _run(revise=lambda _o, _a: 42).objections[0]
    assert o.status == S.ARCHIVED, "生命周期最后一格一定是 ARCHIVED"
    assert o.is_genuinely_resolved is True, "但这不代表它没有被解决"


def test_f5_unreachable_blocks_even_after_archival() -> None:
    """F5（对端不可达）绕开权重，且**归档后仍然否决**。"""
    pending = vdr.Objection(
        objection_id="Of5", task_id="t", source_agent="transport", target_agent="agent_A",
        round=1, category=F5_UNREACHABLE, claim="connect timeout", severity=1.0,
        verification_method="rule:unreachable", evidence_ref="connect timeout",
    )
    pending.transition(S.VERIFYING)
    pending.transition(S.VALIDATED)

    assert blocks_lock(pending, domain_match=0.1) is True, "基础设施故障不因域匹配降低"

    pending.transition(S.ARCHIVED, exit_reason=ExitReason.RISK_ACCEPTED)
    assert pending.is_genuinely_resolved is False, "人工接受风险不算「被解决」"
    assert blocks_lock(pending) is True, (
        "**只有 RESOLVED 放行。** 人工接受风险是「有人签字认了」，"
        "但问题本身仍未解决 —— 主张写的是「有未解决的有效异议就锁不上」，不带限定条。"
        "若将来要让人工覆盖真正放行，需要一条显式的、带审计的入口，"
        "并且必须同步给那句主张加上限定，而不是在这里悄悄放行。"
    )


def test_risk_accepted_is_an_audit_label_not_a_release() -> None:
    """`RISK_ACCEPTED` 只是审计标签，**不改变 Lock 判定**。

    现状：全仓没有任何代码路径会产生 `RISK_ACCEPTED`（只在测试里构造）。
    这条测试把「它不释放 Lock」这个决定钉住，免得以后有人以为名字里带 accepted
    就意味着可以过。
    """
    o = vdr.Objection(
        objection_id="Or", task_id="t", source_agent="b", target_agent="a", round=1,
        category="F4_verifiable", claim="c", severity=0.8,
        verification_method="rule", evidence_ref="F4_verifiable",
    )
    o.transition(S.VERIFYING)
    o.transition(S.VALIDATED)
    o.transition(S.ARCHIVED, exit_reason=ExitReason.RISK_ACCEPTED)

    assert o.exit_reason == ExitReason.RISK_ACCEPTED, "原因记下来了（审计可用）"
    assert blocks_lock(o) is True, "但 Lock 仍然被否决"


def test_multiple_objections_all_counted() -> None:
    """两条同源异议（checker 不同 ⇒ ID 不同）都成立、都没解决 ⇒ 计数是 2。"""
    rec = _run(revise=lambda _o, _a: None, checkers=("agent_B", "agent_C"))
    assert len(rec.objections) == 2
    assert rec.lock_allowed is False
    assert rec.unresolved_at_lock == 2, (
        "旧实现只数仍停在 VALIDATED 的那 1 条，把被归档的那条漏掉了；"
        "fault_injection.py 里记过同一处漏计"
    )


# ---------------------------------------------------------------- 防回退
def test_lock_gate_is_not_is_blocking() -> None:
    """**防回退断言**：`run_vdr` 的 Lock 判定不许退回成只看当前状态。

    这条不测行为，测的是「有人把 `blocks_lock` 换回 `is_blocking`」这种偷懒修复。
    """
    import inspect

    src = inspect.getsource(run_vdr)
    assert "blocks_lock(" in src, (
        "run_vdr 必须用 blocks_lock 算 pending；"
        "用 is_blocking 会让「放弃」被当成「解决」，Lock 被错误放行"
    )


@pytest.mark.parametrize("reason", [
    ExitReason.BUDGET_EXHAUSTED,
    ExitReason.REVISION_FAILED,
    ExitReason.RISK_ACCEPTED,
    ExitReason.UNVERIFIABLE,
])
def test_only_resolved_reason_counts_as_genuine(reason: str) -> None:
    """即使穿过 `RESOLVED`，原因不是 RESOLVED 也不算「真的解决」。"""
    o = vdr.Objection(
        objection_id="O", task_id="t", source_agent="b", target_agent="a", round=1,
        category="F4_verifiable", claim="c", severity=0.8,
        verification_method="rule", evidence_ref="F4_verifiable",
    )
    o.transition(S.VERIFYING)
    o.transition(S.VALIDATED)
    o.transition(S.RESOLVED, exit_reason=reason)
    assert o.is_genuinely_resolved is False
    assert blocks_lock(o) is True, "带着非 RESOLVED 的原因离开，仍然算未解决"
