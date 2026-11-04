# -*- coding: utf-8 -*-
"""入站限流的测试。

## 对应 `docs/safety/THREAT-MODEL.md` 第 3.4 条

**没有入站限流** —— `rate_limit` 只存在于 `openai_compatible.py`，
那是限制我们调 LLM 的速率，不是限制别人打我们。

`RateLimitedTransport` 是补上这一条的最小实现：一个包装层，按发送方令牌桶限速。

## 这个文件测什么

1. **单节点洪泛被压住** —— 这正是它存在的理由；
2. **没有误伤**：正常速率下一条不丢（一个全丢的限流器没有用）；
3. **按发送方隔离**：一个吵闹的节点不能饿死别人（全局限速正好是攻击者想要的）；
4. **超额丢弃是可见的** —— 静默丢包的限流器与没有限流器一样危险；
5. **它与被包装的传输对上层透明**（node_id 一致、出站不限）。

## 不测什么（说明在测试里，不在文档里等人去找）

- 伪造 `sender` 的洪泛（换个名字就是新配额）—— 要身份认证，见威胁模型 3.1；
- 慢速持续滥用（速率在预算内但内容有害）；
- 分布式洪泛（很多节点各发一点）。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.transport.base import Message, Transport  # noqa: E402
from ohcobid.transport.loopback import LoopbackNetwork  # noqa: E402
from ohcobid.transport.ratelimit import RateLimitedTransport  # noqa: E402


def _msg(sender: str, receiver: str, task: str = "t1") -> Message:
    return Message(
        kind="bid",
        sender=sender,
        receiver=receiver,
        task_id=task,
        message_id=f"m-{sender}-{time.monotonic_ns()}",
        payload={"value": 1},
    )


def _pair(rate: float = 1000.0, burst: float = 1000.0):
    """建一个双节点网络，把 **接收端** 包上限流，返回 (外层, 原始接收端, 发送端)。

    ⚠️ **两处容易写错的地方，都是我自己踩过的：**

    ① `b_raw` **不能** `start()` —— 基类的 `start()` 会起一个接收线程，
       把 `_wire_get` 里的消息全抽进 `b_raw._inbox`。
       于是包装层的 `b._wire_get()` 什么都读不到（消息已经被 inner 自己吞了）。
       要限流，就必须**由包装层直接读 inner 的线缆**，inner 不能有自己的接收循环。

    ② 包装层自己**必须** `start()` —— `send()` 检查的是 `self._running`。
       第一版我只 `start()` 了 inner，结果所有发送都报「未启动」。
    """
    net = LoopbackNetwork()
    # require_ack=False：接收端**没有**接收循环（限流层直接读线缆），
    # 所以没人回 ACK。本文件测的是限流，不是 ACK —— 开着它只会让每条 send 等超时。
    a = net.node("agent_A", require_ack=False)   # 发送方（不限流）
    b_raw = net.node("agent_B", require_ack=False)  # 接收方原始 —— **不启动**
    b = RateLimitedTransport(b_raw, per_sender_rate=rate, burst=burst)
    b.start()                        # ← 包装层启动（只置自己的 _running）
    a.start()
    return b, b_raw, a


# ---------------------------------------------------------------- 基本正确性


def test_wraps_a_transport_and_keeps_node_id() -> None:
    """包装层对上层透明：node_id 必须与被包装的一致。"""
    b, b_raw, _ = _pair()
    assert isinstance(b, Transport)
    assert b.node_id == b_raw.node_id == "agent_B"
    assert b.inner is b_raw


def test_normal_rate_loses_nothing() -> None:
    """**没有误伤** —— 一个全丢的限流器没有用。"""
    b, b_raw, a = _pair(rate=1000.0, burst=1000.0)
    for _ in range(20):
        assert a.send(_msg("agent_A", "agent_B")).ok

    got = []
    while True:
        m = b._wire_get(timeout=0.2)
        if m is None:
            break
        got.append(m)

    assert len(got) == 20, f"正常速率下应收到 20 条，实际 {len(got)}"
    assert b.rl_stats.dropped == 0
    assert b.rl_stats.passed == 20


def test_flood_is_throttled() -> None:
    """**它存在的理由**：单节点高速洪泛被压到预算内。"""
    # 速率 5/s、突发 5 —— 一次灌 100 条，绝大多数应被丢
    b, b_raw, a = _pair(rate=5.0, burst=5.0)
    for _ in range(100):
        a.send(_msg("agent_A", "agent_B"))

    got = 0
    while True:
        m = b._wire_get(timeout=0.02)
        if m is None:
            break
        got += 1

    assert got <= 6, f"洪泛应被压到突发量附近，实际放行 {got}"
    assert b.rl_stats.dropped >= 90, f"应丢弃绝大多数，实际 {b.rl_stats.dropped}"
    assert "agent_A" in b.rl_stats.limited_senders


def test_drops_are_visible_in_stats() -> None:
    """**静默丢包的限流器与没有限流器一样危险。**

    上层必须能分辨「消息丢了是因为网络」还是「因为被限流」。
    """
    b, b_raw, a = _pair(rate=2.0, burst=2.0)
    for _ in range(20):
        a.send(_msg("agent_A", "agent_B"))
    while b._wire_get(timeout=0.01) is not None:
        pass

    d = b.rl_stats.to_dict()
    assert d["rate_limited_dropped"] > 0
    assert d["rate_limited_passed"] > 0
    assert d["rate_limited_senders"] == ["agent_A"]


# ---------------------------------------------------------------- 按发送方隔离


def test_reasonable_sender_is_not_starved_by_a_flooder() -> None:
    """**按发送方限速，不是全局**。

    全局限速会让一个吵闹的节点饿死其他所有人 —— 那不是防护，那正好是攻击者想要的效果。
    """
    net = LoopbackNetwork()
    # 同上：require_ack=False，否则每条 send 都在等一个永远不会来的 ACK
    flooder = net.node("flooder", require_ack=False)
    polite = net.node("polite", require_ack=False)
    rx_raw = net.node("rx", require_ack=False)
    rx = RateLimitedTransport(rx_raw, per_sender_rate=5.0, burst=5.0)
    for t in (flooder, polite, rx):
        t.start()

    # 吵闹的节点先灌满
    for _ in range(100):
        flooder.send(_msg("flooder", "rx"))
    # 礼貌节点发 3 条
    for _ in range(3):
        polite.send(_msg("polite", "rx"))

    got = []
    while True:
        m = rx._wire_get(timeout=0.05)
        if m is None:
            break
        got.append(m)

    polite_got = [m for m in got if m.sender == "polite"]
    assert len(polite_got) == 3, (
        f"礼貌节点的 3 条不应被洪泛者挤掉，实际 {len(polite_got)} 条；"
        f"总收到 {len(got)} 条"
    )


# ---------------------------------------------------------------- 透明度


def test_outbound_is_not_rate_limited() -> None:
    """出站不限 —— 限流是防御别人的，不是防自己的。"""
    net = LoopbackNetwork()
    a_raw = net.node("agent_A", require_ack=False)
    a = RateLimitedTransport(a_raw, per_sender_rate=1.0, burst=1.0)
    b = net.node("agent_B", require_ack=False)
    a.start()      # ← 启动**包装层**（第一版我启的是 a_raw，于是 send 报「未启动」）
    b.start()

    ok = sum(1 for _ in range(30) if a.send(_msg("agent_A", "agent_B")).ok)
    assert ok == 30, f"出站不应被限，实际只发出 {ok} 条"


def test_constructor_validates_arguments() -> None:
    """参数校验 —— 配错了要立刻报，不能默默变成「全丢」或「全放」。"""
    net = LoopbackNetwork()
    inner = net.node("x", require_ack=False)
    with pytest.raises(ValueError, match="per_sender_rate"):
        RateLimitedTransport(inner, per_sender_rate=0)
    with pytest.raises(ValueError, match="burst"):
        RateLimitedTransport(inner, per_sender_rate=1.0, burst=0)


def test_documents_what_it_does_not_stop() -> None:
    """**把「挡不住什么」钉在测试里**，而不是留在文档里等人去找。

    限流器存在，很容易被误读成「洪泛问题解决了」。它没有。
    """
    not_covered = {
        "伪造 sender 的洪泛": "换个名字就是新配额 —— 需要身份认证（威胁模型 3.1）",
        "慢速持续滥用": "速率在预算内，但内容有害",
        "分布式洪泛": "很多节点各发一点，每个都在各自配额内",
    }
    assert all(not_covered.values())
    assert len(not_covered) == 3
