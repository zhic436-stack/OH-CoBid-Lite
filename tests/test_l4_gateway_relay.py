"""L4 relay integration: Agent endpoints, two device bridges and ACK return path."""

from __future__ import annotations

import importlib.util
import hashlib
import json
import socket
import sys
import threading
import time
from pathlib import Path

from ohcobid.transport.base import Message, MessageKind
from ohcobid.transport.dsoftbus import DSoftBusTransport, TcpGatewayClient


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("l4_gateway_relay", ROOT / "tools" / "l4_gateway_relay.py")
assert SPEC is not None and SPEC.loader is not None
relay_module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = relay_module
SPEC.loader.exec_module(relay_module)


#: 本进程内已经发出去过的端口。
#:
#: 为什么需要：`bind(("127.0.0.1", 0))` 拿到的端口在 `close()` 之后立刻被系统回收，
#: **下一次调用完全可能拿到同一个端口**。这个测试模块里一个用例就调 6 次
#: （`:100-101` 两次设备端口、`:170-174` 两个 Agent 端口、`:193-194` 又是网关端口），
#: 一旦撞号，被测进程 bind 就会失败 —— 表现为**偶发的** `test_relay_routes_...` 失败。
#: 2026-10-25 在 477 项全量跑里复现过一次，单独跑却通过，就是这个原因。
#: 本模块已经发出去过的端口。
_USED_PORTS: set[int] = set()

#: 端口从这里往上找。
#:
#: **为什么不用 `bind(("127.0.0.1", 0))`**：那样拿到的是**操作系统的临时端口**
#: （Windows 上是 49152–65535）。同一个 pytest 进程里其它测试模块
#: （`test_transport_faults` 等）也在用同样的手法拿端口，
#: **于是两个模块可能拿到同一个号** —— 表现为「单独跑必过、全量跑偶发失败」。
#:
#: 2026-10-26 之前只做了**模块内**去重（`_USED_PORTS`），修不掉跨模块撞号；
#: 这次改成从一个固定高位段顺序取，完全避开 OS 临时端口范围。
_PORT_CURSOR: list[int] = [20000]


def _free_port() -> int:
    """取一个**可绑定**且本进程未用过的端口（从 20000 往上）。"""
    while _PORT_CURSOR[0] < 49000:
        port: int = _PORT_CURSOR[0]
        _PORT_CURSOR[0] += 1
        if port in _USED_PORTS:
            continue
        sock = socket.socket()
        try:
            sock.bind(("127.0.0.1", port))
            ok = True
        except OSError:
            ok = False        # 被别的进程占着，跳到下一个
        finally:
            sock.close()
        if ok:
            _USED_PORTS.add(port)
            return port
    raise RuntimeError("20000–49000 范围内找不到可绑定的端口")
    return port


class _PairedDeviceBridge:
    """Guest bridge substitute: send -> send_ok and recv on the peer device socket."""

    def __init__(self, ports: dict[str, int]) -> None:
        self._ports = ports
        self._conns: dict[str, socket.socket] = {}
        self._lock = threading.Lock()
        self._threads: list[threading.Thread] = []
        self._running = True

    def start(self) -> None:
        for node, port in self._ports.items():
            conn = socket.create_connection(("127.0.0.1", port), timeout=2.0)
            with self._lock:
                self._conns[node] = conn
            thread = threading.Thread(target=self._serve, args=(node, conn), daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        self._running = False
        with self._lock:
            conns = list(self._conns.values())
        for conn in conns:
            conn.close()
        for thread in self._threads:
            thread.join(timeout=1.0)

    def _serve(self, node: str, conn: socket.socket) -> None:
        try:
            while self._running:
                frame = relay_module.decode_frame(conn)
                if frame is None:
                    return
                if frame.get("kind") != "send":
                    continue
                raw = frame["message"]
                conn.sendall(relay_module.encode_frame({"kind": "send_ok", "message_id": raw["message_id"], "ok": True}))
                peer = next(name for name in self._ports if name != node)
                with self._lock:
                    target = self._conns.get(peer)
                assert target is not None
                target.sendall(relay_module.encode_frame({"kind": "recv", "from": raw["sender"], "message": raw}))
        except (OSError, ValueError, KeyError):
            return


def _transport(agent_id: str, port: int) -> DSoftBusTransport:
    gateway = TcpGatewayClient(node_id=agent_id, host="127.0.0.1", port=port, timeout=1.0)
    gateway.connect()
    transport = DSoftBusTransport(agent_id, gateway=gateway, ack_timeout=1.0)
    transport.start()
    return transport


def _message(sender: str, receiver: str) -> Message:
    return Message(
        kind=MessageKind.RESULT,
        sender=sender,
        receiver=receiver,
        task_id="relay-test",
        payload={"answer": "private task text is never kept in relay evidence"},
    )


def test_relay_routes_cross_device_and_local_messages_without_payload_evidence(tmp_path: Path) -> None:
    device_ports = {"node_1": _free_port(), "node_2": _free_port()}
    gateway_1, gateway_2 = _free_port(), _free_port()
    config = tmp_path / "transport.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "agents": {
                    "agent_A": {"host": "127.0.0.1", "port": gateway_1, "device_node": "node_1"},
                    "agent_B": {"host": "127.0.0.1", "port": gateway_2, "device_node": "node_2"},
                    "agent_C": {"host": "127.0.0.1", "port": gateway_2, "device_node": "node_2"},
                },
            }
        ),
        encoding="utf-8",
    )
    relay = relay_module.L4GatewayRelay(
        topology=relay_module.load_topology(config), device_ports=device_ports
    )
    relay.start()
    devices = _PairedDeviceBridge(device_ports)
    devices.start()
    transports = [_transport("agent_A", gateway_1), _transport("agent_B", gateway_2), _transport("agent_C", gateway_2)]
    try:
        # Hello frames are read asynchronously by the relay; wait for all three registrations.
        limit = time.monotonic() + 2.0
        while relay.evidence()["summary"]["agent_connects"] < 3 and time.monotonic() < limit:
            time.sleep(0.01)

        assert transports[0].send(_message("agent_A", "agent_B")).ok is True
        received = transports[1].recv(timeout=2.0)
        assert received is not None and received.sender == "agent_A"

        assert transports[1].send(_message("agent_B", "agent_C")).ok is True
        assert transports[2].recv(timeout=2.0) is not None

        # 计数是**异步**更新的：ACK 走的是与刚才 recv 同一批 socket，
        # 应用消息到达时 ACK 可能还没被数进去。立刻断言是竞态——
        # 2026-10-27 实测：本地 25 轮里挂 1 次，报 `assert 1 >= 2`（local_delivered）。
        #
        # 修法与 hello 注册那段（上面那个 while）一致：**等**，不是放宽断言。
        # 三个计数一起等，避免只等好了一个、另外两个还在窗口里。
        limit = time.monotonic() + 2.0
        while True:
            summary = relay.evidence()["summary"]
            if (
                summary["cross_device_sent"] >= 2
                and summary["cross_device_received"] >= 2
                and summary["local_delivered"] >= 2
            ):
                break
            if time.monotonic() >= limit:
                break
            time.sleep(0.01)

        evidence = relay.evidence()
        assert evidence["summary"]["cross_device_sent"] >= 2  # application message + ACK
        assert evidence["summary"]["cross_device_received"] >= 2
        assert evidence["summary"]["local_delivered"] >= 2  # application message + ACK
        assert "private task text" not in json.dumps(evidence, ensure_ascii=False)
    finally:
        for transport in transports:
            transport.stop()
        devices.stop()
        relay.stop()


