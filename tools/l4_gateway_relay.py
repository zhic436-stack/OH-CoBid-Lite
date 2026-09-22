#!/usr/bin/env python3
"""Host relay for the L4 QEMU DSoftBus experiment.

The guest ``softbus_bridge`` program owns one serial connection per QEMU node.
This relay keeps those two device connections separate from the Python Agent
connections.  A message between different declared nodes is forwarded through
the sender's guest bridge and is delivered back only after the peer guest has
returned a ``recv`` frame.  Messages whose endpoints share a declared node are
delivered locally and recorded as such.

The program deliberately writes only metadata (IDs, directions, byte counts and
SHA-256 digests) to its evidence JSON.  Task prompts, answers and credentials do
not belong in connectivity evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import socket
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping


MAX_FRAME_BYTES = 1 << 20
_HEADER = struct.Struct(">I")


def encode_frame(payload: Mapping[str, Any]) -> bytes:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if not 0 < len(body) <= MAX_FRAME_BYTES:
        raise ValueError("frame length out of range")
    return _HEADER.pack(len(body)) + body


def _read_exact(sock: socket.socket, count: int) -> bytes | None:
    chunks: list[bytes] = []
    remaining = count
    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def decode_frame(sock: socket.socket) -> dict[str, Any] | None:
    header = _read_exact(sock, _HEADER.size)
    if header is None:
        return None
    (size,) = _HEADER.unpack(header)
    if not 0 < size <= MAX_FRAME_BYTES:
        raise ValueError("invalid frame length")
    body = _read_exact(sock, size)
    if body is None:
        return None
    parsed = json.loads(body.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("frame must be an object")
    return parsed


@dataclass(frozen=True)
class AgentEndpoint:
    agent_id: str
    node: str
    host: str
    port: int


def load_topology(path: str | Path) -> dict[str, AgentEndpoint]:
    """Load and validate the public per-Agent transport configuration."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("schema_version") != 1:
        raise ValueError("transport config must declare schema_version=1")
    agents = raw.get("agents")
    if not isinstance(agents, dict) or not agents:
        raise ValueError("transport config must contain a non-empty agents object")
    endpoints: dict[str, AgentEndpoint] = {}
    for agent_id, value in agents.items():
        if not isinstance(agent_id, str) or not isinstance(value, dict):
            raise ValueError("agent entries must be objects")
        host = value.get("host")
        node = value.get("device_node")
        port = value.get("port")
        if not isinstance(host, str) or not host:
            raise ValueError(f"{agent_id}: host is required")
        if not isinstance(node, str) or not node:
            raise ValueError(f"{agent_id}: device_node is required")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError(f"{agent_id}: port must be in 1..65535")
        endpoints[agent_id] = AgentEndpoint(agent_id, node, host, port)
    return endpoints


def parse_node_port(value: str) -> tuple[str, int]:
    node, separator, text = value.partition("=")
    if not separator or not node or not text:
        raise argparse.ArgumentTypeError("expected NODE=PORT")
    try:
        port = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be in 1..65535")
    return node, port


