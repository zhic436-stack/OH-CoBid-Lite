# -*- coding: utf-8 -*-
"""`undetected_error_ratio` 与 `undetected_error_rate` 的分母差异。

## 为什么要单独钉住

两个字段的名字几乎一样，但分母不同：

| 字段 | 分母 | 含义 |
|---|---|---|
| `undetected_error_rate` | **全部运行数** | 未被检出的错误占全部运行的比例 |
| `undetected_error_ratio` | **错误数** | **错误中**未被检出的比例（符合字段名与 Grading 惯例）|

在错误率低时两者差别很大：100 次运行 5 次错、其中 1 次没检出 ——
`rate` = 1/100 = 0.01，`ratio` = 1/5 = 0.20。

**`phase2A_baseline_v1` 的真实数据里，这个差别把结论从「6.7%」变成了「100%」**：
G0 的 `rate` 是 0.0667，而 `ratio` 是 2/2 = 1.0 —— 基线**一次都没检出**。
"""

from __future__ import annotations

from ohcobid.evaluation.metrics import TaskMetrics, summarize


def _m(method: str, correct: bool, detected: bool | None) -> TaskMetrics:
    return TaskMetrics(
        method=method,
        task_id="t",
        category="c",
        seed=0,
        correct=correct,
        error_detected=detected,
    )


class TestDenominators:
    def test_all_errors_undetected_gives_ratio_one(self) -> None:
        """错 2 次、全没检出 —— ratio 是 1.0，不是 2/N。"""
        items = [_m("G0", True, None)] * 8 + [_m("G0", False, False)] * 2
        s = summarize(items)["G0"]
        assert s["error_count"] == 2
        assert s["undetected_error_count"] == 2
        assert s["undetected_error_ratio"] == 1.0
        # 旧字段仍是「占全部运行的比例」
        assert abs(s["undetected_error_rate"] - 2 / 10) < 1e-9

    def test_all_errors_detected_gives_ratio_zero(self) -> None:
        items = [_m("G3", True, None)] * 8 + [_m("G3", False, True)] * 2
        s = summarize(items)["G3"]
        assert s["undetected_error_ratio"] == 0.0
        assert s["undetected_error_count"] == 0

    def test_no_errors_gives_none_not_zero(self) -> None:
        """没有错误时 ratio 是 None —— 「0 个错误里 0 个未检出」不是比例。"""
        items = [_m("G3", True, None)] * 5
        s = summarize(items)["G3"]
        assert s["error_count"] == 0
        assert s["undetected_error_ratio"] is None
        assert s["undetected_error_rate"] == 0.0  # 旧字段仍是 0.0

    def test_partial_undetected(self) -> None:
        """错 4 次、名 1 次没检出 —— ratio = 0.25。"""
        items = [_m("X", False, False)] + [_m("X", False, True)] * 3
        s = summarize(items)["X"]
        assert s["undetected_error_ratio"] == 0.25

# ---------------------------------------------------------------- 错误率的可加分解

class TestErrorRateDecomposition:
    """`error_rate` 把「答错」和「没跑成」混在一起 —— 拆开之后才看得清。"""

    def _m(self, method: str, correct: bool, kind: str | None) -> TaskMetrics:
        return TaskMetrics(
            method=method, task_id="t", category="c", seed=0,
            correct=correct, error_kind=kind,
        )

    def test_execution_failures_are_not_model_errors(self) -> None:
        """10 次运行：5 对 / 3 答错 / 2 执行失败。

        旧指标会说「错误率 0.5」，让人以为模型一半都错；
        真实是「答错率 0.3 + 环境失败 0.2」。
        """
        from ohcobid.protocol.cross_check import FatalErrorKind
        from ohcobid.protocol.unreachable import F5_UNREACHABLE

        items = (
            [self._m("X", True, None)] * 5
            + [self._m("X", False, FatalErrorKind.F4_VERIFIABLE)] * 3
            + [self._m("X", False, FatalErrorKind.F3_EXECUTION)] * 1
            + [self._m("X", False, F5_UNREACHABLE)] * 1
        )
        s = summarize(items)["X"]
        assert abs(s["task_success_rate"] - 0.5) < 1e-12
        assert abs(s["error_rate"] - 0.5) < 1e-12
        # 拆开后
        assert abs(s["answer_error_rate"] - 0.3) < 1e-12
        assert abs(s["execution_failure_rate"] - 0.2) < 1e-12
        assert s["answer_error_count"] == 3
        assert s["execution_failure_count"] == 2

    def test_decomposition_is_additive(self) -> None:
        """answer_error_rate + execution_failure_rate == error_rate —— 恒成立。"""
        from ohcobid.protocol.cross_check import FatalErrorKind
        from ohcobid.protocol.unreachable import F5_UNREACHABLE

        for kinds in (
            [None] * 3,
            [FatalErrorKind.F4_VERIFIABLE] * 2 + [None],
            [FatalErrorKind.F3_EXECUTION, F5_UNREACHABLE],
        ):
            items = [self._m("Y", k is None, k) for k in kinds]
            s = summarize(items)["Y"]
            assert abs(
                s["answer_error_rate"] + s["execution_failure_rate"] - s["error_rate"]
            ) < 1e-12

    def test_no_execution_failures_means_backward_compatible(self) -> None:
        """没有执行失败时 answer_error_rate 就等于旧 error_rate。"""
        from ohcobid.protocol.cross_check import FatalErrorKind

        items = [self._m("Z", True, None)] * 8 + [
            self._m("Z", False, FatalErrorKind.F4_VERIFIABLE)
        ] * 2
        s = summarize(items)["Z"]
        assert abs(s["answer_error_rate"] - s["error_rate"]) < 1e-12
        assert s["execution_failure_rate"] == 0.0

