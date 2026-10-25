# -*- coding: utf-8 -*-
"""F5 Unreachable：把「对端不可达」与「对端执行失败」分开。

## 为什么需要单独一个文件

`cross_check.py` 是 **G3 基线的受保护文件**（`tests/test_vdr_isolation.py` 的 L1 用 sha256 钉住它），
它的说明写着：**「如果只是想加 VDR 相关逻辑，请写在新文件里，不要动旧文件。」**

所以 F5 不放进 `FatalErrorKind`，而是定义在这里。

## 这两件事为什么必须分开

| 类型 | 含义 | 我们知道对端的意见吗 | 该不该阻断 Lock |
|---|---|---|---|
| **F3**（`F3_execution`）| 对端**在**，但它的执行失败了（LLM 报错、validator 崩） | ✅ 知道 —— 它没答案 | ❌ 不该（0.3 < 0.6）|
| **F5**（本文件）| 对端**完全联系不上**（超时 / 连接被拒 / 传输层异常）| ❌ **不知道** | ✅ **必须**（1.0 ≥ 0.6）|

把 F5 记成 F3 的后果：**一次网络故障会伪造出「一致同意」** ——
因为「没收到反对」被当成了「对方没意见」，而真实原因是「我们根本没问到」。

## 这个坑我在 ArkTS 侧先踩了一次

2026-10-25，设备侧 `probePeerAsync` 收不到帧返回空字符串，
`Number("") === 0` 让「不可达」看起来像一个合法的 `peerBid = 0`，
于是本机赢、无异议、判 `lock`。**同一个模式在 Python 侧以「合理的设计」面貌存在。**

两边现在都按「不可达 ≠ 没有异议」处理。
"""

from __future__ import annotations

#: 对端不可达的错误类型标识。与 `FatalErrorKind` 里的 F1–F4 并列使用。
F5_UNREACHABLE = "F5_unreachable"

#: 传输层失败的标记。命中即视为「对端不可达」。
#:
#: 只认传输层失败 —— 「LLM 报错」「答案格式错」这些对端是在的，不能算进来。
UNREACHABLE_MARKERS: tuple[str, ...] = (
    "transporttimeout",
    "transportclosed",
    "transporterror",
    "timeout",
    "timed out",
    "unreachable",
    "connection refused",
    "connectionrefused",
    "connect failed",
    "connection reset",
    "未启动，无法发送",
    "未启动，无法广播",
    "节点不可用",
)


def is_unreachable_error(error: str | None) -> bool:
    """判断一条执行错误是否属于「对端不可达」。"""
    if not error:
        return False
    low = error.lower()
    return any(marker in low for marker in UNREACHABLE_MARKERS)
