"""实验运行器：把 方法 × 任务 × seed 的组合跑成完整实验结果。

**两阶段校准（2026-09-13 决策）**

早期版本在每个任务开始前都把校准档案清零（僵化的 "task-isolated"），
结果校准永远处于 cold start，``-Calibration`` 消融与 ``Full`` 数字完全相同——
消融实验等于没做。正确做法分两阶段：

1. **热身**：在**独立于测试集**的训练任务上跑协作，用 validator 的判定
   更新各 Agent 的 ``CalibrationProfile``；
2. **冻结**：主实验期间不再 ``observe``、也不再 ``reset``——档案固定，
   测试样本之间因此不会再通过"学习"互相污染。

这与方案目录里 ``datasets/train`` 与 ``datasets/frozen_test`` 的分工一致。

另外，每个任务开始前仍会**清空 LLM 计量**：AI 成本必须按任务独立核算。

**执行顺序：默认交错（interleaved）**

早期实现是"方法在外层、任务在内层"——先跑完 G0 的全部任务，再跑 G1……
这在离线环境下无害，但在**真实模型**下会出大问题：外部服务中途劣化时，
**后跑的方法独自承担全部失败**（本项目实测到 G3 全灭而 G0/G1 正常）。
现在默认改为"任务在外层、方法在内层"，让外部扰动**均匀分布**到各个方法；
需要按方法归组的日志时，传 ``interleave=False``。

结果落盘为 ``results/<name>.json``（结构化）与 ``logs/<name>.{log,jsonl}``（过程痕迹）。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from ..agents.agent import Agent
from ..baselines.base import BaseMethod, MethodResult
from ..evaluation.metrics import TaskMetrics, collect_metrics, judge, summarize
from ..evaluation.trace import TraceWriter
from ..protocol.cross_check import FatalErrorKind
from ..tasks.schemas import TaskSpec
from ..transport.loopback import LoopbackNetwork

__all__ = ["RunReport", "run_experiment", "warmup_calibration", "profile_snapshot"]


@dataclass
class RunReport:
    """一次完整实验的结果。"""

    name: str
    seeds: list[int]
    task_count: int
    methods: list[str]
    runs: int
    summary: dict
    metrics: list[TaskMetrics]
    calibration: dict | None = None
    #: 本次实验的网络条件（延迟 / 丢包），用于鲁棒性实验的可追溯性
    network: dict | None = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "seeds": list(self.seeds),
            "task_count": self.task_count,
            "methods": list(self.methods),
            "runs": self.runs,
            "summary": self.summary,
            "calibration": self.calibration,
            "network": self.network,
            "metrics": [item.to_dict() for item in self.metrics],
        }


def profile_snapshot(agents: Sequence[Agent]) -> dict[str, dict]:
    """导出各 Agent 的校准档案（供日志、复现与答辩说明）。"""
    return {
        agent.agent_id: {
            "device_id": agent.device_id,
            "history_size": agent.profile.history_size,
            "success_rate": agent.profile.success_rate,
            "mean_bid": agent.profile.mean_bid,
            "is_cold_start": agent.profile.is_cold_start,
        }
        for agent in agents
    }


def warmup_calibration(
    *,
    method: BaseMethod,
    tasks: Sequence[TaskSpec],
    agents: Sequence[Agent],
    seed: int = 0,
    epochs: int = 1,
) -> dict[str, dict]:
    """热身阶段：在训练任务上积累校准档案。

    只有**被选中并实际产出结果**的 Agent 才会更新档案——这符合"能力是通过
    被选中后的真实表现被认识的"这一直觉。

    返回档案快照。
    """
    if not tasks:
        raise ValueError("热身需要至少一个训练任务")

    for _ in range(max(1, epochs)):
        for task in tasks:
            _run_once(method, task, agents, seed, reset_profiles=False, observe=True)

    return profile_snapshot(agents)


def run_experiment(
    *,
    name: str,
    methods: Sequence[BaseMethod],
    tasks: Sequence[TaskSpec],
    agents: Sequence[Agent],
    seeds: Sequence[int] = (0,),
    output_dir: str | Path = "results",
    trace_dir: str | Path | None = "logs",
    reset_profiles: bool = True,
    network_latency: float = 0.0,
    network_drop: float = 0.0,
    interleave: bool = True,
) -> RunReport:
    """执行全部组合，落盘并返回报告。

    :param reset_profiles: ``True``（默认）每个任务前把校准档案清零，适合冒烟与
        无校准的方法；``False`` 用于**已热身并冻结**的正式主实验——此时档案在整个
        主实验中保持不变。
    :param network_latency: 每跳注入的固定延迟（秒），用于模拟慢链路。
    :param network_drop: 丢包概率，取值 [0, 1]，用于模拟不稳定链路。
        **丢包不会让实验崩溃**——各方法会降级（收齐的竞价变少、Cross-check 变
        DISPUTED、Debate 的 peer 意见缺失），这恰恰是鲁棒性实验要观察的行为。
    """
    if not methods:
        raise ValueError("至少需要一个方法")
    if not tasks:
        raise ValueError("至少需要一个任务")
    if not agents:
        raise ValueError("至少需要一个 Agent")

    collected: list[TaskMetrics] = []
    writer = TraceWriter(trace_dir, name=name) if trace_dir is not None else None
    consecutive_failures = 0

    for seed, method, task in iter_runs(methods, tasks, seeds, interleave=interleave):
        metrics, result = _run_once(
            method,
            task,
            agents,
            seed,
            reset_profiles=reset_profiles,
            network_latency=network_latency,
            network_drop=network_drop,
        )
        collected.append(metrics)
        if writer is not None:
            writer.write(metrics, result)

        # 健康检查：外部服务整体不可用时**提前止损**。
        # 教训：本项目曾因网络中断（用户离开电脑）跑完一整轮 90/90 全部失败的实验，
        # 既浪费时间，又留下一份看起来"跑完了"实则全废的结果文件。
        # 连续多次执行失败说明问题不在单个任务上，继续跑没有意义。
        if metrics.error_kind == FatalErrorKind.F3_EXECUTION:
            consecutive_failures += 1
            if consecutive_failures >= 10:
                raise RuntimeError(
                    f"连续 {consecutive_failures} 次执行失败，疑似外部服务不可用，"
                    f"已提前中止（已完成 {len(collected)} 次运行，本轮结果未落盘）"
                )
        else:
            consecutive_failures = 0

    report = RunReport(
        name=name,
        seeds=list(seeds),
        task_count=len(tasks),
        methods=[method.name for method in methods],
        runs=len(collected),
        summary=summarize(collected),
        metrics=collected,
        calibration=profile_snapshot(agents),
        network={"latency_seconds": network_latency, "drop_probability": network_drop},
    )
    _save(report, Path(output_dir))
    return report


def iter_runs(
    methods: Sequence[BaseMethod],
    tasks: Sequence[TaskSpec],
    seeds: Sequence[int],
    *,
    interleave: bool = True,
):
    """产出 ``(seed, method, task)`` 三元组。

    ``interleave=True``（默认）把**任务放在外层**，使外部扰动（网络抖动、服务限流）
    均匀落到各个方法上；``False`` 则按方法归组，便于逐方法阅读日志。
    """
    if interleave:
        for seed in seeds:
            for task in tasks:
                for method in methods:
                    yield seed, method, task
    else:
        for seed in seeds:
            for method in methods:
                for task in tasks:
                    yield seed, method, task


def _run_once(
    method: BaseMethod,
    task: TaskSpec,
    agents: Sequence[Agent],
    seed: int,
    *,
    reset_profiles: bool = True,
    observe: bool = False,
    network_latency: float = 0.0,
    network_drop: float = 0.0,
) -> tuple[TaskMetrics, MethodResult]:
    """跑一个任务。"""
    for agent in agents:
        if reset_profiles:
            agent.profile.reset()
        agent.llm.reset_usage()  # AI 成本按任务独立核算

    loopback = LoopbackNetwork(
        seed=seed, latency_seconds=network_latency, drop_probability=network_drop
    )
    transports = {
        agent.agent_id: loopback.node(agent.agent_id, ack_timeout=1.0, max_retries=2)
        for agent in agents
    }
    for transport in transports.values():
        transport.start()

    try:
        started = time.perf_counter()
        result = method.run(task, agents, seed=seed, transports=transports)
        duration_ms = (time.perf_counter() - started) * 1000.0
    finally:
        for transport in transports.values():
            transport.stop()

    outcome = judge(task, result.answer_text, execution_error=result.error)

    if observe and result.selected_agent is not None:
        selected = next(
            (agent for agent in agents if agent.agent_id == result.selected_agent), None
        )
        if selected is not None:
            raw_bid = selected.propose_bid(
                task.task_id, seed=seed, task_prompt=task.prompt
            ).bid
            selected.profile.observe(raw_bid, outcome.ok)

    metrics = collect_metrics(
        method_name=method.name,
        task=task,
        result=result,
        outcome=outcome,
        seed=seed,
        duration_ms=duration_ms,
        transports=list(transports.values()),
        llm_clients=[agent.llm for agent in agents],
    )
    return metrics, result


def _save(report: RunReport, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{report.name}.json"
    path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path
