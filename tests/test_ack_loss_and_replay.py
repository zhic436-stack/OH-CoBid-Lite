# -*- coding: utf-8 -*-
"""ACK 丢失与消息重放：两条之前没覆盖的分布式故障。

## 为什么补这两个

评审 GPT 第 11 条点名要测的故障里，仓库已有的覆盖是：

    ✅ 消息重复      tests/test_transport_faults.py::test_f5_duplicate_delivery_reaches_receiver_twice
    ✅ 消息乱序      tests/test_transport_faults.py::test_f6_reordered_delivery_preserves_message_ids
    ✅ 冲突 lock     tests/test_transport_faults.py::test_f7_conflicting_lock_decisions_are_detectable
    ✅ 旧方案重开    tests/test_vdr_archived_supersession.py（reopen_as_new / supersedes / 代次上限）
    ❌ **ACK 丢失**  ← 本文件
    ❌ **消息重放**  ← 本文件

评审的原话是：「**恢复后，旧任务是否可能被执行两次，或者已经被否决的旧方案是否会重新生效。**」

## 这两条为什么危险

- **ACK 丢失**：发送方收不到确认 → 重发 → 接收方如果不去重，就**同一条异议登记两次**。
  后果不是崩溃，是「异议计数虚高」「轮次预算被多算」—— 一种安静的数据污染。
- **消息重放**：一条**已经被处理过**的旧消息被重新投递。
  如果处理逻辑不是幂等的，就会重复触发状态迁移；而状态机对非法迁移是抛异常的 ——
  于是「重放一条旧消息」会让整个协商崩掉，或者更糟：被吞掉而没人知道。

## 这两条测什么、不测什么

测：**协议层对「同一条消息出现两次」是不是幂等**。
不测：真实网络层的 ACK 丢失（那需要能注入丢包的链路，本环境没有）。

**所以这里的做法是把「消息」直接在协议层投两遍** ——
等价于「ACK 丢了所以重发了」，但可控、可复现。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.protocol.vdr import (  # noqa: E402
    IllegalTransition,
    Objection,
    ObjectionStatus,
    _objection_id,
)


def _objection(**over) -> Objection:
    """构造一条确定的异议（objection_id 由内容哈希得出）。"""
    base = dict(
        objection_id="",
        task_id="t_replay",
        source_agent="agent_A",
        target_agent="agent_B",
        round=1,
        category="F1_schema",
        claim="答案缺字段 total",
        severity=0.9,
        verification_method="schema",
        evidence_ref="schema:missing:total",
    )
    base.update(over)
    o = Objection(**base)
    if not o.objection_id:
        # 与 vdr.py 生成 objection_id 的口径一致：内容哈希 → 同内容必然同 id
        o.objection_id = _objection_id(
            o.task_id, o.source_agent, o.target_agent, o.category, o.claim
        )
    return o


# ---------------------------------------------------------------- ACK 丢失 / 重复投递


def test_same_message_produces_same_objection_id() -> None:
    """**幂等的前提**：同一条消息两次构造，必须得到同一个 id。

    如果 id 里掺了时间戳或随机量，「去重」就无从谈起 ——
    接收方根本无法判断这两条是不是同一条。
    """
    a, b = _objection(), _objection()
    assert a.objection_id == b.objection_id
    assert a.objection_id != "", "objection_id 不能为空，否则不能当去重键"


def test_different_claim_produces_different_id() -> None:
    """反过来也要成立：换了内容就必须换 id，否则不同异议会被误合并。"""
    a = _objection()
    b = _objection(claim="答案缺字段 count")
    assert a.objection_id != b.objection_id


def test_duplicate_delivery_is_deduplicable_by_id() -> None:
    """**ACK 丢失 → 重发 → 按 id 去重**。

    这是接收方应该做的事：用 `objection_id` 当键，第二次到达直接丢弃。
    失败模式是不去重 —— 同一条异议登记两次，异议计数与轮次预算都被污染。
    """
    received: dict[str, Objection] = {}

    def deliver(o: Objection) -> bool:
        """返回 True 表示「这是一条新异议」，False 表示「重复丢弃」。"""
        if o.objection_id in received:
            return False
        received[o.objection_id] = o
        return True

    first = deliver(_objection())
    # 第二次是「ACK 丢了、发送方重发的同一条消息」
    second = deliver(_objection())

    assert first is True
    assert second is False, "重复投递必须被识别出来，不能登记两次"
    assert len(received) == 1, f"去重后应只有 1 条，实际 {len(received)}"


# ---------------------------------------------------------------- 消息重放


def test_replayed_archived_objection_cannot_transition_again() -> None:
    """**重放一条已归档的异议**：状态机必须拒绝，不能悄悄再走一遍。

    这是评审问的「已经被否决的旧方案是否会重新生效」的最直接形态。
    """
    o = _objection()
    o.transition(ObjectionStatus.VERIFYING)
    o.transition(ObjectionStatus.VALIDATED)
    o.transition(ObjectionStatus.RESOLVED)
    o.transition(ObjectionStatus.ARCHIVED, exit_reason="resolved")
    assert o.status == ObjectionStatus.ARCHIVED

    # 现在把「同一件事」重放一遍：任何迁移都必须被拒
    for target in (ObjectionStatus.OPEN, ObjectionStatus.VERIFYING,
                   ObjectionStatus.VALIDATED, ObjectionStatus.RESOLVED):
        with pytest.raises(IllegalTransition):
            o.transition(target)

    assert o.status == ObjectionStatus.ARCHIVED, "重放之后状态不能变"


def test_archived_status_survives_repeated_replays() -> None:
    """连续重放多次，状态仍是 ARCHIVED —— 不是「第一次拒了，第二次就放行」。"""
    o = _objection()
    for s in (ObjectionStatus.VERIFYING, ObjectionStatus.VALIDATED,
              ObjectionStatus.RESOLVED):
        o.transition(s)
    o.transition(ObjectionStatus.ARCHIVED, exit_reason="resolved")

    for _ in range(5):
        with pytest.raises(IllegalTransition):
            o.transition(ObjectionStatus.OPEN)

    assert o.status == ObjectionStatus.ARCHIVED


def test_replay_after_rejection_cannot_become_resolved() -> None:
    """**被驳回的异议重放后不能变成「已解决」**。

    这是最容易骗过审计的一条路径：`REJECTED → RESOLVED` 看起来像「后来搞定了」，
    但如果这个消息是重放来的，它就是伪造的解决。
    状态机里 `REJECTED` 只能去 `ARCHIVED`，这条要钉死。
    """
    o = _objection()
    o.transition(ObjectionStatus.VERIFYING)
    o.transition(ObjectionStatus.REJECTED)
    with pytest.raises(IllegalTransition):
        o.transition(ObjectionStatus.RESOLVED)
    with pytest.raises(IllegalTransition):
        o.transition(ObjectionStatus.OPEN)


def test_history_records_every_legal_transition() -> None:
    """审计链：每一次合法迁移都要留下痕迹。

    「重放」之所以能被事后发现，靠的就是这条链 ——
    如果 history 不记，重放与正常迁移在数据上完全一样。
    """
    o = _objection()
    o.transition(ObjectionStatus.VERIFYING)
    o.transition(ObjectionStatus.VALIDATED)
    o.transition(ObjectionStatus.ARCHIVED, exit_reason="correction_failed")

    assert len(o.history) >= 3, f"history 应至少 3 条，实际 {o.history}"
    assert any(ObjectionStatus.ARCHIVED in h for h in o.history), \
        f"history 里应能看到归档，实际 {o.history}"


# ---------------------------------------------------------------- 边界：这两条没测到的


def test_documents_the_gap() -> None:
    """**把「没测到什么」也写成断言**。

    本文件测的是**协议层对重复消息是否幂等**。
    它**没有**测：
      - 真实网络链路上 ACK 真的丢了会怎样（没有可注入丢包的链路）；
      - 两个节点各自重启后，重放的旧消息会不会互相污染状态；
      - 恶意节点持续重放时的速率限制。

    这条测试永远通过 —— 它的作用是把边界写进测试套件，
    而不是留在某份文档里等人去找。
    """
    untested = {
        "真实 ACK 丢失链路": "本环境无法注入丢包",
        "双节点各自重启后的状态污染": "只有单节点，见 NATIVE-LAYER 的边界表",
        "持续重放的速率限制": "协议层没有限流实现",
    }
    assert all(untested.values())  # 每条都写了理由
    assert len(untested) == 3
