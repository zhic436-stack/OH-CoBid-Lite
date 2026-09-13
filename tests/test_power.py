"""power analysis 测试：正态分位数、效应量、样本量估算。

三条关键性质：

1. 正态分位数必须与教科书值一致（Acklam 逼近的误差要在 1e-4 以内）；
2. 效应越小，所需样本量越大——这是 power analysis 的单调性；
3. **效应量为 0 时参数法返回 ``None``（不可达）**，而不是一个假的巨大数字。
   这条很重要：它把"样本量不够"和"效应不存在"区分开。
"""

from __future__ import annotations

import math
import random

import pytest

from ohcobid.evaluation.metrics import TaskMetrics
from ohcobid.evaluation.power import (
    analyse_power,
    empirical_power,
    normal_quantile,
    paired_effect_size,
    required_sample_size,
)


# --------------------------------------------------------------------- 正态分位数
def test_normal_quantile_matches_known_values():
    assert normal_quantile(0.975) == pytest.approx(1.959964, abs=1e-4)
    assert normal_quantile(0.995) == pytest.approx(2.575829, abs=1e-4)
    assert normal_quantile(0.5) == pytest.approx(0.0, abs=1e-8)
    assert normal_quantile(0.8) == pytest.approx(0.841621, abs=1e-4)


def test_normal_quantile_is_symmetric():
    assert normal_quantile(0.2) == pytest.approx(-normal_quantile(0.8), abs=1e-6)


def test_normal_quantile_rejects_out_of_range():
    with pytest.raises(ValueError):
        normal_quantile(0.0)
    with pytest.raises(ValueError):
        normal_quantile(1.0)


# --------------------------------------------------------------------- 效应量
def test_paired_effect_size_is_mean_over_spread():
    diffs = [0.0, 1.0]
    assert paired_effect_size(diffs) == pytest.approx(0.5 / 0.7071067811865476, abs=1e-9)


def test_paired_effect_size_handles_zero_variance():
    assert math.isinf(paired_effect_size([0.3] * 5))
    assert paired_effect_size([0.0] * 5) == 0.0


def test_paired_effect_size_needs_enough_observations():
    with pytest.raises(ValueError):
        paired_effect_size([0.1])


# --------------------------------------------------------------------- 样本量
def test_required_sample_size_grows_as_effect_shrinks():
    for_small_effect = required_sample_size(0.2)
    for_medium_effect = required_sample_size(0.5)
    assert for_small_effect is not None and for_medium_effect is not None
    assert for_small_effect > for_medium_effect


def test_required_sample_size_zero_effect_is_unreachable():
    assert required_sample_size(0.0) is None


def test_required_sample_size_infinite_effect_needs_minimum():
    assert required_sample_size(math.inf) == 2


def test_required_sample_size_matches_textbook():
    # dz = 0.5, alpha = 0.05, power = 0.8 → 经典答案约 34
    size = required_sample_size(0.5, alpha=0.05, power=0.8)
    assert size is not None
    assert 30 <= size <= 40


def test_required_sample_size_requires_more_for_higher_power():
    low = required_sample_size(0.4, power=0.8)
    high = required_sample_size(0.4, power=0.9)
    assert low is not None and high is not None
    assert high > low


# --------------------------------------------------------------------- 经验 power
def test_empirical_power_rises_with_sample_size():
    rng = random.Random(3)
    diffs = [0.3 + rng.gauss(0.0, 0.3) for _ in range(40)]
    small = empirical_power(diffs, 10, n_sim=80, n_boot=250, seed=1)
    large = empirical_power(diffs, 60, n_sim=80, n_boot=250, seed=1)
    assert large > small


def test_empirical_power_is_certain_for_zero_variance_effect():
    assert empirical_power([0.2] * 20, 10, n_sim=40, n_boot=200, seed=2) == pytest.approx(1.0)


def test_empirical_power_is_deterministic():
    diffs = [0.1, 0.2, 0.3, 0.15, 0.25]
    assert empirical_power(diffs, 10, n_sim=50, n_boot=200, seed=5) == empirical_power(
        diffs, 10, n_sim=50, n_boot=200, seed=5
    )


def test_empirical_power_validates_inputs():
    with pytest.raises(ValueError):
        empirical_power([0.1], 5)
    with pytest.raises(ValueError):
        empirical_power([0.1, 0.2], 1)


# --------------------------------------------------------------------- 综合分析
def _paired_metrics(tasks: int = 20) -> list[TaskMetrics]:
    metrics: list[TaskMetrics] = []
    for index in range(tasks):
        task_id = f"t{index:02d}"
        metrics.append(
            TaskMetrics(method="T", task_id=task_id, category="math", seed=0, correct=True)
        )
        metrics.append(
            TaskMetrics(method="B", task_id=task_id, category="math", seed=0, correct=False)
        )
    return metrics


def test_analyse_power_reports_effect_and_sample_size():
    result = analyse_power(
        _paired_metrics(),
        treatment="T",
        baseline="B",
        metric="correct",
        candidates=(15, 30),
        n_sim=40,
        n_boot=200,
    )
    assert result.observed_n == 20
    assert result.observed_diff == pytest.approx(1.0)
    assert math.isinf(result.effect_size)
    assert result.required_n == 2
    assert result.empirical_n == 15


def test_analyse_power_reports_unreachable_for_null_effect():
    metrics: list[TaskMetrics] = []
    for index in range(12):
        task_id = f"t{index:02d}"
        metrics.append(
            TaskMetrics(method="T", task_id=task_id, category="math", seed=0, correct=True)
        )
        metrics.append(
            TaskMetrics(method="B", task_id=task_id, category="math", seed=0, correct=True)
        )
    result = analyse_power(
        metrics, treatment="T", baseline="B", metric="correct", candidates=(15,), n_sim=30, n_boot=150
    )
    assert result.observed_diff == pytest.approx(0.0)
    assert result.required_n is None  # 效应为 0，加多少样本都无用
    assert result.empirical_n is None


def test_analyse_power_requires_paired_observations():
    with pytest.raises(ValueError):
        analyse_power([], treatment="T", baseline="B")
