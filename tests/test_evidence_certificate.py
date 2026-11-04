# -*- coding: utf-8 -*-
"""可重算证据证书：证明「反对必须带证据」不再是「反对必须写个字符串」。

## 这组测试防的是什么

`docs/safety/THREAT-MODEL.md` §3.7 原文承认过：

> 本项目的「反对必须带证据」，实际含义是「**反对必须声明证据引用**」，
> **不是「反对必须出示可验证的证据」**。

`Objection.evidence_ref` 是一个字符串。一个节点写
`evidence_ref="schema:missing:total"` 就能拿到对应的严重度 —— 它不需要真的有那份证据。

2026-10-28 起，每条异议附一张 :class:`EvidenceCertificate`，并且**先重算再采信**。
这组测试逐条验证三道检查，外加「诚实证据必须通过」的反向保证。

## 三道检查各防什么

    ① subject_digest 对得上   → 防张冠李戴（拿 A 题的证据给 B 题用）
    ② rule_id/版本对得上      → 防换规则（宽松规则的结论冒充严格规则的结论）
    ③ 重跑规则后结论一致       → 防凭空编造（压根没跑过，或跑了但结论不同）
"""

from __future__ import annotations

import pytest

from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind
from ohcobid.protocol.evidence import (
    CERT_VERSION,
    EvidenceCertificate,
    MalformedCertificate,
    issue_evidence,
    rule_identity,
    subject_digest,
    verify_evidence,
    verdict_of,
)

TASK = "task-1"
PRODUCERS = frozenset({"agent_B", "agent_C"})


def _validator(answer):
    """规则：答案不是 42 就判 F4。"""
    if answer == 42:
        return CheckOutcome(ok=True)
    return CheckOutcome(ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="不是 42")


def _issue(answer=41, producer="agent_B", validator=_validator):
    from ohcobid.protocol.cross_check import evaluate_answer

    outcome = evaluate_answer(answer, validator)
    return issue_evidence(
        task_id=TASK, answer=answer, outcome=outcome,
        validator=validator, producer=producer,
    )


def _verify(cert, *, answer=41, validator=_validator, producers=PRODUCERS, task_id=TASK):
    return verify_evidence(
        cert, answer=answer, validator=validator, task_id=task_id,
        allowed_producers=producers,
    )


# ---------------------------------------------------------------- 反向保证
def test_honest_certificate_verifies() -> None:
    """诚实签发的证书必须通过 —— 这是「没有修过头」的反向保证。"""
    check = _verify(_issue())
    assert check.ok, check.summary()
    assert check.problems == ()


def test_ok_verdict_round_trips() -> None:
    check = _verify(_issue(answer=42), answer=42)
    assert check.ok, check.summary()


# ---------------------------------------------------------------- ① 张冠李戴
def test_certificate_for_another_answer_is_rejected() -> None:
    """证书说「我审的是 41」，实际答案却是 40 —— 拒。"""
    cert = _issue(answer=41)
    check = _verify(cert, answer=40)
    assert not check.ok
    assert any("答案摘要" in p for p in check.problems)


def test_certificate_for_another_task_is_rejected() -> None:
    cert = _issue()
    check = _verify(cert, task_id="task-2")
    assert not check.ok
    assert any("任务" in p for p in check.problems)


def test_different_types_have_different_digests() -> None:
    """`1` 与 `"1"` 不是同一个答案 —— 摘要必须区分。"""
    assert subject_digest(1) != subject_digest("1")


def test_key_order_does_not_change_the_digest() -> None:
    """但 JSON 键序不该影响摘要，否则同一份答案会被判成两份。"""
    assert subject_digest({"a": 1, "b": 2}) == subject_digest({"b": 2, "a": 1})


# ---------------------------------------------------------------- ② 换规则
def test_certificate_from_another_rule_is_rejected() -> None:
    def other_rule(answer):  # 另一条规则（不同函数 → 不同身份/版本）
        return CheckOutcome(ok=True)

    cert = _issue(validator=other_rule)
    check = _verify(cert, validator=_validator)
    assert not check.ok
    assert any("规则" in p for p in check.problems)


def test_rule_version_is_stable_within_a_rule() -> None:
    """同一条规则两次算出来的版本必须一致，否则诚实证书会自己失效。"""
    assert rule_identity(_validator) == rule_identity(_validator)


# ---------------------------------------------------------------- ③ 凭空编造
def test_forged_verdict_is_rejected_by_recomputation() -> None:
    """**核心**：证书声称 F4，但重跑得到 ok —— 结论对不上，拒。"""
    honest = _issue(answer=41)          # 41 → F4
    forged = EvidenceCertificate(
        task_id=honest.task_id,
        subject_digest=honest.subject_digest,
        rule_id=honest.rule_id,
        rule_version=honest.rule_version,
        verdict="ok",                    # 编造成「通过」
        verifiable=True,
        producer=honest.producer,
    )
    check = _verify(forged, answer=41)
    assert not check.ok
    assert any("重算得到" in p for p in check.problems), check.problems


