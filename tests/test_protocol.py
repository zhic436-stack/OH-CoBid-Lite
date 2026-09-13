"""协议核心离线测试：竞价、校准、分配、交叉校验、决策锁定。

重点验证三件事：
1. 校准确实会改变分配结果（否则 Calibration 这个创新点没有实证价值）；
2. 分配在平局时是确定性的（保证实验可复现）；
3. 异议必须可指向证据，主观分歧只能标记为 DISPUTED。
"""

from __future__ import annotations

import pytest

from ohcobid.agents import Bid, BidWeights, CalibrationProfile, MalformedBid
from ohcobid.protocol import (
    CheckOutcome,
    CheckStatus,
    CrossCheckResult,
    FatalErrorKind,
    allocate,
    cross_check,
    evaluate_answer,
    lock,
)


# --------------------------------------------------------------------- Bid
def test_bid_roundtrip_through_payload():
    bid = Bid(agent_id="agent_B", bid=0.82, confidence=0.76, estimated_cost=1.0, reason="本地信息")
    assert Bid.from_payload(bid.to_payload(include_reason=True)) == bid


def test_bid_payload_omits_reason_by_default():
    """reason 是本地解释，默认**不上网**——通信成本不该被解释性文本主导。"""
    bid = Bid(agent_id="agent_B", bid=0.82, confidence=0.76, reason="一段很长的本地解释文本")
    payload = bid.to_payload()
    assert "reason" not in payload
    assert Bid.from_payload(payload).reason == ""


def test_bid_rejects_out_of_range_values():
    with pytest.raises(MalformedBid):
        Bid(agent_id="agent_A", bid=1.5, confidence=0.5)
    with pytest.raises(MalformedBid):
        Bid(agent_id="agent_A", bid=0.5, confidence=-0.1)
    with pytest.raises(MalformedBid):
        Bid(agent_id="agent_A", bid=0.5, confidence=0.5, estimated_cost=-1.0)


def test_bid_from_payload_flags_missing_fields():
    with pytest.raises(MalformedBid):
        Bid.from_payload({"agent_id": "agent_A", "bid": 0.5})


def test_bid_from_payload_flags_bad_type():
    with pytest.raises(MalformedBid):
        Bid.from_payload({"agent_id": "agent_A", "bid": "high", "confidence": 0.5})


def test_bid_weights_score_uses_calibrated_bid():
    bid = Bid(agent_id="agent_A", bid=0.9, confidence=0.9, estimated_cost=1.0)
    weights = BidWeights(alpha=1.0, beta=1.0, gamma=0.0)
    assert weights.score(bid) == pytest.approx(1.8)
    assert weights.score(bid, calibrated_bid=0.2) == pytest.approx(1.1)


# --------------------------------------------------------------------- Calibration
def test_calibration_cold_start_is_identity():
    profile = CalibrationProfile(
        agent_id="agent_A", success_rate=0.1, mean_bid=0.9, history_size=2, min_history=5
    )
    assert profile.is_cold_start is True
    assert profile.calibrate(0.8) == pytest.approx(0.8)


def test_calibration_penalizes_agent_with_bad_history():
    profile = CalibrationProfile(
        agent_id="agent_A", success_rate=0.2, mean_bid=0.8, history_size=10
    )
    # 0.8 * (0.2 / 0.8) = 0.2（epsilon 会带来 ~1e-6 的相对偏差）
    assert profile.calibrate(0.8) == pytest.approx(0.2, abs=1e-4)


def test_calibration_clips_to_upper_bound():
    profile = CalibrationProfile(
        agent_id="agent_A", success_rate=0.95, mean_bid=0.5, history_size=10
    )
    # 0.95 * (0.95 / 0.5) = 1.805 -> clip 到 1.0
    assert profile.calibrate(0.95) == pytest.approx(1.0)


def test_calibration_observe_updates_history():
    profile = CalibrationProfile(agent_id="agent_A")
    profile.observe(0.8, succeeded=True)
    assert profile.history_size == 1
    assert profile.mean_bid == pytest.approx(0.8)
    assert profile.success_rate == pytest.approx(1.0)

    profile.observe(0.6, succeeded=False)
    assert profile.history_size == 2
    assert profile.mean_bid == pytest.approx(0.7)
    assert profile.success_rate == pytest.approx(0.5)


def test_calibration_reset_restores_neutral_state():
    profile = CalibrationProfile(
        agent_id="agent_A", success_rate=0.9, mean_bid=0.9, history_size=9
    )
    profile.reset()
    assert profile.history_size == 0
    assert profile.success_rate == pytest.approx(0.5)
    assert profile.mean_bid == pytest.approx(0.5)


# --------------------------------------------------------------------- Allocation
def test_allocate_picks_highest_score():
    bids = [
        Bid(agent_id="agent_A", bid=0.9, confidence=0.9, estimated_cost=1.0),
        Bid(agent_id="agent_B", bid=0.7, confidence=0.7, estimated_cost=1.0),
    ]
    result = allocate("task-1", bids, weights=BidWeights(alpha=1.0, beta=1.0, gamma=0.0))
    assert result.selected_agent == "agent_A"
    assert result.scores["agent_A"] == pytest.approx(1.8)


