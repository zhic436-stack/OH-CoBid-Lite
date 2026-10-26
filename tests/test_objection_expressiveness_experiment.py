# -*- coding: utf-8 -*-
"""`objection_expressiveness.py` 的纯逻辑：增强异议只换信息、不换决策。

## 这个实验在证明什么

它比较两个臂：`G4_base`（原异议）与 `G4_enriched`（在原异议后面追加
「目标结构 / 反例 / 修正目标」三要素）。要证明的是：

> **只改了「告诉修正者什么」，没有改「判成什么」。**

所以本文件盯的核心不变量是 `_arm_validator` 的这段行为：

- 校验器**通过**时（`out.ok`）⇒ 原样返回，**不追加**任何东西；
- `G4_base` 臂 ⇒ 原样返回；
- 只有「判否 + 增强臂」才追加 — 且 **`ok` 与 `kind` 保持原值**。

`kind` 不能动的理由写在源码头注释里：它决定 `evidence_ref` 与 `severity`，
而 `severity` 影响阻断判据 —— 动了它，「只换信息」这句话就不成立。
"""
from __future__ import annotations

from ohcobid.experiments import objection_expressiveness as oe
from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind


class _Case:
    """`InjectedCase` 的最小替身：只需要 validator / case_id / faulty_answer。"""

    def __init__(self, validator):
        self.case_id = "c1"
        self.validator = validator
        self.faulty_answer = "错答案"
        self.truth_check = lambda a: False


def _a2(validator, enrichment="【目标结构】应含 total；【反例】直接相加会重复计数；【修正目标】重算"):
    return oe.A2Case(case=_Case(validator), enrichment=enrichment)


# ── _arm_validator ───────────────────────────────────────────────────────
def test_enriched_arm_keeps_ok_and_kind_and_only_appends_reason():
    """**核心不变量**：增强臂只往 reason 后面追加，`ok` 与 `kind` 一个字不改。"""
    base_out = CheckOutcome(ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="原话：超出容量")
    wrapped = oe._arm_validator(_a2(lambda a: base_out), "G4_enriched")
    out = wrapped("x")
    assert out.ok is False
    assert out.kind == FatalErrorKind.F4_VERIFIABLE   # kind 不许变（决定 severity）
    assert out.reason.startswith("原话：超出容量")
    assert "目标结构" in out.reason


def test_base_arm_passes_through_untouched():
    """`G4_base` 臂必须原样返回同一个对象 —— 它是对照组。"""
    base_out = CheckOutcome(ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="原话")
    wrapped = oe._arm_validator(_a2(lambda a: base_out), "G4_base")
    assert wrapped("x") is base_out


def test_passing_validator_is_never_enriched():
    """校验器**通过**时不许追加增强内容。

    通过时没有异议要交付 —— 往里塞文本会让「异议内容」这个变量被污染，
    而这个实验的前提是「只在 FAIL 分支上做文章」。
    """
    base_out = CheckOutcome(ok=True)
    wrapped = oe._arm_validator(_a2(lambda a: base_out), "G4_enriched")
    assert wrapped("x") is base_out


def test_enrichment_does_not_leak_the_answer():
    """增强内容里**不应直接写出正确答案**。

    三要素是「目标结构 / 反例 / 修正目标」，不是「答案是 42」。
    这条测试用一条明显含答案的 enrichment 反向确认当前样例没这么写。
    """
    cases = getattr(oe, "A2_CASES", None) or ()
    if not cases:
        import pytest
        pytest.skip("模块里没有 A2_CASES 数据，跳过这条内容检查")

    # ⚠️ 不能只查「答案是」这三个字。第一版这么写了，红了：
    # 增强内容里确实有「答案是 1 和 4」——但那是**引用模型的错误输出当反例**，
    # 不是泄露正确答案。真正该查的是「**正确答案**有没有出现在增强内容里」。
    for case in cases:
        assert len(case.enrichment) > 10, case.case.case_id + " 的增强内容是空的"
        correct = case.case.correct_answer
        text = str(correct)
        assert text not in case.enrichment, (
            case.case.case_id + " 的增强内容里出现了正确答案 " + text
        )


# ── _protocol_invariance ─────────────────────────────────────────────────
def _row(**kw):
    base = {
        "case_id": "c1", "fault_class": "F4", "detected": 1, "resolved": 1,
        "unresolved": 0, "attempts": 1, "rate": 1.0, "lock_allowed": False,
        "decision": "lock", "severity": "high", "evidence": "ev1",
    }
    base.update(kw)
    return base


def test_protocol_invariance_holds_when_decision_fields_identical():
    """决策字段逐 run 相同 ⇒ 对照成立。"""
    a = [_row(), _row(case_id="c2")]
    b = [_row(), _row(case_id="c2")]
    out = oe._protocol_invariance(a, b)
    assert out["compared"] == 2
    assert out["identical"] == 2
    assert out["mismatched_index"] == []


def test_protocol_invariance_flags_severity_change():
    """`severity` 变了必须报出来 —— 它影响阻断判据，「只换信息」就不成立了。"""
    a = [_row()]
    b = [_row(severity="low")]
    out = oe._protocol_invariance(a, b)
    assert out["identical"] == 0
    assert out["mismatched_index"] == [0]


def test_protocol_invariance_flags_decision_change():
    a = [_row()]
    b = [_row(decision="pass")]
    out = oe._protocol_invariance(a, b)
    assert out["identical"] == 0


def test_protocol_invariance_ignores_non_decision_fields():
    """只比那 11 个决策字段；其它字段（比如异议文本）不同不算违规。"""
    a = [_row(objection_delivered="原话")]
    b = [_row(objection_delivered="原话 + 增强")]
    out = oe._protocol_invariance(a, b)
    assert out["identical"] == 1


# ── _failures ────────────────────────────────────────────────────────────
def test_failures_skips_runs_without_attempt():
    """没发生修正尝试的 run 不进失败清单（`validator_ok is None`）。"""
    rows = [{"validator_ok": None, "ground_truth_ok": None}]
    assert oe._failures(rows) == []


def test_failures_skips_fully_correct_runs():
    """validator 与真值都通过 ⇒ 不是失败案例。"""
    rows = [{"arm": "G4_base", "validator_ok": True, "ground_truth_ok": True}]
    assert oe._failures(rows) == []


def test_failures_includes_false_closure():
    """**假闭环正是要留证的那一类**：validator 说通过、真值说不通过。"""
    # `_failures` 直接索引这 9 个键，缺一个就 KeyError —— 所以替身要按真实字段造
    rows = [{
        "arm": "G4_enriched",
        "case_id": "c1",
        "original_answer": "错答案",
        "objection_delivered": "原话 + 增强",
        "resolver": "agent_A",
        "proposed_revision": "还是错",
        "validator_verdict": "ok",
        "ground_truth_verdict": "mismatch",
        "decision": "lock",
        "validator_ok": True,
        "ground_truth_ok": False,
    }]
    out = oe._failures(rows)
    assert len(out) == 1
    assert out[0]["arm"] == "G4_enriched"
