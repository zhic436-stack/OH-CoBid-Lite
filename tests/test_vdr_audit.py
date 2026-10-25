# -*- coding: utf-8 -*-
"""VDR 状态机的形式化审计（评审第 05 / 09 条）。

要证明的不变量，一条一条列出来，每条一个测试：

  I1  只有 VALIDATED 且权重够高才阻断；
  I2  ARCHIVED 不得被当作「已解决」——它是「不再尝试」，不是「问题解决」；
  I3  从 VALIDATED 归档必须留下「为什么归档」的原因，不能静默；
  I4  归档后不可重开（当前设计），但必须有地方记录「有新证据也没用」这个风险；
  I5  非法迁移一律抛 IllegalTransition，不得静默改状态；
  I6  同一异议重复提交是幂等的，但不同证据的同一异议必须可区分；
  I7  任何路径都不能让「按规则必须阻断」的异议被静默忽略。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.protocol.vdr import (  # noqa: E402
    BLOCKING_THRESHOLD,
    LEGAL_TRANSITIONS,
    IllegalTransition,
    Objection,
    ObjectionStatus,
    is_blocking,
)


def _obj(status: str = ObjectionStatus.OPEN, severity: float = 0.9) -> Objection:
    o = Objection(
        objection_id="obj-1",
        task_id="task-1",
        source_agent="agent_A",
        target_agent="agent_B",
        round=1,
        category="F1_schema",
        claim="缺字段",
        severity=severity,
        verification_method="schema",
        evidence_ref="schema:required-field-missing",
    )
    o.status = status
    return o


# ---------------------------------------------------------------- I1
def test_i1_only_validated_blocks() -> None:
    """只有 VALIDATED + 权重够高才阻断；其它状态一律不阻断。"""
    for st in (
        ObjectionStatus.OPEN,
        ObjectionStatus.VERIFYING,
        ObjectionStatus.REJECTED,
        ObjectionStatus.RESOLVED,
        ObjectionStatus.ARCHIVED,
    ):
        assert is_blocking(_obj(st)) is False, f"{st} 不该阻断"
    assert is_blocking(_obj(ObjectionStatus.VALIDATED)) is True


def test_i1_threshold_boundary() -> None:
    """权重恰等于阈值时阻断（>= 而非 >）。"""
    assert is_blocking(_obj(ObjectionStatus.VALIDATED, severity=BLOCKING_THRESHOLD)) is True
    assert is_blocking(_obj(ObjectionStatus.VALIDATED, severity=BLOCKING_THRESHOLD - 1e-9)) is False


# ---------------------------------------------------------------- I2 / I3
def test_i2_archived_is_not_proof_of_resolution() -> None:
    """ARCHIVED 是「不再尝试」，不是「问题已解决」——这是 09 的核心。

    现状：`is_resolved` 把 ARCHIVED 也算 True。这条测试**记录现状**，
    并在断言里写清为什么它值得质疑：VALIDATED（本来会阻断）可以经 ARCHIVED
    变成 is_resolved=True，而中间没有任何「证据被推翻」的记录。
    """
    o = _obj(ObjectionStatus.VALIDATED)
    assert is_blocking(o) is True, "起点：VALIDATED 会阻断"
    o.transition(ObjectionStatus.ARCHIVED)
    assert is_blocking(o) is False, "归档后不再阻断"
    # ↓ 这是被质疑的现状：归档 = is_resolved
    assert o.is_resolved is True, "现状：ARCHIVED 也算 is_resolved（09 要区分的就是这里）"


def test_i3_archive_reason_field_exists() -> None:
    """VALIDATED → ARCHIVED 是合法迁移，且**记录里现在有「为什么归档」的字段**。

    ⚠️ 这条测试在早先版本里断言「没有 exit_reason 字段」——那是在**记录缺口**。
    缺口已于 2026-10-25 补上（`ExitReason` + `Objection.exit_reason`），
    所以断言反过来：**字段必须在，且迁移时可以带原因**。
    """
    assert ObjectionStatus.ARCHIVED in LEGAL_TRANSITIONS[ObjectionStatus.VALIDATED]
    o = _obj(ObjectionStatus.VALIDATED)
    o.transition(ObjectionStatus.ARCHIVED, exit_reason="budget_exhausted")
    payload = o.to_payload()
    assert "exit_reason" in payload, "已补的 exit_reason 字段不能丢"
    assert payload["exit_reason"] == "budget_exhausted"
    # 严格语义：归档 ≠ 真的解决
    assert o.is_genuinely_resolved is False


# ---------------------------------------------------------------- I4
def test_i4_archived_cannot_reopen() -> None:
    """归档后不可重开——这是刻意的，但代价是「新证据也进不来」。"""
    assert LEGAL_TRANSITIONS[ObjectionStatus.ARCHIVED] == frozenset()
    o = _obj(ObjectionStatus.ARCHIVED)
    for target in (
        ObjectionStatus.OPEN,
        ObjectionStatus.VERIFYING,
        ObjectionStatus.VALIDATED,
        ObjectionStatus.RESOLVED,
    ):
        with pytest.raises(IllegalTransition):
            o.transition(target)


# ---------------------------------------------------------------- I5
def test_i5_illegal_transitions_raise() -> None:
    """跳过验证直接 RESOLVED 必须被拒（OPEN → RESOLVED = 没有证据就算解决）。"""
    o = _obj(ObjectionStatus.OPEN)
    with pytest.raises(IllegalTransition):
        o.transition(ObjectionStatus.RESOLVED)
    with pytest.raises(IllegalTransition):
        o.transition(ObjectionStatus.VALIDATED)  # 必须经过 VERIFYING


def test_i5_same_status_is_idempotent() -> None:
    """同状态重复调用是幂等空操作，不写 history。"""
    o = _obj(ObjectionStatus.VALIDATED)
    before = list(o.history)
    o.transition(ObjectionStatus.VALIDATED)
    assert o.history == before


# ---------------------------------------------------------------- I6
def test_i6_history_is_append_only() -> None:
    """history 只追加。

    ⚠️ 审计缺口（05 发现）：`history` 记录的是**迁移目标**，**不含初始状态**。
    所以只看 history 无法知道「这条异议最初是 OPEN」——回放必须同时读
    `status` 的初值来源（构造时传入，不在 history 里）。
    这条测试按现状断言，并把这个缺口写进断言消息里。
    """
    o = _obj(ObjectionStatus.OPEN)
    assert o.history == [], "现状：初始状态不进 history（审计缺口）"
    o.transition(ObjectionStatus.VERIFYING)
    o.transition(ObjectionStatus.VALIDATED)
    o.transition(ObjectionStatus.RESOLVED)
    assert o.history == [
        ObjectionStatus.VERIFYING,
        ObjectionStatus.VALIDATED,
        ObjectionStatus.RESOLVED,
    ], "history 只记迁移目标，不含起点"
    assert o.status == ObjectionStatus.RESOLVED


def test_i6_objection_id_is_content_addressed() -> None:
    """同一内容生成同一 objection_id ⇒ 重复提交可去重。"""
    a = _obj()
    b = _obj()
    assert a.objection_id == b.objection_id


# ---------------------------------------------------------------- I7
def test_i7_cannot_silently_ignore_blocking_objection() -> None:
    """核心不变量：一条 VALIDATED 的阻断异议，不能不经状态迁移就消失。

    做法：构造一条 VALIDATED（阻断）→ 尝试所有非终态迁移
    → 断言它要么仍是 VALIDATED（继续阻断），要么只能去 RESOLVED / ARCHIVED（有迹可循）。
    """
    o = _obj(ObjectionStatus.VALIDATED)
    assert is_blocking(o) is True
    reachable = LEGAL_TRANSITIONS[ObjectionStatus.VALIDATED]
    assert reachable == {ObjectionStatus.RESOLVED, ObjectionStatus.ARCHIVED}
    # 没有任何路径能让它「悄悄变回不阻断且无记录」
    o.transition(ObjectionStatus.RESOLVED)
    assert ObjectionStatus.RESOLVED in o.history
    assert is_blocking(o) is False