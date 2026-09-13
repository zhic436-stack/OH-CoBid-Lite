"""样本量分析（power analysis）。

方案第十八节要求：**W3 通过 power analysis 确定样本量 N**。本模块提供两种口径：

1. **参数近似**（`required_sample_size`）：配对检验的经典公式
   ``n = ((z_{alpha/2} + z_{beta}) / dz)^2``，其中 ``dz`` 是配对效应量 Cohen's dz。
   快速，但依赖正态近似。
2. **经验 power**（`empirical_power`）：直接从观测到的 task 级差异重采样，
   估计"给 N 个 task 时能检出该效应的概率"，再找出达到目标 power 的最小 N。
   计算量更大，但**不依赖任何分布假设**，与本项目"一切可重放"的风格一致。

两者都**不依赖 scipy/numpy**：正态分位数用 Acklam 有理逼近（绝对误差 < 1.2e-9），
bootstrap 用标准库随机源。

**一个必须正视的用法限制**：若观测到的效应量本身接近 0，
参数法会给出"不可达"，这不是工具失败，而是结论本身——
要么该效应真的不存在，要么当前指标无法度量它。不能靠加大样本量"治好"。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from statistics import mean, stdev
from typing import Sequence

from .metrics import TaskMetrics
from .statistics import paired_bootstrap_ci, task_level_observations

# --------------------------------------------------------------------- 正态分位数
# Acklam 有理逼近的系数
_A = (
    -3.969683028665376e01,
    2.209460984245205e02,
    -2.759285104469687e02,
    1.383577518672690e02,
    -3.066479806614716e01,
    2.506628277459239e00,
)
_B = (
    -5.447609879822406e01,
    1.615858368580409e02,
    -1.556989798598866e02,
    6.680131188771972e01,
    -1.328068155288572e01,
)
_C = (
    -7.784894002430293e-03,
    -3.223964580411365e-01,
    -2.400758277161838e00,
    -2.549732539343734e00,
    4.374664141464968e00,
    2.938163982698783e00,
)
_D = (
    7.784695709041462e-03,
    3.224671290700398e-01,
    2.445134137142996e00,
    3.754408661907416e00,
)
_P_LOW = 0.02425
_P_HIGH = 1.0 - _P_LOW


def normal_quantile(p: float) -> float:
    """标准正态分布的分位数（Acklam 逼近）。"""
    if not 0.0 < p < 1.0:
        raise ValueError("p 必须位于 (0, 1)")

    if p < _P_LOW:
        q = math.sqrt(-2.0 * math.log(p))
        return (
            ((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]
        ) / ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)

    if p <= _P_HIGH:
        q = p - 0.5
        r = q * q
        return (
            (((((_A[0] * r + _A[1]) * r + _A[2]) * r + _A[3]) * r + _A[4]) * r + _A[5]) * q
        ) / (((((_B[0] * r + _B[1]) * r + _B[2]) * r + _B[3]) * r + _B[4]) * r + 1.0)

    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(
        ((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]
    ) / ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)


# --------------------------------------------------------------------- 效应量与样本量
def paired_effect_size(diffs: Sequence[float]) -> float:
    """配对效应量 Cohen's dz = 差值均值 / 差值标准差。"""
    if len(diffs) < 2:
        raise ValueError("至少需要 2 个配对观测")
    spread = stdev(diffs)
    if spread == 0.0:
        return math.inf if mean(diffs) != 0.0 else 0.0
    return mean(diffs) / spread


def required_sample_size(
    effect_size: float, *, alpha: float = 0.05, power: float = 0.8
) -> int | None:
    """参数法估算所需样本量；效应量为 0 时返回 ``None``（不可达）。"""
    if effect_size == 0.0:
        return None
    if math.isinf(effect_size):
        return 2  # 零方差且均值非零：任意样本量都能检出
    z_alpha = normal_quantile(1.0 - alpha / 2.0)
    z_beta = normal_quantile(power)
    return max(2, math.ceil(((z_alpha + z_beta) / abs(effect_size)) ** 2))


def empirical_power(
    diffs: Sequence[float],
    n_tasks: int,
    *,
    alpha: float = 0.05,
    n_sim: int = 200,
    n_boot: int = 400,
    seed: int = 0,
) -> float:
    """给定样本量时检出该效应的经验概率。

    做法：从观测到的 task 级差异中有放回地抽 ``n_tasks`` 个，做一次配对 bootstrap
    检验，统计"置信区间不跨 0"的比例。完全不依赖分布假设。
    """
    if len(diffs) < 2:
        raise ValueError("至少需要 2 个配对观测")
    if n_tasks < 2:
        raise ValueError("n_tasks 至少为 2")

    rng = random.Random(seed)
    detected = 0
    for _ in range(n_sim):
        sample = [diffs[rng.randrange(len(diffs))] for _ in range(n_tasks)]
        _, low, high = paired_bootstrap_ci(
            sample, n_boot=n_boot, alpha=alpha, seed=rng.randrange(1 << 30)
        )
        if low > 0.0 or high < 0.0:
            detected += 1
    return detected / n_sim


@dataclass
class PowerAnalysis:
    """一次 power analysis 的结论。"""

    metric: str
    treatment: str
    baseline: str
    observed_n: int
    observed_diff: float
    effect_size: float
    required_n: int | None
    empirical_n: int | None
    target_power: float
    alpha: float

    def to_dict(self) -> dict:
        return {
            "metric": self.metric,
            "treatment": self.treatment,
            "baseline": self.baseline,
            "observed_n": self.observed_n,
            "observed_diff": self.observed_diff,
            "effect_size": self.effect_size,
            "required_n": self.required_n,
            "empirical_n": self.empirical_n,
            "target_power": self.target_power,
            "alpha": self.alpha,
        }


def analyse_power(
    metrics: Sequence[TaskMetrics],
    *,
    treatment: str,
    baseline: str,
    metric: str = "correct",
    alpha: float = 0.05,
    target_power: float = 0.8,
    candidates: Sequence[int] = (15, 30, 60, 100, 150, 200),
    n_sim: int = 200,
    n_boot: int = 400,
    seed: int = 0,
) -> PowerAnalysis:
    """对 ``treatment`` vs ``baseline`` 做一次完整的样本量分析。"""
    treatment_obs = task_level_observations(metrics, method=treatment, metric=metric)
    baseline_obs = task_level_observations(metrics, method=baseline, metric=metric)
    shared = sorted(set(treatment_obs) & set(baseline_obs))
    if len(shared) < 2:
        raise ValueError(f"配对观测不足（只有 {len(shared)} 个）")

    diffs = [treatment_obs[task_id] - baseline_obs[task_id] for task_id in shared]
    effect = paired_effect_size(diffs)
    required = required_sample_size(effect, alpha=alpha, power=target_power)

    empirical: int | None = None
    for candidate in sorted(candidates):
        power = empirical_power(
            diffs, candidate, alpha=alpha, n_sim=n_sim, n_boot=n_boot, seed=seed
        )
        if power >= target_power:
            empirical = candidate
            break

    return PowerAnalysis(
        metric=metric,
        treatment=treatment,
        baseline=baseline,
        observed_n=len(shared),
        observed_diff=mean(diffs),
        effect_size=effect,
        required_n=required,
        empirical_n=empirical,
        target_power=target_power,
        alpha=alpha,
    )
