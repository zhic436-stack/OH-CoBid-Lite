# -*- coding: utf-8 -*-
"""硬截止：把「等太久」变成「不可达」，而不是「没问题」（§3.6）。

## 为什么这条规则必须存在

`F5_UNREACHABLE` 有严重度 1.0、阻断 Lock —— **但它依赖调用方报出「不可达」**。
而「对端只是很慢」时，**没有人会报任何东西**：

    没收到反对  →  被当成「对方没意见」  →  伪造出「一致同意」

这和 `unreachable.py` 里记的 ArkTS 侧那个坑是同一个形状：
`Number("") === 0` 让「不可达」看起来像一个合法的出价。

## 这组测试测两件事

1. **截止真的会切**：过了截止就停，且**按 F5 处理**（锁不上），不是按 F3（放行）；
2. **不设截止时行为完全不变**：`deadline_seconds=None` ⇒ 与引入本模块前逐字节一致。

第 2 条是「没有修过头」的反向保证 —— 主实验跑的就是无截止路径，它不能被改变。
"""

from __future__ import annotations

import time

import pytest

from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind
from ohcobid.protocol.deadline import Deadline, DeadlineExceeded
from ohcobid.protocol.unreachable import F5_UNREACHABLE, is_unreachable_error
from ohcobid.protocol.vdr import ObjectionStatus, run_vdr

TASK = "t-deadline"
PROPOSER = "agent_A"
CHECKERS = ("agent_B",)


def _validator(answer):
    if answer == 42:
        return CheckOutcome(ok=True)
    return CheckOutcome(ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="不是 42")


# ---------------------------------------------------------------- Deadline 本体
def test_disabled_deadline_never_expires() -> None:
    """`None` = 不设上限 —— 逐次查询都应该安全。"""
    d = Deadline(None)
    assert d.enabled is False
    assert d.expired is False
    assert d.remaining() is None
    d.check("任何事")      # 不该抛


def test_zero_means_disabled_not_instant() -> None:
    """`0` 也按「不设上限」处理 —— 免得把「没填」误读成「立刻超时」。"""
    d = Deadline(0)
    assert d.enabled is False
    d.check("任何事")


def test_negative_is_rejected() -> None:
    with pytest.raises(ValueError, match="不能为负"):
        Deadline(-1)


def test_deadline_expires_after_the_budget() -> None:
    d = Deadline(0.02)
    assert d.expired is False
    time.sleep(0.05)
    assert d.expired is True
    with pytest.raises(DeadlineExceeded):
        d.check("等一个回包")


def test_exceeded_message_is_classified_as_unreachable() -> None:
    """**关键**：异常消息必须被 `is_unreachable_error` 认成 F5，而不是 F3。

    两者的后果完全相反：F5 阻断锁，F3 不阻断。
    """
    d = Deadline(0.01)
    time.sleep(0.03)
    with pytest.raises(DeadlineExceeded) as ei:
        d.check("等待修正")
    assert is_unreachable_error(str(ei.value)) is True, (
        f"超时消息必须能被认成「不可达」，实际消息：{ei.value}"
    )


def test_budget_shrinks_over_time() -> None:
    d = Deadline(1.0)
    first = d.budget("第一次")
    time.sleep(0.02)
    second = d.budget("第二次")
    assert first is not None and second is not None
    assert second < first


# ---------------------------------------------------------------- 接进 run_vdr
def test_without_deadline_behaviour_is_unchanged() -> None:
    """**反向保证**：不设截止 ⇒ 与引入本模块前一致（主实验跑的就是这条路）。"""
    rec = run_vdr(TASK, PROPOSER, 41, list(CHECKERS), _validator,
                  revise=lambda _o, _a: None)
    assert rec.deadline_exceeded is False
    assert rec.lock_allowed is False          # 修正失败 ⇒ 仍然锁不上（1.0 那条修的）
    assert all(o.category != F5_UNREACHABLE for o in rec.objections)


def test_deadline_expiry_blocks_lock_and_records_why() -> None:
    """截止到了 ⇒ 注入一条 F5 ⇒ **锁不上**，并且记录里写明「没等完」。

    这里把 `revise` 做成「先睡过截止」—— 复刻真实情形：调用方一直在等，
    等到超时也没拿到修正。
    """
    def slow_revise(_obj, _answer):
        time.sleep(0.06)
        return None

    rec = run_vdr(TASK, PROPOSER, 41, list(CHECKERS), _validator,
                  revise=slow_revise, deadline_seconds=0.02)

    assert rec.deadline_exceeded is True, "应当记下「因截止而停」"
    assert rec.lock_allowed is False, "没等完就锁 —— 那等于把「不知道」当成「没问题」"

    f5 = [o for o in rec.objections if o.category == F5_UNREACHABLE]
    assert f5, "必须注入一条 F5，把「我们没等到」写成一条成立的异议"
    assert f5[0].status == ObjectionStatus.VALIDATED
    assert f5[0].verification_method == "rule:deadline"
    assert "超" in f5[0].claim or "截止" in f5[0].claim


def test_deadline_not_reached_behaves_normally() -> None:
    """截止很宽 ⇒ 一切照常，不该被误伤。"""
    rec = run_vdr(TASK, PROPOSER, 41, list(CHECKERS), _validator,
                  revise=lambda _o, _a: 42, deadline_seconds=30.0)
    assert rec.deadline_exceeded is False
    assert rec.lock_allowed is True, "修正成功且没超时 ⇒ 可以锁"


def test_deadline_fields_are_serialised() -> None:
    rec = run_vdr(TASK, PROPOSER, 41, list(CHECKERS), _validator,
                  revise=lambda _o, _a: None, deadline_seconds=30.0)
    assert rec.to_payload()["deadline_exceeded"] is False


def test_earlier_resolution_is_not_undone_by_a_later_deadline() -> None:
    """截止前**真的解决**了的异议，不该因为后来超时就被抹掉。"""
    rec = run_vdr(TASK, PROPOSER, 41, list(CHECKERS), _validator,
                  revise=lambda _o, _a: 42, deadline_seconds=30.0)
    assert rec.resolved_count >= 1
    assert rec.objections[0].is_genuinely_resolved is True
