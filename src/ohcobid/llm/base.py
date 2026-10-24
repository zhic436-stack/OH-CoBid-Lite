"""LLM 接口抽象：把"模型调用"与"协作协议"解耦。

三条硬性要求：

1. 协议层与实验层**只依赖** :class:`LLMClient` 接口，换模型不改上层代码；
2. 每次调用都被计量（调用次数、输入/输出 token、延迟）——直接支撑方案的
   **AI Cost** 指标；
3. 调用失败被捕获并记录到 ``LLMResponse.error``（对应 F3 Execution Error），
   **不抛异常、不中断实验**，否则一次 API 超时就会毁掉一整轮批量运行。
"""

from __future__ import annotations

import abc
import hashlib
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMUsage:
    """一次调用的 token 消耗。"""

    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def to_dict(self) -> dict:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class LLMResponse:
    """一次调用的结果。"""

    text: str
    usage: LLMUsage
    model: str
    latency_ms: float
    error: str | None = None
    #: 本次请求的 (system + prompt) 的 sha256 前 16 位。
    #: 用途：缓存命中率分析的观测点——相同前缀的调用应有相同前缀哈希。
    #: 默认空串，保持向后兼容（老格式的结果文件解析不受影响）。
    prompt_sha256: str = ""

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "usage": self.usage.to_dict(),
            "model": self.model,
            "latency_ms": self.latency_ms,
            "error": self.error,
            "prompt_sha256": self.prompt_sha256,
        }


class LLMClient(abc.ABC):
    """LLM 客户端基类。

    子类只需实现 :meth:`_invoke`；计量、异常包装、延迟统计由基类统一处理。
    """

    def __init__(self, model: str) -> None:
        self.model = model
        self._calls = 0
        self._input_tokens = 0
        self._output_tokens = 0
        self._latencies_ms: list[float] = []

    @abc.abstractmethod
    def _invoke(self, prompt: str, system: str | None) -> tuple[str, LLMUsage]:
        """真正调用模型，返回 (文本, token 用量)。"""

    def complete(self, prompt: str, *, system: str | None = None) -> LLMResponse:
        """调用模型；失败被包装为带 ``error`` 的响应。"""
        started = time.perf_counter()
        try:
            text, usage = self._invoke(prompt, system)
            error: str | None = None
        except Exception as exc:  # noqa: BLE001 - 外部依赖失败不应中断实验
            text, usage, error = "", LLMUsage(), str(exc)

        latency_ms = (time.perf_counter() - started) * 1000.0
        self._calls += 1
        self._input_tokens += usage.input_tokens
        self._output_tokens += usage.output_tokens
        self._latencies_ms.append(latency_ms)
        return LLMResponse(
            text=text,
            usage=usage,
            model=self.model,
            latency_ms=latency_ms,
            error=error,
            prompt_sha256=_prompt_sha16(system, prompt),
        )

    @property
    def call_count(self) -> int:
        return self._calls

    def usage_summary(self) -> dict:
        mean_latency = (
            sum(self._latencies_ms) / len(self._latencies_ms) if self._latencies_ms else None
        )
        return {
            "model": self.model,
            "calls": self._calls,
            "input_tokens": self._input_tokens,
            "output_tokens": self._output_tokens,
            "total_tokens": self._input_tokens + self._output_tokens,
            "mean_latency_ms": mean_latency,
        }

    def reset_usage(self) -> None:
        """清空计量（每个任务独立核算 AI 成本）。"""
        self._calls = 0
        self._input_tokens = 0
        self._output_tokens = 0
        self._latencies_ms = []


def _prompt_sha16(system: str | None, prompt: str) -> str:
    """(system + prompt) 的 sha256 前 16 位——缓存命中率分析的观测键。

    相同前缀的调用得到可比对的哈希；分析期可据此判断「同一条 prompt 的
    重复调用」是否落在供应商缓存的 TTL 与作用域内。
    空 prompt 且空 system 时返回空串（不伪造一个哈希）。
    """
    if not prompt and not system:
        return ""
    h = hashlib.sha256()
    if system:
        h.update(system.encode("utf-8"))
        h.update(b"\x00")
    h.update((prompt or "").encode("utf-8"))
    return h.hexdigest()[:16]
