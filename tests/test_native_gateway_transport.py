# -*- coding: utf-8 -*-
"""`NativeGatewayTransport` 的测试。

## 测什么、不测什么

**测**：这个 transport 与「原生 C 服务端」之间的协议是否对得上 ——
4 字节大端长度头、JSON 原样回显、连不上时报错说清原因。

**不测**：C 服务端本身。它有自己的 89 项宿主测试（`tools/test_native_host.py`），
而且它在被 C 编译器验证，不该由 Python 再验一遍。

所以这里用一个**照同一规格写的 Python 回声服务端**当对端 ——
规格来自 `frame_codec.c` 与 `DSoftBusGateway.ets`，三处必须一致。
真的设备联调另有一条（见 `docs/architecture/NATIVE-LAYER.md`），那条不在单元测试里跑，
因为单元测试不该要求模拟器开着。
"""
from __future__ import annotations

import socket
import struct
import threading
from collections.abc import Iterator

import pytest

from ohcobid.transport.base import Message, TransportError
from ohcobid.transport.dsoftbus import MAX_FRAME_BYTES
from ohcobid.transport.native_gateway import NativeGatewayTransport

_HEADER = struct.Struct(">I")


class _EchoServer:
    """照 C 侧规格写的回声服务端：`[4 字节大端长度][body]` → 原样回 body。"""

    def __init__(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(2)
        self.port = self._sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self.received: list[bytes] = []

    def __enter__(self) -> "_EchoServer":
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        try:
            self._sock.close()
        except OSError:
            pass
        self._thread.join(timeout=2.0)

    def _serve(self) -> None:
        try:
            conn, _ = self._sock.accept()
        except OSError:
            return
        with conn:
            while True:
                try:
                    body = self._read(conn)
                except (ConnectionError, OSError):
                    return
                if body is None:
                    return
                # 存**整帧**（头 + 体）：下面要断言长度头，只存 body 就断言不了
                self.received.append(_HEADER.pack(len(body)) + body)
                conn.sendall(_HEADER.pack(len(body)) + body)

    @staticmethod
    def _read(conn: socket.socket) -> bytes | None:
        header = _recv(conn, _HEADER.size)
        if header is None:
            return None
        (n,) = _HEADER.unpack(header)
        return _recv(conn, n)


def _recv(conn: socket.socket, n: int) -> bytes | None:
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def _message() -> Message:
    return Message(
        kind="result",
        sender="agent_A",
        receiver="agent_B",
        task_id="native-gateway-test",
        payload={"answer": "[1,4]"},
    )


def test_send_goes_through_and_echoes_verbatim() -> None:
    """核心断言：报文真的到了对端，且服务端原样回显 —— 说明帧格式对得上。"""
    with _EchoServer() as server:
        with NativeGatewayTransport("agent_A", port=server.port) as transport:
            result = transport.send(_message())
        assert result.ok is True
        assert len(server.received) == 1
        # 服务端收到的字节，应当能被 Message.decode 还原成同一条报文
        back = Message.decode(server.received[0][4:])  # 跳过 4 字节长度头
        assert back.sender == "agent_A"
        assert back.receiver == "agent_B"
        assert back.payload == {"answer": "[1,4]"}


def test_frame_header_is_big_endian_uint32() -> None:
    """长度头必须是 4 字节大端 —— 写错的话对端会把长度读成天文数字然后卡死。"""
    msg = _message()
    expected_len = len(msg.encode())
    with _EchoServer() as server:
        with NativeGatewayTransport("agent_A", port=server.port) as transport:
            transport.send(msg)
        raw = server.received[0]
    assert _HEADER.unpack(raw[:4])[0] == expected_len, "长度头应为 body 字节数"
    assert len(raw) == 4 + expected_len, "整帧 = 4 字节头 + body"
    # 再验一次**字节序**：长度头必须是大端。
    #
    # 这里不能把长度写死。第一版写的是 `raw[:4] == b"\x00\x00\x00\xb1"`，
    # 而 `Message.timestamp` 是浮点数，它的十进制表示长度会变
    # （实测同一份报文出现过 175 / 176 / 177 三种长度），
    # 于是那条断言只在某一个长度上成立，表现为偶发失败 —— 被 pre-commit 抓到。
    # **写成「计算出来的大端字节」才对**：验的是字节序，不是某个具体数值。
    assert raw[:4] == expected_len.to_bytes(4, "big"), (
        f"长度头不是大端表示：期望 {expected_len} → "
        f"{expected_len.to_bytes(4, 'big').hex()}，实际 {raw[:4].hex()}"
    )


def test_connect_failure_names_what_to_check() -> None:
    """连不上时不能只抛一个 OSError —— 要把「检查什么」说出来。"""
    # 拿一个刚关掉的端口：一定连不上
    with _EchoServer() as server:
        dead_port = server.port
    transport = NativeGatewayTransport("agent_A", port=dead_port, connect_timeout=1.0)
    with pytest.raises(TransportError) as excinfo:
        transport.start()
    text = str(excinfo.value)
    assert "hdc fport" in text or "服务端起没起" in text


def test_server_returning_wrong_bytes_is_loud() -> None:
    """对端回的东西不对时，必须报错而不是猜 —— 静默容忍会掩盖「连错了服务」。"""

    class _BadServer(_EchoServer):
        def _serve(self) -> None:  # type: ignore[override]
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            with conn:
                body = self._read(conn)
                if body is None:
                    return
                self.received.append(body)
                # 回一个不一样的东西
                wrong = b'{"tampered":true}'
                conn.sendall(_HEADER.pack(len(wrong)) + wrong)

    with _BadServer() as server:
        transport = NativeGatewayTransport("agent_A", port=server.port)
        transport.start()
        try:
            with pytest.raises(Exception) as excinfo:
                transport.send(_message())
            assert "回显" in str(excinfo.value) or "不一致" in str(excinfo.value)
        finally:
            transport.stop()


def test_oversized_message_is_rejected_before_sending() -> None:
    with _EchoServer() as server:
        transport = NativeGatewayTransport("agent_A", port=server.port)
        transport.start()
        try:
            big = Message(
                kind="result",
                sender="a",
                receiver="b",
                task_id="t",
                payload={"blob": "x" * (MAX_FRAME_BYTES + 10)},
            )
            with pytest.raises(Exception):
                transport.send(big)
        finally:
            transport.stop()
