"""OpenAI 兼容协议的 LLM 客户端（DeepSeek 使用同一套接口）。

三条设计取舍：

1. **不引入第三方 SDK**，只用标准库 ``urllib`` 发请求。依赖越少，越容易在设备侧复现，
   也避免 SDK 大版本变更把实验记录变得不可复现。
2. **API key 只从环境变量 / ``.env`` 读取，绝不硬编码**，也绝不写进日志或 trace——
   ``.env`` 已被 ``.gitignore`` 忽略，而本模块只持有值本身。
3. **失败统一包装**：超时、限流、网络中断都会变成 ``LLMResponse.error``（由基类捕获），
   上层按 F3 Execution Error 记账。一次网络抖动不该毁掉整轮批量实验。

``temperature`` 默认 0.0：方案要求 W3 冻结模型参数，确定性优先。
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .base import LLMClient, LLMUsage
from .env import get_setting

__all__ = ["OpenAICompatibleLLM", "build_from_env", "list_models", "resolve_api_key"]

DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"
#: 凭据的环境变量名，按顺序取第一个可用的。通用名优先、官方名作为兼容回退——
#: 这样在官方 API 与中转站之间切换只需要改 ``.env``，不必动代码。
API_KEY_SETTINGS = ("OHCOBID_LLM_API_KEY", "DEEPSEEK_API_KEY")

#: 进程级请求节流：保证**任意两次请求**之间至少间隔这么多秒（0 表示不限速）。
#:
#: 为什么必须做成进程级、而不能只靠单次调用内的退避：
#: G1 每个任务要连发 3 次调用，而**每个 Agent 是不同的客户端实例**——
#: 各自退避挡不住"三个 Agent 的请求几乎同时到达"。
#: 实测：只加退避后仍有 12/68 ≈ 17.6% 的 429；那是限流打出来的假象，
#: 会把 G1 的成功率系统性压低。**预防（节流）比事后补救（退避）有效。**
_RATE_LOCK = threading.Lock()
_LAST_REQUEST_AT = 0.0


def _throttle(min_interval: float) -> None:
    """全进程共享的请求节流。"""
    global _LAST_REQUEST_AT
    if min_interval <= 0.0:
        return
    with _RATE_LOCK:
        now = time.perf_counter()
        elapsed = now - _LAST_REQUEST_AT
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
            now = time.perf_counter()
        _LAST_REQUEST_AT = now


class OpenAICompatibleLLM(LLMClient):
    """通过 ``/chat/completions`` 调用远程模型。"""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        max_attempts: int = 4,
        retry_backoff: float = 1.0,
        rate_limit_backoff: float = 6.0,
        min_request_interval: float = 1.0,
    ) -> None:
        super().__init__(model)
        if not api_key:
            raise ValueError("api_key 不能为空")
        self._api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_attempts = max(1, max_attempts)
        self.retry_backoff = retry_backoff
        self.rate_limit_backoff = rate_limit_backoff
        self.min_request_interval = min_request_interval

    # ------------------------------------------------------------------ 内部
    def _build_payload(self, prompt: str, system: str | None) -> bytes:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        if self.max_tokens is not None:
            payload["max_tokens"] = self.max_tokens
        return json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def _invoke(self, prompt: str, system: str | None) -> tuple[str, LLMUsage]:
        url = f"{self.base_url}/chat/completions"
        body = self._build_payload(prompt, system)
        last_error: Exception | None = None

        # 请求前先节流：把突发压平，从源头避免把服务端限流打出来。
        # 注意节流几乎不额外增加总时长——单次调用本身就要 2~5 秒，
        # 而重试（429 后等 6 秒起）才是真正的耗时来源。
        _throttle(self.min_request_interval)

        for attempt in range(self.max_attempts):
            request = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self._api_key}",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    parsed = json.loads(response.read().decode("utf-8"))
                return self._extract(parsed)
            except Exception as exc:  # noqa: BLE001 - 网络/协议错误统一重试
                # 只保留异常文本并截断：避免把请求头（含 Authorization）带进错误信息
                last_error = exc
                if attempt + 1 < self.max_attempts:
                    # 退避策略：指数增长；**遇到 429 再额外拉长**。
                    #
                    # 教训：G1 每个任务要连发 3 次调用（3 个 Agent 依次作答），
                    # 用固定的 1 秒间隔硬撞会被限流——实测 40 次失败全部是 429，
                    # 且 40/40 集中在 G1 身上，把它的成功率系统性压低。
                    # 那是限流造成的假象，不是方法本身的差异，必须消除。
                    wait = self.retry_backoff * (2**attempt)
                    if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
                        wait = max(wait, self.rate_limit_backoff)
                    time.sleep(wait)

        raise RuntimeError(f"调用真实模型失败（已尝试 {self.max_attempts} 次）: {last_error}")

    @staticmethod
    def _extract(parsed: dict) -> tuple[str, LLMUsage]:
        try:
            text = parsed["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"响应缺少 choices[0].message.content: {str(parsed)[:200]}") from exc

        usage = parsed.get("usage") or {}
        return str(text), LLMUsage(
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
        )


def resolve_api_key(env_file: str | Path = ".env") -> str | None:
    """按 :data:`API_KEY_SETTINGS` 的顺序取第一个可用凭据。"""
    for name in API_KEY_SETTINGS:
        value = get_setting(name, env_file=env_file)
        if value:
            return value
    return None


def build_from_env(
    *,
    env_file: str | Path = ".env",
    model: str | None = None,
    **kwargs,
) -> OpenAICompatibleLLM | None:
    """按环境配置构建客户端；**没有配置 key 时返回 ``None``**。

    返回 ``None`` 而不是抛异常，是为了让调用方能干净地退回离线 mock：
    没有凭据时实验仍然必须能跑。
    """
    # 若给了 model，先看能不能按前缀分派到「某家厂商的专用 key」。
    # 这条路径只在使用中转站 + 多厂商模型时生效；不开时行为与原来完全一致。
    per_model = _dispatch_per_model(model, env_file) if model else None
    if per_model:
        api_key, base_url = per_model
    else:
        api_key = resolve_api_key(env_file)
        if not api_key:
            return None
        base_url = get_setting(
            "OHCOBID_LLM_BASE_URL", default=DEFAULT_BASE_URL, env_file=env_file
        )

    return OpenAICompatibleLLM(
        api_key=api_key,
        model=model or get_setting("OHCOBID_LLM_MODEL", default=DEFAULT_MODEL, env_file=env_file),
        base_url=base_url,
        **kwargs,
    )


#: 模型名前缀 -> (key 的环境变量名, base_url 的环境变量名)
_PER_MODEL_ROUTES: tuple[tuple[str, str, str], ...] = (
    # 只放中转站上确实存在的模型前缀。
    # deepseek-chat 走官方直连（历史实验全用它），不能因前缀被劫持到中转站。
    ("glm-", "OHCOBID_KEY_GLM", "OHCOBID_RELAY_BASE_URL"),
    ("gpt-", "OHCOBID_KEY_CODEX", "OHCOBID_RELAY_BASE_URL"),
)


def _dispatch_per_model(model: str, env_file: str | Path) -> tuple[str, str] | None:
    """按模型前缀找专用凭据；找不到返回 None（回落到默认 key）。

    这样同一个实验里可以让 agent_A 走 deepseek、agent_B 走 GLM、agent_C 走 GPT，
    而不用改任何实验代码——只改 ``--agent-models`` 参数。
    """
    lowered = model.lower()
    for prefix, key_env, url_env in _PER_MODEL_ROUTES:
        if lowered.startswith(prefix):
            key = get_setting(key_env, default="", env_file=env_file)
            if not key:
                return None
            url = get_setting(url_env, default="", env_file=env_file) or get_setting(
                "OHCOBID_LLM_BASE_URL", default=DEFAULT_BASE_URL, env_file=env_file
            )
            return key, url
    return None


def list_models(
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    env_file: str | Path = ".env",
    timeout: float = 30.0,
) -> list[str]:
    """列出服务端可用模型（``GET /models``）。

    中转站聚合了多家厂商的模型，**必须先知道有哪些模型名可用**，
    否则"给不同 Agent 配不同模型"就无从谈起。
    """
    key = api_key or resolve_api_key(env_file)
    if not key:
        raise ValueError("没有可用凭据，无法列模型")
    endpoint = (
        base_url
        or get_setting("OHCOBID_LLM_BASE_URL", default=DEFAULT_BASE_URL, env_file=env_file)
    ).rstrip("/")

    request = urllib.request.Request(
        f"{endpoint}/models",
        headers={"Authorization": f"Bearer {key}"},
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        parsed = json.loads(response.read().decode("utf-8"))

    entries = parsed.get("data") if isinstance(parsed, dict) else None
    if not isinstance(entries, list):
        raise RuntimeError(f"响应结构不是预期的模型列表: {str(parsed)[:200]}")
    return sorted(str(item["id"]) for item in entries if isinstance(item, dict) and item.get("id"))
