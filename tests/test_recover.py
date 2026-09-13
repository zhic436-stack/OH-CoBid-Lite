"""断点恢复工具的测试。

**为什么它值得专门测**：``results/<name>.json`` 是**整轮实验结束时**一次性落盘的，
而 ``logs/<name>.jsonl`` 是**逐条追加**的。长实验一旦被中断（断网、关机、误杀），
恢复工具就是唯一能救回已完成观测的手段——**它自己当然必须被测过**，
否则等真出事时才发现它坏了，代价就是几个小时。

这里覆盖的都是真实中断场景：**最后一行只写了一半**、空行、只有 trace 没有 metrics 的行。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ohcobid.evaluation.metrics import TaskMetrics, summarize
from ohcobid.experiments.recover import build_report, load_jsonl_metrics, main


def _line(
    method: str,
    task_id: str,
    seed: int,
    *,
    correct: bool = True,
    error_detected: bool | None = None,
    messages: int = 4,
    bytes_sent: int = 900,
    tokens: int = 71,
) -> str:
    """造一行与 :class:`~ohcobid.evaluation.trace.TraceWriter` 输出同构的记录。"""
    metrics = TaskMetrics(
        method=method,
        task_id=task_id,
        category="math",
        seed=seed,
        correct=correct,
        error_detected=error_detected,
        messages_sent=messages,
        bytes_sent=bytes_sent,
        llm_calls=1,
        input_tokens=tokens - 1,
        output_tokens=1,
        duration_ms=1200.0,
    )
    return json.dumps({"metrics": metrics.to_dict()}, ensure_ascii=False)


@pytest.fixture()
def jsonl(tmp_path: Path) -> Path:
    path = tmp_path / "logs" / "exp.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                _line("G3_full", "math_001", 0),
                _line("G3_full", "math_002", 0, correct=False, error_detected=False),
                _line("G0_single", "math_001", 0, messages=0, bytes_sent=0),
                _line("G3_full", "math_001", 1),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def test_loads_all_records(jsonl: Path) -> None:
    metrics = load_jsonl_metrics(jsonl)
    assert len(metrics) == 4
    assert {item.method for item in metrics} == {"G3_full", "G0_single"}


def test_truncated_last_line_is_skipped(jsonl: Path, capsys) -> None:
    """中断时最后一行常常只写了一半——必须跳过它，而不是让整个恢复失败。"""
    raw = jsonl.read_text(encoding="utf-8")
    jsonl.write_text(raw + '{"metrics": {"method": "G3_full", "task', encoding="utf-8")

    metrics = load_jsonl_metrics(jsonl)
    assert len(metrics) == 4  # 半截行被丢弃，其余 4 条完好
    assert "跳过 1 行" in capsys.readouterr().out


def test_blank_lines_are_ignored(jsonl: Path) -> None:
    raw = jsonl.read_text(encoding="utf-8")
    jsonl.write_text(raw + "\n\n   \n", encoding="utf-8")
    assert len(load_jsonl_metrics(jsonl)) == 4


def test_lines_without_metrics_are_skipped(jsonl: Path) -> None:
    """只有 trace、没有 metrics 的行同样要跳过（trace 不是可汇总的观测）。"""
    raw = jsonl.read_text(encoding="utf-8")
    jsonl.write_text(
        raw + json.dumps({"trace": ["只有 trace"]}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    assert len(load_jsonl_metrics(jsonl)) == 4


def test_build_report_matches_run_experiment_shape(jsonl: Path) -> None:
    """重建出的报告要与 ``run_experiment`` 正常落盘的结构同构，否则下游不可比。"""
    report = build_report(load_jsonl_metrics(jsonl), name="exp")

    assert report["name"] == "exp"
    assert report["runs"] == 4
    assert report["task_count"] == 2  # math_001 / math_002
    assert report["methods"] == ["G0_single", "G3_full"]
    assert report["seeds"] == [0, 1]
    assert len(report["metrics"]) == 4
    assert report["summary"]["G3_full"]["runs"] == 3


def test_summary_is_recomputed_from_recovered_metrics(jsonl: Path) -> None:
    """恢复出的汇总必须与 summarize() 逐项一致——用同一套口径，两份结果才可比。"""
    metrics = load_jsonl_metrics(jsonl)
    report = build_report(metrics, name="exp")
    assert report["summary"] == summarize(metrics)


def test_build_report_rejects_empty_input() -> None:
    with pytest.raises(ValueError):
        build_report([], name="empty")


def test_main_writes_results_json(jsonl: Path, tmp_path: Path, capsys) -> None:
    out = tmp_path / "results"
    code = main([str(jsonl), "--name", "restored", "--output-dir", str(out)])
    assert code == 0

    written = json.loads((out / "restored.json").read_text(encoding="utf-8"))
    assert written["runs"] == 4
    assert written["name"] == "restored"
    assert "恢复 4 次运行" in capsys.readouterr().out


def test_main_defaults_name_to_jsonl_stem(jsonl: Path, tmp_path: Path) -> None:
    out = tmp_path / "results"
    main([str(jsonl), "--output-dir", str(out)])
    assert (out / "exp.json").exists()
