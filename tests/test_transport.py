"""传输层离线测试：ACK 闭环、超时重试、丢包、统计、消息模式校验。

这些测试**不触网、不依赖外部服务**，可确定性重复运行（随机源固定 seed）。
"""

from __future__ import annotations

import contextlib
import json

import pytest

from ohcobid.transport import (
    LoopbackNetwork,
    MalformedMessage,
    Message,
    MessageKind,
    TransportClosed,
)


@contextlib.contextmanager
def running(*transports):
    """启动若干节点，退出时统一停止。"""
    for transport in transports:
        transport.start()
    try:
        yield transports
    finally:
        for transport in transports:
            transport.stop()


def _bid(sender: str, receiver: str, task_id: str = "t1", bid: float = 0.8) -> Message:
    return Message(
        kind=MessageKind.BID,
        sender=sender,
        receiver=receiver,
        task_id=task_id,
        payload={"bid": bid, "reason": "拥有与任务相关的本地信息"},
    )


# --------------------------------------------------------------------- 消息模式
def test_message_roundtrip_is_lossless():
    message = _bid("agent_A", "agent_B")
    assert Message.decode(message.encode()) == message


def test_message_decode_rejects_bad_json():
    with pytest.raises(MalformedMessage):
        Message.decode(b"this is not json")


def test_message_decode_rejects_missing_fields():
    raw = json.dumps({"kind": "bid", "sender": "A"}).encode("utf-8")
    with pytest.raises(MalformedMessage):
        Message.decode(raw)


def test_message_decode_rejects_non_object_payload():
    raw = json.dumps(
        {
            "kind": "bid",
            "sender": "A",
            "receiver": "B",
            "task_id": "t1",
            "message_id": "m1",
            "payload": [1, 2, 3],
        }
    ).encode("utf-8")
    with pytest.raises(MalformedMessage):
        Message.decode(raw)


def test_size_bytes_grows_with_payload():
    small = _bid("A", "B", bid=0.1)
    large = _bid("A", "B", bid=0.1)
    large = Message(
        kind=large.kind,
        sender=large.sender,
        receiver=large.receiver,
        task_id=large.task_id,
        payload={**large.payload, "extra": "x" * 200},
    )
    assert large.size_bytes() > small.size_bytes()


# --------------------------------------------------------------------- 通信闭环
def test_send_with_ack_delivers_message():
    network = LoopbackNetwork(seed=1234)
    a, b = network.node("agent_A"), network.node("agent_B")

    with running(a, b):
        result = a.send(_bid("agent_A", "agent_B"))

        assert result.ok is True
        assert result.acked is True
        assert result.attempts == 1
        assert result.error is None

        received = b.recv(timeout=1.0)
        assert received is not None
        assert received.kind == MessageKind.BID
        assert received.sender == "agent_A"
        assert received.payload["bid"] == 0.8


def test_send_without_ack_reports_not_acked():
    network = LoopbackNetwork(seed=1234)
    a, b = network.node("agent_A", require_ack=False), network.node("agent_B", require_ack=False)

    with running(a, b):
        result = a.send(_bid("agent_A", "agent_B"))
        assert result.ok is True
        assert result.acked is False
        assert b.recv(timeout=1.0) is not None


def test_broadcast_counts_as_single_message_and_skips_ack():
    """广播：一次投递算**一条**消息，且接收端不回 ACK。

    依据是 DSoftBus 的 ``PublishLNN`` 广播语义。若按接收者个数记成 ``n-1`` 条，
    带广播语义的协议会在通信成本对比中系统性吃亏。
    """
    network = LoopbackNetwork(seed=1234)
    a, b, c = network.node("agent_A"), network.node("agent_B"), network.node("agent_C")

    with running(a, b, c):
        result = a.broadcast(_bid("agent_A", "*"), ["agent_A", "agent_B", "agent_C"])

        assert result.ok is True
        assert result.acked is False
        assert a.stats().messages_sent == 1      # 一次广播只算一条
        assert a.stats().messages_received == 0  # 广播不产生 ACK

        for node in (b, c):
            received = node.recv(timeout=1.0)
            assert received is not None
            assert received.broadcast is True
            assert received.receiver == node.node_id  # 广播被展开为具体接收者
            assert node.stats().messages_sent == 0    # 接收端不为广播回 ACK


def test_broadcast_excludes_the_sender():
    network = LoopbackNetwork(seed=1234)
    a = network.node("agent_A")
    with running(a):
        a.broadcast(_bid("agent_A", "*"), ["agent_A"])
        assert a.recv(timeout=0.05) is None


def test_broadcast_requires_started_transport():
    network = LoopbackNetwork(seed=1234)
    a = network.node("agent_A")
    with pytest.raises(TransportClosed):
        a.broadcast(_bid("agent_A", "*"), ["agent_B"])


