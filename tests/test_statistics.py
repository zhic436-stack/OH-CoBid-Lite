"""统计检验测试：task 层聚合、配对 bootstrap、多重比较校正。

关键点：

1. **task 层聚合**——同一 task 的多个 seed 必须先取均值，否则样本量被虚增；
2. **配对结构**——只有两边都出现的 task 才参与比较；
3. **Bonferroni 校正**——校正后的 alpha 必须是 ``alpha / 比较次数``。
"""

from __future__ import annotations

import pytest

from ohcobid.evaluation.metrics import TaskMetrics
from ohcobid.evaluation.statistics import (
    METRIC_EXTRACTORS,
    compare_to_baseline,
    paired_bootstrap_ci,
    task_level_observations,
)


def metric(method: str, task_id: str, seed: int, *, correct: bool = True, **kwargs) -> TaskMetrics:
    return TaskMetrics(
        method=method,
        task_id=task_id,
        category="math",
        seed=seed,
        correct=correct,
        **kwargs,
    )


# --------------------------------------------------------------------- 聚合
def test_task_level_observations_average_across_seeds():
    metrics = [
        metric("M", "t1", 0, correct=True),
        metric("M", "t1", 1, correct=False),
        metric("M", "t1", 2, correct=True),
        metric("M", "t2", 0, correct=True),
    ]
    observations = task_level_observations(metrics, method="M", metric="correct")
    assert observations["t1"] == pytest.approx(2 / 3)
    assert observations["t2"] == pytest.approx(1.0)


def test_task_level_observations_filter_by_method():
    metrics = [
        metric("A", "t1", 0, correct=True),
        metric("B", "t1", 0, correct=False),
    ]
    assert task_level_observations(metrics, method="A", metric="correct") == {"t1": 1.0}
    assert task_level_observations(metrics, method="B", metric="correct") == {"t1": 0.0}
    assert task_level_observations(metrics, method="C", metric="correct") == {}


def test_unknown_metric_raises():
    with pytest.raises(KeyError):
        task_level_observations([], method="M", metric="不存在的指标")


def test_metric_extractors_cover_documented_metrics():
    for name in (
        "correct",
        "undetected_error",
        "messages_sent",
        "bytes_sent",
        "llm_calls",
        "total_tokens",
        "duration_ms",
    ):
        assert name in METRIC_EXTRACTORS


def test_undetected_error_metric_only_counts_unflagged_mistakes():
    metrics = [
        metric("M", "t1", 0, correct=False, error_detected=False),  # 错且没人发现 → 1
        metric("M", "t2", 0, correct=False, error_detected=True),   # 错但被标出 → 0
        metric("M", "t3", 0, correct=True, error_detected=None),    # 正确 → 0
    ]
    observations = task_level_observations(metrics, method="M", metric="undetected_error")
    assert observations == {"t1": 1.0, "t2": 0.0, "t3": 0.0}


# --------------------------------------------------------------------- bootstrap
def test_bootstrap_ci_is_degenerate_for_constant_difference():
    mean_diff, low, high = paired_bootstrap_ci([0.2] * 10)
    assert mean_diff == pytest.approx(0.2)
    assert low == pytest.approx(0.2)
    assert high == pytest.approx(0.2)


def test_bootstrap_ci_is_deterministic_for_same_seed():
    diffs = [0.1, -0.05, 0.3, 0.0, 0.25, -0.1]
    first = paired_bootstrap_ci(diffs, seed=7)
    second = paired_bootstrap_ci(diffs, seed=7)
    assert first == second


def test_bootstrap_ci_requires_data():
    with pytest.raises(ValueError):
        paired_bootstrap_ci([])


def test_bootstrap_ci_rejects_tiny_n_boot():
    with pytest.raises(ValueError):
        paired_bootstrap_ci([0.1], n_boot=10)


# --------------------------------------------------------------------- 配对比较
def _dataset_with_constant_gap(gap: float, *, tasks: int = 8, seeds: int = 3):
    """构造 treatment 恒比 baseline 高 ``gap`` 的数据集。"""
    metrics = []
    for index in range(tasks):
        task_id = f"t{index:02d}"
        for seed in range(seeds):
            metrics.append(metric("T", task_id, seed, correct=True))
            metrics.append(metric("B", task_id, seed, correct=gap <= 0.0))
    return metrics


def test_compare_detects_a_clear_difference():
    metrics = _dataset_with_constant_gap(1.0)
    comparisons = compare_to_baseline(
        metrics, treatment="T", baselines=["B"], metric="correct"
    )
    assert len(comparisons) == 1
    result = comparisons[0]
    assert result.n_tasks == 8
    assert result.mean_diff == pytest.approx(1.0)
    assert result.significant is True


def test_compare_reports_no_difference_when_identical():
    metrics = [
        metric("T", f"t{i}", seed, correct=True) for i in range(6) for seed in range(3)
    ] + [metric("B", f"t{i}", seed, correct=True) for i in range(6) for seed in range(3)]

    result = compare_to_baseline(metrics, treatment="T", baselines=["B"], metric="correct")[0]
    assert result.mean_diff == pytest.approx(0.0)
    assert result.significant is False


def test_bonferroni_correction_divides_alpha():
    metrics = _dataset_with_constant_gap(1.0)
    comparisons = compare_to_baseline(
        metrics, treatment="T", baselines=["B", "C", "D"], metric="correct"
    )
    # C / D 没有观测，会被跳过，但校正分母仍是基线个数 3
    assert len(comparisons) == 1
    assert comparisons[0].alpha == pytest.approx(0.05 / 3)


def test_explicit_correction_overrides_baseline_count():
    metrics = _dataset_with_constant_gap(1.0)
    result = compare_to_baseline(
        metrics, treatment="T", baselines=["B"], metric="correct", correction=1
    )[0]
    assert result.alpha == pytest.approx(0.05)


def test_compare_requires_treatment_observations():
    metrics = [metric("B", "t1", 0)]
    with pytest.raises(ValueError):
        compare_to_baseline(metrics, treatment="T", baselines=["B"])


def test_compare_uses_paired_tasks_only():
    metrics = [
        metric("T", "t1", 0, correct=True),
        metric("T", "t2", 0, correct=False),
        metric("B", "t1", 0, correct=False),
        # B 在 t2 上缺席 → t2 不参与配对
    ]
    result = compare_to_baseline(metrics, treatment="T", baselines=["B"], metric="correct")[0]
    assert result.n_tasks == 1
    assert result.mean_diff == pytest.approx(1.0)
