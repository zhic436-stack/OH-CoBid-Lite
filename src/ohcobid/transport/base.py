"""传输层抽象：把「Agent 之间怎么通信」与「Agent 协商逻辑」解耦。

OH-CoBid 协议层只依赖本模块的 :class:`Transport` 接口，不关心底层通道是
OpenHarmony DSoftBus、loopback 还是其他实现。这样：

- 协议与实验逻辑可以在**没有设备**的环境中确定性验证（离线、可复现）；
- OpenHarmony 设备侧只需实现同一个接口，对外暴露 DSoftBus 的发现/组网/传输能力。

消息可靠性（ACK / 超时 / 重试）在**基类**里统一实现，子类只需关心"怎么把字节
放到对端"和"怎么从本端取走字节"两件事。
"""

from __future__ import annotations

import abc
import json
import queue
import threading
import time
import uuid
from dataclasses import dataclass, field, replace
from typing import Any, Sequence


class MessageKind:
    """消息类型常量（字符串，便于跨语言/跨设备实现）。"""

    TASK = "task"
    BID = "bid"
    CROSS_CHECK = "cross_check"
    LOCK = "lock"
    RESULT = "result"
    ACK = "ack"


class TransportError(Exception):
    """传输层异常基类。"""


class TransportClosed(TransportError):
    """在未启动或已停止的传输上执行操作。"""


class TransportTimeout(TransportError):
    """等待 ACK 超时（重试耗尽）。"""


class MalformedMessage(TransportError):
    """消息无法解析或字段非法（对应方案中的 F1 Schema Error）。"""


_REQUIRED_FIELDS = ("kind", "sender", "receiver", "task_id", "message_id", "payload")


@dataclass(frozen=True)
class Message:
    """一条 Agent 间消息。

    所有消息必须携带 ``task_id``、``sender``、``receiver``、``message_id``、``timestamp``
    （对应方案第二十四节的数据结构约定）。
    """

    kind: str
    sender: str
    receiver: str
    task_id: str
    payload: dict[str, Any] = field(default_factory=dict)
    message_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    #: 是否为广播消息。广播**在统计上只算一条**（依据：DSoftBus 的 PublishLNN
    #: 本身就是广播机制），且接收端不回 ACK（广播是尽力而为）。
    broadcast: bool = False

    def encode(self) -> bytes:
        """序列化为紧凑 UTF-8 JSON（用于统计序列化字节数）。

        ``broadcast`` 只在为真时写入，避免给普通单播消息增加无谓的字节。
        """
        data: dict[str, Any] = {
            "kind": self.kind,
            "sender": self.sender,
            "receiver": self.receiver,
            "task_id": self.task_id,
            "message_id": self.message_id,
            "timestamp": self.timestamp,
            "payload": self.payload,
        }
        if self.broadcast:
            data["broadcast"] = True
        return json.dumps(
            data,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")

    @classmethod
    def decode(cls, raw: bytes) -> "Message":
        """反序列化，校验字段完整性；失败抛出 :class:`MalformedMessage`。"""
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MalformedMessage(f"无法解析消息: {exc}") from exc
        if not isinstance(data, dict):
            raise MalformedMessage("消息必须是 JSON 对象")
        missing = [name for name in _REQUIRED_FIELDS if name not in data]
        if missing:
            raise MalformedMessage(f"消息缺少字段: {missing}")
        if not isinstance(data["payload"], dict):
            raise MalformedMessage("payload 必须是 JSON 对象")
        return cls(
            kind=str(data["kind"]),
            sender=str(data["sender"]),
            receiver=str(data["receiver"]),
            task_id=str(data["task_id"]),
            payload=data["payload"],
            message_id=str(data["message_id"]),
            timestamp=float(data.get("timestamp", time.time())),
            broadcast=bool(data.get("broadcast", False)),
        )

    def size_bytes(self) -> int:
        """消息序列化后的字节数（通信成本指标之一）。"""
        return len(self.encode())

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "sender": self.sender,
            "receiver": self.receiver,
            "task_id": self.task_id,
            "payload": self.payload,
            "message_id": self.message_id,
            "timestamp": self.timestamp,
            "broadcast": self.broadcast,
        }


@dataclass
class SendResult:
    """一次发送的结果（用于日志与通信成本统计）。"""

    message_id: str
    ok: bool
    acked: bool
    attempts: int
    latency_ms: float | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": self.message_id,
            "ok": self.ok,
            "acked": self.acked,
            "attempts": self.attempts,
            "latency_ms": self.latency_ms,
            "error": self.error,
        }


