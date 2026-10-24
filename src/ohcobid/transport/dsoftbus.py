"""DSoftBus 传输后端：把 OH-CoBid 协议接到 OpenHarmony 的分布式软总线。

**为什么是"Python 侧 ↔ TCP ↔ ArkTS 网关"而不是直接在 Python 里调 DSoftBus**

OpenHarmony 的分布式能力通过 **ArkTS** API 暴露，**没有 Python 绑定**：

- ``@kit.DistributedServiceKit`` 的 ``distributedDeviceManager``：设备发现与信任绑定；
- 同 Kit 的 ``abilityConnectionManager``（API 18+）：跨设备会话与数据收发。

因此本后端拆成两半：

    Python 侧（本模块）  ── TCP 桥接协议 ──▶  OH 设备侧 ArkTS 网关（adapters/ohos/）

这样拆的两个理由：

1. **可离线验证**：桥接协议与路由逻辑可以用一个本地 TCP 网关**完整测通**，不需要任何设备
   ——设备不是想有就有的，把"能被验证的部分"和"必须等设备的部分"分开，进度才不被卡住；
2. **设备侧可替换**：真实部署时只需在 ArkTS 侧把同一套桥接协议接到 DSoftBus 上，
   Python 侧一行都不用改。

**OpenHarmony 侧的硬约束（它们直接决定了本模块的形状）**

| 约束 | 对本模块的影响 |
|---|---|
| 需 ``ohos.permission.DISTRIBUTED_DATASYNC`` | 权限只能在 ArkTS 侧声明，Python 侧无从申请——所以网关必须存在 |
| **发现链路 ≠ 可信设备链路** | ``discover()`` 只回答"能看到谁"；**能发消息的前提是 ``bind()`` 已成功**，故 :class:`DeviceInfo` 必须带 ``trusted`` 标志 |
| Wi-Fi 场景要求同一局域网、发现持续 2 分钟且上限 99 台 | ``discover()`` 返回的是**快照**，不是实时视图；部署前提写进 adapters/ohos/README.md |
| ``sendMessage`` 文本上限 1KB，更大的要走 ``sendData``（ArrayBuffer） | 本模块**统一走字节通道**，不为大小分叉 |

**失败语义**（与 :mod:`ohcobid.transport.base` 的约定一致）

- ``_wire_put`` 返回 ``True`` 表示网关确认投递；``False`` 表示**确定失败**
  （对端不可信 / 链路断开）。这个返回值不能省——广播不重传，
  若再不记录投递结果，丢包就会完全静默（鲁棒性实验将观测不到任何劣化）。
- 网关整个不可达时抛 :class:`GatewayUnavailable`，由上层记 F3 Execution Error，
  而不是让整轮实验崩掉。
"""

from __future__ import annotations

import abc
import json
import queue
import socket
import struct
import threading
from dataclasses import dataclass
from typing import Any, Sequence

from .base import MalformedMessage, Message, Transport

__all__ = [
    "DeviceInfo",
    "DSoftBusGateway",
    "DSoftBusTransport",
    "GatewayUnavailable",
    "TcpGatewayClient",
    "decode_frame",
    "encode_frame",
]


class GatewayUnavailable(Exception):
    """网关不可达、握手失败或连接中断。

    单独定义而不复用 :class:`TransportError`：前者是"设备侧还没准备好"，
    后者是"协议层数据有问题"，两者的处置方式完全不同。
    """


@dataclass(frozen=True)
class DeviceInfo:
    """一台设备的元信息（对应官方 ``DeviceBasicInfo`` 加上信任状态）。

    ``trusted=False`` 表示设备**能被发现但还不能通信**——这是 OpenHarmony 上最容易
    踩的坑：``startDiscovering`` 的成功只说明"看得见"，真正能发消息必须 ``bindTarget``
    成功（即 DDS 已同步）。
    """

    device_id: str
    device_name: str = ""
    device_type: int = 0
    network_id: str = ""
    trusted: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "device_type": self.device_type,
            "network_id": self.network_id,
            "trusted": self.trusted,
        }


# ---------------------------------------------------------------------- 桥接协议
_FRAME_HEADER = struct.Struct(">I")
#: 单帧上限。防御性：坏掉的对端不该能把我们的内存吃光。
MAX_FRAME_BYTES = 1 << 20


