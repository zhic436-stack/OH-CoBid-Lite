"""鲁棒性实验：在劣化链路下重复对照，观察各方法如何降级。

    PYTHONPATH=src python -m ohcobid.experiments.robustness --drops 0,0.1,0.3,0.5

为什么必须做这一组（对应方案第十五节的 ``communication failure rate``，
以及评分项里的"性能优化与稳定性"）：

- 真实 DSoftBus 链路上会丢包、会变慢。**只在零丢包下比较，等于回避了最容易出问题的地方**；
- 各方法的降级方式完全不同：G3 只需一轮竞价，丢包后可能收不齐 Bid；
  Debate 依赖多轮交换，丢包后 peer 意见直接缺失。谁更抗劣化，是稳定性的直接证据；
- 这一组完全离线、确定（seed 固定），可反复重放。

**注意**：本实验用的仍是 mock 模型，结论只能说明"机制在劣化链路下的降级行为"，
不能当作真实链路性能。
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean
from typing import Sequence

from ..baselines import (
    FULL,
    CoBidMethod,
    DebateMethod,
    IndependentMultiAgentMethod,
    SingleAgentMethod,
)
from ..evaluation.metrics import TaskMetrics
from ..tasks import build_dataset, load_dataset
from .factory import build_mock_agents
from .runner import run_experiment, warmup_calibration

DEFAULT_TASKS = "datasets/tasks_v1.json"
WARMUP_SEED = 20260914


def build_methods(debate_rounds: int = 2) -> list:
    """四组正式方法（不含消融——鲁棒性实验关心的是方法间的差异）。"""
    return [
        SingleAgentMethod(),
        IndependentMultiAgentMethod(),
        # loopback 没有真实往返延迟，所以用短超时：丢包时只等 50ms 就降级。
        # 若沿用默认 2s，每一档都会在超时上空耗数分钟。
        # （真实设备侧应配置符合实际链路 RTT 的超时值。）
        DebateMethod(rounds=debate_rounds, recv_timeout=0.05),
        # 与主实验保持同一方法名，否则结果无法与主实验对照
        CoBidMethod(name=FULL, recv_timeout=0.05),
    ]


def aggregate(metrics: Sequence[TaskMetrics], method: str) -> dict:
    """按方法聚合出鲁棒性关心的几个量。"""
    items = [item for item in metrics if item.method == method]
    if not items:
        return {}
    return {
        "runs": len(items),
        "success_rate": sum(1 for item in items if item.correct) / len(items),
        "mean_messages": mean(item.messages_sent for item in items),
        "mean_retries": mean(item.retries for item in items),
        # 至少发生过一次传输失败的任务占比——比平均失败次数更能反映"是否被劣化击穿"
        "failure_rate": mean(1.0 if item.transport_failures > 0 else 0.0 for item in items),
        # 广播丢失：广播不重传，这是链路劣化最直接的证据
        "loss_rate": mean(1.0 if item.broadcast_drops > 0 else 0.0 for item in items),
        "mean_broadcast_drops": mean(item.broadcast_drops for item in items),
        "mean_objections": mean(item.objection_count for item in items),
    }


@dataclass
class RobustnessRow:
    drop_probability: float
    per_method: dict[str, dict] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"drop_probability": self.drop_probability, "methods": self.per_method}


def sweep(
    *,
    drops: Sequence[float],
    tasks: Sequence,
    seeds: Sequence[int],
    debate_rounds: int = 2,
    warmup_epochs: int = 2,
    output_dir: str | Path = "results",
    trace_dir: str | Path | None = None,
) -> list[RobustnessRow]:
    """对每个丢包率跑一轮完整对照。

    每一档都**重新热身**（而不是沿用上一档的档案），否则档与档之间会互相污染。
    ``warmup_epochs=0`` 可关闭热身（测试与冒烟用）。
    """
    for drop in drops:
        if not 0.0 <= drop <= 1.0:
            raise ValueError(f"丢包率必须位于 [0, 1]，实际为 {drop}")

    rows: list[RobustnessRow] = []
    train_tasks = build_dataset(instances_per_template=5, seed=WARMUP_SEED)

    for drop in drops:
        agents = build_mock_agents(tasks, extra_tasks=train_tasks)
        if warmup_epochs > 0:
            warmup_calibration(
                method=CoBidMethod(),
                tasks=train_tasks,
                agents=agents,
                seed=1,
                epochs=warmup_epochs,
            )
        report = run_experiment(
            name=f"robustness_drop{int(round(drop * 100)):02d}",
            methods=build_methods(debate_rounds),
            tasks=tasks,
            agents=agents,
            seeds=seeds,
            output_dir=output_dir,
            trace_dir=trace_dir,
            reset_profiles=False,
            network_drop=drop,
        )
        rows.append(
            RobustnessRow(
                drop_probability=drop,
                per_method={
                    name: aggregate(report.metrics, name) for name in report.methods
                },
            )
        )
    return rows


def format_table(rows: Sequence[RobustnessRow]) -> str:
    """把逐档结果渲染成一张"成功率 + 重试"对照表。"""
    if not rows:
        return "（没有结果）"

    methods = list(rows[0].per_method)
    header = f"{'丢包率':<8}" + "".join(
        f"{name + ' 成功率（广播丢失）':<30}" for name in methods
    )
    lines = [header, f"{'-' * 8}" + "-" * (30 * len(methods))]

    for row in rows:
        cells = []
        for name in methods:
            stats = row.per_method.get(name, {})
            rate = stats.get("success_rate", float("nan"))
            losses = stats.get("mean_broadcast_drops", 0.0)
            cells.append(f"{rate:.3f}（丢 {losses:.1f}）".ljust(30))
        lines.append(f"{row.drop_probability:<8.2f}" + "".join(cells))

    return chr(10).join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="劣化链路下的鲁棒性实验")
    parser.add_argument("--drops", default="0,0.1,0.3,0.5", help="逗号分隔的丢包率列表")
    parser.add_argument("--tasks", default=DEFAULT_TASKS)
    parser.add_argument("--seeds", default="0,1", help="逗号分隔的 seed 列表")
    parser.add_argument("--debate-rounds", type=int, default=2)
    parser.add_argument(
        "--warmup-epochs", type=int, default=2, help="每档预热轮数（0 表示不热身）"
    )
    parser.add_argument("--output-dir", default="results")
    parser.add_argument("--json-out", default="results/robustness.json")
    args = parser.parse_args(argv)

    tasks_path = Path(args.tasks)
    tasks = load_dataset(tasks_path) if tasks_path.exists() else build_dataset()
    drops = [float(part) for part in args.drops.split(",") if part.strip()]
    seeds = [int(part) for part in args.seeds.split(",") if part.strip()]

    rows = sweep(
        drops=drops,
        tasks=tasks,
        seeds=seeds,
        debate_rounds=args.debate_rounds,
        warmup_epochs=args.warmup_epochs,
        output_dir=args.output_dir,
    )

    print("劣化链路下的鲁棒性（成功率 / 平均广播丢失次数）")
    print(format_table(rows))

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps([row.to_dict() for row in rows], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"\n已写出 {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
