# -*- coding: utf-8 -*-
"""原生网关传输：把协商报文送到**设备上的 C 服务端**。

## 这是什么

`transport/dsoftbus.py` 走 OpenHarmony 软总线（需要真机与 hichain 互信）；
`transport/loopback.py` 走同进程队列。

这个实现走第三条：**设备上那个用 C 写的 TCP 服务端**。

它存在的意义不是"又一个 transport"，而是把两件事连起来：

    协商协议（Python）  ──TCP──▶  C 服务端（设备内，poll 循环）

C 服务端在此之前只会跑 VDR 命令或回 `ACK:`。加上「JSON 原样回显」之后，
它才真能承载协商报文 —— 因为 `Message.encode()` 产出的就是 JSON，
任何前缀都会让 `Message.decode()` 失败。

## 连接方式

设备上的服务端只绑 `127.0.0.1`（不对外暴露），所以宿主机上要先转发：

    hdc fport tcp:19999 tcp:<设备上显示的端口>

然后：

    with NativeGatewayTransport("agent_A", port=19999) as t:
        t.send(Message(kind="result", sender="agent_A", receiver="agent_B", ...))

## 边界

- **不做重连**：端口转发断了就是断了，重连归调用方；
- **同步语义**：`_wire_put` 发一帧、读一帧回显；`_wire_get` 没有对端推送，
  所以恒返回 `None`（这是与 loopback 的**真实差异**，不假装成一样）；
- 连不上时 `start()` 抛 `TransportError` 并说清要检查什么 —— **静默降级是最难查的一类问题**。
"""
from __future__ import annotations

import socket
import struct

from .base import (
    MalformedMessage,
    Message,
    Transport,
    TransportClosed,
    TransportError,
    TransportTimeout,
)
#: 帧长上限：与 ArkTS 的 MAX_FRAME_BYTES、C 的 OC_MAX_FRAME_BYTES 同值。
#: 定义在 dsoftbus.py 里（那是第一个用到它的后端），这里引用同一份，不复制常量。
from .dsoftbus import MAX_FRAME_BYTES

#: 长度头：4 字节大端。与 C 侧 frame_codec、ArkTS 的 encodeFrame 同一规格。
_HEADER = struct.Struct(">I")


class NativeGatewayTransport(Transport):
    """走 TCP 到原生 C 服务端的传输。"""

    def __init__(
        self,
        node_id: str,
        *,
        host: str = "127.0.0.1",
        port: int = 19999,
        connect_timeout: float = 3.0,
        io_timeout: float = 3.0,
        require_ack: bool = False,
        **kwargs: object,
    ) -> None:
        # require_ack 默认 False：**回显本身就是确认**。
        # 若置 True，基类的接收线程会为每条收到的消息回一个 ACK，
        # 而那个 ACK 也要走 _wire_put —— 它同步等回显，于是接收线程
        # 会等自己发出去的 ACK 的回显，必然死锁。
        super().__init__(node_id, require_ack=require_ack, **kwargs)  # type: ignore[arg-type]
        self.host = host
        self.port = port
        self.connect_timeout = connect_timeout
        self.io_timeout = io_timeout
        self._sock: socket.socket | None = None

    # -- 生命周期 ---------------------------------------------------------

    def start(self) -> None:
        if self._sock is not None:
            return
        try:
            sock = socket.create_connection((self.host, self.port), timeout=self.connect_timeout)
        except OSError as exc:
            raise TransportError(
                f"连不上原生网关 {self.host}:{self.port} —— "
                f"设备上的服务端起没起？宿主端口转发做了吗（hdc fport）？原始错误：{exc}"
            ) from exc
        sock.settimeout(self.io_timeout)
        self._sock = sock
        # 基类的 start() 负责 _running 标记与接收线程。
        # 接收线程只调 _wire_get（本实现恒返回 None），不碰 socket ——
        # 所以 socket 上只有 send 一个使用者，没有并发问题。
        super().start()

    def stop(self) -> None:
        super().stop()
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    # -- 线缆原语 ---------------------------------------------------------

    def _wire_put(self, message: Message) -> bool:
        sock = self._sock
        if sock is None:
            raise TransportClosed("native gateway 未启动（先调 start()）")

        body = message.encode()
        if len(body) > MAX_FRAME_BYTES:
            raise MalformedMessage(f"报文 {len(body)} 字节超过上限 {MAX_FRAME_BYTES}")
        frame = _HEADER.pack(len(body)) + body

        try:
            sock.sendall(frame)
            reply = self._read_frame(sock)
        except socket.timeout as exc:
            raise TransportTimeout("原生网关读回超时") from exc
        except OSError as exc:
            raise TransportClosed(f"原生网关连接中断：{exc}") from exc

        # 服务端对 JSON 报文**原样回显**，所以这里应当是同一份字节。
        # 不一致就说明对端不是我们以为的那个服务端 —— 必须响，不能猜。
        if reply != body:
            raise MalformedMessage(
                f"回显与发出去的不一致（发 {len(body)} 字节，收 {len(reply)} 字节）——"
                "对端可能不是原生 C 服务端"
            )
        return True

    def _wire_get(self, timeout: float | None) -> Message | None:
        # 这个后端没有「对端主动推来的消息」：C 服务端是同步回显的。
        # 这是与 loopback 的真实差异，明写在这里，不假装成一样。
        return None

    # -- 内部 -------------------------------------------------------------

    @staticmethod
    def _read_frame(sock: socket.socket) -> bytes:
        header = _recv_exact(sock, _HEADER.size)
        (length,) = _HEADER.unpack(header)
        if length > MAX_FRAME_BYTES:
            raise MalformedMessage(f"帧长度非法：{length}")
        return _recv_exact(sock, length)


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise TransportClosed("对端关闭了连接")
        buf += chunk
    return buf
