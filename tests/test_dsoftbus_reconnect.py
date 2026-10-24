# -*- coding: utf-8 -*-
"""DSoftBus 传输层的断线重连测试。

为什么要有这一组：评审第 1 条问「断开通信后系统的协商状态会如何变化」。
改动前 `TcpGatewayClient` 一旦断线就永久失效 —— 之后每次 send 都返回 False，
实验会把整段记成 F3 Execution Error，看起来像「机制坏了」，实际只是「够不着网关」。
"""

from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from local_dsoftbus_gateway import Gateway  # noqa: E402
from ohcobid.transport.base import Message  # noqa: E402
from ohcobid.transport.dsoftbus import TcpGatewayClient  # noqa: E402


def _start(port: int):
    gw = Gateway()
    ready = threading.Event()
    box: dict[str, socket.socket] = {}

    def serve() -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", port))
        srv.listen(8)
        box["srv"] = srv
        ready.set()
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                break
            threading.Thread(target=gw.handle, args=(conn,), daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    assert ready.wait(5), "网关未在 5 秒内就绪"
    return gw, box


def _kill(gw: Gateway, box: dict) -> None:
    box["srv"].close()
    for s in list(gw._peers.values()):
        try:
            s.shutdown(socket.SHUT_RDWR)
            s.close()
        except OSError:
            pass


def test_reconnect_after_gateway_restart() -> None:
    """断线重启后应自动重连，重连计数加一，发送恢复。"""
    port = 9621
    gw1, box1 = _start(port)
    b = TcpGatewayClient(node_id="node_b", host="127.0.0.1", port=port, timeout=2.0)
    a = TcpGatewayClient(node_id="node_a", host="127.0.0.1", port=port, timeout=2.0)
    b.connect()
    a.connect()
    time.sleep(0.4)

    assert a.send_message(Message(kind="bid", sender="node_a", receiver="node_b", task_id="t1"))
    assert a.reconnect_count == 0

    _kill(gw1, box1)
    time.sleep(0.5)
    _start(port)
    time.sleep(0.3)

    # 两边各触发一次重连
    b.send_message(Message(kind="ping", sender="node_b", receiver="node_a", task_id="w"))
    time.sleep(1.0)
    ok = a.send_message(Message(kind="bid", sender="node_a", receiver="node_b", task_id="t2"))
    assert ok is True, "重连后发送应成功"
    assert a.reconnect_count >= 1
    assert b.reconnect_count >= 1
    a.close()
    b.close()


def test_auto_reconnect_can_be_disabled() -> None:
    """关掉 auto_reconnect 后行为应回到「断线即失效」。"""
    port = 9622
    gw1, box1 = _start(port)
    c = TcpGatewayClient(node_id="node_x", host="127.0.0.1", port=port, timeout=1.0)
    c.auto_reconnect = False
    c.connect()
    time.sleep(0.3)
    _kill(gw1, box1)
    time.sleep(0.4)
    ok = c.send_message(Message(kind="bid", sender="node_x", receiver="node_y", task_id="t"))
    assert ok is False, "关掉重连后应判失败"
    assert c.reconnect_count == 0
    c.close()


def test_hello_is_sent_again_after_reconnect() -> None:
    """重连时必须重发 hello，否则网关不认这个 node_id。"""
    port = 9623
    gw1, box1 = _start(port)
    c = TcpGatewayClient(node_id="node_y", host="127.0.0.1", port=port, timeout=1.0)
    c.connect()
    time.sleep(0.3)
    assert "node_y" in gw1._peers
    _kill(gw1, box1)
    time.sleep(0.4)
    gw2, box2 = _start(port)
    time.sleep(0.3)
    # 触发一次重连（对端不在线，但 send 会先重连再判失败）
    c.send_message(Message(kind="bid", sender="node_y", receiver="node_z", task_id="t"))
    time.sleep(1.0)
    assert "node_y" in gw2._peers, "重连后应重新注册到新网关"
    c.close()
    box2["srv"].close()