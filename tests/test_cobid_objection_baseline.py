"""G4（G3 + VDR 闭环）的覆盖率补齐（qwen 评审要覆盖率数据）。

这个文件之前覆盖率是 **0%** —— 它是 G3+VDR 的主基线，却没被 tests/ 里任何用例碰到。
（不是没跑过：G4 真模型实验跑过，只是那些调用不在 pytest 里。）

用**假 inner** 注入 + **ScriptedMockLLM**，不需要真模型、不需要设备，
把四条分支都走到：

1. 没有异议 ⇒ 直接沿用 G3 决策，不多花调用；
2. `selected_agent is None` ⇒ 同上；
3. 有异议且修正不上 ⇒ 决策变成 lock_disputed；
4. 有异议且修正后复验通过 ⇒ 决策保持可锁。

外加 `_metric_line` 的两种形态（无 record / 有 record），以及它能被机器解析。
"""

from __future__ import annotations

import pytest

from ohcobid.agents import Agent
from ohcobid.baselines.base import BaseMethod, MethodResult
from ohcobid.baselines.cobid_objection import (
    G3_FULL,
    G4,
    REVISION_SUFFIX,
    CoBidObjectionMethod,
)
from ohcobid.llm import ScriptedMockLLM
from ohcobid.tasks.schemas import TaskSpec


class _FakeInner(BaseMethod):
    """假的 G3：直接返回预设结果，不跑真正的协商。"""

    name = G3_FULL

    def __init__(self, *, answer: str, statuses: dict[str, str],
                 decision: str = "lock", selected: str | None = "agent_A"):
        self._answer = answer
        self._statuses = statuses
        self._decision = decision
        self._selected = selected
        self.recross_result: dict[str, str] | None = None
        self.recross_calls = 0

    def run(self, task, agents, *, seed=0, transports=None) -> MethodResult:
        return MethodResult(
            method=self.name,
            task_id=task.task_id,
            answer_text=self._answer,
            selected_agent=self._selected,
            decision=self._decision,
            statuses=dict(self._statuses),
            trace=["fake-g3"],
            error=None,
        )

    def _cross_check_phase(self, task, agents, selected_id, answer_text, transports, trace):
        self.recross_calls += 1
        trace.append("recheck")
        if self.recross_result is not None:
            return dict(self.recross_result)
        return {"agent_B": "pass"}


def _agent(agent_id: str = "agent_A", answer: str = "41") -> Agent:
    client = ScriptedMockLLM(answers={"问题": answer}, skill=1.0)
    return Agent(agent_id=agent_id, device_id="device_" + agent_id, llm=client)


def _task(validator: str = "numeric_exact", expected: int = 41) -> TaskSpec:
    # prompt 里必须含「问题」：ScriptedMockLLM 的 answers 以它为键。
    return TaskSpec(
        task_id="math_001",
        category="math",
        prompt="问题：求答案，只输出数字。",
        expected=expected,
        validator=validator,
        metadata={},
    )


# ------------------------------------------------------------------ 无异议
def test_no_objection_reuses_g3_decision():
    inner = _FakeInner(answer="41", statuses={"agent_A": "pass", "agent_B": "pass"})
    out = CoBidObjectionMethod(inner=inner).run(_task(), [_agent()])
    assert out.method == G4
    assert out.decision == "lock"
    assert out.answer_text == "41"
    assert any("无异议" in t for t in out.trace)
    assert any(t.startswith("VDR detected=0") for t in out.trace)
    assert inner.recross_calls == 0, "无异议时不该有任何复验"


def test_no_selected_agent_reuses_g3_decision():
    inner = _FakeInner(answer="41", statuses={"agent_A": "pass"}, selected=None)
    out = CoBidObjectionMethod(inner=inner).run(_task(), [_agent()])
    assert out.decision == "lock"
    assert any("无异议" in t for t in out.trace)


# ------------------------------------------------------------------ 有异议
# 注意容易搞错的一件事：
#
# **异议不能来自提议者本人**。CoBidObjectionMethod 只看 base.statuses 里 != "pass"
# 的 agent，而 proposer 就是 base.selected_agent。让 agent_A 既当提议者又当异议者，
# 会变成自说自话。所以下面都是：selected=agent_A，异议来自 agent_B。
#
# 2026-10-28 修复：原先这里写着「修正失败后仍然可以锁 —— 这是当前行为，不是笔误，
# 要改它就会动 G4 的实验结论，所以只把行为钉住」。**那条理由经实测不成立：**
#   扫了 results/ 下 1926 个 json、69 条含 lock_allowed 的记录，
#   **没有任何一条**是被这个漏洞放行的。那些 case 恰好都还有第二条异议停在
#   VALIDATED，是靠运气挡住锁的。
# 所以 `blocks_lock` 修了进去，三条语义从「放弃可锁」改成「放弃仍然锁不上」。
# 复现：tests/test_vdr_lock_gate.py。


