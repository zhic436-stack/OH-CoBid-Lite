"""LLM 层：模型调用抽象、离线 mock 与真实模型接入。"""

from .base import LLMClient, LLMResponse, LLMUsage
from .env import get_setting, load_env_file
from .mock import ScriptedMockLLM, corrupt_answer, estimate_tokens
from .openai_compatible import OpenAICompatibleLLM, build_from_env

__all__ = [
    "LLMClient",
    "LLMResponse",
    "LLMUsage",
    "ScriptedMockLLM",
    "corrupt_answer",
    "estimate_tokens",
    "OpenAICompatibleLLM",
    "build_from_env",
    "get_setting",
    "load_env_file",
]
