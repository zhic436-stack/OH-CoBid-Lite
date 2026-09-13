"""评测层：指标、统计检验、样本量分析、运行日志与离线实验支撑工具。"""

from .answer_bank import build_answer_bank, reference_answer_text, tasks_by_id
from .metrics import (
    TaskMetrics,
    aggregate_llm_usage,
    aggregate_transport_stats,
    collect_metrics,
    judge,
    summarize,
)
from .power import (
    PowerAnalysis,
    analyse_power,
    empirical_power,
    normal_quantile,
    paired_effect_size,
    required_sample_size,
)
from .statistics import (
    METRIC_EXTRACTORS,
    PairedComparison,
    compare_to_baseline,
    paired_bootstrap_ci,
    task_level_observations,
)
from .trace import TraceWriter, format_trace

__all__ = [
    "build_answer_bank",
    "reference_answer_text",
    "tasks_by_id",
    "TaskMetrics",
    "aggregate_llm_usage",
    "aggregate_transport_stats",
    "collect_metrics",
    "judge",
    "summarize",
    "PowerAnalysis",
    "analyse_power",
    "empirical_power",
    "normal_quantile",
    "paired_effect_size",
    "required_sample_size",
    "METRIC_EXTRACTORS",
    "PairedComparison",
    "compare_to_baseline",
    "paired_bootstrap_ci",
    "task_level_observations",
    "TraceWriter",
    "format_trace",
]