def test_objection_without_transport_archives_and_forbids_lock():
    """异议拿不到 transports ⇒ 修正不了 ⇒ 归档 ⇒ **仍然锁不上**。

    ⚠️ 2026-10-28 语义变更：这条以前叫 `..._and_allows_lock`，断言 `decision == "lock"`。
    那是在钉住一个缺陷：**「放弃」被当成了「解决」**。
    现在回归 `blocks_lock` 的正确语义 —— 成立过但没解决的异议继续挡住 Lock。
    """
    inner = _FakeInner(answer="40", statuses={"agent_A": "pass", "agent_B": "objection"})
    out = CoBidObjectionMethod(inner=inner).run(
        _task(),
        [_agent("agent_A", answer="40"), _agent("agent_B", answer="40")],
        transports=None,
    )
    assert out.decision == "lock_disputed", (
        f"异议成立过却没被解决，不得锁定；实际 {out.decision}"
    )
    assert any("VDR detected=1" in t for t in out.trace)
    assert any("unresolved=1" in t for t in out.trace), (
        "归档≠解决，锁定时仍有 1 条未解决"
    )


def test_objection_allows_lock_when_revision_validates():
    """异议 → 修正 → 复验通过 ⇒ 可锁，且采用修正后的答案。"""
    inner = _FakeInner(answer="40", statuses={"agent_A": "pass", "agent_B": "objection"})
    inner.recross_result = {"agent_B": "pass"}
    out = CoBidObjectionMethod(inner=inner).run(
        _task(),
        [_agent("agent_A", answer="41"), _agent("agent_B", answer="41")],
        transports={"agent_B": object()},
    )
    assert out.decision == "lock"
    assert out.answer_text == "41", "应当采用修正后的答案"
    assert inner.recross_calls >= 1
    assert any("再验证 -> 通过" in t for t in out.trace)


def test_revision_failing_recheck_forbids_lock():
    """修正后复验**仍不通过** ⇒ 异议被归档 ⇒ **仍然锁不上**。

    这一条原来是整组测试里最不理想的地方：**答案还是错的，但可以锁**。
    2026-10-28 修好了 —— 答案仍然是错的，所以仍然不许锁。这才是正确的。
    """
    inner = _FakeInner(answer="40", statuses={"agent_A": "pass", "agent_B": "objection"})
    inner.recross_result = {"agent_B": "objection"}
    out = CoBidObjectionMethod(inner=inner).run(
        _task(),
        [_agent("agent_A", answer="40"), _agent("agent_B", answer="40")],
        transports={"agent_B": object()},
    )
    assert any("再验证 -> 不通过" in t for t in out.trace)
    assert out.decision == "lock_disputed", (
        "复验不通过 ⇒ 异议未解决 ⇒ 不得锁定。"
        "旧语义（归档即放行）已被 blocks_lock 取代，见 tests/test_vdr_lock_gate.py"
    )


# ------------------------------------------------------------------ 工具函数
def test_metric_line_without_record():
    line = CoBidObjectionMethod._metric_line(None)
    assert line.startswith("VDR detected=0 resolved=0")
    assert "rate=n/a" in line


def test_metric_line_is_machine_parsable():
    """有 record 时那一行必须能被 'k=v' 解析出来 —— 聚合脚本依赖它。"""
    inner = _FakeInner(answer="40", statuses={"agent_A": "pass", "agent_B": "objection"})
    out = CoBidObjectionMethod(inner=inner).run(
        _task(), [_agent("agent_A", answer="40"), _agent("agent_B", answer="40")]
    )
    line = next(t for t in out.trace if t.startswith("VDR detected="))
    kv = dict(part.split("=", 1) for part in line.split()[1:])
    assert set(kv) >= {"detected", "resolved", "unresolved", "disputed",
                       "rounds", "attempts", "rate"}
    assert kv["detected"] == "1"


def test_revision_suffix_mentions_the_claim():
    text = REVISION_SUFFIX.format(claim="答案应为 41")
    assert "答案应为 41" in text
    assert "只输出最终答案" in text


def test_constants():
    assert G4 == "G4_objection_loop"
    assert G3_FULL == "G3_ohcobid_full"
