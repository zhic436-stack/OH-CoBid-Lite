"""VDR 单元测试：测的是**理论假设**，不是代码行数。

对应会诊给定的四组验收清单：
  1. 状态机完整性 —— 生命周期只能单向走，非法跳转必须抛错（审计链不可断）
  2. 阻断判据     —— 有效且高权重才阻断；无证据不阻断；低可信只记录；已解决不阻断
  3. history 指标 —— resolved_count / detected_count 不能被 ARCHIVED 吃掉
  4. 终止性       —— MAX_ROUNDS / RESOLUTION_BUDGET 生效，恶意循环异议不能无限运行
"""

from __future__ import annotations

import json

import pytest

from ohcobid.protocol import vdr
from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind

S = vdr.ObjectionStatus


# ---------------------------------------------------------------- 测试替身

def json_array_validator(answer):
    """真实场景里会有的规则校验器：答案必须是 JSON 数组。"""
    try:
        data = json.loads(answer) if isinstance(answer, str) else answer
    except Exception:  # noqa: BLE001
        return CheckOutcome(ok=False, kind=FatalErrorKind.F1_SCHEMA, reason="不是合法 JSON")
    if not isinstance(data, list):
        return CheckOutcome(ok=False, kind=FatalErrorKind.F1_SCHEMA, reason="顶层不是数组")
    return CheckOutcome(ok=True)


def broken_validator(_answer):
    """校验器自己坏了 → F3 → 不可验证。"""
    raise RuntimeError("validator 不可用")


class SameClaimValidator:
    """反复提**同一条**异议的 Agent。"""

    def __call__(self, _answer):
        return CheckOutcome(ok=False, kind=FatalErrorKind.F1_SCHEMA, reason="固定说法")


class WhackAMoleValidator:
    """恶意 Agent：每被问一次就换一个说法，永远"还有问题"。"""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, _answer):
        self.calls += 1
        return CheckOutcome(
            ok=False,
            kind=FatalErrorKind.F4_VERIFIABLE,
            reason="第 {0} 次发现问题".format(self.calls),
        )


def make_objection(severity: float = 0.9, status: str = S.VALIDATED, history=None):
    return vdr.Objection(
        objection_id="O-test",
        task_id="t",
        source_agent="agent_B",
        target_agent="agent_A",
        round=1,
        category="F1_schema",
        claim="claim",
        severity=severity,
        verification_method="rule:validator",
        evidence_ref="F1_schema",
        status=status,
        history=list(history if history is not None else []),
    )


# ---------------------------------------------------------------- 1 状态机

def test_lifecycle_is_linear():
    o = make_objection(status=S.OPEN, history=[S.OPEN])
    for nxt in (S.VERIFYING, S.VALIDATED, S.RESOLVED, S.ARCHIVED):
        o.transition(nxt)
    assert o.history == [S.OPEN, S.VERIFYING, S.VALIDATED, S.RESOLVED, S.ARCHIVED]
    assert o.status == S.ARCHIVED


@pytest.mark.parametrize(
    "current,next_status",
    [
        (S.ARCHIVED, S.OPEN),      # 归档不得复活
        (S.ARCHIVED, S.VALIDATED),
        (S.OPEN, S.RESOLVED),      # 跳过验证 = 没有证据
        (S.OPEN, S.ARCHIVED),
        (S.VALIDATED, S.OPEN),
        (S.RESOLVED, S.VALIDATED),
    ],
)
def test_illegal_transitions_are_rejected(current, next_status):
    o = make_objection(status=current, history=[current])
    with pytest.raises(vdr.IllegalTransition):
        o.transition(next_status)


def test_transition_same_status_is_idempotent():
    o = make_objection(status=S.VALIDATED, history=[S.OPEN, S.VERIFYING, S.VALIDATED])
    o.transition(S.VALIDATED)
    assert o.history == [S.OPEN, S.VERIFYING, S.VALIDATED]


def test_archived_is_terminal():
    assert vdr.LEGAL_TRANSITIONS[S.ARCHIVED] == frozenset()


# ---------------------------------------------------------------- 2 阻断判据

