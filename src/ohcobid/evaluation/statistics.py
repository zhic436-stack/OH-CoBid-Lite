"""统计检验：先在 task 层聚合，再做配对比较。

方案第十八节把这件事说得很清楚：

    不能把 5 个 Seed 当成 5 个独立样本。正确结构是每个 Task 先跨 seed 聚合，
    得到 N 个 task-level observations，再做 paired comparison。

本模块提供：

- :func:`task_level_observations`：把 ``(method, task_id, seed)`` 的三维指标压成
  ``(method, task_id)``；
- :func:`paired_bootstrap_ci`：配对 bootstrap 置信区间；
- :func:`compare_to_baseline`：treatment vs 各基线，并做 Bonferroni 多重比较校正。

**有意不依赖 scipy/numpy**：用 bootstrap 而非参数检验，既不需要分布假设，
也保证在任何环境（包括只有标准库的机器）都能复现同样的数字。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from statistics import mean
from typing import Callable, Sequence

from .metrics import TaskMetrics

#: 预置指标提取器：把一条 TaskMetrics 压成单个可比较的数值
METRIC_EXTRACTORS: dict[str, Callable[[TaskMetrics], float]] = {
    "correct": lambda item: 1.0 if item.correct else 0.0,
    # 修正后 H4 的度量：错误且"没人发现"记 1
    "undetected_error": lambda item: 1.0 if item.error_detected is False else 0.0,
    "messages_sent": lambda item: float(item.messages_sent),
    "bytes_sent": lambda item: float(item.bytes_sent),
    "llm_calls": lambda item: float(item.llm_calls),
    "total_tokens": lambda item: float(item.total_tokens),
    "duration_ms": lambda item: float(item.duration_ms),
}


def _extractor(metric: str) -> Callable[[TaskMetrics], float]:
    try:
        return METRIC_EXTRACTORS[metric]
    except KeyError as exc:
        raise KeyError(
            f"未知指标 {metric!r}；可用: {sorted(METRIC_EXTRACTORS)}"
        ) from exc


def task_level_observations(
    metrics: Sequence[TaskMetrics], *, method: str, metric: str
) -> dict[str, float]:
    """把某方法在多个 seed 下的指标，按 task_id 聚合成一个值。

    这正是方案要求的"先在 Task 层聚合"——避免把 5 个 seed 误当成 5 个独立样本。
    """
    extract = _extractor(metric)
    grouped: dict[str, list[float]] = {}
    for item in metrics:
        if item.method != method:
            continue
        grouped.setdefault(item.task_id, []).append(extract(item))
    return {task_id: mean(values) for task_id, values in grouped.items()}


def paired_bootstrap_ci(
    diffs: Sequence[float], *, n_boot: int = 5000, alpha: float = 0.05, seed: int = 0
) -> tuple[float, float, float]:
    """对配对差异做 bootstrap，返回 ``(均值, 下界, 上界)``。

    用重采样而不是 t 分布：不需要正态假设，小样本下也更诚实。
    """
    if not diffs:
        raise ValueError("配对差异为空，无法做区间估计")
    if n_boot < 100:
        raise ValueError("n_boot 至少为 100")

    rng = random.Random(seed)
    count = len(diffs)
    resampled: list[float] = []
    for _ in range(n_boot):
        total = 0.0
        for _ in range(count):
            total += diffs[rng.randrange(count)]
        resampled.append(total / count)
    resampled.sort()

    low_index = max(0, int((alpha / 2) * n_boot))
    high_index = min(n_boot - 1, int((1 - alpha / 2) * n_boot) - 1)
    return mean(diffs), resampled[low_index], resampled[high_index]


@dataclass
class PairedComparison:
    """一次配对比较的结果。"""

    metric: str
    treatment: str
    baseline: str
    n_tasks: int
    treatment_mean: float
    baseline_mean: float
    mean_diff: float
    ci_low: float
    ci_high: float
    alpha: float
    significant: bool

    def to_dict(self) -> dict:
        return {
            "metric": self.metric,
            "treatment": self.treatment,
            "baseline": self.baseline,
            "n_tasks": self.n_tasks,
            "treatment_mean": self.treatment_mean,
            "baseline_mean": self.baseline_mean,
            "mean_diff": self.mean_diff,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "alpha": self.alpha,
            "significant": self.significant,
        }


def compare_to_baseline(
    metrics: Sequence[TaskMetrics],
    *,
    treatment: str,
    baselines: Sequence[str],
    metric: str = "correct",
    alpha: float = 0.05,
    n_boot: int = 5000,
    seed: int = 0,
    correction: int | None = None,
) -> list[PairedComparison]:
    """把 treatment 与每个基线做配对比较。

    :param correction: 多重比较的分母；默认取基线个数（Bonferroni）。
        方案建议 3 次主要比较时 ``alpha' = 0.05 / 3 ≈ 0.0167``。
    """
    treatment_obs = task_level_observations(metrics, method=treatment, metric=metric)
    if not treatment_obs:
        raise ValueError(f"没有找到方法 {treatment!r} 的观测")

    baseline_list = list(baselines)
    divisor = correction if correction is not None else max(1, len(baseline_list))
    adjusted_alpha = alpha / divisor

    comparisons: list[PairedComparison] = []
    for baseline in baseline_list:
        baseline_obs = task_level_observations(metrics, method=baseline, metric=metric)
        shared = sorted(set(treatment_obs) & set(baseline_obs))
        if not shared:
            continue
        diffs = [treatment_obs[task_id] - baseline_obs[task_id] for task_id in shared]
        diff_mean, low, high = paired_bootstrap_ci(
            diffs, n_boot=n_boot, alpha=adjusted_alpha, seed=seed
        )
        comparisons.append(
            PairedComparison(
                metric=metric,
                treatment=treatment,
                baseline=baseline,
                n_tasks=len(shared),
                treatment_mean=mean(treatment_obs[task_id] for task_id in shared),
                baseline_mean=mean(baseline_obs[task_id] for task_id in shared),
                mean_diff=diff_mean,
                ci_low=low,
                ci_high=high,
                alpha=adjusted_alpha,
                # 置信区间不跨 0 才算显著
                significant=(low > 0.0) or (high < 0.0),
            )
        )
    return comparisons