def test_calibration_changes_allocation_outcome():
    """核心创新点的实证：校准把"嘴上自信"的 Agent 拉下来。"""
    bids = [
        Bid(agent_id="agent_A", bid=0.9, confidence=0.9, estimated_cost=1.0),
        Bid(agent_id="agent_B", bid=0.7, confidence=0.7, estimated_cost=1.0),
    ]
    weights = BidWeights(alpha=1.0, beta=1.0, gamma=0.0)

    raw = allocate("task-1", bids, weights=weights)
    assert raw.selected_agent == "agent_A"  # 不校准时，原始 bid 高者胜

    profiles = {
        "agent_A": CalibrationProfile(
            agent_id="agent_A", success_rate=0.2, mean_bid=0.9, history_size=10
        ),
        "agent_B": CalibrationProfile(
            agent_id="agent_B", success_rate=0.9, mean_bid=0.7, history_size=10
        ),
    }
    calibrated = allocate("task-1", bids, profiles=profiles, weights=weights)

    assert calibrated.selected_agent == "agent_B"
    assert calibrated.calibrated_bids["agent_A"] == pytest.approx(0.2, abs=1e-4)
    assert calibrated.calibrated_bids["agent_B"] == pytest.approx(0.9, abs=1e-4)


def test_allocate_tie_break_is_deterministic():
    bids = [
        Bid(agent_id="agent_b", bid=0.5, confidence=0.5, estimated_cost=1.0),
        Bid(agent_id="agent_a", bid=0.5, confidence=0.5, estimated_cost=1.0),
    ]
    result = allocate("task-1", bids, weights=BidWeights(gamma=0.0))
    assert result.selected_agent == "agent_a"


def test_allocate_with_no_bids_returns_none():
    result = allocate("task-1", [])
    assert result.selected_agent is None
    assert result.scores == {}


def test_allocate_cost_penalty_changes_choice():
    bids = [
        Bid(agent_id="agent_A", bid=0.8, confidence=0.8, estimated_cost=1.6),
        Bid(agent_id="agent_B", bid=0.7, confidence=0.7, estimated_cost=0.1),
    ]
    weights = BidWeights(alpha=1.0, beta=1.0, gamma=0.5)
    result = allocate("task-1", bids, weights=weights)
    assert result.selected_agent == "agent_B"


# --------------------------------------------------------------------- Cross-check
def _exact_validator(expected):
    def validate(answer):
        if answer == expected:
            return CheckOutcome(ok=True)
        return CheckOutcome(
            ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason=f"期望 {expected}，实际 {answer}"
        )

    return validate


def test_cross_check_passes_on_correct_answer():
    outcome = evaluate_answer(42, _exact_validator(42))
    result = cross_check("agent_A", "agent_B", outcome)
    assert result.status == CheckStatus.PASS
    assert result.objection is None


def test_cross_check_raises_objection_on_verifiable_error():
    outcome = evaluate_answer(41, _exact_validator(42))
    result = cross_check("agent_A", "agent_B", outcome)
    assert result.status == CheckStatus.OBJECTION
    assert result.evidence == FatalErrorKind.F4_VERIFIABLE


def test_evaluate_answer_flags_empty_output_as_f2():
    for empty in (None, "", "   "):
        outcome = evaluate_answer(empty, _exact_validator(42))
        assert outcome.ok is False
        assert outcome.kind == FatalErrorKind.F2_EMPTY


def test_evaluate_answer_flags_validator_crash_as_f3():
    def boom(_answer):
        raise RuntimeError("模拟执行异常")

    outcome = evaluate_answer("任意答案", boom)
    assert outcome.kind == FatalErrorKind.F3_EXECUTION
    assert outcome.verifiable is False


def test_subjective_disagreement_becomes_disputed():
    """开放式问题：校验方不能凭主观意见推翻答案，只能标记 disputed。"""
    outcome = CheckOutcome(ok=False, reason="我觉得这个答案不够好", verifiable=False)
    result = cross_check("agent_C", "agent_B", outcome)
    assert result.status == CheckStatus.DISPUTED
    assert result.objection == "我觉得这个答案不够好"


def test_cross_check_result_roundtrip():
    result = CrossCheckResult(
        checker="agent_A",
        target="agent_B",
        status=CheckStatus.OBJECTION,
        objection="结果与给定约束冲突",
        evidence="constraint_03 violated",
    )
    assert CrossCheckResult.from_payload(result.to_payload()) == result


# --------------------------------------------------------------------- Lock
def test_lock_without_objections():
    results = [CrossCheckResult(checker="agent_A", target="agent_B", status=CheckStatus.PASS)]
    decision = lock("task-1", "agent_B", results)
    assert decision.decision == "lock"
    assert decision.has_objection is False
    assert decision.statuses == {"agent_A": CheckStatus.PASS}


def test_lock_with_objection_is_marked_but_still_locks():
    results = [
        CrossCheckResult(checker="agent_A", target="agent_B", status=CheckStatus.PASS),
        CrossCheckResult(
            checker="agent_C",
            target="agent_B",
            status=CheckStatus.OBJECTION,
            objection="constraint_03 violated",
            evidence=FatalErrorKind.F4_VERIFIABLE,
        ),
    ]
    decision = lock("task-1", "agent_B", results)
    assert decision.decision == "lock_disputed"
    assert decision.has_objection is True
    assert decision.objections == (("agent_C", "constraint_03 violated"),)
    assert decision.to_payload()["objections"] == [["agent_C", "constraint_03 violated"]]


def test_lock_with_disputed_status_is_marked():
    results = [
        CrossCheckResult(
            checker="agent_C",
            target="agent_B",
            status=CheckStatus.DISPUTED,
            objection="无法用明确规则判定",
        )
    ]
    decision = lock("task-1", "agent_B", results)
    assert decision.decision == "lock_disputed"
    assert decision.objections == ()
