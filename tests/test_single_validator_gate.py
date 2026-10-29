"""`G0_single_gate`：**一个 Agent + 同一道校验器 + 同一道门**。

## 这条基线要证什么

外部评审 P1：「接入不读取标准答案的在线校验器，**增加 Single＋Validator＋Gate 基线**」。

它把「多 Agent」整个拿掉，只留「门」，于是能回答一个关键问题：

> G3 比 G0 安全，是**协商**带来的，还是**那道门**带来的？

如果 `G0_single_gate` 的「错误执行率」与 G3 一样低、而 LLM 调用只有 1 次 ——
**那安全性来自门**。这对本项目不利，但必须说，因为核心主张本来就是
「有未解决的有效异议就锁不上」，**不是「三个 Agent 更聪明」**。

## 这个测试钉住三件事

1. 答对 ⇒ `lock`；答错 ⇒ `lock_disputed`（**门真的在拦**）；
2. 只用**一个** Agent（不偷偷调别人）；
3. 它出现在正式对照里（`main_methods()`），不是只写在文档里的概念。
"""

from __future__ import annotations

import pytest

from ohcobid.agents import Agent
from ohcobid.baselines import (
    SingleValidatorGateMethod,
    main_methods,
    single_validator_gate_baselines,
)
from ohcobid.evaluation import build_answer_bank
from ohcobid.llm import ScriptedMockLLM
from ohcobid.tasks import build_dataset

TASKS = build_dataset()
BANK = build_answer_bank(TASKS)


def make_agent(agent_id: str = "agent_A", *, skill: float = 1.0) -> Agent:
    return Agent(
        agent_id=agent_id,
        device_id=f"device_{agent_id}",
        llm=ScriptedMockLLM(answers=BANK, skill=skill, seed=1),
        capability=0.9,
    )


def _run(skill: float):
    task = TASKS[0]
    return SingleValidatorGateMethod().run(task, [make_agent(skill=skill)], seed=0)


def test_not_in_main_methods_until_it_has_data() -> None:
    """**故意不在 `main_methods()` 里。**

    外部评审 2026-10-30：它实现得对，但 **900 次主实验没有它的数据**。
    挂进 `main_methods()` 等于暗示「门就够了」有数据支撑 —— 那是暗示，不是证据。
    **撤出，等重跑后再挂。**
    """
    names = [m.name for m in main_methods()]
    assert "G0_single_gate" not in names, (
        f"它不该在 main_methods 里（会暗示有数据），实际 {names}"
    )


def test_reachable_explicitly() -> None:
    """但**必须能显式取到** —— 它是实现好、等重跑的，不是删掉。"""
    names = [m.name for m in single_validator_gate_baselines()]
    assert names == ["G0_single_gate"], f"显式取不到，实际 {names}"


def test_correct_answer_locks() -> None:
    """答对 ⇒ 门开（`lock`）。"""
    result = _run(skill=1.0)
    assert result.decision == "lock", f"答对不该被拦，实际 {result.decision}"


def test_wrong_answer_is_blocked_by_the_gate() -> None:
    """答错 ⇒ 门关（`lock_disputed`）。**这就是「门」的全部价值。**"""
    task = TASKS[0]
    bad_agent = Agent(
        agent_id="agent_A",
        device_id="device_agent_A",
        llm=ScriptedMockLLM(answers={"__none__": "这显然不是一个合格答案"}, skill=1.0, seed=1),
        capability=0.9,
    )
    result = SingleValidatorGateMethod().run(task, [bad_agent], seed=0)
    assert result.decision == "lock_disputed", (
        f"答错必须被门拦住，实际 {result.decision}"
    )
    assert "validator" in result.statuses
    assert "门控决策" in " ".join(result.trace)


def test_uses_exactly_one_agent() -> None:
    """**只调第一个 Agent** —— 这条基线不能偷偷用别人。"""
    agents = [make_agent(n) for n in ("agent_A", "agent_B", "agent_C")]
    result = SingleValidatorGateMethod().run(TASKS[0], agents, seed=0)
    assert result.selected_agent == "agent_A", (
        f"应只用 agent_A，实际 {result.selected_agent}"
    )


def test_requires_at_least_one_agent() -> None:
    with pytest.raises(ValueError):
        SingleValidatorGateMethod().run(TASKS[0], [], seed=0)