def test_blocking_requires_validated_and_sufficient_weight():
    assert vdr.is_blocking(make_objection(severity=0.9)) is True
    assert vdr.is_blocking(make_objection(severity=0.9, status=S.RESOLVED)) is False
    assert vdr.is_blocking(make_objection(severity=0.9, status=S.ARCHIVED)) is False
    assert vdr.is_blocking(make_objection(severity=0.9, status=S.VERIFYING)) is False


def test_blocking_threshold_boundary():
    assert vdr.is_blocking(make_objection(severity=0.6)) is True       # 等于阈值 → 阻断
    assert vdr.is_blocking(make_objection(severity=0.59)) is False


def test_low_reliability_records_but_does_not_block():
    """低可信反对只记录、不阻断（reliability 只在 G4_reliability 扩展臂里非 1）。"""
    o = make_objection(severity=0.9)
    assert vdr.is_blocking(o, reliability=0.5) is False
    assert vdr.is_blocking(o, domain_match=0.5) is False
    assert vdr.effective_weight(o, reliability=0.5) == pytest.approx(0.45)


def test_objection_without_evidence_does_not_block():
    """无证据的反对 → DISPUTED → 只记录、不阻断。"""
    rec = vdr.run_vdr(
        task_id="t",
        proposer="agent_A",
        original_answer='["1", "4"]',
        checkers=["agent_B", "agent_C"],
        validator=broken_validator,
        revise=lambda _o, _a: '["1", "4"]',
    )
    assert rec.objections == ()
    assert rec.disputed == 2
    assert rec.lock_allowed is True
    assert rec.detected_and_resolved_rate is None


def test_severity_table_covers_f1_to_f4():
    assert vdr.severity_of(FatalErrorKind.F2_EMPTY) == 1.0
    assert vdr.severity_of(FatalErrorKind.F1_SCHEMA) == 0.9
    assert vdr.severity_of(FatalErrorKind.F4_VERIFIABLE) == 0.8
    assert vdr.severity_of(FatalErrorKind.F3_EXECUTION) == 0.3
    assert vdr.severity_of("unknown") == vdr.DEFAULT_SEVERITY


# ---------------------------------------------------------------- 3 history 指标

def _resolved_run():
    return vdr.run_vdr(
        task_id="t",
        proposer="agent_A",
        original_answer="答案是 1 和 4",
        checkers=["agent_B", "agent_C"],
        validator=json_array_validator,
        revise=lambda _o, _a: '["1", "4"]',
    )


def test_resolution_closes_every_objection_from_the_same_round():
    """回归：修正成功必须把**同轮所有**针对旧答案的异议一并关闭。

    demo 第一版只关了被选中的那一条，导致「修正成功却仍然阻断 Lock」。
    """
    rec = _resolved_run()
    assert rec.detected_count == 2
    assert rec.resolved_count == 2
    assert rec.unresolved_at_lock == 0
    assert rec.lock_allowed is True
    assert rec.detected_and_resolved_rate == pytest.approx(1.0)


def test_metrics_are_counted_from_history_not_current_status():
    """回归：RESOLVED 之后立刻 ARCHIVED，若按 status 计数会永远统计成 0。"""
    rec = _resolved_run()
    assert all(o.status == S.ARCHIVED for o in rec.objections)
    assert rec.resolved_count == 2
    assert rec.validated_count == 2
    assert S.RESOLVED in rec.objections[0].history


def test_unresolved_objection_forbids_lock():
    """两条同源异议（B / C 各一条，ID 因 checker 不同而不同），修正失败 ⇒ 都不算解决。

    ⚠️ 2026-10-28：`unresolved_at_lock` 由 **1 → 2**。
    原来它只数「锁定时仍在 VALIDATED 的」，于是那条被归档的（= 放弃）**漏计**；
    `fault_injection.py` 里早就记过同一处漏计（见那里的 `detected_not_resolved`）。
    现在用 `blocks_lock` 按历史算，两条都算未解决 —— 数字变大，但这是对的。
    """
    rec = vdr.run_vdr(
        task_id="t",
        proposer="agent_A",
        original_answer="答案是 1 和 4",
        checkers=["agent_B", "agent_C"],
        validator=json_array_validator,
        revise=lambda _o, _a: None,
    )
    assert rec.lock_allowed is False
    assert rec.unresolved_at_lock == 2, (
        "两条异议都成立过、都没被解决（一条被归档=放弃，一条仍挂着），"
        "Lock 门槛必须把两条都算进去"
    )
    assert rec.resolved_count == 0
    assert rec.detected_and_resolved_rate == pytest.approx(0.0)


