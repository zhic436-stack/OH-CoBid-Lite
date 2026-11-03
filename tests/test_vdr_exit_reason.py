# -*- coding: utf-8 -*-
"""评审 09：把「归档」与「问题已解决」彻底区分。

`is_resolved` 保持原语义（ARCHIVED 也算 True）——不改既有实验判定。
新增 `is_genuinely_resolved`：只有 RESOLVED 且写明 exit_reason 才算真的解决。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.protocol.vdr import ExitReason, IllegalTransition, Objection, ObjectionStatus  # noqa: E402


def _obj(status: str = ObjectionStatus.OPEN) -> Objection:
    o = Objection(
        objection_id="o1", task_id="t1", source_agent="agent_A", target_agent="agent_B",
        round=1, category="F1_schema", claim="缺字段", severity=0.9,
        verification_method="schema", evidence_ref="schema:missing",
    )
    o.status = status
    return o


def test_exit_reason_is_recorded() -> None:
    """迁移到终态时可以带原因，且被记下来。"""
    o = _obj(ObjectionStatus.VALIDATED)
    o.transition(ObjectionStatus.RESOLVED, exit_reason=ExitReason.RESOLVED)
    assert o.exit_reason == ExitReason.RESOLVED
    assert "exit_reason" in o.to_payload()


def test_archived_is_not_genuinely_resolved() -> None:
    """**核心**：VALIDATED → ARCHIVED（修正失败）不算「真的解决」。"""
    o = _obj(ObjectionStatus.VALIDATED)
    o.transition(ObjectionStatus.ARCHIVED, exit_reason=ExitReason.BUDGET_EXHAUSTED)
    # 原语义不变
    assert o.is_resolved is True
    # 严格语义：归档 ≠ 解决
    assert o.is_genuinely_resolved is False


def test_resolved_with_reason_is_genuinely_resolved() -> None:
    o = _obj(ObjectionStatus.VALIDATED)
    o.transition(ObjectionStatus.RESOLVED, exit_reason=ExitReason.RESOLVED)
    assert o.is_genuinely_resolved is True


def test_resolved_without_reason_is_not_genuine() -> None:
    """迁移了但没写原因 ⇒ 严格语义下不算（逼调用方写原因）。"""
    o = _obj(ObjectionStatus.VALIDATED)
    o.transition(ObjectionStatus.RESOLVED)
    assert o.is_resolved is True
    assert o.is_genuinely_resolved is False, "没写 exit_reason 就不算真的解决"


def test_five_exit_reasons_exist() -> None:
    """09 要求的五种退出原因都要有常量。"""
    for name in ("RESOLVED", "EVIDENCE_REJECTED", "UNVERIFIABLE",
                 "BUDGET_EXHAUSTED", "RISK_ACCEPTED"):
        assert hasattr(ExitReason, name), f"缺 ExitReason.{name}"


def test_exit_reason_survives_in_payload() -> None:
    """审计记录必须能说明「为什么退出阻断」。"""
    o = _obj(ObjectionStatus.VALIDATED)
    o.transition(ObjectionStatus.ARCHIVED, exit_reason=ExitReason.RISK_ACCEPTED)
    p = o.to_payload()
    assert p["exit_reason"] == ExitReason.RISK_ACCEPTED
    assert p["status"] == ObjectionStatus.ARCHIVED


def test_illegal_transition_still_raises_even_with_reason() -> None:
    """带原因也不能跳过合法迁移。"""
    o = _obj(ObjectionStatus.OPEN)
    try:
        o.transition(ObjectionStatus.RESOLVED, exit_reason=ExitReason.RESOLVED)
    except IllegalTransition:
        return
    raise AssertionError("OPEN → RESOLVED 应被拒")
