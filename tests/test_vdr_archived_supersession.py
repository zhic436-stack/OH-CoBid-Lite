
"""归档后继（评审 06）：ARCHIVED 不可复活，但可以「以新异议形式重新提出」。

这份测试守两条互相拉扯的要求：

1. **归档之后新证据不能被忽略** —— 否则一条被超预算归档的异议永远消失；
2. **但也不能无限续命** —— 否则恶意 Agent 不断补「新证据」就能把结论永久卡住。

解法：原异议永远 `ARCHIVED`（状态机里 `ARCHIVED: frozenset()`，没有出边），
新异议是独立的一条，用 `supersedes` 指回它；代次上限默认 1。
"""

from __future__ import annotations

import pytest

from ohcobid.protocol.vdr import (
    DEFAULT_MAX_SUPERSESSION_CHAIN,
    ExitReason,
    Objection,
    ObjectionStatus,
    reopen_as_new,
    supersession_depth,
)


def _obj(
    oid: str = "O1",
    *,
    claim: str = "答案与期望不符",
    status: str = ObjectionStatus.ARCHIVED,
    exit_reason: str | None = ExitReason.BUDGET_EXHAUSTED,
    supersedes: str = "",
) -> Objection:
    obj = Objection(
        objection_id=oid,
        task_id="math_001",
        source_agent="agent_B",
        target_agent="agent_A",
        round=1,
        category="F4_VERIFIABLE",
        claim=claim,
        severity=0.8,
        verification_method="numeric_exact",
        evidence_ref="evidence/a.json",
        supersedes=supersedes,
    )
    # **必须走合法路径**：OPEN → VERIFYING → VALIDATED → ARCHIVED。
    # 不能一步 OPEN → ARCHIVED —— 状态机不允许，这正是「归档必须经过验证」的保证。
    if status == ObjectionStatus.OPEN:
        return obj
    obj.transition(ObjectionStatus.VERIFYING)
    obj.transition(
        ObjectionStatus.REJECTED if status == ObjectionStatus.REJECTED else ObjectionStatus.VALIDATED
    )
    obj.transition(status, exit_reason=exit_reason)
    return obj


def _archive(obj: Objection, exit_reason: str = ExitReason.BUDGET_EXHAUSTED) -> Objection:
    """把一条异议沿合法路径推到 ARCHIVED。"""
    if obj.status == ObjectionStatus.ARCHIVED:
        return obj
    if obj.status == ObjectionStatus.OPEN:
        obj.transition(ObjectionStatus.VERIFYING)
        obj.transition(ObjectionStatus.VALIDATED)
    elif obj.status == ObjectionStatus.VERIFYING:
        obj.transition(ObjectionStatus.VALIDATED)
    elif obj.status in (ObjectionStatus.REJECTED, ObjectionStatus.RESOLVED):
        pass  # 这两态本来就只能去 ARCHIVED
    obj.transition(ObjectionStatus.ARCHIVED, exit_reason=exit_reason)
    return obj


# ---------------------------------------------------------------- 状态机本体
def test_archived_is_terminal():
    """ARCHIVED 没有任何出边 —— 这是「不复活」的机器保证。"""
    from ohcobid.protocol.vdr import LEGAL_TRANSITIONS

    assert LEGAL_TRANSITIONS[ObjectionStatus.ARCHIVED] == frozenset()


def test_transition_out_of_archived_raises():
    from ohcobid.protocol.vdr import IllegalTransition

    obj = _obj()
    with pytest.raises(IllegalTransition):
        obj.transition(ObjectionStatus.OPEN)


# ---------------------------------------------------------------- 派生新异议
def test_reopen_creates_new_objection_and_leaves_original_archived():
    original = _obj()
    by_id = {original.objection_id: original}

    fresh = reopen_as_new(
        original,
        round=2,
        claim="补跑后发现答案应为 41（原期望 44），差异可复核",
        evidence_ref="evidence/b.json",
        by_id=by_id,
    )

    assert fresh.objection_id != original.objection_id
    assert fresh.status == ObjectionStatus.OPEN
    assert fresh.supersedes == original.objection_id
    assert fresh.history == [ObjectionStatus.OPEN]
    # 原异议一个字段都没被动过
    assert original.status == ObjectionStatus.ARCHIVED
    assert original.supersedes == ""


def test_reopen_requires_archived_source():
    obj = _obj(status=ObjectionStatus.OPEN, exit_reason=None)
    with pytest.raises(ValueError, match="只能从已归档"):
        reopen_as_new(obj, round=2, claim="随便", evidence_ref="e", by_id={obj.objection_id: obj})


def test_reopen_rejects_duplicate_content():
    """内容完全一样 ⇒ 撞回同一个 ID ⇒ 明确报错，而不是悄悄返回旧对象。

    注意这里必须用**真实的内容哈希 ID**：`objection_id` 由
    `_objection_id(task, source, target, category, claim)` 算出，
    所以「同一条 claim 重新提出」会精确撞回同一个 ID。
    """
    from ohcobid.protocol.vdr import _objection_id

    real_id = _objection_id("math_001", "agent_B", "agent_A", "F4_VERIFIABLE", "答案与期望不符")
    original = _obj(oid=real_id)
    by_id = {real_id: original}
    with pytest.raises(ValueError, match="已经存在"):
        reopen_as_new(
            original, round=2, claim=original.claim,
            evidence_ref="evidence/again.json", by_id=by_id,
        )


def test_reopen_chain_is_capped():
    """代次上限：默认 1 代。第 2 次重新提出必须被拒。"""
    gen0 = _obj(oid="O0", claim="原始理由")
    by_id = {gen0.objection_id: gen0}
    gen1 = reopen_as_new(gen0, round=2, claim="第一代新证据", evidence_ref="e1", by_id=by_id)
    by_id[gen1.objection_id] = gen1
    _archive(gen1)

    assert supersession_depth(gen1, by_id) == 1
    with pytest.raises(ValueError, match="代次超限"):
        reopen_as_new(gen1, round=3, claim="第二代新证据", evidence_ref="e2", by_id=by_id)


def test_depth_of_non_successor_is_zero():
    obj = _obj()
    assert supersession_depth(obj, {obj.objection_id: obj}) == 0


def test_depth_detects_cycle():
    a = _obj(oid="A", supersedes="B")
    b = _obj(oid="B", supersedes="A")
    with pytest.raises(ValueError, match="环"):
        supersession_depth(a, {"A": a, "B": b})


def test_depth_detects_missing_parent():
    a = _obj(oid="A", supersedes="NOPE")
    with pytest.raises(ValueError, match="不存在"):
        supersession_depth(a, {"A": a})


def test_payload_exposes_supersedes():
    original = _obj()
    by_id = {original.objection_id: original}
    fresh = reopen_as_new(
        original, round=2, claim="新证据", evidence_ref="e", by_id=by_id
    )
    payload = fresh.to_payload()
    assert payload["supersedes"] == original.objection_id
    assert original.to_payload()["supersedes"] == ""


def test_default_chain_is_one():
    assert DEFAULT_MAX_SUPERSESSION_CHAIN == 1
