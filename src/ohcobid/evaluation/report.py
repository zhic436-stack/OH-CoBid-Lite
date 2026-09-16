"""把已存档的实验结果重建成统计报告（W4：Statistics → Final Report）。

统计方法**全部复用** :mod:`ohcobid.evaluation.statistics`（task 层聚合 + 配对
bootstrap + Bonferroni），这里只负责：把 ``results/<name>.json`` 里逐次运行的
``metrics`` 还原成 :class:`TaskMetrics`、按方案要求做 G3 vs G0/G1/G2 的配对比较、
并落成一份可引用可复现的报告。**不另起一套统计。**
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import fields
from pathlib import Path
from typing import Any, Sequence

from .metrics import TaskMetrics
from .statistics import compare_to_baseline

DEFAULT_TREATMENT = "G3_ohcobid_full"
DEFAULT_BASELINES = ("G0_single", "G1_independent", "G2_debate")
PRIMARY_METRIC = "correct"
REPORT_METRICS = (
    "correct",
    "undetected_error",
    "messages_sent",
    "bytes_sent",
    "llm_calls",
    "total_tokens",
)
# 指标越大越好还是越小越好：写结论时用它，避免把「省了 token」说成「变差了」。
DIRECTION = {
    "correct": "higher",
    "undetected_error": "lower",
    "messages_sent": "lower",
    "bytes_sent": "lower",
    "llm_calls": "lower",
    "total_tokens": "lower",
}


def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_task_metrics(path: str | Path) -> list[TaskMetrics]:
    """从结果文件里还原逐次运行的 TaskMetrics。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = payload.get("metrics")
    if not isinstance(rows, list) or not rows:
        raise ValueError("结果文件里没有逐次运行的 metrics：" + str(path))
    allowed = {item.name for item in fields(TaskMetrics)}
    return [
        TaskMetrics(**{key: value for key, value in row.items() if key in allowed})
        for row in rows
    ]


def build_report(
    metrics: Sequence[TaskMetrics],
    *,
    treatment: str = DEFAULT_TREATMENT,
    baselines: Sequence[str] = DEFAULT_BASELINES,
    metrics_to_report: Sequence[str] = REPORT_METRICS,
    alpha: float = 0.05,
    n_boot: int = 10000,
    seed: int = 0,
    correction: int | None = None,
) -> dict[str, Any]:
    """按方案第十七/十八节做统计：先 task 层聚合，再配对比较，再做 Bonferroni。"""
    divisors = list(baselines)
    divisor = correction if correction is not None else max(1, len(divisors))
    report: dict[str, Any] = {
        "treatment": treatment,
        "baselines": divisors,
        "alpha": alpha,
        "correction_divisor": divisor,
        "alpha_corrected": alpha / divisor,
        "n_runs": len(metrics),
        "n_boot": n_boot,
        "primary_metric": PRIMARY_METRIC,
        "aggregation": "task-level（先按 task_id 跨 seed 取均值，再配对比较）",
        "comparisons": {},
    }
    for metric in metrics_to_report:
        comparisons = compare_to_baseline(
            metrics,
            treatment=treatment,
            baselines=divisors,
            metric=metric,
            alpha=alpha,
            n_boot=n_boot,
            seed=seed,
            correction=divisor,
        )
        report["comparisons"][metric] = [item.to_dict() for item in comparisons]
    return report


def summary_lines(report: dict[str, Any]) -> list[str]:
    """把报告压成人能读的几行；不改变任何数字。"""
    lines: list[str] = []
    lines.append(
        "配对比较："
        + str(report["treatment"])
        + " vs "
        + ", ".join(str(item) for item in report["baselines"])
        + "；alpha="
        + str(report["alpha"])
        + "；Bonferroni 分母="
        + str(report["correction_divisor"])
        + "；校正后 alpha="
        + format(report["alpha_corrected"], ".6f")
    )
    for metric, comparisons in report["comparisons"].items():
        trend = DIRECTION.get(metric, "higher")
        lines.append(
            "指标 " + str(metric) + "（越大越好：" + str(trend == "higher") + "）"
        )
        for item in comparisons:
            lines.append(
                "  %s  n=%d  均值 %.4f vs %.4f  差=%+.4f  CI=[%.4f, %.4f]  %s"
                % (
                    item["baseline"],
                    item["n_tasks"],
                    item["treatment_mean"],
                    item["baseline_mean"],
                    item["mean_diff"],
                    item["ci_low"],
                    item["ci_high"],
                    "显著" if item["significant"] else "不显著",
                )
            )
    return lines
