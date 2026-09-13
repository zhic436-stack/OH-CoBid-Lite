"""``local_context`` 注入测试。

背景（WORKLOG 第 14 次会话）：早期实现定义了 ``local_context`` 却从未使用，
导致所有 Agent 用**同一个模型 + 同一段提示词**，在 ``temperature=0`` 下答案完全相同——
"多 Agent 协作"在真实模型下是空的。这个文件把"上下文必须真的进入提示词"固定下来。
"""

from __future__ import annotations

from ohcobid.agents import Agent
from ohcobid.llm import ScriptedMockLLM


def _agent(**kwargs) -> Agent:
    params = {
        "agent_id": "agent_A",
        "device_id": "device_agent_A",
        "llm": ScriptedMockLLM(answers={}, skill=1.0),
    }
    params.update(kwargs)
    return Agent(**params)


def test_build_prompt_includes_device_and_context():
    agent = _agent(local_context={"设备角色": "存储节点", "缓存": "3 条历史记录"})
    prompt = agent.build_prompt("计算 22 + 89")

    assert "device_agent_A" in prompt
    assert "存储节点" in prompt
    assert "3 条历史记录" in prompt


def test_task_text_stays_at_the_end_of_the_prompt():
    """任务原文必须留在最后——它是生成时最靠近的信息，不能被上下文淹没。"""
    agent = _agent(local_context={"设备角色": "存储节点"})
    prompt = agent.build_prompt("计算 22 + 89")
    assert prompt.endswith("计算 22 + 89")


def test_prompt_is_unchanged_without_context():
    agent = _agent()
    assert agent.build_prompt("计算 22 + 89") == "计算 22 + 89"


def test_context_injection_can_be_disabled():
    agent = _agent(local_context={"设备角色": "存储节点"}, use_local_context=False)
    assert agent.build_prompt("计算 22 + 89") == "计算 22 + 89"


def test_different_agents_produce_different_prompts():
    """同质化的根因就是这个：上下文不同，提示词才不同。"""
    first = _agent(agent_id="agent_A", device_id="d_a", local_context={"设备角色": "高算力节点"})
    second = _agent(agent_id="agent_B", device_id="d_b", local_context={"设备角色": "低功耗节点"})
    assert first.build_prompt("同一道题") != second.build_prompt("同一道题")


def test_answer_uses_the_context_augmented_prompt():
    agent = _agent(local_context={"设备角色": "存储节点"})
    agent.answer("计算 22 + 89")
    # ScriptedMockLLM 未登记任何提示词，会走 fallback；这里只关心调用确实发生了
    assert agent.llm.call_count == 1
