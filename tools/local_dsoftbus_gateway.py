# -*- coding: utf-8 -*-
"""本地 TCP 网关：把 DSoftBus 桥接协议在**单机上**跑通。

它不模拟 DSoftBus，也不假装是 OpenHarmony。它做的是
:mod:`ohcobid.transport.dsoftbus` 文档里承诺的那件事：

    「桥接协议与路由逻辑可以用一个本地 TCP 网关完整测通，不需要任何设备」

于是「Agent 消息能不能跨进程按桥接协议正确路由」这件事**可以在没有 C 桥、
没有 QEMU、没有真机的情况下被验证**。真正的 DSoftBus 段仍然只到传输层
（见 docs/evidence/CROSS-NODE-EVIDENCE.md），这里是**协议层**。

桥接协议（与 dsoftbus.py 的 TcpGatewayClient 一致）：
  hello    {"kind":"hello","node_id":"agent_A"}
  send     {"kind":"send","to":"agent_B","message":{...}}
  recv     {"kind":"recv","from":"agent_A","message":{...}}
  send_ok  {"kind":"send_ok","message_id":..,"ok":true}
  discover {"kind":"discover"}
  devices  {"kind":"devices","devices":[{"device_id":..,"device_name":..,"trusted":true}]}

用法：
    python tools/local_dsoftbus_gateway.py --port 9527
    python tools/two_node_agent_demo.py          # 自动起网关并跑两节点
"""

from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import threading
import time

_HEADER = struct.Struct(">I")
MAX_FRAME = 1 << 20


def encode(payload: dict) -> bytes:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _HEADER.pack(len(body)) + body


def recv_exactly(sock: socket.socket, n: int) -> bytes | None:
    chunks, remaining = [], n
    while remaining > 0:
        try:
            chunk = sock.recv(remaining)
        except OSError:
            return None
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def recv_frame(sock: socket.socket) -> dict | None:
    hdr = recv_exactly(sock, _HEADER.size)
    if hdr is None:
        return None
    (length,) = _HEADER.unpack(hdr)
    if length > MAX_FRAME:
        return None
    body = recv_exactly(sock, length)
    if body is None:
        return None
    try:
        return json.loads(body.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None


class Gateway:
    def __init__(self) -> None:
        self._peers: dict[str, socket.socket] = {}
        self._lock = threading.Lock()
        self._msg_id = 0
        self.log: list[str] = []

    def _note(self, text: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {text}"
        self.log.append(line)
        print(line, flush=True)

    def _next_id(self) -> int:
        with self._lock:
            self._msg_id += 1
            return self._msg_id

    def handle(self, sock: socket.socket) -> None:
        sock.settimeout(None)
        node_id = None
        try:
            while True:
                frame = recv_frame(sock)
                if frame is None:
                    break
                kind = frame.get("kind")
                if kind == "hello":
                    node_id = frame.get("node_id")
                    with self._lock:
                        self._peers[node_id] = sock
                    self._note(f"hello  node_id={node_id}  在线={sorted(self._peers)}")
                    sock.sendall(encode({"kind": "hello_ok", "node_id": node_id}))
                elif kind == "send":
                    to = frame.get("to")
                    msg = frame.get("message") or {}
                    with self._lock:
                        target = self._peers.get(to)
                    ok = target is not None
                    if ok:
                        target.sendall(encode({"kind": "recv", "from": node_id, "message": msg}))
                        self._note(f"route  {node_id} -> {to}  type={msg.get('type')}  ok=True")
                    else:
                        self._note(f"route  {node_id} -> {to}  FAIL(对端不在线)")
                    sent_id = str(msg.get("message_id", "") or self._next_id())
                    sock.sendall(encode({"kind": "send_ok",
                                         "message_id": sent_id, "ok": ok}))
                elif kind == "discover":
                    with self._lock:
                        devices = [
                            {
                                "device_id": n,
                                "device_name": n,
                                "device_type": 1,
                                "network_id": f"local-{n}",
                                "trusted": True,
                            }
                            for n in sorted(self._peers)
                        ]
                    self._note(f"discover {node_id} 看到 {len(devices)} 台")
                    sock.sendall(encode({"kind": "devices", "devices": devices}))
        finally:
            with self._lock:
                if node_id and self._peers.get(node_id) is sock:
                    del self._peers[node_id]
            try:
                sock.close()
            except OSError:
                pass
            if node_id:
                self._note(f"bye    node_id={node_id}  在线={sorted(self._peers)}")

    def serve(self, port: int, ready: threading.Event | None = None) -> socket.socket:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", port))
        srv.listen(8)
        self._note(f"网关监听 127.0.0.1:{port}")
        if ready:
            ready.set()
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                break
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9527)
    args = ap.parse_args(argv)
    try:
        Gateway().serve(args.port)
    except KeyboardInterrupt:
        print("\n网关退出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
