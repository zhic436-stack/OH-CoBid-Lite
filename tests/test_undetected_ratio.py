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
