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
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from ..agents.agent import Agent
from ..baselines.base import BaseMethod, MethodResult, MethodResult
from ..evaluation.metrics import TaskMetrics, collect_metrics, judge, summarize, is_unreachable_error
from ..evaluation.trace import TraceWriter
from ..protocol.cross_check import FatalErrorKind
from ..tasks.schemas import TaskSpec
from ..transport.loopback import LoopbackNetwork

from .baseline import experiment_meta
from .transports import make_transports

__all__ = ["RunReport", "run_experiment", "warmup_calibration", "profile_snapshot"]

#: 连续失败达到该值即中止。抓的是"服务彻底挂了"（断网后一路 100% 失败）。
CONSECUTIVE_FAILURE_LIMIT = 10

#: 滚动窗口长度，以及窗口内失败数的中止阈值（20 次里失败 12 次 = 60%）。
#:
#: **为什么必须有第二道闸**：断网期间失败是**散布**的——中间偶尔夹着成功，
#: 连续计数器就永远够不到 10，于是整轮观测被一路记完、数据全部报废。
#: 本项目实际遇到过 **315 条失败观测被完整写完**的情况。
#:
#: **只认连续失败的健康检查，对断续故障是盲的。**
FAILURE_WINDOW = 20
FAILURE_WINDOW_LIMIT = 12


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
    #: 最小版本绑定：实验代码 commit + 冻结通信底座（tag / build_id）+ 传输模式。
    #: 使任何一份数据都能自证「跑在哪个版本上」，无需翻阅提交历史。
    experiment_meta: dict | None = None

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
            "experiment_meta": self.experiment_meta,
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
    transport_mode: str = "loopback",
    env_file: str | None = None,
    transport_config: str | Path | Mapping[str, object] | None = None,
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
            _run_once(
                method,
                task,
                agents,
                seed,
                reset_profiles=False,
                observe=True,
                # 热身也必须走同一个传输，否则跨设备实验里热身是环回、
                # 正式跑是设备侧，两边不是一回事。
                transport_mode=transport_mode,
                env_file=env_file,
                transport_config=transport_config,
            )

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
    transport_mode: str = "loopback",
    env_file: str | None = None,
    transport_config: str | Path | Mapping[str, object] | None = None,
    interleave: bool = True,
    dump_tasks: bool = True,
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
    # 版本绑定在一轮开始时解析一次：整轮数据必须自证跑在同一份实验代码 +
    # 同一个冻结通信底座上。
    meta = experiment_meta(transport_mode)
    output_path = Path(output_dir)
    consecutive_failures = 0
    recent_failures: deque[bool] = deque(maxlen=FAILURE_WINDOW)

    for seed, method, task in iter_runs(methods, tasks, seeds, interleave=interleave):
        metrics, result = _run_once(
            method,
            task,
            agents,
            seed,
            reset_profiles=reset_profiles,
            network_latency=network_latency,
            network_drop=network_drop,
            transport_mode=transport_mode,
            env_file=env_file,
            transport_config=transport_config,
        )
        collected.append(metrics)
        if writer is not None:
            writer.write(metrics, result)
        if dump_tasks:
            dump_task_record(
                output_path,
                name,
                task=task,
                method_name=method.name,
                seed=seed,
                result=result,
                metrics=metrics,
                meta=meta,
            )

        # 健康检查：外部服务不可用时**提前止损**。两道闸，缺一不可：
        #
        # ① **连续失败** —— 抓"服务彻底挂了"（断网后一路 100% 失败）；
        # ② **滚动窗口失败率** —— 抓"断续失败"。
        #
        # ② 是踩坑补上的：断网期间失败是**散布**的，连续计数器始终够不到阈值，
        # 于是 315 条失败观测被一路记完、整轮数据报废。
        # **只认连续失败的健康检查，对断续故障是盲的。**
        failed = metrics.error_kind == FatalErrorKind.F3_EXECUTION
        consecutive_failures = consecutive_failures + 1 if failed else 0
        recent_failures.append(failed)

        if consecutive_failures >= CONSECUTIVE_FAILURE_LIMIT:
            raise RuntimeError(
                f"连续 {consecutive_failures} 次执行失败，疑似外部服务不可用，"
                f"已提前中止（已完成 {len(collected)} 次运行，本轮结果未落盘）"
            )
        recent_failed = sum(recent_failures)
        if len(recent_failures) == FAILURE_WINDOW and (
            recent_failed >= FAILURE_WINDOW_LIMIT
        ):
            raise RuntimeError(
                f"最近 {FAILURE_WINDOW} 次运行中有 {recent_failed} 次执行失败"
                f"（阈值 {FAILURE_WINDOW_LIMIT}），疑似外部服务持续不稳，"
                f"已提前中止（已完成 {len(collected)} 次运行，本轮结果未落盘）"
            )

    report = RunReport(
        name=name,
        seeds=list(seeds),
        task_count=len(tasks),
        methods=[method.name for method in methods],
        runs=len(collected),
        summary=summarize(collected),
        metrics=collected,
        calibration=profile_snapshot(agents),
        network={
            "latency_seconds": network_latency,
            "drop_probability": network_drop,
            # 结果文件必须自证「这份数据是怎么来的」：
            # loopback = 同进程环回，dsoftbus = 经设备侧桥。
            "transport": transport_mode,
        },
        experiment_meta=meta,
    )
    _save(report, output_path)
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
    transport_mode: str = "loopback",
    env_file: str | None = None,
    transport_config: str | Path | Mapping[str, object] | None = None,
) -> tuple[TaskMetrics, MethodResult]:
    """跑一个任务。"""
    for agent in agents:
        if reset_profiles:
            agent.profile.reset()
        agent.llm.reset_usage()  # AI 成本按任务独立核算

    # 传输不在这里写死：选择走 .transports.make_transports（默认 loopback，
    # 行为与改动前逐字节一致；跨设备实验才需要 dsoftbus）。
    transports = make_transports(
        agents,
        seed=seed,
        latency_seconds=network_latency,
        drop_probability=network_drop,
        mode=transport_mode,
        env_file=env_file,
        transport_config=transport_config,
    )
    for transport in transports.values():
        transport.start()

    try:
        started = time.perf_counter()
        result = method.run(task, agents, seed=seed, transports=transports)
        duration_ms = (time.perf_counter() - started) * 1000.0
    finally:
        for transport in transports.values():
            transport.stop()

    # 传输层不可达 → F5（必须阻断），其余执行失败 → F3（不阻断）。
    outcome = judge(
        task,
        result.answer_text,
        execution_error=result.error,
        unreachable=is_unreachable_error(result.error),
    )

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


def dump_task_record(
    directory: Path,
    name: str,
    *,
    task: TaskSpec,
    method_name: str,
    seed: int,
    result: MethodResult,
    metrics: TaskMetrics,
    meta: dict | None,
) -> Path:
    """把一个运行单元的原始痕迹落盘。

    主结果文件是「方法 × 任务」的汇总；答辩问「这个 token 数怎么来的」时需要的却是
    单次运行的输入 / 产出 / 计量。一个运行单元一个文件，不做目录树设计——能回溯就够。
    """
    safe = "_".join([task.task_id, method_name, "seed" + str(seed)])
    path = directory / (name + "_tasks") / (safe + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "task_id": task.task_id,
        "method": method_name,
        "seed": seed,
        "input": task.to_public_dict(),
        "expected": task.expected,
        "result": result.to_dict(),
        "messages": list(result.trace),
        "metrics": metrics.to_dict(),
        "build_id": (meta or {}).get("bridge_build_id"),
        "experiment_meta": dict(meta or {}),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _save(report: RunReport, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{report.name}.json"
    path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path
