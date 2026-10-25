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

# ---------------------------------------------------------------- 端到端：VDR 闭环

class TestVdrLoopBlocksOnUnreachable:
    """把 F5 接进 `run_vdr` 后，**对端不可达必须真的挡住 Lock**。

    这一层是补上一个接线缺口：`run_vdr` 内部的 `evaluate_answer` 只跑 validator，
    **不接收执行错误**，所以「对端联系不上」原本根本进不了阻断判定。
    """

    def _v_ok(self, answer):
        from ohcobid.protocol.cross_check import CheckOutcome
        return CheckOutcome(ok=True)

    def test_normal_run_has_no_blocking_objection(self) -> None:
        from ohcobid.protocol.vdr import run_vdr, is_blocking

        rec = run_vdr("t-normal", "agent_A", "ans", ["checker_1"], self._v_ok)
        assert not any(is_blocking(o) for o in rec.objections)

    def test_unreachable_injects_blocking_objection(self) -> None:
        from ohcobid.protocol.vdr import run_vdr, is_blocking

        rec = run_vdr(
            "t-unreach", "agent_A", "ans", ["checker_1"], self._v_ok,
            execution_error="TransportTimeout: 节点 node_B 等待 2.0s 未收到消息",
        )
        assert len(rec.objections) >= 1
        f5 = [o for o in rec.objections if o.category == F5_UNREACHABLE]
        assert f5, "对端不可达必须产生一条 F5 异议"
        assert is_blocking(f5[0]) is True

    def test_unreachable_blocks_even_with_low_domain_match(self) -> None:
        """基础设施故障不因「领域不匹配」而减轻 —— F5 绕开加权。"""
        from ohcobid.protocol.vdr import run_vdr, is_blocking

        rec = run_vdr(
            "t-unreach-dm", "agent_A", "ans", ["checker_1"], self._v_ok,
            execution_error="host unreachable",
            domain_match=0.1,
        )
        f5 = [o for o in rec.objections if o.category == F5_UNREACHABLE]
        assert f5
        assert is_blocking(f5[0], domain_match=0.1) is True

    def test_llm_error_does_not_inject_f5(self) -> None:
        """LLM 报错不是不可达 —— 不该产生 F5 异议。"""
        from ohcobid.protocol.vdr import run_vdr

        rec = run_vdr(
            "t-llm-err", "agent_A", "ans", ["checker_1"], self._v_ok,
            execution_error="LLM 返回 500: internal server error",
        )
        assert not [o for o in rec.objections if o.category == F5_UNREACHABLE]
