"""离线确定性 LLM：让整条实验链路不依赖任何外部服务。

用途：

- 在没有 API key、网络不稳的环境下，验证**协议与实验框架本身**是否正确；
- 用 ``skill`` 参数模拟"不同能力的 Agent"，产生可复现的成功/失败分布；
- 固定 seed 后，同一 ``(seed, skill, prompt)`` 永远得到同一结果——
  这是方案要求的"实验可复现"的底线。

**重要边界**：mock 的数据**不能用于证明 OH-CoBid 的性能**。它只能证明
框架、指标与统计流程本身是对的。真实结论必须由真实模型产出。

真实模型接入时，只需另写一个 :class:`~ohcobid.llm.base.LLMClient` 子类，
协议层与实验层无需改动。
"""

from __future__ import annotations

import json
import random
from typing import Mapping

from .base import LLMClient, LLMUsage


def estimate_tokens(text: str) -> int:
    """粗略估算 token 数（离线环境无法使用真实 tokenizer）。

    仅用于让 AI Cost 指标的**流程**可跑通；正式实验必须改用真实 tokenizer
    或 API 返回的 usage。
    """
    return max(1, len(text) // 4)


def _extract_number(text: str) -> float | None:
    buffer: list[str] = []
    for char in text:
        if char.isdigit() or char == ".":
            buffer.append(char)
        elif char == "-" and not buffer:
            buffer.append(char)
        elif buffer:
            break
    if not buffer:
        return None
    try:
        return float("".join(buffer))
    except ValueError:
        return None


def corrupt_answer(text: str) -> str:
    """构造一个"看起来合理但是错"的答案，用于模拟能力不足的 Agent。

    按答案形态分别处理，保证**每种任务类型都会真的被判错**：

    - 数字：加一（注意纯数字如 ``42`` 本身也是合法 JSON，必须先处理）；
    - JSON 对象：把第一个字段改成明显错误的值；
    - JSON 数组：追加一个不存在的元素（对集合/顺序/背包类任务都会失败）；
    - 其他：返回一句无法解析的说明（触发 F1 Schema Error）。
    """
    try:
        parsed = json.loads(text)
    except ValueError:
        number = _extract_number(text)
        if number is None:
            return "无法确定。"
        shifted = int(number) + 1 if float(number).is_integer() else number + 1.0
        return str(shifted)

    if isinstance(parsed, bool):
        return "无法确定。"

    if isinstance(parsed, (int, float)):
        return str(parsed + 1)

    if isinstance(parsed, dict) and parsed:
        cloned = dict(parsed)
        first_key = next(iter(cloned))
        cloned[first_key] = "__wrong__"
        return json.dumps(cloned, ensure_ascii=False)

    if isinstance(parsed, list):
        return json.dumps([*parsed, "__wrong__"], ensure_ascii=False)

    return "无法确定。"


class ScriptedMockLLM(LLMClient):
    """按"提示词 -> 参考答案"脚本作答的离线模型。

    :param answers: prompt -> 参考答案文本
    :param skill: 答对概率，1.0 表示总是答对，0.0 表示总是答错
    :param seed: 随机源，配合 ``(seed, skill, prompt)`` 保证确定性
    :param fallback: 未在 ``answers`` 中登记的提示词所返回的内容
    """

    def __init__(
        self,
        model: str = "mock-scripted",
        answers: Mapping[str, str] | None = None,
        skill: float = 1.0,
        seed: int = 0,
        fallback: str = "无法确定。",
    ) -> None:
        super().__init__(model)
        if not 0.0 <= skill <= 1.0:
            raise ValueError("skill 必须位于 [0, 1]")
        self._answers = dict(answers or {})
        self.skill = skill
        self.seed = seed
        self.fallback = fallback

    @property
    def answer_count(self) -> int:
        """已登记的提示词数量（用于自检答案库覆盖是否完整）。"""
        return len(self._answers)

    def knows(self, prompt: str) -> bool:
        return self._lookup(prompt) is not None

    def _lookup(self, prompt: str) -> str | None:
        """查找提示词对应的答案。

        先精确匹配；不中时回退到"**以某个已登记提示词开头**"的匹配。
        后者服务于 Debate 这类协议：它会在原任务之后追加"其他 Agent 的答案 +
        修正要求"，新提示词仍以原任务开头，应当仍能取到该 Agent 自己的答案。
        取**最长**匹配，避免短提示词误命中。
        """
        if prompt in self._answers:
            return self._answers[prompt]
        candidates = [key for key in self._answers if prompt.startswith(key)]
        if not candidates:
            return None
        return self._answers[max(candidates, key=len)]

    def _invoke(self, prompt: str, system: str | None) -> tuple[str, LLMUsage]:
        truth = self._lookup(prompt)
        rng = random.Random(f"{self.seed}|{self.skill}|{prompt}")

        if truth is None:
            text = self.fallback
        elif rng.random() < self.skill:
            text = truth
        else:
            text = corrupt_answer(truth)

        usage = LLMUsage(
            input_tokens=estimate_tokens(prompt),
            output_tokens=estimate_tokens(text),
        )
        return text, usage
