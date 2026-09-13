"""从实验结果 JSON 生成样本量分析报告。

    PYTHONPATH=src python -m ohcobid.experiments.power_report results/multiseed_r2.json

单独做成一个入口是有意的：``results/<name>.json`` 已经包含全部 task 级指标，
读回来即可做 power analysis，**不必重跑一遍实验**（一次多 seed 实验要跑好几分钟）。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from ..baselines import FULL
from ..evaluation import analyse_power
from ..evaluation.metrics import TaskMetrics

DEFAULT_METRICS = ("correct", "undetected_error", "total_tokens", "messages_sent")


def load_metrics(path: str | Path) -> list[TaskMetrics]:
    """从实验结果 JSON 读回 task 级指标。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return [TaskMetrics.from_dict(item) for item in payload["metrics"]]


def build_rows(
    metrics: Sequence[TaskMetrics],
    *,
    treatment: str = FULL,
    metrics_to_analyse: Sequence[str] = DEFAULT_METRICS,
    alpha: float = 0.05,
    n_sim: int = 60,
    n_boot: int = 200,
    candidates: Sequence[int] = (15, 30, 60, 100, 150, 200),
    seed: int = 0,
) -> list[dict]:
    """对每个（指标 × 基线）组合做 power analysis。"""
    baselines = sorted({item.method for item in metrics if item.method != treatment})
    divisor = max(1, len(baselines))

    rows: list[dict] = []
    for metric in metrics_to_analyse:
        for baseline in baselines:
            try:
                analysis = analyse_power(
                    metrics,
                    treatment=treatment,
                    baseline=baseline,
                    metric=metric,
                    alpha=alpha / divisor,
                    n_sim=n_sim,
                    n_boot=n_boot,
                    candidates=candidates,
                    seed=seed,
                )
            except ValueError:
                continue  # 该组合没有足够的配对观测
            rows.append(analysis.to_dict())
    return rows


def format_verdict(row: dict) -> str:
    """把一行分析结果翻译成一句可读的结论。"""
    required = row["required_n"]
    empirical = row["empirical_n"]
    observed = row["observed_n"]

    if required is None and empirical is None:
        return "效应量为 0 → 加大样本量无效（问题在指标或效应本身）"
    if empirical is not None and empirical <= observed:
        return f"当前 {observed} 个 task 已足够"
    target = empirical if empirical is not None else required
    return f"建议 ≥ {target} 个 task"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="样本量分析（power analysis）")
    parser.add_argument("results", help="results/<name>.json 路径")
    parser.add_argument("--treatment", default=FULL, help="被检验的方法")
    parser.add_argument("--n-sim", type=int, default=60, help="经验 power 的模拟次数")
    parser.add_argument("--n-boot", type=int, default=200, help="每次模拟内的 bootstrap 次数")
    parser.add_argument("--json-out", default="", help="把结果另存为 JSON 的路径")
    args = parser.parse_args(argv)

    metrics = load_metrics(args.results)
    rows = build_rows(metrics, treatment=args.treatment, n_sim=args.n_sim, n_boot=args.n_boot)

    print(f"样本量分析：treatment = {args.treatment}，目标 power = 0.8")
    print(f"（数据源 {args.results}，alpha 已按基线个数做 Bonferroni 校正）\n")
    for row in rows:
        required = row["required_n"]
        empirical = row["empirical_n"]
        print(
            f"  {row['metric']:<18} vs {row['baseline']:<30} "
            f"dz={row['effect_size']:+.3f}  "
            f"参数法 {required if required is not None else '∞'} / "
            f"经验法 {empirical if empirical is not None else '∞'}  → {format_verdict(row)}"
        )

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\n已写出 {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
