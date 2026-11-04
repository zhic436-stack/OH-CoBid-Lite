# -*- coding: utf-8 -*-
"""异议授权：**谁能对哪个任务提异议**（`docs/safety/THREAT-MODEL.md` §3.5）。

## 补的是什么

原文：「**没有「谁能对什么提出异议」的规则。** 任何 `source_agent` 都能对任何
`task_id` 提异议。」

`Objection.source_agent` 是自由字符串。在当前实现里异议由 `run_vdr` 从 `checkers`
本地构造，所以**恰好**受限 —— 但模型本身没写下来，没有一处代码在说「这个来源无权」。

2026-10-28 把规则写成 `ObjectionPolicy`，并在两处接上（F5 合成来源、checker 构造的异议）。

## 这组测试的两块

1. **规则本身**：指派者 / 外人 / 提议者自己 / 任务号不符 / 合成来源越界；
2. **接线**：rejected 的异议必须被**记下来**（`record.unauthorized`），
   而不是静默消失 —— 静默失败是这个仓库反复修过的形状。

## 边界（不能说成「权限系统」）

这是**应用层授权**：管「这条异议该不该被采信」，不管「进程能访问什么资源」。
它防不住被授权的校验者说谎，也防不住消息被丢弃。
"""

from __future__ import annotations

import pytest

from ohcobid.protocol.authorization import (
    SYNTHETIC_SOURCES,
    ObjectionPolicy,
    UnauthorizedObjection,
)
from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind
from ohcobid.protocol.unreachable import F5_UNREACHABLE
from ohcobid.protocol.vdr import ObjectionStatus, run_vdr

TASK = "task-1"
PROPOSER = "agent_A"
CHECKERS = ("agent_B", "agent_C")


def _policy() -> ObjectionPolicy:
    return ObjectionPolicy.for_task(TASK, PROPOSER, [PROPOSER, *CHECKERS])


def _validator(answer):
    if answer == 42:
        return CheckOutcome(ok=True)
    return CheckOutcome(ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="不是 42")


# ---------------------------------------------------------------- 规则本身
def test_assigned_checker_is_allowed() -> None:
    p = _policy()
    for who in CHECKERS:
        assert p.permits(who, "F4_verifiable") is True
    p.check(TASK, "agent_B", "F4_verifiable")   # 不该抛


def test_proposer_is_not_in_the_allowed_set() -> None:
    """提议者不在允许集合里 —— 与 `run_vdr` 选 checkers 的规则一致。"""
    p = _policy()
    assert PROPOSER not in p.allowed_objectors


def test_outsider_is_rejected() -> None:
    p = _policy()
    assert p.permits("agent_Z", "F4_verifiable") is False
    with pytest.raises(UnauthorizedObjection, match="不是本任务指派的校验者"):
        p.check(TASK, "agent_Z", "F4_verifiable")


def test_proposer_cannot_object_to_itself() -> None:
    """提议者对自己提异议 = 自说自话。**错误信息要能直接看懂。**"""
    p = _policy()
    with pytest.raises(UnauthorizedObjection, match="不能对自己提异议"):
        p.check(TASK, PROPOSER, "F4_verifiable")


def test_wrong_task_is_rejected() -> None:
    p = _policy()
    with pytest.raises(UnauthorizedObjection, match="任务"):
        p.check("task-2", "agent_B", "F4_verifiable")


def test_synthetic_transport_source_only_for_f5() -> None:
    """`transport` 是合成来源，**只允许用于 F5** —— 否则它是万能提异议入口。"""
    p = _policy()
    assert p.permits("transport", F5_UNREACHABLE) is True
    assert p.permits("transport", "F4_verifiable") is False
    with pytest.raises(UnauthorizedObjection, match="只允许用于"):
        p.check(TASK, "transport", "F4_verifiable")


def test_synthetic_sources_are_declared() -> None:
    """合成来源必须是**登记的**，不能随便加 —— 加了就等于开了后门。"""
    assert set(SYNTHETIC_SOURCES) == {"transport"}


def test_snapshot_is_auditable_and_contains_no_secrets() -> None:
    snap = _policy().snapshot()
    assert snap["task_id"] == TASK
    assert snap["proposer"] == PROPOSER
    assert snap["allowed_objectors"] == sorted(CHECKERS)
    assert "key" not in repr(snap).lower()


# ---------------------------------------------------------------- 接线
def test_honest_run_has_no_unauthorized_objections() -> None:
    """诚实路径：每条异议都是被指派的校验者提的 —— 一条都不该被拒。"""
    rec = run_vdr(TASK, PROPOSER, 41, list(CHECKERS), _validator,
                  revise=lambda _o, _a: None)
    assert rec.objections
    assert rec.unauthorized == (), f"诚实路径不该有未授权：{rec.unauthorized}"


def test_f5_objection_is_still_admitted() -> None:
    """F5（对端不可达）由 `transport` 注入 —— 它必须**仍然**能进来。"""
    from ohcobid.protocol.unreachable import F5_UNREACHABLE as F5
    rec = run_vdr(TASK, PROPOSER, 42, list(CHECKERS), _validator,
                  execution_error="connect timeout")
    f5s = [o for o in rec.objections if o.category == F5]
    assert f5s, "F5 异议必须被注入并成立"
    assert f5s[0].status == ObjectionStatus.VALIDATED
    assert rec.unauthorized == ()


def test_unauthorized_objection_is_recorded_not_silently_dropped(monkeypatch) -> None:
    """**接线测试**：把策略改成「谁都不许提」，异议必须被**记下来**。

    静默消失是这个仓库反复修过的形状 —— 「被拒了」必须是可看见的结果。
    """
    import ohcobid.protocol.vdr as vdr_mod

    def nobody_allowed(task_id, proposer, agent_ids):
        return ObjectionPolicy(task_id=task_id, allowed_objectors=frozenset(), proposer=proposer)

    monkeypatch.setattr(vdr_mod.ObjectionPolicy, "for_task", staticmethod(nobody_allowed))

    rec = run_vdr(TASK, PROPOSER, 41, list(CHECKERS), _validator,
                  revise=lambda _o, _a: None)

    assert rec.objections == (), "没被授权的异议不该被构造出来"
    assert len(rec.unauthorized) >= 1, "被拒的异议必须留下记录"
    assert any("未获授权" in u for u in rec.unauthorized)
    assert rec.lock_allowed is True, "没有成立的异议 ⇒ 可以锁（但原因写在 unauthorized 里）"


def test_unauthorized_appears_in_payload() -> None:
    """记录要能被序列化出来 —— 否则审计拿不到。"""
    rec = run_vdr(TASK, PROPOSER, 41, list(CHECKERS), _validator,
                  revise=lambda _o, _a: None)
    payload = rec.to_payload()
    assert "unauthorized" in payload
    assert isinstance(payload["unauthorized"], list)