def encode_frame(payload: dict) -> bytes:
    """把一条控制/数据帧编码为 ``[4 字节大端长度][UTF-8 JSON]``。

    长度前缀是必要的：TCP 是字节流，没有消息边界；不显式分帧就只能靠"读一次"
    碰运气，长消息必然被截断。ArkTS 侧实现同一套分帧。
    """
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(body) > MAX_FRAME_BYTES:
        raise ValueError(f"帧过大：{len(body)} > {MAX_FRAME_BYTES}")
    return _FRAME_HEADER.pack(len(body)) + body


def _recv_exactly(sock: socket.socket, count: int) -> bytes | None:
    """精确读够 ``count`` 字节；对端正常关闭返回 ``None``。"""
    chunks: list[bytes] = []
    remaining = count
    while remaining > 0:
        try:
            chunk = sock.recv(remaining)
        except OSError as exc:
            raise GatewayUnavailable(f"读取网关失败: {exc}") from exc
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def decode_frame(sock: socket.socket) -> dict | None:
    """从 socket 读一帧；对端关闭返回 ``None``。"""
    header = _recv_exactly(sock, _FRAME_HEADER.size)
    if header is None:
        return None
    (length,) = _FRAME_HEADER.unpack(header)
    if length > MAX_FRAME_BYTES:
        raise MalformedMessage(f"帧长度非法: {length}")
    body = _recv_exactly(sock, length)
    if body is None:
        return None
    try:
        parsed = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MalformedMessage(f"帧无法解析: {exc}") from exc
    if not isinstance(parsed, dict):
        raise MalformedMessage("帧必须是 JSON 对象")
    return parsed


# ---------------------------------------------------------------------- 网关接口
class DSoftBusGateway(abc.ABC):
    """设备侧网关的 Python 侧视图。

    只暴露四件事：发、收、发现、关闭。**刻意不暴露 bind**——信任绑定是用户交互行为
    （PIN 码确认），由设备侧 UI 触发，不该由协议层程序化调用。
    """

    @abc.abstractmethod
    def send_message(self, message: Message) -> bool:
        """投递一条消息。返回 ``False`` 表示**确定失败**（对端不可信/链路断开）。"""

    @abc.abstractmethod
    def poll_message(self, timeout: float | None) -> Message | None:
        """取一条发给本节点的消息，超时返回 ``None``。"""

    @abc.abstractmethod
    def discover(self) -> list[DeviceInfo]:
        """返回当前可见/已信任设备的**快照**。"""

    @abc.abstractmethod
    def close(self) -> None: ...


