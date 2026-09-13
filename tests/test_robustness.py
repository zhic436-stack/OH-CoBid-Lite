"""鲁棒性实验测试。

最能说明问题的一条：**丢包必须可观测**。

我们最终断言的是**广播丢失计数**，而不是重传次数——因为广播不要求 ACK，
丢包不会触发重传；若只盯着重试次数，会漏掉全部广播丢失，链路劣化就成了盲区。
这条断言失败，说明"注入 → 观测"的链条断了。
"""

from __future__ import annotations

import pytest

from ohcobid.evaluation.metrics import TaskMetrics
from ohcobid.experiments.robustness import (
    FULL,
    RobustnessRow,
    aggregate,
    build_methods,
    format_table,
    sweep,
)
from ohcobid.tasks import build_dataset


def _metrics(method: str, *, correct: bool = True, failures: int = 0) -> list[TaskMetrics]:
    return [
        TaskMetrics(
            method=method,
            task_id=f"t{index}",
            category="math",
            seed=0,
            correct=correct,
            messages_sent=5,
            retries=0,
            transport_failures=failures,
        )
        for index in range(4)
    ]


# --------------------------------------------------------------------- 聚合
def test_aggregate_computes_success_rate():
    metrics = _metrics("M", correct=True) + _metrics("M", correct=False)[:2]
    stats = aggregate(metrics, "M")
    assert stats["runs"] == 6
    assert stats["success_rate"] == pytest.approx(4 / 6)
    assert stats["mean_messages"] == pytest.approx(5.0)


def test_aggregate_failure_rate_counts_tasks_with_any_failure():
    metrics = _metrics("M")
    metrics[0].transport_failures = 2
    stats = aggregate(metrics, "M")
    assert stats["failure_rate"] == pytest.approx(0.25)


def test_aggregate_on_unknown_method_returns_empty():
    assert aggregate(_metrics("M"), "N") == {}


# --------------------------------------------------------------------- 方法集与渲染
def test_build_methods_returns_the_four_main_methods():
    names = [method.name for method in build_methods()]
    assert names == ["G0_single", "G1_independent", "G2_debate", FULL]


def test_format_table_renders_a_row():
    row = RobustnessRow(
        drop_probability=0.0,
        per_method={"G0_single": {"success_rate": 0.5, "mean_retries": 0.0}},
    )
    text = format_table([row])
    assert "丢包率" in text
    assert "0.500" in text


def test_format_table_handles_empty_input():
    assert format_table([]) == "（没有结果）"


# --------------------------------------------------------------------- 端到端
def test_sweep_reports_one_row_per_drop_rate(tmp_path):
    tasks = build_dataset(instances_per_template=1)  # 6 个任务
    rows = sweep(
        drops=[0.0, 0.3],
        tasks=tasks,
        seeds=[0],
        warmup_epochs=0,
        output_dir=tmp_path,
        trace_dir=None,
    )
    assert [row.drop_probability for row in rows] == [0.0, 0.3]
    for row in rows:
        assert set(row.per_method) == {"G0_single", "G1_independent", "G2_debate", FULL}


def test_lossy_link_drops_broadcasts(tmp_path):
    """丢包必须可见——广播不重传，全靠 broadcast_drops 计数。"""
    tasks = build_dataset(instances_per_template=1)
    rows = sweep(
        drops=[0.0, 0.4],
        tasks=tasks,
        seeds=[0],
        warmup_epochs=0,
        output_dir=tmp_path,
        trace_dir=None,
    )
    clean, lossy = rows
    clean_losses = sum(stats["mean_broadcast_drops"] for stats in clean.per_method.values())
    lossy_losses = sum(stats["mean_broadcast_drops"] for stats in lossy.per_method.values())
    assert clean_losses == 0.0, "零丢包时不应有广播丢失"
    assert lossy_losses > 0.0, "丢包链路上必须观测到广播丢失"


def test_sweep_validates_drop_range(tmp_path):
    tasks = build_dataset(instances_per_template=1)
    with pytest.raises(ValueError):
        sweep(
            drops=[1.5],
            tasks=tasks,
            seeds=[0],
            warmup_epochs=0,
            output_dir=tmp_path,
            trace_dir=None,
        )