def test_ack_timeout_retries_then_fails():
    # 丢包率 100%：消息永远到不了对端，也就永远没有 ACK
    network = LoopbackNetwork(drop_probability=1.0, seed=7)
    a = network.node("agent_A", ack_timeout=0.05, max_retries=2)
    b = network.node("agent_B")

    with running(a, b):
        result = a.send(_bid("agent_A", "agent_B"))

        assert result.ok is False
        assert result.acked is False
        assert result.attempts == 3  # 首次 + 2 次重试
        assert result.error == "ack timeout"

        stats = a.stats()
        assert stats.retries == 2
        assert stats.failures == 1
        assert b.recv(timeout=0.05) is None


def test_partial_drop_still_delivers_with_seed():
    network = LoopbackNetwork(drop_probability=0.5, seed=99)
    a = network.node("agent_A", require_ack=False)
    b = network.node("agent_B", require_ack=False)

    delivered = 0
    with running(a, b):
        for index in range(20):
            a.send(_bid("agent_A", "agent_B", task_id=f"t{index}"))
        while b.recv(timeout=0.05) is not None:
            delivered += 1

    assert 0 < delivered < 20  # 部分送达、部分丢弃


def test_three_node_chain_closes_the_loop():
    """W1 验收等价物：A -> B -> C 的跨节点通信闭环。"""
    network = LoopbackNetwork(seed=1234)
    a, b, c = network.node("agent_A"), network.node("agent_B"), network.node("agent_C")

    with running(a, b, c):
        first = a.send(_bid("agent_A", "agent_B", task_id="task-001", bid=0.62))
        assert first.ok and first.acked

        hop1 = b.recv(timeout=1.0)
        assert hop1 is not None and hop1.sender == "agent_A"

        second = b.send(
            Message(
                kind=MessageKind.BID,
                sender="agent_B",
                receiver="agent_C",
                task_id=hop1.task_id,
                payload=hop1.payload,
            )
        )
        assert second.ok and second.acked

        hop2 = c.recv(timeout=1.0)
        assert hop2 is not None
        assert hop2.sender == "agent_B"
        assert hop2.task_id == "task-001"
        assert hop2.payload["bid"] == 0.62


def test_latency_is_reflected_in_stats():
    network = LoopbackNetwork(latency_seconds=0.01, seed=1234)
    a, b = network.node("agent_A"), network.node("agent_B")

    with running(a, b):
        result = a.send(_bid("agent_A", "agent_B"))
        assert result.ok is True
        assert result.latency_ms is not None
        assert result.latency_ms >= 1.0  # 至少包含一次注入延迟


# --------------------------------------------------------------------- 统计
def test_stats_count_application_and_ack_messages():
    network = LoopbackNetwork(seed=1234)
    a, b = network.node("agent_A"), network.node("agent_B")
    message = _bid("agent_A", "agent_B")

    with running(a, b):
        a.send(message)
        assert b.recv(timeout=1.0) is not None

        stats_a, stats_b = a.stats(), b.stats()
        assert stats_a.messages_sent == 1  # 应用消息
        assert stats_a.messages_received == 1  # 对端回的 ACK
        assert stats_a.bytes_sent == message.size_bytes()
        assert stats_b.messages_received == 1
        assert stats_b.messages_sent == 1  # 本端回的 ACK
        assert stats_a.failures == 0
        assert stats_a.retries == 0


def test_stats_snapshot_is_isolated_from_internal_state():
    network = LoopbackNetwork(seed=1234)
    a = network.node("agent_A")
    snapshot = a.stats()
    snapshot.latencies_ms.append(12345.0)
    assert a.stats().latencies_ms == []


# --------------------------------------------------------------------- 错误路径
def test_send_on_unstarted_transport_raises():
    network = LoopbackNetwork(seed=1234)
    a = network.node("agent_A")
    with pytest.raises(TransportClosed):
        a.send(_bid("agent_A", "agent_B"))


def test_send_with_mismatched_sender_raises():
    network = LoopbackNetwork(seed=1234)
    a, b = network.node("agent_A"), network.node("agent_B")
    with running(a, b):
        with pytest.raises(ValueError):
            a.send(_bid("agent_B", "agent_A"))


def test_unknown_target_node_raises():
    network = LoopbackNetwork(seed=1234)
    a = network.node("agent_A")
    with running(a):
        with pytest.raises(KeyError):
            a.send(_bid("agent_A", "agent_missing"))


def test_recv_timeout_returns_none():
    network = LoopbackNetwork(seed=1234)
    a = network.node("agent_A")
    with running(a):
        assert a.recv(timeout=0.02) is None


def test_stop_is_idempotent():
    network = LoopbackNetwork(seed=1234)
    a = network.node("agent_A")
    a.start()
    a.stop()
    a.stop()
    assert a.is_running is False


def test_duplicate_node_id_is_rejected():
    network = LoopbackNetwork(seed=1234)
    network.node("agent_A")
    with pytest.raises(ValueError):
        network.node("agent_A")