class TcpGatewayClient(DSoftBusGateway):
    """通过 TCP 与 OH 设备侧的 ArkTS 网关通信。

    本类**不依赖任何 OpenHarmony 组件**，因此可以用一个本地假网关完整测试；
    真实部署时把对端换成设备上的网关即可。

    桥接消息（JSON，长度前缀分帧）：

    ==================  ==========================================
    ``hello``           ``{"kind":"hello","node_id":"agent_A"}``
    ``send``            ``{"kind":"send","to":"agent_B","message":{...}}``
    ``recv``            ``{"kind":"recv","from":"agent_B","message":{...}}``
    ``send_ok``         ``{"kind":"send_ok","message_id":..,"ok":true}``
    ``devices``         ``{"kind":"devices","devices":[...]}``
    ``discover``        ``{"kind":"discover"}``
    ==================  ==========================================
    """

    def __init__(
        self,
        *,
        node_id: str,
        host: str = "127.0.0.1",
        port: int = 9527,
        timeout: float = 5.0,
    ) -> None:
        self.node_id = node_id
        self.host = host
        self.port = port
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._lock = threading.Lock()
        self._inbox: "queue.Queue[Message]" = queue.Queue()
        self._acks: dict[str, threading.Event] = {}
        #: 网关对每次 send 的回执（key 为 message_id）
        self._send_results: dict[str, bool] = {}
        #: discover() 收到的最新快照。DeviceInfo.trusted 区分「看得见」与「能通信」
        self._devices: list[DeviceInfo] = []
        self._devices_ready = threading.Event()
        self._reader: threading.Thread | None = None
        self._running = False
        #: 断线自动重连（默认开）。设 False 则行为与改动前完全一致。
        self.auto_reconnect = True
        #: 重连尝试上限（0 = 无限）。
        self.max_reconnects = 3
        #: 每次重连前的等待（秒），按次数线性退避。
        self.reconnect_backoff = 0.5
        #: 累计重连成功次数，便于实验里观测链路抖动。
        self.reconnect_count = 0

    # ------------------------------------------------------------------ 生命周期
    def connect(self) -> None:
        """建立连接并完成 ``hello`` 握手。"""
        try:
            sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        except OSError as exc:
            raise GatewayUnavailable(
                f"无法连接 DSoftBus 网关 {self.host}:{self.port} —— {exc}。"
                "设备侧的 ArkTS 网关未启动，或桥接地址配置错误。"
            ) from exc
        self._sock = sock
        self._running = True
        self._reader = threading.Thread(
            target=self._read_loop, name=f"gw-{self.node_id}", daemon=True
        )
        self._reader.start()
        self._send({"kind": "hello", "node_id": self.node_id})

    def _reconnect(self) -> bool:
        """断线后重连并重发 hello。成功返回 True。

        为什么需要它：网关进程重启、TCP 被中间设备掐断、或设备侧网关崩溃，
        都会让 ``self._sock`` 上的读写同时失效。若不重连，此后**每一次**
        ``send_message`` 都会返回 False，实验会把整段记成 F3 Execution Error ——
        那看起来像「机制坏了」，实际只是「够不着网关」。
        """
        if not self.auto_reconnect:
            return False
        # 先把旧连接清干净（读线程可能还挂着）
        self._running = False
        old = self._sock
        self._sock = None
        if old is not None:
            try:
                old.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                old.close()
            except OSError:
                pass
        attempts = self.max_reconnects if self.max_reconnects > 0 else 10 ** 6
        for i in range(attempts):
            if i:
                time.sleep(self.reconnect_backoff * i)
            try:
                sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            except OSError:
                continue
            self._sock = sock
            self._running = True
            self._reader = threading.Thread(
                target=self._read_loop, name=f"gw-{self.node_id}-r{self.reconnect_count + 1}",
                daemon=True,
            )
            self._reader.start()
            try:
                self._send({"kind": "hello", "node_id": self.node_id})
            except GatewayUnavailable:
                continue
            self.reconnect_count += 1
            return True
        return False

    def close(self) -> None:
        self._running = False
        if self._sock is not None:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self._sock.close()
            self._sock = None
        if self._reader is not None:
            self._reader.join(timeout=2.0)
            self._reader = None

    # ------------------------------------------------------------------ 网关接口
    def send_message(self, message: Message) -> bool:
        expected = message.message_id
        event = threading.Event()
        with self._lock:
            self._acks[expected] = event
        try:
            self._send(
                {
                    "kind": "send",
                    "to": message.receiver,
                    "message": message.to_dict(),
                }
            )
            if event.wait(self.timeout):
                with self._lock:
                    ok = self._send_results.pop(expected, True)
                return bool(ok)
            # 等不到回执 = 投递状态未知。**先怀疑链路已断**：TCP 的 sendall 只写进
            # 本地发送缓冲，对端死掉时它不会报错，所以「写成功但无 ACK」是断线的
            # 典型表现。重连一次再重发，仍无回执才判失败。
            if self.auto_reconnect and self._reconnect():
                retry_ev = threading.Event()
                with self._lock:
                    self._acks[expected] = retry_ev
                try:
                    self._send(
                        {
                            "kind": "send",
                            "to": message.receiver,
                            "message": message.to_dict(),
                        }
                    )
                    if retry_ev.wait(self.timeout):
                        with self._lock:
                            ok = self._send_results.pop(expected, True)
                        return bool(ok)
                finally:
                    with self._lock:
                        self._acks.pop(expected, None)
            # 网关没有回执、重连也失败：投递状态未知。不能把未知写成成功。
            return False
        finally:
            with self._lock:
                self._acks.pop(expected, None)

    def poll_message(self, timeout: float | None) -> Message | None:
        try:
            return self._inbox.get(timeout=timeout)
        except queue.Empty:
            return None

    def discover(self) -> list[DeviceInfo]:
        """请求设备快照。

        注意这是**快照**：OpenHarmony 的发现会持续一段时间且上限 99 台，
        结果不是实时视图。真实部署时上游需要接受这种"最终一致"。
        """
        self._devices.clear()
        self._devices_ready.clear()
        self._send({"kind": "discover"})
        self._devices_ready.wait(self.timeout)
        return list(self._devices)

    # ------------------------------------------------------------------ 内部
    def _send(self, payload: dict) -> None:
        sock = self._sock
        if sock is None:
            # 没连接时先尝试接上（首次 connect 之外的重连路径）
            if payload.get("kind") != "hello" and self._reconnect():
                sock = self._sock
            if sock is None:
                raise GatewayUnavailable("网关连接尚未建立")
        try:
            sock.sendall(encode_frame(payload))
        except OSError as exc:
            # 写失败 = 链路已断。重连一次再重发，仍失败才向上报。
            if payload.get("kind") != "hello" and self._reconnect():
                sock = self._sock
                if sock is not None:
                    try:
                        sock.sendall(encode_frame(payload))
                        return
                    except OSError as exc2:
                        raise GatewayUnavailable(f"重连后仍写入失败: {exc2}") from exc2
            raise GatewayUnavailable(f"写入网关失败: {exc}") from exc

    def _read_loop(self) -> None:
        sock = self._sock
        if sock is None:
            return
        try:
            while self._running:
                frame = decode_frame(sock)
                if frame is None:
                    break
                self._handle_frame(frame)
        except (GatewayUnavailable, MalformedMessage):
            pass
        finally:
            self._running = False

    def _handle_frame(self, frame: dict) -> None:
        kind = str(frame.get("kind", ""))
        if kind == "recv":
            raw = frame.get("message")
            if isinstance(raw, dict):
                try:
                    self._inbox.put(Message.decode(json.dumps(raw).encode("utf-8")))
                except MalformedMessage:
                    pass
        elif kind == "send_ok":
            message_id = str(frame.get("message_id", ""))
            with self._lock:
                self._send_results[message_id] = bool(frame.get("ok", True))
                self._acks.get(message_id, threading.Event()).set()
        elif kind == "devices":
            raw_list = frame.get("devices")
            if isinstance(raw_list, list):
                self._devices = [
                    DeviceInfo(
                        device_id=str(item.get("device_id", "")),
                        device_name=str(item.get("device_name", "")),
                        device_type=int(item.get("device_type", 0) or 0),
                        network_id=str(item.get("network_id", "")),
                        trusted=bool(item.get("trusted", False)),
                    )
                    for item in raw_list
                    if isinstance(item, dict) and item.get("device_id")
                ]
            self._devices_ready.set()


