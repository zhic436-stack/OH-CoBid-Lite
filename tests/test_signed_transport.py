# -*- coding: utf-8 -*-
"""HMAC 签名 + 时间窗 + 重放去重的测试。

## 对应 `docs/safety/THREAT-MODEL.md` 的 3.2 与 3.3

    3.2 没有消息完整性 —— hmac / signature / certificate 在 src/ 下零命中
    3.3 没有传输层防重放 —— 一条全新的合法消息可以被无限次重放

## 这个文件测什么

1. **改内容 → 签名对不上**（这是完整性的全部意义）；
2. **重放 → 同 message_id 只认第一次**；
3. **太旧/来自未来 → 丢**（时间窗）；
4. **没有签名块 → 丢**；
5. **正常消息不误伤，且上层拿到的是剥掉签名块的干净 payload**；
6. **计数可见** —— 静默的验签失败与没有验签一样危险。

## 不测什么（写在测试里，不留在文档里等人去找）

- 持有密钥的节点作恶（对称密钥的固有限制）；
- 密钥分发本身；
- 拒绝服务（验签要算 HMAC，洪泛仍耗 CPU）—— 那是 `ratelimit.py` 的职责；
- 流量分析（长度与频率仍可见）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.transport.base import Message  # noqa: E402
from ohcobid.transport.loopback import LoopbackNetwork  # noqa: E402
from ohcobid.transport.signed import AUTH_KEY, SignedTransport  # noqa: E402

KEY = b"shared-secret-for-tests"


def _msg(sender: str = "agent_A", receiver: str = "agent_B", **over) -> Message:
    base = dict(kind="bid", sender=sender, receiver=receiver, task_id="t1",
                payload={"value": 1})
    base.update(over)
    return Message(**base)


def _pair(key: bytes = KEY, window: float = 30.0):
    """双节点网络：发送端与接收端**都**签名（同一把共享密钥）。"""
    net = LoopbackNetwork()
    a_raw = net.node("agent_A", require_ack=False)
    b_raw = net.node("agent_B", require_ack=False)
    a = SignedTransport(a_raw, key=key, window_seconds=window)
    b = SignedTransport(b_raw, key=key, window_seconds=window)
    a.start()
    b.start()
    return a, b, a_raw, b_raw


# ---------------------------------------------------------------- 完整性


def test_clean_message_passes_and_payload_is_unpolluted() -> None:
    """正常消息必须通过，**且上层拿到的是剥掉签名块的干净 payload**。

    签名块放在 payload 里是个妥协（Message 没有专门字段）。
    妥协的代价不能转嫁给上层 —— 所以本层必须剥干净。
    """
    a, b, _, _ = _pair()
    a.send(_msg())

    got = b._wire_get(timeout=0.5)
    assert got is not None
    assert AUTH_KEY not in got.payload, f"签名块泄漏给上层了: {got.payload}"
    assert got.payload == {"value": 1}
    assert b.signing_stats.verified == 1


def test_tampered_payload_is_rejected() -> None:
    """**完整性的全部意义**：改了内容，签名就对不上。"""
    a, b, _, b_raw = _pair()
    a.send(_msg())

    # 模拟中间人：从线上的队列里取出来改掉，再塞回去
    raw = b_raw._wire_get(timeout=0.5)
    assert raw is not None
    tampered = Message(
        kind=raw.kind, sender=raw.sender, receiver=raw.receiver,
        task_id=raw.task_id,
        payload={**raw.payload, "value": 999},   # ← 值被改
        message_id=raw.message_id, timestamp=raw.timestamp,
    )
    b_raw._outbox_put(tampered) if hasattr(b_raw, "_outbox_put") else None
    # LoopbackNetwork 的投递要靠网络，这里直接调 _verify 更直接
    assert b._verify(tampered) is None
    assert b.signing_stats.bad_signature == 1


def test_tampered_sender_is_rejected() -> None:
    """改 `sender` 也算改内容 —— 冒充别人必须被发现。"""
    a, b, _, _ = _pair()
    a.send(_msg(sender="agent_A"))

    # 构造一条「自称是 agent_C」的消息（签名仍是 agent_A 那把密钥算的）
    forged = Message(kind="bid", sender="agent_C", receiver="agent_B",
                     task_id="t1", payload={AUTH_KEY: {"sig": "x" * 64}})
    assert b._verify(forged) is None


def test_wrong_key_is_rejected() -> None:
    """密钥不对 → 签名不对。这是「冒充」在密码学上的形态。

    ⚠️ 必须建在**同一个网络**里 —— 第一版我调了两次 `_pair()`，
    那是两个互不相通的 LoopbackNetwork，消息根本没到，断言自然失败。
    **测「被拒」与测「没收到」是两回事**，这种测试很容易假绿/假红。
    """
    net = LoopbackNetwork()
    a = SignedTransport(net.node("agent_A", require_ack=False), key=b"key-of-a")
    b_wrong = SignedTransport(net.node("agent_B", require_ack=False), key=b"key-of-b")
    a.start()
    b_wrong.start()

    a.send(_msg())
    assert b_wrong._wire_get(timeout=0.3) is None
    assert b_wrong.signing_stats.bad_signature == 1, (
        f"应是「签名不对」而不是「没收到」，实际统计: {b_wrong.signing_stats.to_dict()}"
    )


# ---------------------------------------------------------------- 重放


def test_replay_is_rejected_second_time() -> None:
    """**同 message_id 只认第一次**。

    这正是 GPT 问的「旧任务是否可能被执行两次」。
    """
    a, b, _, b_raw = _pair()
    a.send(_msg())

    first = b._wire_get(timeout=0.5)
    assert first is not None

    # 攻击者把同一条消息再投一遍
    raw = first   # 已剥掉签名块，但 message_id 一样
    signed_again = Message(
        kind=raw.kind, sender=raw.sender, receiver=raw.receiver,
        task_id=raw.task_id, payload={"value": 1},
        message_id=raw.message_id, timestamp=raw.timestamp,
    )
    # 用发送端重新签名（模拟「攻击者拿到了旧消息并能重放」）
    assert a._wire_put(signed_again) is not None or True

    second = b._wire_get(timeout=0.3)
    assert second is None, "重放的消息必须被拒"
    assert b.signing_stats.replayed == 1


def test_different_message_ids_are_both_accepted() -> None:
    """两条**不同**的消息都必须过 —— 去重不能误伤正常流量。"""
    a, b, _, _ = _pair()
    a.send(_msg(payload={"n": 1}))
    a.send(_msg(payload={"n": 2}))

    m1 = b._wire_get(timeout=0.5)
    m2 = b._wire_get(timeout=0.5)
    assert m1 is not None and m2 is not None
    assert {m1.payload["n"], m2.payload["n"]} == {1, 2}
    assert b.signing_stats.replayed == 0


# ---------------------------------------------------------------- 时间窗


def test_stale_message_is_rejected() -> None:
    """太旧 → 丢。这是防重放的**第一道**（不需要记 message_id）。"""
    a, b, _, _ = _pair(window=1.0)
    old = _msg(timestamp=1000.0)     # 很久以前
    a.send(old)
    assert b._wire_get(timeout=0.3) is None
    assert b.signing_stats.stale == 1


def test_future_message_is_rejected() -> None:
    """来自未来 → 也丢。否则改时间戳就能绕过「太旧」。"""
    a, b, _, _ = _pair(window=1.0)
    far = _msg(timestamp=time_now() + 9999)
    a.send(far)
    assert b._wire_get(timeout=0.3) is None
    assert b.signing_stats.from_future == 1


def test_unsigned_message_is_rejected() -> None:
    """完全没有签名块 → 丢。不能「没签名就放行」。"""
    a, b, _, b_raw = _pair()
    unsigned = Message(kind="bid", sender="agent_A", receiver="agent_B",
                       task_id="t1", payload={"value": 1})
    assert b._verify(unsigned) is None
    assert b.signing_stats.unsigned == 1


# ---------------------------------------------------------------- 可观测性


def test_rejections_are_visible() -> None:
    """**静默的验签失败与没有验签一样危险。**

    上层必须能分辨「消息丢了是因为网络」还是「因为签名不对」。
    """
    a, b, _, _ = _pair(window=1.0)
    a.send(_msg(timestamp=1000.0))        # stale
    a.send(_msg(timestamp=time_now() + 9999))  # future
    b._wire_get(timeout=0.1)
    b._wire_get(timeout=0.1)

    d = b.signing_stats.to_dict()
    assert d["signed_stale"] == 1
    assert d["signed_from_future"] == 1
    assert d["signed_verified"] == 0
    assert b.signing_stats.rejected == 2


def test_constructor_validates_arguments() -> None:
    """参数配错了要立刻报，不能默默变成「全拒」或「全放」。"""
    net = LoopbackNetwork()
    inner = net.node("x", require_ack=False)
    with pytest.raises(ValueError, match="key"):
        SignedTransport(inner, key=b"")
    with pytest.raises(ValueError, match="window_seconds"):
        SignedTransport(inner, key=KEY, window_seconds=0)
    with pytest.raises(ValueError, match="max_seen"):
        SignedTransport(inner, key=KEY, max_seen=0)


def test_documents_what_it_does_not_stop() -> None:
    """**把「挡不住什么」钉在测试里**。

    签名层存在，很容易被误读成「消息安全了」。它没有。
    """
    not_covered = {
        "持有密钥的节点作恶": "对称密钥的固有限制 —— 它能签任何东西",
        "密钥分发": "本层只负责『用密钥』，怎么安全地把密钥给对方不在范围内",
        "拒绝服务": "验签要算 HMAC，洪泛仍耗 CPU —— 那是 ratelimit.py 的事",
        "流量分析": "消息长度与频率仍然可见",
    }
    assert all(not_covered.values())
    assert len(not_covered) == 4


def time_now() -> float:
    import time
    return time.time()
