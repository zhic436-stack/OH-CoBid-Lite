"""统计报告的离线测试：直接读已存档的主实验结果，不触网。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ohcobid.evaluation.report import (
    build_report,
    load_task_metrics,
    summary_lines,
)

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / "results" / "real_5seeds_explore.json"


@pytest.fixture(scope="module")
def report():
    return build_report(load_task_metrics(SOURCE), n_boot=200)


def test_task_level_aggregation_and_bonferroni(report):
    assert report["n_runs"] == 900
    assert report["correction_divisor"] == 3
    assert abs(report["alpha_corrected"] - 0.05 / 3) < 1e-12
    assert "task" in report["aggregation"]


def test_every_metric_compared_against_all_three_baselines(report):
    assert set(report["comparisons"]) == {
        "correct",
        "undetected_error",
        "messages_sent",
        "bytes_sent",
        "llm_calls",
        "total_tokens",
    }
    for comparisons in report["comparisons"].values():
        assert len(comparisons) == 3
        for item in comparisons:
            assert item["treatment"] == "G3_ohcobid_full"
            assert item["n_tasks"] == 30


def test_quality_gain_over_single_agent_is_positive(report):
    mapped = {item["baseline"]: item for item in report["comparisons"]["correct"]}
    assert mapped["G0_single"]["mean_diff"] > 0


def test_llm_cost_is_lower_than_debate(report):
    mapped = {item["baseline"]: item for item in report["comparisons"]["llm_calls"]}
    assert mapped["G2_debate"]["mean_diff"] < 0
    assert mapped["G2_debate"]["significant"] is True


def test_quality_is_a_tie_with_debate(report):
    """实测：质量上 G3 与 Debate 打平（差恰好为 0）。方案要求照实报告，不许粉饰。"""
    mapped = {item["baseline"]: item for item in report["comparisons"]["correct"]}
    assert mapped["G2_debate"]["mean_diff"] == 0.0


def test_message_count_is_higher_than_debate(report):
    """实测反直觉：G3 的消息条数比 Debate 还多 1 条（显著）。测试锁实测值，不锁预期值。"""
    mapped = {item["baseline"]: item for item in report["comparisons"]["messages_sent"]}
    assert mapped["G2_debate"]["mean_diff"] > 0


def test_report_is_json_serialisable(report):
    payload = json.dumps(report, ensure_ascii=False)
    assert "G3_ohcobid_full" in payload


def test_summary_lines_are_readable(report):
    lines = summary_lines(report)
    assert lines
    assert "配对比较" in lines[0]
    assert any("指标 correct" in line for line in lines)


def test_missing_metrics_section_raises(tmp_path):
    bad = tmp_path / "empty.json"
    bad.write_text(json.dumps({"summary": {}}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_task_metrics(bad)