def test_forged_verifiable_flag_is_rejected() -> None:
    honest = _issue(answer=41)
    forged = EvidenceCertificate(
        task_id=honest.task_id, subject_digest=honest.subject_digest,
        rule_id=honest.rule_id, rule_version=honest.rule_version,
        verdict=honest.verdict, verifiable=False, producer=honest.producer,
    )
    check = _verify(forged, answer=41)
    assert not check.ok
    assert any("verifiable" in p for p in check.problems)


# ---------------------------------------------------------------- 产出者与版本
def test_producer_must_be_an_assigned_checker() -> None:
    cert = _issue(producer="agent_Z")
    check = _verify(cert)
    assert not check.ok
    assert any("不是本任务指派的校验者" in p for p in check.problems)


def test_unsupported_cert_version_is_refused() -> None:
    payload = _issue().to_payload()
    payload["cert_version"] = CERT_VERSION + 1
    with pytest.raises(MalformedCertificate, match="版本"):
        EvidenceCertificate.from_payload(payload)


@pytest.mark.parametrize("missing", [
    "cert_version", "task_id", "subject_digest", "rule_id",
    "rule_version", "verdict", "verifiable", "producer",
])
def test_missing_field_is_refused(missing) -> None:
    payload = _issue().to_payload()
    payload.pop(missing)
    with pytest.raises(MalformedCertificate, match="缺字段"):
        EvidenceCertificate.from_payload(payload)


def test_empty_string_field_is_refused() -> None:
    payload = _issue().to_payload()
    payload["producer"] = "   "
    with pytest.raises(MalformedCertificate, match="非空字符串"):
        EvidenceCertificate.from_payload(payload)


def test_verifiable_must_be_bool() -> None:
    payload = _issue().to_payload()
    payload["verifiable"] = "true"          # 字符串不算
    with pytest.raises(MalformedCertificate, match="布尔"):
        EvidenceCertificate.from_payload(payload)


def test_payload_round_trips() -> None:
    cert = _issue()
    assert EvidenceCertificate.from_payload(cert.to_payload()) == cert


# ---------------------------------------------------------------- 接进 VDR
def test_vdr_attaches_a_verifiable_certificate() -> None:
    """跑一次 VDR，异议上必须带一张**能被重算**的证书。"""
    from ohcobid.protocol.vdr import run_vdr

    rec = run_vdr(TASK, "agent_A", 41, ["agent_B", "agent_C"], _validator,
                  revise=lambda _o, _a: None)
    assert rec.objections, "应当产生异议"
    for o in rec.objections:
        assert o.evidence_cert is not None, f"异议 {o.objection_id} 没有证据证书"
        cert = EvidenceCertificate.from_payload(o.evidence_cert)
        check = verify_evidence(
            cert, answer=41, validator=_validator, task_id=TASK,
            allowed_producers=frozenset({"agent_B", "agent_C"}),
        )
        assert check.ok, f"证书重算失败：{check.summary()}"

    assert rec.evidence_rejected == (), "诚实路径不该有被驳回的证据"


def test_vdr_rejects_objection_whose_evidence_cannot_be_recomputed(monkeypatch) -> None:
    """**接线测试**：证据重算不过的异议必须变成 REJECTED，且**不阻断 Lock**。

    做法是把 `verify_evidence` 换成一个恒失败的版本 —— 这不是「测 mock」，
    而是「测这个失败分支真的接上了」：如果哪天有人把重算那一步删掉，
    这条会因为没有 REJECTED 而失败。
    """
    import ohcobid.protocol.vdr as vdr_mod
    from ohcobid.protocol.evidence import EvidenceCheck
    from ohcobid.protocol.vdr import ObjectionStatus, run_vdr

    def always_fail(*_a, **_k):
        return EvidenceCheck(ok=False, problems=("模拟：证书重算不一致",))

    monkeypatch.setattr(vdr_mod, "verify_evidence", always_fail)

    rec = run_vdr(TASK, "agent_A", 41, ["agent_B"], _validator,
                  revise=lambda _o, _a: None)

    o = rec.objections[0]
    assert o.status == ObjectionStatus.REJECTED, (
        f"证据重算不上，异议不该成立；实际 {o.status}"
    )
    assert o.exit_reason == "evidence_rejected"
    assert any("不可重算" in t for t in rec.evidence_rejected)

    # 被驳回的异议从未 VALIDATED ⇒ 不构成对 Lock 的否决
    assert rec.lock_allowed is True, (
        "证据不成立的异议不该锁住结论 —— 但它也**不该被静默当成通过**，"
        "见 evidence_rejected"
    )
    assert rec.detected_count == 0, "没成立过的异议不计入 detected"
