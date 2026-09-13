"""Bid 走 LLM 的变体测试。

五条关键要求：

1. **模型只给原始维度**（capability / confidence / cost），
   **Bid 由系统按与分配器相同的公式合成**——这是"这个 bid 怎么来的"的可答性来源；
2. **可解析**：能读出 JSON，并容忍前后夹带的解释文字；
3. **范围安全**：越界数值被 clip，合成结果同样落到 `[0, 1]`；
4. **必须回退**：解析失败或调用失败都不能崩，要退回程序 Bid
   （一次格式错误不该毁掉整轮实验，对应 F1 Schema Error 的容错）；
5. **不该白花调用**：没有任务内容时不调模型。
"""

from __future__ import annotations

import pytest

from ohcobid.agents import Agent, BidWeights, LLMBidAgent
from ohcobid.llm import LLMClient, LLMUsage

#: 三个原始维度的合法输出样例
_THREE_DIMS = '{"capability": 0.4, "confidence": 0.3, "cost": 0.5}'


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


# ------------------------------------------------------------- 系统合成 Bid
def test_composes_bid_from_model_dimensions():
    """核心：模型给维度，**系统**按与分配器相同的公式算出 Bid。"""
    agent = _agent(_THREE_DIMS)
    bid = agent.propose_bid("t1", task_prompt="算 1+1")

    # 默认权重 alpha=1.0, beta=1.0, gamma=0.3
    assert bid.bid == pytest.approx(0.4 + 0.3 - 0.3 * 0.5)
    assert bid.confidence == pytest.approx(0.3)
    assert agent.parse_failures == 0
    assert bid.agent_id == "agent_A"


def test_reason_exposes_raw_dimensions():
    """可解释性：从 reason 能看出模型给的原始评估。"""
    agent = _agent(_THREE_DIMS)
    reason = agent.propose_bid("t1", task_prompt="算 1+1").reason
    assert "capability=0.40" in reason
    assert "confidence=0.30" in reason
    assert "cost=0.50" in reason


def test_respects_custom_weights():
    agent = _agent(
        '{"capability": 1.0, "confidence": 1.0, "cost": 1.0}',
        weights=BidWeights(alpha=1.0, beta=0.0, gamma=1.0),
    )
    assert agent.propose_bid("t1", task_prompt="算 1+1").bid == pytest.approx(0.0)


def test_clips_composed_bid_to_unit_interval():
    agent = _agent('{"capability": 0.95, "confidence": 0.95, "cost": 0.0}')
    assert agent.propose_bid("t1", task_prompt="算 1+1").bid == 1.0


# --------------------------------------------------------------------- 解析
def test_tolerates_surrounding_prose():
    agent = _agent('我的评估如下：{"capability": 0.5, "confidence": 0.5, "cost": 0.5} 以上。')
    assert agent.parse_failures == 0
    assert 0.0 <= agent.propose_bid("t1", task_prompt="算 1+1").bid <= 1.0


def test_clips_out_of_range_dimensions():
    agent = _agent('{"capability": 5, "confidence": -3, "cost": 99}')
    agent.propose_bid("t1", task_prompt="算 1+1")
    assert agent.parse_failures == 0  # 越界被 clip，不算解析失败


def test_missing_dimension_counts_as_parse_failure():
    agent = _agent('{"capability": 0.5, "confidence": 0.5}')  # 缺 cost
    agent.propose_bid("t1", seed=0, task_prompt="算 1+1")
    assert agent.parse_failures == 1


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
    client = ScriptedClient(_THREE_DIMS)
    agent = LLMBidAgent(agent_id="a", device_id="d", llm=client, capability=0.7)

    agent.propose_bid("t1", seed=0)  # 没有 task_prompt

    assert client.call_count == 0


def test_prompt_requests_the_three_dimensions():
    client = ScriptedClient(_THREE_DIMS)
    agent = LLMBidAgent(agent_id="a", device_id="device_X", llm=client, capability=0.7)

    agent.propose_bid("t1", task_prompt="算 22+89")

    prompt = client.prompts[0]
    assert "device_X" in prompt
    assert "算 22+89" in prompt
    # 提示词必须点名这三个维度，而不是直接要一个 bid
    for field_name in ("capability", "confidence", "cost"):
        assert field_name in prompt


def test_bid_costs_one_llm_call():
    """这正是要量出来的东西：Bid 走 LLM 时每个任务多一次调用。"""
    client = ScriptedClient(_THREE_DIMS)
    agent = LLMBidAgent(agent_id="a", device_id="d", llm=client, capability=0.7)

    agent.propose_bid("t1", task_prompt="算 1+1")

    assert client.call_count == 1