def test_l4_evidence_checker_rejects_payloads_and_missing_device_proof(tmp_path: Path) -> None:
    checker_spec = importlib.util.spec_from_file_location("check_l4_evidence", ROOT / "tools" / "check_l4_evidence.py")
    assert checker_spec is not None and checker_spec.loader is not None
    checker = importlib.util.module_from_spec(checker_spec)
    sys.modules[checker_spec.name] = checker
    checker_spec.loader.exec_module(checker)
    config = tmp_path / "config.json"
    config.write_text('{"schema_version":1,"agents":{}}', encoding="utf-8")
    digest = hashlib.sha256(config.read_bytes()).hexdigest()
    result = tmp_path / "result.json"
    result.write_text(json.dumps({"runs": 18, "network": {"transport": "dsoftbus"}, "criteria_passed": True, "reproducibility": {"transport_config_sha256": digest}}), encoding="utf-8")
    relay = tmp_path / "relay.json"
    relay.write_text(json.dumps({"summary": {"agent_connects": 3, "device_connects": 2, "cross_device_sent": 1, "cross_device_received": 1, "send_rejected": 0, "invalid_frames": 0}, "events": [{"event": "send_requested", "payload": "must not be here"}]}), encoding="utf-8")
    log = tmp_path / "node.log"
    log.write_text("BRIDGE_SEND message_id=x\n", encoding="utf-8")
    report = checker.evaluate(result, relay, config, [log])
    assert report["ok"] is False
    assert any("payload" in item for item in report["problems"])
    assert any("CALLBACK_BODY" in item for item in report["problems"])


def test_relay_shutdown_does_not_count_its_own_socket_close_as_invalid_frame(tmp_path: Path) -> None:
    device_ports = {"node_1": _free_port(), "node_2": _free_port()}
    relay = relay_module.L4GatewayRelay(
        topology={
            "agent_A": relay_module.AgentEndpoint("agent_A", "node_1", "127.0.0.1", _free_port()),
            "agent_B": relay_module.AgentEndpoint("agent_B", "node_2", "127.0.0.1", _free_port()),
        },
        device_ports=device_ports,
    )
    relay.start()
    devices = _PairedDeviceBridge(device_ports)
    devices.start()
    try:
        time.sleep(0.05)
        relay.stop()
        assert relay.evidence()["summary"]["invalid_frames"] == 0
    finally:
        devices.stop()


def test_cross_device_runner_uses_declared_agent_endpoints(tmp_path: Path) -> None:
    """Run all 18 mock cells through the relay, not through loopback."""
    from ohcobid.experiments.cross_device import run_cross_device

    device_ports = {"node_1": _free_port(), "node_2": _free_port()}
    gateway_1, gateway_2 = _free_port(), _free_port()
    config = tmp_path / "transport.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "agents": {
                    "agent_A": {"host": "127.0.0.1", "port": gateway_1, "device_node": "node_1"},
                    "agent_B": {"host": "127.0.0.1", "port": gateway_2, "device_node": "node_2"},
                    "agent_C": {"host": "127.0.0.1", "port": gateway_2, "device_node": "node_2"},
                },
            }
        ),
        encoding="utf-8",
    )
    relay = relay_module.L4GatewayRelay(
        topology=relay_module.load_topology(config), device_ports=device_ports
    )
    relay.start()
    devices = _PairedDeviceBridge(device_ports)
    devices.start()
    try:
        report = run_cross_device(
            transport="dsoftbus",
            transport_config=str(config),
            name="mock_l4",
            output_dir=str(tmp_path / "results"),
            trace_dir=str(tmp_path / "traces"),
            extra_args=("--warmup-epochs", "0"),
        )
        assert report["runs"] == 18
        assert report["network"]["transport"] == "dsoftbus"
        assert report["criteria_passed"] is True
        assert relay.evidence()["summary"]["cross_device_received"] > 0
    finally:
        devices.stop()
        relay.stop()