class DSoftBusTransport(Transport):
    """把 :class:`DSoftBusGateway` 接到 :class:`~ohcobid.transport.base.Transport`。

    只实现两个"线缆"原语，ACK / 超时 / 重试 / 统计全部由基类处理——
    这也正是当初把传输层做成可插拔的收益：**协议一次都不用改**。
    """

    _immediate_reject_on_wire_false = True

    def __init__(
        self,
        node_id: str,
        *,
        gateway: DSoftBusGateway,
        require_ack: bool = True,
        ack_timeout: float = 1.0,
        max_retries: int = 2,
    ) -> None:
        super().__init__(
            node_id,
            require_ack=require_ack,
            ack_timeout=ack_timeout,
            max_retries=max_retries,
        )
        self.gateway = gateway

    def _wire_put(self, message: Message) -> bool | None:
        try:
            return self.gateway.send_message(message)
        except GatewayUnavailable:
            # 网关挂了不等于协议逻辑错了：返回 False 让基类按投递失败记账，
            # 上层会把它记成 F3 Execution Error。扔异常会把整轮实验打断。
            return False

    def _wire_get(self, timeout: float | None) -> Message | None:
        try:
            return self.gateway.poll_message(timeout)
        except GatewayUnavailable:
            return None

    def stop(self) -> None:
        super().stop()
        self.gateway.close()


def build_gateway_from_env(
    *, node_id: str, env_file: str | None = None
) -> TcpGatewayClient | None:
    """按环境配置构建网关客户端；**没配置时返回 ``None``**。

    与 LLM 客户端同样的约定：没有设备侧配置就干净地退回离线实验，
    而不是抛异常——没有设备的机器同样必须能跑通全部离线测试。
    """
    from ..llm.env import get_setting

    host = get_setting("OHCOBID_DSOFTBUS_HOST", env_file=env_file)
    if not host:
        return None
    port_text = get_setting("OHCOBID_DSOFTBUS_PORT", default="9527", env_file=env_file)
    try:
        port = int(port_text)
    except ValueError as exc:
        raise ValueError("OHCOBID_DSOFTBUS_PORT 必须是整数") from exc
    if not 1 <= port <= 65535:
        raise ValueError("OHCOBID_DSOFTBUS_PORT 必须在 1..65535")
    return TcpGatewayClient(node_id=node_id, host=host, port=port)


def default_device_ids(count: int, prefix: str = "agent_") -> Sequence[str]:
    """按 OH-CoBid 的 Agent 命名约定生成设备 id（占位，供适配层使用）。"""
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return [f"{prefix}{letters[index]}" for index in range(count)]