def test_rate_is_none_when_no_valid_objection():
    rec = vdr.run_vdr(
        task_id="t",
        proposer="agent_A",
        original_answer='["1", "4"]',
        checkers=["agent_B"],
        validator=json_array_validator,
        revise=lambda _o, _a: None,
    )
    assert rec.detected_count == 0
    assert rec.detected_and_resolved_rate is None


def test_record_keeps_the_four_audit_fields():
    rec = _resolved_run()
    payload = rec.to_payload()
    for key in ("original_answer", "objections", "revision", "revalidation"):
        assert key in payload
    assert payload["original_answer"] == "答案是 1 和 4"
    assert payload["revision"] == '["1", "4"]'
    assert payload["revalidation"]["ok"] is True
    first = payload["objections"][0]
    assert first["history"][0] == S.OPEN
    assert first["evidence_ref"] == FatalErrorKind.F1_SCHEMA
    assert first["verification_method"] == "rule:validator"


# ---------------------------------------------------------------- 4 终止性

def test_same_objection_cannot_be_reopened():
    rec = vdr.run_vdr(
        task_id="t",
        proposer="agent_A",
        original_answer="x",
        checkers=["agent_B"],
        validator=SameClaimValidator(),
        revise=lambda _o, _a: None,
        max_rounds=5,
        resolution_budget=3,
    )
    assert len(rec.objections) == 1          # 内容哈希去重，反复提也只算一条
    assert rec.rounds <= 5
    assert rec.resolution_attempts <= 3


@pytest.mark.parametrize("max_rounds", [1, 2, 3, 5])
@pytest.mark.parametrize("budget", [0, 1, 2, 3])
def test_malicious_agent_cannot_loop_forever(max_rounds, budget):
    """恶意 Agent 不停说"还有问题"，系统必须有界终止。"""
    rec = vdr.run_vdr(
        task_id="t",
        proposer="agent_A",
        original_answer="x",
        checkers=["agent_B"],
        validator=WhackAMoleValidator(),
        revise=lambda _o, _a: "y",
        max_rounds=max_rounds,
        resolution_budget=budget,
    )
    assert rec.rounds <= max_rounds
    assert rec.resolution_attempts <= budget


def test_defaults_are_hard_caps():
    assert vdr.MAX_ROUNDS == 2
    assert vdr.RESOLUTION_BUDGET == 1
    rec = vdr.run_vdr(
        task_id="t",
        proposer="agent_A",
        original_answer="x",
        checkers=["agent_B", "agent_C"],
        validator=WhackAMoleValidator(),
        revise=lambda _o, _a: "y",
    )
    assert rec.rounds <= vdr.MAX_ROUNDS
    assert rec.resolution_attempts <= vdr.RESOLUTION_BUDGET


def test_no_reviser_means_no_resolution_attempt():
    rec = vdr.run_vdr(
        task_id="t",
        proposer="agent_A",
        original_answer="x",
        checkers=["agent_B"],
        validator=SameClaimValidator(),
        revise=None,
    )
    assert rec.resolution_attempts == 0
    assert rec.lock_allowed is False


@pytest.mark.parametrize(
    "kwargs",
    [{"max_rounds": 0}, {"resolution_budget": -1}],
)
def test_invalid_parameters_raise(kwargs):
    with pytest.raises(ValueError):
        vdr.run_vdr(
            task_id="t",
            proposer="agent_A",
            original_answer="x",
            checkers=["agent_B"],
            validator=json_array_validator,
            **kwargs,
        )
