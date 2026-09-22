"""DSoftBus 传输后端的离线测试。

**这些测试没有、也不需要任何 OpenHarmony 设备。** 做法是：用一个本地 TCP 假网关
扮演"设备侧 ArkTS 网关"，于是 Python 侧的全部逻辑——分帧、路由、ACK、广播语义、
失败降级——都能在这里被确定性地验证。

真正等设备的只剩一件事：**ArkTS 侧把同一套桥接协议接到 DSoftBus 上**。
这套拆分方式（把"必须等设备"的部分压到最小）正是当前没有设备时唯一可行的做法。
"""

from __future__ import annotations

import socket
import threading
import time

import pytest

from ohcobid.transport.base import Message, MessageKind
from ohcobid.transport.dsoftbus import (
    DeviceInfo,
    DSoftBusTransport,
    GatewayUnavailable,
    TcpGatewayClient,
    build_gateway_from_env,
    decode_frame,
    encode_frame,
)

# ---------------------------------------------------------------------- 假网关


class FakeGatewayServer:
    """最小的设备侧网关替身：只做路由，不做任何 DSoftBus 的事。

    它实现的是 :mod:`ohcobid.transport.dsoftbus` 文档里那套桥接协议，
    因此它同时也是 **ArkTS 侧实现的参考规格**。
    """

    def __init__(self, *, devices: list[DeviceInfo] | None = None) -> None:
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(8)
        self.port: int = self._server.getsockname()[1]

        self.devices = devices or []
        #: 设为 False 时，所有 send 都回执失败——用来测"对端不可信/链路断开"
        self.accept_sends = True
        self._clients: dict[str, socket.socket] = {}
        self._lock = threading.Lock()
        self._threads: list[threading.Thread] = []
        self._running = True

    def start(self) -> None:
        thread = threading.Thread(target=self._accept_loop, daemon=True)
        thread.start()
        self._threads.append(thread)

    def stop(self) -> None:
        self._running = False
        try:
            self._server.close()
        except OSError:
            pass
        with self._lock:
            for conn in self._clients.values():
                try:
                    conn.close()
                except OSError:
                    pass
            self._clients.clear()
        for thread in self._threads:
            thread.join(timeout=1.0)

    # ------------------------------------------------------------------ 内部
    def _accept_loop(self) -> None:
        while self._running:
            try:
                conn, _ = self._server.accept()
            except OSError:
                return
            thread = threading.Thread(target=self._serve, args=(conn,), daemon=True)
            thread.start()
            self._threads.append(thread)

    def _serve(self, conn: socket.socket) -> None:
        try:
            while self._running:
                frame = decode_frame(conn)
                if frame is None:
                    return
                self._handle(conn, frame)
        except Exception:  # noqa: BLE001 - 测试替身，出错即断开
            return

    def _reply(self, conn: socket.socket, payload: dict) -> None:
        try:
            conn.sendall(encode_frame(payload))
        except OSError:
            pass

    def _handle(self, conn: socket.socket, frame: dict) -> None:
        kind = str(frame.get("kind", ""))
        if kind == "hello":
            with self._lock:
                self._clients[str(frame.get("node_id", ""))] = conn
        elif kind == "send":
            raw = frame.get("message") or {}
            message_id = str(raw.get("message_id", ""))
            target_id = str(frame.get("to", ""))
            with self._lock:
                target = self._clients.get(target_id)
            ok = target is not None and self.accept_sends
            self._reply(conn, {"kind": "send_ok", "message_id": message_id, "ok": ok})
            if ok and target is not None:
                self._reply(target, {"kind": "recv", "from": raw.get("sender", ""), "message": raw})
        elif kind == "discover":
            self._reply(
                conn,
                {"kind": "devices", "devices": [item.to_dict() for item in self.devices]},
            )


@pytest.fixture()
def gateway_server():
    server = FakeGatewayServer(
        devices=[
            DeviceInfo(device_id="agent_B", device_name="phone-B", trusted=True),
            DeviceInfo(device_id="agent_C", device_name="pad-C", trusted=False),
        ]
    )
    server.start()
    yield server
    server.stop()


def _connect(server: FakeGatewayServer, node_id: str) -> tuple[TcpGatewayClient, DSoftBusTransport]:
    gateway = TcpGatewayClient(node_id=node_id, host="127.0.0.1", port=server.port, timeout=2.0)
    gateway.connect()
    transport = DSoftBusTransport(node_id, gateway=gateway, ack_timeout=1.0)
    transport.start()
    return gateway, transport


def _make_message(sender: str, receiver: str, text: str = "42") -> Message:
    return Message(
        kind=MessageKind.RESULT,
        sender=sender,
        receiver=receiver,
        task_id="math_001",
        payload={"answer": text},
    )


# ---------------------------------------------------------------------- 测试