# ---------------------------------------------------------------- executed 口径

class TestExecutedDenominator:
    """`task_success_rate` 的分母是全部运行，执行失败会拉低它。

    「在跑成了的那些里有多准」是另一个问题，需要另一个分母。
    """

    def _m(self, method: str, correct: bool, kind: str | None,
           tokens: int = 100, calls: int = 1) -> TaskMetrics:
        # TaskMetrics 没有 total_tokens 字段 —— 它是 input_tokens + output_tokens 的属性
        return TaskMetrics(
            method=method, task_id="t", category="c", seed=0,
            correct=correct, error_kind=kind,
            input_tokens=tokens // 2, output_tokens=tokens - tokens // 2,
            llm_calls=calls,
        )

    def test_success_rate_drops_only_because_of_infra(self) -> None:
        """10 次运行：5 对 / 3 答错 / 2 执行失败（失败的不花 token）。"""
        from ohcobid.protocol.cross_check import FatalErrorKind
        from ohcobid.protocol.unreachable import F5_UNREACHABLE

        items = (
            [self._m("X", True, None)] * 5
            + [self._m("X", False, FatalErrorKind.F4_VERIFIABLE)] * 3
            + [self._m("X", False, FatalErrorKind.F3_EXECUTION, tokens=0, calls=0)] * 1
            + [self._m("X", False, F5_UNREACHABLE, tokens=0, calls=0)] * 1
        )
        s = summarize(items)["X"]

        assert s["runs"] == 10
        assert s["executed_runs"] == 8
        # 全量口径：被基础设施拉低
        assert abs(s["task_success_rate"] - 0.5) < 1e-12
        # 只算跑成的：真实准确率
        assert abs(s["task_success_rate_executed"] - 5 / 8) < 1e-12
        # token 也一样：失败样本的 0 会稀释全量均值
        assert abs(s["mean_total_tokens"] - 80.0) < 1e-9        # 800 / 10
        assert abs(s["mean_total_tokens_executed"] - 100.0) < 1e-9  # 800 / 8
        assert abs(s["mean_llm_calls_executed"] - 1.0) < 1e-12

    def test_all_executed_means_identical(self) -> None:
        """没有执行失败时，executed 口径等于全量口径（向后兼容）。"""
        items = [self._m("Y", True, None)] * 7 + [self._m("Y", False, "F4_verifiable")] * 3
        s = summarize(items)["Y"]
        assert s["executed_runs"] == s["runs"] == 10
        assert s["task_success_rate_executed"] == s["task_success_rate"]
        assert s["mean_total_tokens_executed"] == s["mean_total_tokens"]

    def test_all_failed_gives_none_not_crash(self) -> None:
        """全部执行失败时 executed 口径返回 None，而不是除零崩溃。"""
        from ohcobid.protocol.unreachable import F5_UNREACHABLE

        items = [self._m("Z", False, F5_UNREACHABLE, tokens=0, calls=0)] * 4
        s = summarize(items)["Z"]
        assert s["executed_runs"] == 0
        assert s["task_success_rate_executed"] is None
        assert s["mean_total_tokens_executed"] is None
        assert s["mean_llm_calls_executed"] is None
