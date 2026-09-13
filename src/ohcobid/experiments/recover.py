"""从增量 jsonl 恢复实验结果。

    PYTHONPATH=src python -m ohcobid.experiments.recover logs/real_full_30x3.jsonl

**为什么需要它**

``results/<name>.json`` 是在**整轮实验结束时**一次性落盘的，而 ``logs/<name>.jsonl``
是**逐条追加**的。于是长时间实验一旦被中断（断网、关机、手动 kill），
已完成的观测全都还在，却因为最后那一步没执行而"看起来什么都没有"。

本项目已经踩过两次这类坑：

1. 断网后实验继续跑完，产出 90/90 全失败的结果文件（现在已有连续失败止损）；
2. 长时间实验若被中断，results 缺失——本工具就是为这种情况准备的。

**用法**：把 jsonl 重建为与 ``run_experiment`` 相同结构的报告，
汇总口径复用 :func:`~ohcobid.evaluation.metrics.summarize`，保证与正常落盘的结果可比。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..evaluation.metrics import TaskMetrics, summarize


def load_jsonl_metrics(path: str | Path) -> list[TaskMetrics]:
    """逐行读回 jsonl，取出其中的 metrics。"""
    records: list[TaskMetrics] = []
    skipped = 0
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except ValueError:
            skipped += 1  # 中断时最后一行可能是半截的
            continue
        metrics = payload.get("metrics") if isinstance(payload, dict) else None
        if not isinstance(metrics, dict):
            skipped += 1
            continue
        records.append(TaskMetrics.from_dict(metrics))
    if skipped:
        print(f"（跳过 {skipped} 行无法解析的记录——通常是中断时写了一半的那行）")
    return records


def build_report(metrics: list[TaskMetrics], *, name: str) -> dict:
    """把观测重建成与 ``run_experiment`` 相同结构的报告。"""
    if not metrics:
        raise ValueError("没有可用的观测记录")

    seeds = sorted({item.seed for item in metrics})
    return {
        "name": name,
        "seeds": seeds,
        "task_count": len({item.task_id for item in metrics}),
        "methods": sorted({item.method for item in metrics}),
        "runs": len(metrics),
        "summary": summarize(metrics),
        "calibration": None,
        "network": None,
        "metrics": [item.to_dict() for item in metrics],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从增量 jsonl 恢复实验结果")
    parser.add_argument("jsonl", help="logs/<name>.jsonl 路径")
    parser.add_argument("--name", default="", help="输出文件名（默认沿用 jsonl 的名字）")
    parser.add_argument("--output-dir", default="results")
    args = parser.parse_args(argv)

    source = Path(args.jsonl)
    name = args.name or source.stem

    metrics = load_jsonl_metrics(source)
    report = build_report(metrics, name=name)

    target = Path(args.output_dir) / f"{name}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"从 {source} 恢复 {report['runs']} 次运行")
    print(f"任务数 {report['task_count']}，方法 {report['methods']}，seeds {report['seeds']}")
    print(f"已写出 {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
