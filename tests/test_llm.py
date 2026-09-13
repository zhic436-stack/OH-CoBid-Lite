"""LLM 层离线测试：确定性、计量、错误包装，以及与 validator 的闭环。

最关键的两条：

1. ``skill=1.0`` 时 mock 的答案必须**通过**所有任务的 validator；
2. ``skill=0.0`` 时 mock 的答案必须**被所有任务的 validator 拒绝**。

第 2 条同时校验了两件事：mock 的"错误"确实是错误，以及 validator 不会
把错误答案放过去。
"""

from __future__ import annotations

import pytest

from ohcobid.evaluation import build_answer_bank
from ohcobid.llm import LLMClient, LLMUsage, ScriptedMockLLM, corrupt_answer, estimate_tokens
from ohcobid.tasks import build_dataset, run_validator


def _bank():
    return build_answer_bank(build_dataset())


# --------------------------------------------------------------------- 基本行为
def test_mock_returns_scripted_answer():
    client = ScriptedMockLLM(answers={"计算 1 + 1 的结果。只需输出数字。": "2"}, skill=1.0)
    response = client.complete("计算 1 + 1 的结果。只需输出数字。")
    assert response.ok is True
    assert response.text == "2"
    assert response.usage.total_tokens > 0
    assert response.model == "mock-scripted"


def test_mock_is_deterministic_for_same_seed_and_prompt():
    first = ScriptedMockLLM(answers={"q": "42"}, skill=0.5, seed=7).complete("q").text
    second = ScriptedMockLLM(answers={"q": "42"}, skill=0.5, seed=7).complete("q").text
    assert first == second


def test_mock_seed_changes_failure_distribution():
    texts = {
        ScriptedMockLLM(answers={"q": "42"}, skill=0.5, seed=seed).complete("q").text
        for seed in range(30)
    }
    assert len(texts) > 1  # 不同 seed 会得到不同的答对/答错组合


def test_mock_unknown_prompt_uses_fallback():
    client = ScriptedMockLLM(answers={}, skill=1.0, fallback="无法确定。")
    assert client.complete("没有登记过的提示词").text == "无法确定。"


def test_mock_rejects_invalid_skill():
    with pytest.raises(ValueError):
        ScriptedMockLLM(skill=1.5)


# --------------------------------------------------------------------- 计量
def test_usage_accumulates_across_calls():
    client = ScriptedMockLLM(answers={"q": "42"}, skill=1.0)
    client.complete("q")
    client.complete("q")
    summary = client.usage_summary()
    assert summary["calls"] == 2
    assert summary["input_tokens"] > 0
    assert summary["output_tokens"] > 0
    assert summary["total_tokens"] == summary["input_tokens"] + summary["output_tokens"]
    assert summary["mean_latency_ms"] is not None


def test_reset_usage_clears_counters():
    client = ScriptedMockLLM(answers={"q": "42"}, skill=1.0)
    client.complete("q")
    client.reset_usage()
    assert client.call_count == 0
    assert client.usage_summary()["total_tokens"] == 0


def test_llm_errors_are_captured_not_raised():
    class BoomClient(LLMClient):
        def _invoke(self, prompt: str, system: str | None):
            raise RuntimeError("模拟 API 超时")

    client = BoomClient("boom-model")
    response = client.complete("任意提示词")

    assert response.ok is False
    assert "模拟 API 超时" in (response.error or "")
    assert response.text == ""
    # 失败的调用同样计入成本——真实 API 超时也可能已经产生计费
    assert client.call_count == 1
    assert response.usage == LLMUsage()


# --------------------------------------------------------------------- corrupt 语义
def test_corrupt_answer_shifts_numbers():
    assert corrupt_answer("42") == "43"


def test_corrupt_answer_is_different_from_truth():
    for truth in ("42", '{"x": 3, "y": 1}', "[1, 4]", "随便一段文字"):
        assert corrupt_answer(truth) != truth


def test_estimate_tokens_is_positive():
    assert estimate_tokens("") >= 1
    assert estimate_tokens("x" * 400) == 100


# --------------------------------------------------------------------- 与 validator 的闭环
def test_skill_one_answers_pass_every_validator():
    bank = _bank()
    for task in build_dataset():
        client = ScriptedMockLLM(answers=bank, skill=1.0, seed=1)
        text = client.complete(task.prompt).text
        outcome = run_validator(task.validator, text, task.expected, task.metadata)
        assert outcome.ok is True, f"{task.task_id} 的满分答案被拒绝: {outcome.reason}"


def test_skill_zero_answers_are_rejected_by_every_validator():
    bank = _bank()
    for task in build_dataset():
        client = ScriptedMockLLM(answers=bank, skill=0.0, seed=1)
        text = client.complete(task.prompt).text
        outcome = run_validator(task.validator, text, task.expected, task.metadata)
        assert outcome.ok is False, f"{task.task_id} 的错误答案未被拒绝: {text!r}"


def test_intermediate_skill_produces_both_outcomes():
    """中等能力应当产生成功与失败混合的分布，否则实验失去区分度。"""
    bank = _bank()
    outcomes = []
    for task in build_dataset():
        client = ScriptedMockLLM(answers=bank, skill=0.5, seed=2026)
        text = client.complete(task.prompt).text
        outcomes.append(
            run_validator(task.validator, text, task.expected, task.metadata).ok
        )
    assert any(outcomes) and not all(outcomes)
