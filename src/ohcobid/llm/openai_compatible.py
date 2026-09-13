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
import time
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
        max_attempts: int = 2,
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
                    time.sleep(1.0)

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
    api_key = resolve_api_key(env_file)
    if not api_key:
        return None

    return OpenAICompatibleLLM(
        api_key=api_key,
        model=model or get_setting("OHCOBID_LLM_MODEL", default=DEFAULT_MODEL, env_file=env_file),
        base_url=get_setting(
            "OHCOBID_LLM_BASE_URL", default=DEFAULT_BASE_URL, env_file=env_file
        ),
        **kwargs,
    )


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
