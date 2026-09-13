"""Bid 走 LLM 的变体测试。

四条关键要求：

1. **可解析**：模型给出的 JSON 能被正确读出，并容忍前后夹带的解释文字；
2. **范围安全**：越界数值被 clip 到 [0, 1]，而不是让非法 Bid 流进分配器；
3. **必须回退**：解析失败或调用失败都不能崩，要退回程序 Bid——
   一次格式错误不该毁掉整轮实验（对应 F1 Schema Error 的容错）；
4. **不该白花调用**：没有任务内容时不调模型（那个自评没有依据）。
"""

from __future__ import annotations

import pytest

from ohcobid.agents import Agent, LLMBidAgent
from ohcobid.llm import LLMClient, LLMUsage


class ScriptedClient(LLMClient):
    """返回预设文本的假客户端，便于精确控制解析路径。"""

    def __init__(self, text: str, *, error: str | None = None) -> None:
        super().__init__("scripted")
        self._text = text
        self._error = error
        self.prompts: list[str] = []

    def _invoke(self, prompt: str, system: str | None):
        self.prompts.append(prompt)
        if self._error:
            raise RuntimeError(self._error)
        return self._text, LLMUsage(input_tokens=5, output_tokens=5)


def _agent(text: str, **kwargs) -> LLMBidAgent:
    return LLMBidAgent(
        agent_id="agent_A",
        device_id="device_agent_A",
        llm=ScriptedClient(text),
        capability=0.8,
        **kwargs,
    )


# --------------------------------------------------------------------- 解析
def test_parses_model_supplied_bid():
    agent = _agent('{"bid": 0.42, "confidence": 0.37}')
    bid = agent.propose_bid("t1", task_prompt="算 1+1")
    assert bid.bid == pytest.approx(0.42)
    assert bid.confidence == pytest.approx(0.37)
    assert agent.parse_failures == 0
    assert bid.agent_id == "agent_A"


def test_tolerates_surrounding_prose():
    agent = _agent('我的评估如下：{"bid": 0.5, "confidence": 0.5} 以上。')
    assert agent.propose_bid("t1", task_prompt="算 1+1").bid == pytest.approx(0.5)


def test_clips_out_of_range_values():
    agent = _agent('{"bid": 5, "confidence": -3}')
    bid = agent.propose_bid("t1", task_prompt="算 1+1")
    assert bid.bid == 1.0
    assert bid.confidence == 0.0


# --------------------------------------------------------------------- 回退
def test_falls_back_and_counts_on_unparsable_output():
    agent = _agent("我无法评估这个问题。")
    expected = Agent.propose_bid(agent, "t1", seed=0)  # 程序 Bid 作为参照

    bid = agent.propose_bid("t1", seed=0, task_prompt="算 1+1")

    assert bid.bid == pytest.approx(expected.bid)
    assert agent.parse_failures == 1


def test_falls_back_when_model_call_fails():
    agent = LLMBidAgent(
        agent_id="agent_A",
        device_id="device_agent_A",
        llm=ScriptedClient("", error="boom"),
        capability=0.6,
    )
    bid = agent.propose_bid("t1", seed=0, task_prompt="算 1+1")
    assert 0.0 <= bid.bid <= 1.0
    # 调用失败不算"解析失败"——两者要能分开归因
    assert agent.parse_failures == 0


def test_raises_when_fallback_disabled():
    agent = _agent("坏输出", fallback_on_parse_error=False)
    with pytest.raises(ValueError):
        agent.propose_bid("t1", task_prompt="算 1+1")


# --------------------------------------------------------------------- 调用纪律
def test_skips_model_when_no_task_prompt():
    client = ScriptedClient('{"bid": 0.9, "confidence": 0.9}')
    agent = LLMBidAgent(agent_id="a", device_id="d", llm=client, capability=0.7)

    agent.propose_bid("t1", seed=0)  # 没有 task_prompt

    assert client.call_count == 0


def test_prompt_contains_device_and_task():
    client = ScriptedClient('{"bid": 0.5, "confidence": 0.5}')
    agent = LLMBidAgent(agent_id="a", device_id="device_X", llm=client, capability=0.7)

    agent.propose_bid("t1", task_prompt="算 22+89")

    assert "device_X" in client.prompts[0]
    assert "算 22+89" in client.prompts[0]


def test_bid_costs_one_llm_call():
    """这正是要量出来的东西：Bid 走 LLM 时每个任务多一次调用。"""
    client = ScriptedClient('{"bid": 0.5, "confidence": 0.5}')
    agent = LLMBidAgent(agent_id="a", device_id="d", llm=client, capability=0.7)

    agent.propose_bid("t1", task_prompt="算 1+1")

    assert client.call_count == 1