class L4GatewayRelay:
    """Routes local Agent gateway sessions through the two QEMU bridge sessions."""

    def __init__(
        self,
        *,
        topology: Mapping[str, AgentEndpoint],
        device_ports: Mapping[str, int],
    ) -> None:
        declared_nodes = {endpoint.node for endpoint in topology.values()}
        missing_nodes = declared_nodes.difference(device_ports)
        if missing_nodes:
            raise ValueError("no device port for " + ", ".join(sorted(missing_nodes)))
        self.topology = dict(topology)
        self.device_ports = dict(device_ports)
        self._lock = threading.RLock()
        self._running = threading.Event()
        self._device_conns: dict[str, socket.socket] = {}
        self._agent_conns: dict[str, socket.socket] = {}
        self._conn_agents: dict[int, str] = {}
        self._send_locks: dict[int, threading.Lock] = {}
        self._pending: dict[tuple[str, str], tuple[str, socket.socket]] = {}
        self._listeners: list[socket.socket] = []
        self._threads: list[threading.Thread] = []
        self.events: list[dict[str, Any]] = []

    def start(self) -> None:
        self._running.set()
        for node, port in self.device_ports.items():
            self._listen(port, self._serve_device, node)
        for port in sorted({endpoint.port for endpoint in self.topology.values()}):
            self._listen(port, self._serve_agent, port)

    def stop(self) -> None:
        self._running.clear()
        with self._lock:
            conns = [*self._device_conns.values(), *self._agent_conns.values()]
            self._device_conns.clear()
            self._agent_conns.clear()
            self._conn_agents.clear()
            self._send_locks.clear()
        for conn in conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            conn.close()
        for listener in self._listeners:
            listener.close()
        for thread in self._threads:
            thread.join(timeout=1.0)

    def evidence(self) -> dict[str, Any]:
        with self._lock:
            events = list(self.events)
        return {
            "schema_version": 1,
            "scope": (
                "Python Agents run on the host. QEMU openEuler Embedded + DSoftBus "
                "bridges carry inter-node messages; this is not OpenHarmony device-side Agent execution."
            ),
            "topology": {
                agent_id: {"device_node": endpoint.node, "gateway_port": endpoint.port}
                for agent_id, endpoint in self.topology.items()
            },
            "events": events,
            "summary": self._summarise(events),
        }

    @staticmethod
    def _summarise(events: list[dict[str, Any]]) -> dict[str, int]:
        return {
            "agent_connects": sum(event["event"] == "agent_connected" for event in events),
            "device_connects": sum(event["event"] == "device_connected" for event in events),
            "cross_device_sent": sum(
                event["event"] == "send_requested" and event.get("route") == "cross_device"
                for event in events
            ),
            "cross_device_received": sum(
                event["event"] == "recv_delivered" and event.get("route") == "cross_device"
                for event in events
            ),
            "local_delivered": sum(
                event["event"] == "recv_delivered" and event.get("route") == "local"
                for event in events
            ),
            "send_rejected": sum(event["event"] == "send_rejected" for event in events),
            "invalid_frames": sum(event["event"] == "invalid_frame" for event in events),
        }

    def _listen(self, port: int, handler, identity: str | int) -> None:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", port))
        listener.listen(16)
        listener.settimeout(0.5)
        self._listeners.append(listener)
        thread = threading.Thread(
            target=self._accept_loop,
            args=(listener, handler, identity),
            name=f"l4-listener-{port}",
            daemon=True,
        )
        thread.start()
        self._threads.append(thread)
        print(f"L4_LISTEN port={port}", flush=True)

    def _accept_loop(self, listener: socket.socket, handler, identity: str | int) -> None:
        while self._running.is_set():
            try:
                conn, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            conn.settimeout(None)
            thread = threading.Thread(target=handler, args=(conn, identity), daemon=True)
            thread.start()
            self._threads.append(thread)

    def _serve_device(self, conn: socket.socket, node: str) -> None:
        with self._lock:
            old = self._device_conns.get(node)
            self._device_conns[node] = conn
            self._send_locks[id(conn)] = threading.Lock()
            self._record("device_connected", node=node)
        if old is not None and old is not conn:
            old.close()
        try:
            while self._running.is_set():
                frame = decode_frame(conn)
                if frame is None:
                    return
                self._handle_device_frame(node, frame)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            # stop() deliberately shuts down the socket to release the virtio
            # channel.  That teardown OSError is not a malformed wire frame.
            if self._running.is_set():
                self._record("invalid_frame", source="device", node=node, reason=type(exc).__name__)
        finally:
            with self._lock:
                if self._device_conns.get(node) is conn:
                    self._device_conns.pop(node, None)
                    self._send_locks.pop(id(conn), None)
                    self._record("device_disconnected", node=node)
            conn.close()

    def _serve_agent(self, conn: socket.socket, port: int) -> None:
        agent_id = ""
        try:
            while self._running.is_set():
                frame = decode_frame(conn)
                if frame is None:
                    return
                kind = str(frame.get("kind", ""))
                if kind == "hello":
                    agent_id = self._register_agent(conn, port, str(frame.get("node_id", "")))
                elif kind == "send":
                    self._handle_agent_send(conn, agent_id, frame)
                elif kind == "discover":
                    self._send_agent(conn, {"kind": "devices", "devices": self._devices()})
                else:
                    self._record("invalid_frame", source="agent", agent_id=agent_id, reason="unknown_kind")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            if self._running.is_set():
                self._record("invalid_frame", source="agent", agent_id=agent_id, reason=type(exc).__name__)
        finally:
            with self._lock:
                if agent_id and self._agent_conns.get(agent_id) is conn:
                    self._agent_conns.pop(agent_id, None)
                    self._record("agent_disconnected", agent_id=agent_id)
                self._conn_agents.pop(id(conn), None)
                self._send_locks.pop(id(conn), None)
            conn.close()

    def _register_agent(self, conn: socket.socket, port: int, agent_id: str) -> str:
        endpoint = self.topology.get(agent_id)
        if endpoint is None or endpoint.port != port:
            self._record("invalid_frame", source="agent", agent_id=agent_id, reason="undeclared_endpoint")
            self._send_agent(conn, {"kind": "error", "reason": "undeclared_agent_endpoint"})
            return ""
        with self._lock:
            previous = self._agent_conns.get(agent_id)
            self._agent_conns[agent_id] = conn
            self._conn_agents[id(conn)] = agent_id
            self._send_locks[id(conn)] = threading.Lock()
            self._record("agent_connected", agent_id=agent_id, node=endpoint.node)
        if previous is not None and previous is not conn:
            previous.close()
        return agent_id

    def _handle_agent_send(self, source: socket.socket, agent_id: str, frame: Mapping[str, Any]) -> None:
        raw = frame.get("message")
        receiver = str(frame.get("to", ""))
        message_id = str(raw.get("message_id", "")) if isinstance(raw, dict) else ""
        if not agent_id or not isinstance(raw, dict) or not message_id:
            self._reject(source, message_id, agent_id, "invalid_send")
            return
        sender_endpoint = self.topology.get(agent_id)
        receiver_endpoint = self.topology.get(receiver)
        if sender_endpoint is None or receiver_endpoint is None or str(raw.get("sender")) != agent_id:
            self._reject(source, message_id, agent_id, "undeclared_route")
            return
        digest = hashlib.sha256(
            json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if sender_endpoint.node == receiver_endpoint.node:
            self._record_message("send_requested", raw, digest, "local", sender_endpoint, receiver_endpoint)
            self._send_agent(source, {"kind": "send_ok", "message_id": message_id, "ok": True})
            self._deliver(receiver, raw, "local", sender_endpoint, receiver_endpoint, digest)
            return
        key = (sender_endpoint.node, message_id)
        with self._lock:
            device = self._device_conns.get(sender_endpoint.node)
            collision = key in self._pending
            if not collision and device is not None:
                self._pending[key] = (agent_id, source)
        if device is None:
            self._reject(source, message_id, agent_id, "device_channel_unavailable")
            return
        if collision:
            self._reject(source, message_id, agent_id, "duplicate_message_id")
            return
        self._record_message("send_requested", raw, digest, "cross_device", sender_endpoint, receiver_endpoint)
        if not self._send(device, frame):
            with self._lock:
                self._pending.pop(key, None)
            self._reject(source, message_id, agent_id, "device_write_failed")

    def _handle_device_frame(self, ingress_node: str, frame: Mapping[str, Any]) -> None:
        kind = str(frame.get("kind", ""))
        if kind == "send_ok":
            message_id = str(frame.get("message_id", ""))
            with self._lock:
                pending = self._pending.pop((ingress_node, message_id), None)
            if pending is None:
                self._record("invalid_frame", source="device", node=ingress_node, reason="unmatched_send_ok")
                return
            agent_id, source = pending
            self._send_agent(source, {"kind": "send_ok", "message_id": message_id, "ok": bool(frame.get("ok"))})
            self._record("send_confirmed", agent_id=agent_id, node=ingress_node, message_id=message_id, ok=bool(frame.get("ok")))
            return
        if kind == "recv":
            raw = frame.get("message")
            if not isinstance(raw, dict):
                self._record("invalid_frame", source="device", node=ingress_node, reason="recv_without_message")
                return
            receiver = str(raw.get("receiver", ""))
            receiver_endpoint = self.topology.get(receiver)
            sender_endpoint = self.topology.get(str(raw.get("sender", "")))
            if receiver_endpoint is None or sender_endpoint is None:
                self._record("invalid_frame", source="device", node=ingress_node, reason="recv_undeclared_route")
                return
            digest = hashlib.sha256(
                json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            route = "cross_device" if sender_endpoint.node != receiver_endpoint.node else "local"
            self._deliver(receiver, raw, route, sender_endpoint, receiver_endpoint, digest)
            return
        self._record("invalid_frame", source="device", node=ingress_node, reason="unknown_kind")

    def _deliver(
        self,
        receiver: str,
        raw: Mapping[str, Any],
        route: str,
        sender: AgentEndpoint,
        target: AgentEndpoint,
        digest: str,
    ) -> None:
        with self._lock:
            conn = self._agent_conns.get(receiver)
        if conn is None or not self._send_agent(conn, {"kind": "recv", "from": raw.get("sender", ""), "message": raw}):
            self._record("send_rejected", agent_id=receiver, reason="receiver_unavailable")
            return
        self._record_message("recv_delivered", raw, digest, route, sender, target)

    def _reject(self, conn: socket.socket, message_id: str, agent_id: str, reason: str) -> None:
        self._send_agent(conn, {"kind": "send_ok", "message_id": message_id, "ok": False})
        self._record("send_rejected", agent_id=agent_id, message_id=message_id, reason=reason)

    def _devices(self) -> list[dict[str, Any]]:
        return [
            {"device_id": agent_id, "device_name": endpoint.node, "trusted": True}
            for agent_id, endpoint in sorted(self.topology.items())
        ]

    def _send_agent(self, conn: socket.socket, payload: Mapping[str, Any]) -> bool:
        return self._send(conn, payload)

    def _send(self, conn: socket.socket, payload: Mapping[str, Any]) -> bool:
        with self._lock:
            lock = self._send_locks.get(id(conn))
        if lock is None:
            return False
        try:
            with lock:
                conn.sendall(encode_frame(payload))
            return True
        except (OSError, ValueError):
            return False

    def _record_message(
        self,
        event: str,
        raw: Mapping[str, Any],
        digest: str,
        route: str,
        sender: AgentEndpoint,
        receiver: AgentEndpoint,
    ) -> None:
        self._record(
            event,
            route=route,
            message_id=str(raw.get("message_id", "")),
            kind=str(raw.get("kind", "")),
            sender=sender.agent_id,
            receiver=receiver.agent_id,
            sender_node=sender.node,
            receiver_node=receiver.node,
            bytes=len(json.dumps(raw, ensure_ascii=False, separators=(",", ":")).encode("utf-8")),
            sha256=digest,
        )

    def _record(self, event: str, **fields: Any) -> None:
        with self._lock:
            self.events.append({"ts": round(time.time(), 3), "event": event, **fields})
        print("L4_EVENT " + json.dumps({"event": event, **fields}, ensure_ascii=False), flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport-config", required=True)
    parser.add_argument("--device", action="append", type=parse_node_port, required=True, metavar="NODE=PORT")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--seconds", type=int, default=240)
    parser.add_argument("--stop-file", type=Path, default=None, help="gracefully finish and write evidence when this file appears")
    args = parser.parse_args(argv)
    device_ports = dict(args.device)
    if len(device_ports) != len(args.device):
        parser.error("device nodes must be unique")
    try:
        relay = L4GatewayRelay(topology=load_topology(args.transport_config), device_ports=device_ports)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    relay.start()
    deadline = time.monotonic() + args.seconds
    try:
        while time.monotonic() < deadline and not (args.stop_file and args.stop_file.exists()):
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        relay.stop()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(relay.evidence(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
