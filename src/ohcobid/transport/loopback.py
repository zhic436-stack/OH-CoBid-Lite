"""进程内 loopback 传输后端：离线、确定性、可注入延迟与丢包。

用途（见方案第二十一节 W1 的验收要求）：

- 在没有 OpenHarmony 设备的环境里验证"多节点通信闭环 + ACK + 超时重试 + 日志"；
- 通过 ``latency_seconds`` / ``drop_probability`` 注入网络劣化，测试协议的鲁棒性；
- 通过 ``seed`` 固定随机源，保证实验**可复现**。

多个 :class:`LoopbackTransport` 挂在同一个 :class:`LoopbackNetwork` 上即构成一个
"局域网"，等价于 DSoftBus 里处于同一 LAN 的多台设备。
"""

from __future__ import annotations

import queue
import random
import time

from .base import Message, Transport


class LoopbackNetwork:
    """一组共享同一"网络"的节点（等价于同一个局域网）。"""

    def __init__(
        self,
        *,
        latency_seconds: float = 0.0,
        drop_probability: float = 0.0,
        seed: int | None = None,
    ) -> None:
        if not 0.0 <= drop_probability <= 1.0:
            raise ValueError("drop_probability 必须位于 [0, 1]")
        if latency_seconds < 0:
            raise ValueError("latency_seconds 不能为负")
        self.latency_seconds = latency_seconds
        self.drop_probability = drop_probability
        self._rng = random.Random(seed)
        self._queues: dict[str, "queue.Queue[Message]"] = {}

    # ------------------------------------------------------------------ 内部
    def _register(self, node_id: str) -> "queue.Queue[Message]":
        if node_id in self._queues:
            raise ValueError(f"节点 {node_id!r} 已存在于该网络")
        wire: "queue.Queue[Message]" = queue.Queue()
        self._queues[node_id] = wire
        return wire

    def _wire_of(self, node_id: str) -> "queue.Queue[Message]":
        try:
            return self._queues[node_id]
        except KeyError as exc:
            raise KeyError(
                f"目标节点 {node_id!r} 不在该网络中（已知节点: {sorted(self._queues)}）"
            ) from exc

    def _transmit(self, node_id: str, message: Message) -> bool:
        """投递一条消息；返回是否成功（丢包返回 False）。"""
        if self.drop_probability and self._rng.random() < self.drop_probability:
            return False
        if self.latency_seconds > 0:
            time.sleep(self.latency_seconds)
        self._wire_of(node_id).put(message)
        return True

    # ------------------------------------------------------------------ 公共
    def node(self, node_id: str, **kwargs: object) -> "LoopbackTransport":
        """在网络中创建一个节点（设备）。"""
        return LoopbackTransport(node_id, self, **kwargs)  # type: ignore[arg-type]

    @property
    def node_ids(self) -> list[str]:
        return sorted(self._queues)


class LoopbackTransport(Transport):
    """基于进程内队列的传输实现。"""

    def __init__(self, node_id: str, network: LoopbackNetwork, **kwargs: object) -> None:
        super().__init__(node_id, **kwargs)  # type: ignore[arg-type]
        self._network = network
        self._wire = network._register(node_id)

    def _wire_put(self, message: Message) -> bool:
        """投递并返回结果——丢包必须能被上层看见（广播不重传，全靠这个计数）。"""
        return self._network._transmit(message.receiver, message)

    def _wire_get(self, timeout: float | None) -> Message | None:
        try:
            return self._wire.get(timeout=timeout)
        except queue.Empty:
            return None
