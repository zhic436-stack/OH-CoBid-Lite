# -*- coding: utf-8 -*-
"""F5（对端不可达）与 F3（对端在但执行失败）的区分 —— 防假共识。

**背景**：2026-10-25 在 ArkTS 侧发现一个假共识 bug ——
对端进程被 kill 后，`Number("")` 把「不可达」当成了「对端出价 0」，
于是本机赢、无异议、判 `lock`。

**同一个坑在 Python 侧以「合理的设计」面貌存在**：
`F3_EXECUTION` 的定义里含「通信失败」，严重度 0.3 < 阻断阈值 0.6，
所以对端联系不上时 Lock 照样通过。

**本文件钉住这个区分**：
- F3（对端在，执行失败）→ 严重度 0.3，不阻断
- F5（对端不可达）→ 严重度 1.0，**必须阻断**
"""

from __future__ import annotations

import pytest

from ohcobid.protocol.cross_check import FatalErrorKind
from ohcobid.protocol.vdr import BLOCKING_THRESHOLD, severity_of
from ohcobid.protocol.unreachable import F5_UNREACHABLE
from ohcobid.evaluation.metrics import is_unreachable_error


class TestSeverity:
    def test_f3_is_low(self) -> None:
        """对端在、只是执行失败 —— 严重度低。"""
        assert severity_of(FatalErrorKind.F3_EXECUTION) == 0.3
        assert severity_of(FatalErrorKind.F3_EXECUTION) < BLOCKING_THRESHOLD

    def test_f5_blocks(self) -> None:
        """对端不可达 —— 严重度达到阻断阈值。"""
        assert severity_of(F5_UNREACHABLE) >= BLOCKING_THRESHOLD

    def test_f5_equals_empty_answer(self) -> None:
        """F5 与 F2（空回答）同级：都不能据此认定「没有异议」。"""
        assert severity_of(F5_UNREACHABLE) == severity_of(
            FatalErrorKind.F2_EMPTY
        )


class TestClassifier:
    @pytest.mark.parametrize(
        "err",
        [
            "TransportTimeout: 节点 node_1 等待 2.0s 未收到消息",
            "TransportClosed: 节点 node_1 未启动，无法发送",
            "TransportError: connection reset by peer",
            "connect failed: Connection refused",
            "请求超时 timeout after 5s",
            "host unreachable",
        ],
    )
    def test_transport_failures_are_unreachable(self, err: str) -> None:
        assert is_unreachable_error(err) is True

    @pytest.mark.parametrize(
        "err",
        [
            "LLM 返回 500: internal server error",
            "model output truncated",
            "json decode error",
            "",
            None,
        ],
    )
    def test_non_transport_errors_are_not_unreachable(self, err) -> None:
        assert is_unreachable_error(err) is False