def test_unicast_arrives_and_gets_acked(gateway_server):
    """单播经"设备侧网关"到达对端，且 ACK 正常——整条链路是通的。"""
    gateway_a, transport_a = _connect(gateway_server, "agent_A")
    gateway_b, transport_b = _connect(gateway_server, "agent_B")
    try:
        result = transport_a.send(_make_message("agent_A", "agent_B", "42"))
        assert result.ok and result.acked

        received = transport_b.recv(timeout=3.0)
        assert received is not None
        assert received.payload["answer"] == "42"
        assert received.sender == "agent_A"
    finally:
        transport_a.stop()
        transport_b.stop()


def test_discover_distinguishes_visible_from_trusted(gateway_server):
    """**发现 ≠ 可通信**：这个区分是 OpenHarmony 上最容易踩的坑，必须显式建模。"""
    gateway, transport = _connect(gateway_server, "agent_A")
    try:
        devices = {item.device_id: item for item in gateway.discover()}
        assert set(devices) == {"agent_B", "agent_C"}
        assert devices["agent_B"].trusted is True
        assert devices["agent_C"].trusted is False
    finally:
        transport.stop()


def test_broadcast_counts_one_message_and_no_ack(gateway_server):
    """广播在统计上只算一条、且不要求 ACK——否则会系统性高估广播成本。"""
    gateway_a, transport_a = _connect(gateway_server, "agent_A")
    gateway_b, transport_b = _connect(gateway_server, "agent_B")
    gateway_c, transport_c = _connect(gateway_server, "agent_C")
    try:
        before = transport_a.stats().messages_sent
        transport_a.broadcast(_make_message("agent_A", "*"), ["agent_A", "agent_B", "agent_C"])
        transport_a.stop()  # 等接收循环结束，避免与统计竞争

        assert transport_a.stats().messages_sent == before + 1

        assert transport_b.recv(timeout=3.0) is not None
        assert transport_c.recv(timeout=3.0) is not None
    finally:
        transport_b.stop()
        transport_c.stop()


def test_send_failure_is_reported_not_raised(gateway_server):
    """对端不可信 / 链路断开时，返回失败而不是抛异常。

    返回 ``False`` 让基类把它记进 ``broadcast_drops``；若改成抛异常，
    一整轮批量实验会被一次链路抖动打断。
    """
    gateway_server.accept_sends = False
    gateway_a, transport_a = _connect(gateway_server, "agent_A")
    gateway_b, transport_b = _connect(gateway_server, "agent_B")
    try:
        transport_a.broadcast(_make_message("agent_A", "*"), ["agent_B"])
        assert transport_a.stats().broadcast_drops == 1
    finally:
        transport_a.stop()
        transport_b.stop()


def test_gateway_unreachable_is_reported_as_a_failed_send():
    """网关不可达必须记录失败，不能在 require_ack=False 下伪装成成功。"""

    class DeadGateway:
        def send_message(self, message):
            raise GatewayUnavailable("设备侧网关没起来")

        def poll_message(self, timeout):
            raise GatewayUnavailable("设备侧网关没起来")

        def discover(self):
            return []

        def close(self):
            pass

    transport = DSoftBusTransport("agent_A", gateway=DeadGateway(), require_ack=False)
    transport.start()
    try:
        result = transport.send(_make_message("agent_A", "agent_B"))
        assert result.ok is False
        assert result.error == "wire rejected"
        assert transport.stats().failures == 1
    finally:
        transport.stop()


def test_connect_to_missing_gateway_raises_gateway_unavailable():
    """连不上网关要给出**可诊断**的错误信息，而不是裸的 ConnectionRefused。"""
    client = TcpGatewayClient(node_id="agent_A", host="127.0.0.1", port=1, timeout=0.5)
    with pytest.raises(GatewayUnavailable) as excinfo:
        client.connect()
    assert "ArkTS 网关" in str(excinfo.value)


def test_frames_survive_tcp_fragmentation():
    """分帧必须扛得住 TCP 的半包与粘包——这是自己实现协议最容易错的地方。"""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    received: list[dict] = []

    def serve():
        conn, _ = server.accept()
        try:
            first = decode_frame(conn)
            received.append(first)
            second = decode_frame(conn)
            received.append(second)
        finally:
            conn.close()
            server.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()

    client = socket.create_connection(("127.0.0.1", port), timeout=2.0)
    frame_a = encode_frame({"kind": "send", "to": "agent_B"})
    frame_b = encode_frame({"kind": "discover"})
    # 故意把两帧"粘"在一起、且按碎片写出，模拟真实 TCP 行为
    blob = frame_a + frame_b
    for index in range(0, len(blob), 3):
        client.sendall(blob[index : index + 3])
    client.close()
    thread.join(timeout=3.0)

    assert [item["kind"] for item in received] == ["send", "discover"]


def test_build_gateway_from_env_returns_none_without_config(tmp_path):
    """没配置设备侧地址时返回 ``None``，让离线实验照常跑——与 LLM 客户端同一约定。"""
    env_file = tmp_path / ".env"
    env_file.write_text("OHCOBID_LLM_MODEL=deepseek-chat\n", encoding="utf-8")
    assert build_gateway_from_env(node_id="agent_A", env_file=str(env_file)) is None