@dataclass
class TransportStats:
    """通信成本统计（对应方案第十五节 Communication Cost）。"""

    messages_sent: int = 0
    messages_received: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    retries: int = 0
    failures: int = 0
    #: 广播投递被链路丢弃的**接收者次数**。广播不重传，这些丢失只能靠上层协议的
    #: 超时/降级来兜底——必须可见，否则链路劣化无法被度量。
    broadcast_drops: int = 0
    latencies_ms: list[float] = field(default_factory=list)

    def record_latency(self, latency_ms: float | None) -> None:
        if latency_ms is not None:
            self.latencies_ms.append(latency_ms)

    @property
    def mean_latency_ms(self) -> float | None:
        if not self.latencies_ms:
            return None
        return sum(self.latencies_ms) / len(self.latencies_ms)

    def to_dict(self) -> dict[str, Any]:
        return {
            "messages_sent": self.messages_sent,
            "messages_received": self.messages_received,
            "bytes_sent": self.bytes_sent,
            "bytes_received": self.bytes_received,
            "retries": self.retries,
            "failures": self.failures,
            "broadcast_drops": self.broadcast_drops,
            "mean_latency_ms": self.mean_latency_ms,
        }


class Transport(abc.ABC):
    """Agent 间传输接口。

    子类只需实现两个"线缆"原语：

    - :meth:`_wire_put`：把消息投递到对端的线上（失败/丢包由底层决定）
    - :meth:`_wire_get`：从本端的线上取一条消息（超时返回 ``None``）

    ACK、超时、重试、统计由基类统一处理。
    """

    #: 环回后端的 ``False`` 表示可重试的模拟丢包；设备网关的 ``False``
    #: 则表示已收到明确拒绝。子类按其线缆语义选择是否立即失败。
    _immediate_reject_on_wire_false = False

    def __init__(
        self,
        node_id: str,
        *,
        require_ack: bool = True,
        ack_timeout: float = 1.0,
        max_retries: int = 2,
    ) -> None:
        self.node_id = node_id
        self.require_ack = require_ack
        self.ack_timeout = ack_timeout
        self.max_retries = max_retries

        self._inbox: "queue.Queue[Message]" = queue.Queue()
        self._acks: dict[str, threading.Event] = {}
        self._lock = threading.Lock()
        self._stats = TransportStats()
        self._running = False
        self._receiver: threading.Thread | None = None

    # ------------------------------------------------------------------ 子类实现
    @abc.abstractmethod
    def _wire_put(self, message: Message) -> bool | None:
        """把消息投递到对端。

        返回 ``True`` 表示投递成功、``False`` 表示**确定失败**（如链路丢包）、
        ``None`` 表示底层无法判断（按成功处理）。

        这个返回值是必要的：广播不要求 ACK，若再不记录投递结果，
        **丢包就会完全静默**——鲁棒性实验将无法观测到任何链路劣化。
        """

    @abc.abstractmethod
    def _wire_get(self, timeout: float | None) -> Message | None:
        """从本端取一条消息，超时返回 ``None``。"""

    # ------------------------------------------------------------------ 生命周期
    def start(self) -> None:
        """启动接收循环（负责回 ACK 与投递到 inbox）。"""
        if self._running:
            return
        self._running = True
        self._receiver = threading.Thread(
            target=self._receive_loop, name=f"rx-{self.node_id}", daemon=True
        )
        self._receiver.start()

    def stop(self) -> None:
        """停止接收循环；幂等。"""
        if not self._running:
            return
        self._running = False
        if self._receiver is not None:
            self._receiver.join(timeout=2.0)
            self._receiver = None

    def __enter__(self) -> "Transport":
        self.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop()

    @property
    def is_running(self) -> bool:
        return self._running

    # ------------------------------------------------------------------ 公共操作
    def send(self, message: Message) -> SendResult:
        """发送一条消息。

        ``require_ack=True`` 时会等待 ACK，超时按 ``ack_timeout`` 重试，
        最多 ``max_retries`` 次；重试耗尽返回 ``ok=False`` 的结果（不抛异常，
        以便上层把它当作 F3 Execution Error 记录）。
        """
        if not self._running:
            raise TransportClosed(f"节点 {self.node_id} 未启动，无法发送")
        if message.sender != self.node_id:
            raise ValueError(
                f"消息 sender={message.sender!r} 与节点 {self.node_id!r} 不一致"
            )

        started = time.perf_counter()
        attempts = 0

        while attempts <= self.max_retries:
            attempts += 1
            ack_event: threading.Event | None = None
            if self.require_ack:
                ack_event = threading.Event()
                with self._lock:
                    self._acks[message.message_id] = ack_event

            delivered = self._wire_put(message)
            self._stats.messages_sent += 1
            self._stats.bytes_sent += message.size_bytes()

            # ``False`` means the wire backend has a definite negative result
            # (for example DSoftBus returned send_ok=false). Waiting for an ACK
            # after that would turn a diagnosable rejection into a misleading
            # timeout, and ``require_ack=False`` used to report it as success.
            if delivered is False and self._immediate_reject_on_wire_false:
                with self._lock:
                    self._acks.pop(message.message_id, None)
                self._stats.failures += 1
                return SendResult(
                    message_id=message.message_id,
                    ok=False,
                    acked=False,
                    attempts=attempts,
                    latency_ms=(time.perf_counter() - started) * 1000.0,
                    error="wire rejected",
                )

            if not self.require_ack:
                latency = (time.perf_counter() - started) * 1000.0
                self._stats.record_latency(latency)
                return SendResult(
                    message_id=message.message_id,
                    ok=True,
                    acked=False,
                    attempts=attempts,
                    latency_ms=latency,
                )

            assert ack_event is not None
            if ack_event.wait(self.ack_timeout):
                with self._lock:
                    self._acks.pop(message.message_id, None)
                latency = (time.perf_counter() - started) * 1000.0
                self._stats.record_latency(latency)
                return SendResult(
                    message_id=message.message_id,
                    ok=True,
                    acked=True,
                    attempts=attempts,
                    latency_ms=latency,
                )

            with self._lock:
                self._acks.pop(message.message_id, None)
            if attempts <= self.max_retries:
                self._stats.retries += 1

        self._stats.failures += 1
        return SendResult(
            message_id=message.message_id,
            ok=False,
            acked=False,
            attempts=attempts,
            latency_ms=(time.perf_counter() - started) * 1000.0,
            error="ack timeout",
        )

    def broadcast(self, message: Message, receivers: Sequence[str]) -> SendResult:
        """一次广播给多个节点。

        两个语义要点（都是为了让通信成本反映**真实链路**而不是模拟细节）：

        1. **统计上只算一条消息**。依据是 OpenHarmony DSoftBus 的 ``PublishLNN``
           本身就是广播机制：真实链路上只产生一份报文。若按接收者个数拆成
           ``n-1`` 条，会系统性高估广播成本，使"带广播语义的协议"在对比中吃亏。
        2. **不要求 ACK**（广播是尽力而为），与单播的可靠语义明确区分开。

        ``message.receiver`` 会被忽略并展开为各个接收者。
        """
        if not self._running:
            raise TransportClosed(f"节点 {self.node_id} 未启动，无法广播")
        if message.sender != self.node_id:
            raise ValueError(
                f"消息 sender={message.sender!r} 与节点 {self.node_id!r} 不一致"
            )

        started = time.perf_counter()
        targets = [target for target in receivers if target != self.node_id]
        dropped = 0
        for target in targets:
            if self._wire_put(replace(message, receiver=target, broadcast=True)) is False:
                dropped += 1

        self._stats.messages_sent += 1
        self._stats.broadcast_drops += dropped
        self._stats.bytes_sent += message.size_bytes()
        latency = (time.perf_counter() - started) * 1000.0
        self._stats.record_latency(latency)
        return SendResult(
            message_id=message.message_id,
            ok=True,
            acked=False,
            attempts=1,
            latency_ms=latency,
        )

    def recv(self, timeout: float | None = None) -> Message | None:
        """取出下一条投递给本节点的应用层消息（不含 ACK），超时返回 ``None``。"""
        try:
            return self._inbox.get(timeout=timeout)
        except queue.Empty:
            return None

    def stats(self) -> TransportStats:
        """返回统计快照（列表字段为副本，避免外部修改内部状态）。"""
        with self._lock:
            return TransportStats(
                messages_sent=self._stats.messages_sent,
                messages_received=self._stats.messages_received,
                bytes_sent=self._stats.bytes_sent,
                bytes_received=self._stats.bytes_received,
                retries=self._stats.retries,
                failures=self._stats.failures,
                broadcast_drops=self._stats.broadcast_drops,
                latencies_ms=list(self._stats.latencies_ms),
            )

    # ------------------------------------------------------------------ 内部
    def _receive_loop(self) -> None:
        while self._running:
            message = self._wire_get(timeout=0.05)
            if message is None:
                continue

            self._stats.messages_received += 1
            self._stats.bytes_received += message.size_bytes()

            if message.kind == MessageKind.ACK:
                ack_for = message.payload.get("ack_for")
                with self._lock:
                    event = self._acks.get(str(ack_for)) if ack_for else None
                if event is not None:
                    event.set()
                continue

            if self.require_ack and not message.broadcast:
                # 由接收端传输层回复 ACK（模拟接收侧协议栈确认）；
                # ACK 同样计入通信成本统计（真实网络中它也占用带宽）。
                # 广播消息不回 ACK：广播是尽力而为，逐个确认会抹掉广播的成本优势。
                ack = Message(
                    kind=MessageKind.ACK,
                    sender=self.node_id,
                    receiver=message.sender,
                    task_id=message.task_id,
                    payload={"ack_for": message.message_id},
                )
                self._wire_put(ack)
                with self._lock:
                    self._stats.messages_sent += 1
                    self._stats.bytes_sent += ack.size_bytes()

            self._inbox.put(message)
