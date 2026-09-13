"""运行日志：把每个任务的执行痕迹写成人类可读文本 + 结构化 JSONL。

对应方案第二十五节。人类可读版本刻意做成比赛 Demo 现场可以直接滚动展示的形态：
竞价、分配、校验、锁定、tokens、消息数、耗时逐行打出。

JSONL 版本供后续统计与复现使用——**日志里同时保留 trace 与指标**，
这样任何一个结论都能回放到具体某个任务的某一轮。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..baselines.base import MethodResult
from .metrics import TaskMetrics


def format_trace(metrics: TaskMetrics, result: MethodResult) -> str:
    """渲染单个任务的可读日志。"""
    verdict = "正确" if metrics.correct else "错误"
    if metrics.error_kind:
        verdict = f"{verdict}（{metrics.error_kind}）"

    lines = [f"Task {metrics.task_id}  [{metrics.method}]  seed={metrics.seed}"]
    lines.extend(f"  {line}" for line in result.trace)
    lines.append(f"  判定: {verdict}")
    if metrics.quality_reason:
        lines.append(f"  说明: {metrics.quality_reason}")
    lines.append(
        f"  LLM: {metrics.llm_calls} 次调用, {metrics.total_tokens} tokens"
        f"（输入 {metrics.input_tokens} / 输出 {metrics.output_tokens}）"
    )
    lines.append(
        f"  通信: 发出 {metrics.messages_sent} 条 / {metrics.bytes_sent} 字节,"
        f" 重试 {metrics.retries}, 失败 {metrics.transport_failures}"
    )
    lines.append(f"  耗时: {metrics.duration_ms:.1f} ms")
    return chr(10).join(lines)


class TraceWriter:
    """同时输出可读日志与 JSONL 记录。"""

    def __init__(self, directory: str | Path, *, name: str = "experiment") -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.log_path = self.directory / f"{name}.log"
        self.jsonl_path = self.directory / f"{name}.jsonl"
        # 每次实验重开文件，避免与历史运行混在一起
        self.log_path.write_text("", encoding="utf-8")
        self.jsonl_path.write_text("", encoding="utf-8")

    def write(self, metrics: TaskMetrics, result: MethodResult) -> None:
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(format_trace(metrics, result))
            handle.write(chr(10) * 2)

        record = {"metrics": metrics.to_dict(), "trace": list(result.trace)}
        with self.jsonl_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + chr(10))
