"""实验 runner 与指标采集测试（小规模、离线）。

覆盖四件事：

1. 全组合是否都跑到了、指标字段是否完整；
2. 结果与 trace 是否真的落盘；
3. G0 的通信成本是否为 0、G3 是否大于 0（指标必须能区分方法）；
4. 任务之间校准档案是否被重置（否则样本不独立）。
"""

from __future__ import annotations

import json

import pytest

from ohcobid.baselines import CoBidMethod, IndependentMultiAgentMethod, SingleAgentMethod
from ohcobid.evaluation import TaskMetrics, judge, summarize
from ohcobid.experiments import build_mock_agents, run_experiment
from ohcobid.protocol import FatalErrorKind
from ohcobid.tasks import build_dataset


def small_tasks():
    """6 个任务（每类模板一个），保证测试跑得快。"""
    return build_dataset(instances_per_template=1)


def run_small(tmp_path, methods, *, name="smoke", tasks=None, agents=None):
    tasks = tasks or small_tasks()
    agents = agents or build_mock_agents(tasks)
    return run_experiment(
        name=name,
        methods=methods,
        tasks=tasks,
        agents=agents,
        seeds=[0],
        output_dir=tmp_path / "results",
        trace_dir=tmp_path / "logs",
    )


# --------------------------------------------------------------------- 基本跑通
def test_run_experiment_covers_every_combination(tmp_path):
    methods = [SingleAgentMethod(), IndependentMultiAgentMethod(), CoBidMethod()]
    tasks = small_tasks()
    report = run_small(tmp_path, methods, tasks=tasks)

    assert report.runs == len(tasks) * len(methods)
    assert len(report.metrics) == report.runs
    assert set(report.summary) == {method.name for method in methods}
    assert all(isinstance(item, TaskMetrics) for item in report.metrics)


def test_summary_values_are_in_sane_ranges(tmp_path):
    methods = [SingleAgentMethod(), CoBidMethod()]
    report = run_small(tmp_path, methods)

    for method, summary in report.summary.items():
        assert 0.0 <= summary["task_success_rate"] <= 1.0, method
        assert summary["mean_messages_sent"] >= 0.0, method
        assert summary["mean_total_tokens"] >= 0.0, method
        assert summary["mean_duration_ms"] >= 0.0, method


def test_multiple_seeds_multiply_runs(tmp_path):
    tasks = small_tasks()
    agents = build_mock_agents(tasks)
    report = run_experiment(
        name="seeds",
        methods=[SingleAgentMethod()],
        tasks=tasks,
        agents=agents,
        seeds=[0, 1, 2],
        output_dir=tmp_path / "results",
        trace_dir=None,
    )
    assert report.runs == len(tasks) * 3
    assert {item.seed for item in report.metrics} == {0, 1, 2}


# --------------------------------------------------------------------- 落盘
def test_report_is_written_to_disk(tmp_path):
    report = run_small(tmp_path, [SingleAgentMethod()], name="written")

    path = tmp_path / "results" / "written.json"
    assert path.exists()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["name"] == "written"
    assert payload["runs"] == report.runs
    assert payload["task_count"] == len(small_tasks())
    assert len(payload["metrics"]) == report.runs
    assert set(payload["summary"]) == {"G0_single"}


def test_trace_log_and_jsonl_are_written(tmp_path):
    report = run_small(tmp_path, [SingleAgentMethod()], name="traced")

    log_text = (tmp_path / "logs" / "traced.log").read_text(encoding="utf-8")
    assert "判定:" in log_text
    assert "通信:" in log_text

    jsonl_lines = [
        line
        for line in (tmp_path / "logs" / "traced.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(jsonl_lines) == report.runs
    first = json.loads(jsonl_lines[0])
    assert "metrics" in first and "trace" in first


def test_trace_can_be_disabled(tmp_path):
    # 显式传 trace_dir=None 时不产生任何日志文件
    run_experiment(
        name="no_trace",
        methods=[SingleAgentMethod()],
        tasks=small_tasks(),
        agents=build_mock_agents(small_tasks()),
        seeds=[0],
        output_dir=tmp_path / "results",
        trace_dir=None,
    )
    assert not (tmp_path / "logs" / "no_trace.log").exists()
    assert not (tmp_path / "logs" / "no_trace.jsonl").exists()


# --------------------------------------------------------------------- 指标能区分方法
def test_single_agent_has_zero_communication_cost(tmp_path):
    report = run_small(tmp_path, [SingleAgentMethod()])
    assert all(item.messages_sent == 0 for item in report.metrics)
    assert all(item.bytes_sent == 0 for item in report.metrics)


def test_cobid_has_communication_cost(tmp_path):
    report = run_small(tmp_path, [CoBidMethod()])
    assert all(item.messages_sent > 0 for item in report.metrics)


def test_every_method_has_quality_verdict(tmp_path):
    report = run_small(
        tmp_path, [SingleAgentMethod(), IndependentMultiAgentMethod(), CoBidMethod()]
    )
    for item in report.metrics:
        assert isinstance(item.correct, bool)
        if not item.correct:
            assert item.error_kind is not None


# --------------------------------------------------------------------- 实验纪律
def test_calibration_profile_is_reset_between_tasks(tmp_path):
    tasks = small_tasks()
    agents = build_mock_agents(tasks)
    agents[0].profile.history_size = 9
    agents[0].profile.success_rate = 0.1

    run_experiment(
        name="reset",
        methods=[SingleAgentMethod()],
        tasks=tasks,
        agents=agents,
        seeds=[0],
        output_dir=tmp_path / "results",
        trace_dir=None,
    )

    assert agents[0].profile.history_size == 0
    assert agents[0].profile.success_rate == pytest.approx(0.5)


def test_run_experiment_validates_inputs(tmp_path):
    tasks = small_tasks()
    agents = build_mock_agents(tasks)

    with pytest.raises(ValueError):
        run_experiment(name="x", methods=[], tasks=tasks, agents=agents)
    with pytest.raises(ValueError):
        run_experiment(name="x", methods=[SingleAgentMethod()], tasks=[], agents=agents)
    with pytest.raises(ValueError):
        run_experiment(name="x", methods=[SingleAgentMethod()], tasks=tasks, agents=[])


# --------------------------------------------------------------------- 判定与聚合
def test_judge_maps_execution_error_to_f3():
    task = small_tasks()[0]
    outcome = judge(task, "", execution_error="模拟 API 超时")
    assert outcome.ok is False
    assert outcome.kind == FatalErrorKind.F3_EXECUTION


def test_judge_uses_validator_for_normal_answers():
    task = next(item for item in small_tasks() if item.category == "math")
    assert judge(task, str(task.expected)).ok is True
    assert judge(task, str(task.expected + 1)).ok is False


def test_summarize_computes_rates_and_means():
    items = [
        TaskMetrics(
            method="M", task_id="t1", category="math", seed=0,
            correct=True, messages_sent=2, llm_calls=1, input_tokens=10, output_tokens=5,
        ),
        TaskMetrics(
            method="M", task_id="t2", category="math", seed=0,
            correct=False, messages_sent=4, llm_calls=1, input_tokens=10, output_tokens=5,
        ),
    ]
    summary = summarize(items)["M"]
    assert summary["runs"] == 2
    assert summary["task_success_rate"] == pytest.approx(0.5)
    assert summary["mean_messages_sent"] == pytest.approx(3.0)
    assert summary["mean_total_tokens"] == pytest.approx(15.0)
