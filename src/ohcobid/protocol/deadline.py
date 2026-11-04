# -*- coding: utf-8 -*-
"""硬截止：把「等太久」变成「不可达」（`docs/safety/THREAT-MODEL.md` §3.6）。

## 补的是什么

`F5_UNREACHABLE`（对端不可达）有严重度 1.0、阻断 Lock，**但它依赖调用方正确地
报告了「不可达」**。而协议里原来没有一条规则说：

    等多久算「等太久」？

于是有两种漏法：

1. 对端只是**很慢**而不是报错 —— 调用方一直等，没人产生任何错误串，
   于是「没收到反对」被当成「对方没意见」，**一次网络卡顿会伪造出「一致同意」**；
2. 对端**部分失败**（重试了三次还在重试）—— 同样没有一条线说「到此为止」。

**⇒ 补一条硬截止**：过了就按「不可达」处理，不是按「没问题」处理。

## 为什么这是一条**协议层**的规则，不是调用方的自觉

`unreachable.py` 只能识别**已经存在的**错误串（`timeout` / `connection refused` …）。
它不认识「什么都没发生」。而「什么都没发生」恰恰是最危险的状态 ——
它长得和「一切顺利」一模一样。

## 语义（三条，都写进测试）

1. **截止不是错误，是信息**：它说明「我们没问到」，所以按 F5 阻断，不按 F3 放行；
2. **已经达成的解决不撤销**：截止前真正 RESOLVED 的异议仍然是 RESOLVED；
3. **未截止时行为完全不变**：`deadline_seconds=None` 时，本模块不产生任何影响。

## 边界

- 它管的是**协作层面的等待上限**，不是单次 socket 超时（那个由传输层
  `recv(timeout=...)` 负责，已经存在）。
- 它**不保证**「截止时一定拿到了最好的答案」—— 它只是把「等」变成「放弃并记录」。
"""

from __future__ import annotations

import time

__all__ = ["Deadline", "DeadlineExceeded"]


class DeadlineExceeded(RuntimeError):
    """等待超过硬截止。

    消息里**刻意包含 `timeout` 字样** —— :func:`ohcobid.protocol.unreachable.is_unreachable_error`
    据此把它归类为「对端不可达」（F5，阻断级），而不是「执行失败」（F3，不阻断）。
    这是两个后果完全相反的分类，措辞不能含糊。
    """


class Deadline:
    """一个一次性、不可延长的等待上限。

    :param seconds: 秒数。`None` 或 `<= 0` 表示**不设上限**（行为与没有本模块时一致）。
    """

    __slots__ = ("_seconds", "_started_at")

    def __init__(self, seconds: float | None) -> None:
        if seconds is not None and seconds < 0:
            raise ValueError("deadline 不能为负（要表示「无上限」请传 None）")
        self._seconds = None if not seconds else float(seconds)
        self._started_at = time.monotonic()

    # ---------------------------------------------------------------- 查询

    @property
    def enabled(self) -> bool:
        return self._seconds is not None

    @property
    def expired(self) -> bool:
        return self.remaining() is not None and self.remaining() <= 0  # type: ignore[operator]

    def elapsed(self) -> float:
        return time.monotonic() - self._started_at

    def remaining(self) -> float | None:
        """剩余秒数；不设上限时返回 `None`。"""
        if self._seconds is None:
            return None
        return self._seconds - self.elapsed()

    # ---------------------------------------------------------------- 断言

    def check(self, what: str) -> None:
        """过了截止就抛 :class:`DeadlineExceeded`。

        :param what: 当时在等什么（写进异常消息，便于审计）。
        """
        rem = self.remaining()
        if rem is not None and rem <= 0:
            # 消息里**必须出现英文 `timeout`**：`is_unreachable_error` 靠这个词
            # 把它归类为 F5（阻断）而不是 F3（放行）。少了它，一次超时会被
            # 当成「执行失败」—— 那正是 3.6 要防的那个坑。
            raise DeadlineExceeded(
                f"deadline exceeded / timeout：超过硬截止 {self._seconds:g}s"
                f"（当时在等：{what}）—— 按「对端不可达」处理，不按「没有异议」处理"
            )

    def budget(self, what: str) -> float | None:
        """把「还要等多久」压到不超过剩余额度。

        交给传输层的单次超时用这个，免得单次 `recv` 比总截止还长。
        """
        self.check(what)
        return self.remaining()

    def __repr__(self) -> str:  # pragma: no cover - 排障用
        if not self.enabled:
            return "Deadline(∞)"
        return f"Deadline({self._seconds:g}s, remaining={self.remaining():.2f}s)"
