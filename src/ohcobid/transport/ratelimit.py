# -*- coding: utf-8 -*-
"""入站限流：一个 Transport 包装层，按发送方限速，丢弃并**记账**。

## 为什么需要它

`docs/safety/THREAT-MODEL.md` 第 3.4 条：**没有入站限流**。

    rate_limit / _throttle 只存在于 src/ohcobid/clients/openai_compatible.py
    —— 那是限制**我们调 LLM** 的速率，不是限制**别人打我们**。

后果：一个节点可以用满带宽发帧，其它节点的消息淹没在噪声里。这不需要破解任何东西。

## 为什么做成包装层，而不是改 Transport

`Transport` 是 ABC，只有两个原语（`_wire_put` / `_wire_get`）。
包一层就能给**任何**后端加限流：loopback、DSoftBus 桥、原生网关，一处编写处处可用。

**而且不需要动受保护文件**（`cross_check.py` / `locking.py` / `baselines/cobid.py` /
`calibration.py` / `frozen_v1.json` 的 sha256 钉在 `test_vdr_isolation.py` 里）。

## 三个设计决定

**① 按发送方限速，不是全局限速。**
全局限速会让一个吵闹的节点饿死其他所有人 —— 那不是防护，那正好是攻击者想要的效果。
按 `message.sender` 分别计数，每个节点有自己的配额。

**② 超额丢弃，不抛异常。**
抛异常会被上层当成「链路坏了」，而实际是「对方太吵」。
丢弃 + 计数才是正确语义 —— 与已有的 `broadcast_drops` 一致：
**丢失必须可见，否则链路劣化无法被度量。**

**③ 计数必须能被读出来。**
本层的 `stats` 暴露 `rate_limited_drops` 与 `rate_limited_senders`。
**一个静默丢包的限流器，和没有限流器一样危险** —— 上层会以为消息丢了是网络问题。

## 它挡什么、不挡什么

挡：单节点的高速洪泛（令牌桶把速率压到预算内）。
不挡：
  - **慢速但持续的滥用**（速率在预算内，但内容有害）；
  - **伪造 `sender` 的洪泛**（换个名字就是新配额 —— 这需要身份认证，见威胁模型 3.1）；
  - **分布式洪泛**（很多节点各发一点）。

**这三条写在代码里，因为「限流器存在」很容易被误读成「洪泛解决了」。**
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from .base import Message, Transport

__all__ = ["RateLimitedTransport", "RateLimitStats"]


@dataclass
class _Bucket:
    """一个发送方的令牌桶。"""

    tokens: float
    last: float


@dataclass
class RateLimitStats:
    """限流层的可观测状态。**这些数必须能被读出来**，否则丢包是静默的。"""

    #: 因超额而被丢弃的消息数（按消息计，不是按字节）
    dropped: int = 0
    #: 被限过速的发送方（出现过超额的 sender 集合）
    limited_senders: set[str] = field(default_factory=set)
    #: 放行的消息数
    passed: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "rate_limited_dropped": self.dropped,
            "rate_limited_passed": self.passed,
            "rate_limited_senders": sorted(self.limited_senders),
        }


class RateLimitedTransport(Transport):
    """给任意 Transport 加入站限流。

    参数
    ----
    inner
        被包装的传输。
    per_sender_rate
        每个发送方每秒允许的消息数（令牌桶的补充速率）。
    burst
        每个发送方的桶容量 —— 允许的瞬时突发量。
    """

    def __init__(
        self,
        inner: Transport,
        *,
        per_sender_rate: float = 20.0,
        burst: float = 40.0,
    ) -> None:
        if per_sender_rate <= 0:
            raise ValueError("per_sender_rate 必须 > 0")
        if burst < 1:
            raise ValueError("burst 必须 >= 1")
        # 基类的 node_id 与 inner 保持一致 —— 包装层对外应该是透明的
        super().__init__(inner.node_id, require_ack=False)
        self._inner = inner
        self._rate = float(per_sender_rate)
        self._burst = float(burst)
        self._buckets: dict[str, _Bucket] = {}
        self._rl_lock = threading.Lock()
        self.rl_stats = RateLimitStats()

    # ------------------------------------------------------------------ 原语

    def _wire_put(self, message: Message) -> bool | None:
        # 出站不限流 —— 限流是防御别人的，不是防自己的
        return self._inner._wire_put(message)

    def _wire_get(self, timeout: float | None) -> Message | None:
        """取一条消息；超额的直接丢弃并**继续取下一条**，不把空转返回给上层。"""
        # 超额丢弃之后不能直接返回 None —— 那会被上层读成「超时/没有消息」，
        # 而实际是「有消息但被我们丢了」。所以要继续取，直到拿到一条合规的
        # 或者真的超时。
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            if remaining is not None and remaining <= 0:
                return None
            message = self._inner._wire_get(remaining)
            if message is None:
                return None
            if self._allow(message.sender):
                self.rl_stats.passed += 1
                return message
            # 超额：记账后继续取（不把这个空档当成超时）
            with self._rl_lock:
                self.rl_stats.dropped += 1
                self.rl_stats.limited_senders.add(message.sender)

    # ------------------------------------------------------------------ 生命周期

    def start(self) -> None:
        """启动限流层。

        ⚠️ **这里有意不调用 `self._inner.start()`。**

        基类 `Transport.start()` 做两件事：置 `_running`、起一个接收线程，
        而那个线程会把 inner 的 `_wire_get` 里的消息**全部抽进 `inner._inbox`** ——
        包装层的 `_wire_get` 于是永远读不到东西（消息已经被 inner 自己吞了）。

        要限流，就必须**由包装层直接读 inner 的线缆**，inner 不能有自己的接收循环。

        出站不受影响：包装层的 `_wire_put` 直接调 `inner._wire_put`，
        那条路径不检查 `inner._running`（检查的是 `send()`，而 `send()` 由包装层继承）。

        **代价要说清**：如果某个 inner 后端的 `_wire_get` **依赖** `start()` 先做初始化
        （比如要先连上桥），这个包装层就不能直接用 —— 那种情况要么给 inner 一个
        单独的「只初始化、不起接收循环」入口，要么把限流做进那个后端自己。
        本仓库现有三个后端（loopback / dsoftbus / native_gateway）的 `_wire_get`
        都不依赖 `start()`，所以这个限制目前不触发。
        """
        self._running = True

    def stop(self) -> None:
        self._running = False
        self._inner.stop()

    # ------------------------------------------------------------------ 令牌桶

    def _allow(self, sender: str) -> bool:
        """按发送方取一个令牌。取到返回 True，否则 False。"""
        now = time.monotonic()
        with self._rl_lock:
            b = self._buckets.get(sender)
            if b is None:
                # 新发送方：满桶起步（允许一次突发）
                b = _Bucket(tokens=self._burst, last=now)
                self._buckets[sender] = b
            else:
                elapsed = now - b.last
                b.tokens = min(self._burst, b.tokens + elapsed * self._rate)
                b.last = now
            if b.tokens >= 1.0:
                b.tokens -= 1.0
                return True
            return False

    # ------------------------------------------------------------------ 透明度

    @property
    def inner(self) -> Transport:
        """被包装的传输。测试与排障用。"""
        return self._inner
