"""G4_objection_loop：在 G3 的完整管线之上加一层 VDR 闭环。

单变量原则（本实验存在的全部意义）
----------------------------------
G4 与 G3 的差别**只有一处**：当交叉校验报出有效异议时，G4 会让**被选中者
按异议重答一次**，并把修正结果交回 checkers 再验证一次；然后才决定是否允许 Lock。
其余环节（竞价 / 校准 / 分配 / 作答 / 一次交叉校验 / 传输层 / 指标采集）**逐字复用 G3**。

所以本类是**组合**而不是复制：`inner` 就是 :class:`CoBidMethod`（G3），
只有「异议闭环」这一段是新代码。`tests/test_vdr_isolation.py` 保证 G3 那一侧没被动过。

口径说明（必须一起引用，否则会误读指标）
----------------------------------------
* G3 的 `lock_disputed` = 「有异议，但照样锁定」；
  G4 的 `lock_disputed` = 「VDR 判定**不允许锁定**（存在未解决的有效异议）」。
  **同名不同义，G4 这边更严格**。因此跨臂比较 `lock_disputed` 占比时，
  下降的一部分来自语义收紧，不全是"问题变少了"——报告里必须写明这一点。
* Resolution 策略固定为「原 Agent 修正」（第一版只做这一个变量）；
  「换次优 Agent 接管」留作后续消融，不在本臂里出现。
* reliability 恒为 1.0（守 task-isolated 口径），跨任务可靠性属 G4_reliability，不在本臂。
"""

from __future__ import annotations

from functools import partial
from typing import Mapping, Sequence

from ..agents.agent import Agent
from ..protocol import vdr
from ..protocol.cross_check import evaluate_answer
from ..tasks.schemas import TaskSpec
from ..tasks.validators import run_validator
from ..transport.base import Transport
from .base import BaseMethod, MethodResult
from .cobid import CoBidMethod

__all__ = ["G4", "CoBidObjectionMethod"]

G4 = "G4_objection_loop"
G3_FULL = "G3_ohcobid_full"

#: 修正提示词模板。**只加一段异议说明**，不改任务本身。
REVISION_SUFFIX = (
    "\n\n【上一轮被指出的问题】{claim}\n"
    "请针对该问题修正后重新作答，只输出最终答案。"
)


class CoBidObjectionMethod(BaseMethod):
    """G4：G3 + VDR 闭环（异议 → 原 Agent 修正 → 再验证 → 决定是否允许 Lock）。"""

    name = G4

    def __init__(
        self,
        *,
        name: str = G4,
        inner: BaseMethod | None = None,
        threshold: float = vdr.BLOCKING_THRESHOLD,
        max_rounds: int = vdr.MAX_ROUNDS,
        resolution_budget: int = vdr.RESOLUTION_BUDGET,
    ) -> None:
        self.name = name
        #: 复用的 G3 实例。默认用与冻结主实验相同的构造参数。
        self.inner = inner if inner is not None else CoBidMethod(name=G3_FULL)
        self.threshold = threshold
        self.max_rounds = max_rounds
        self.resolution_budget = resolution_budget

    # ------------------------------------------------------------------ 主流程
    def run(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        *,
        seed: int = 0,
        transports: Mapping[str, Transport] | None = None,
    ) -> MethodResult:
        base = self.inner.run(task, agents, seed=seed, transports=transports)
        trace = list(base.trace)

        # 必须与 G3 的 _cross_check_phase 用**同一个** validator 包装：
        # 少传 metadata 会让 run_validator 判不出来，结论从 objection 退化成 disputed，
        # 异议根本进不了闭环（本轮实测踩到：run 之间 detected 全为 0）。
        validate = partial(
            run_validator, task.validator, expected=task.expected, metadata=task.metadata
        )
        objecting = [cid for cid, status in base.statuses.items() if status != "pass"]

        # 没有异议 → 与 G3 完全同路，不多花一次调用、不改决策。
        if not objecting or base.selected_agent is None:
            trace.append("VDR 无异议，直接沿用 G3 决策")
            trace.append(self._metric_line(None))
            return self._result(base, base.answer_text, base.decision, trace)

        record = vdr.run_vdr(
            task_id=task.task_id,
            proposer=base.selected_agent,
            original_answer=base.answer_text,
            checkers=objecting,
            validator=validate,
            revise=self._make_reviser(task, agents, transports, base.selected_agent, trace),
            threshold=self.threshold,
            max_rounds=self.max_rounds,
            resolution_budget=self.resolution_budget,
        )

        if record.revision is not None:
            answer_text = record.revision
        else:
            answer_text = base.answer_text
        # VDR 判定不允许锁定 → 用既有词表里的 lock_disputed 表达"未解决"（口径已收紧）。
        decision = base.decision if record.lock_allowed else "lock_disputed"
        trace.append("VDR Lock -> " + decision)
        trace.append(self._metric_line(record))
        return self._result(base, answer_text, decision, trace)

    # ------------------------------------------------------------------ 子步骤
    def _make_reviser(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        transports: Mapping[str, Transport] | None,
        selected_id: str,
        trace: list[str],
    ):
        """构造 Resolution：原 Agent 按异议重答一次，再交回 checkers 走传输层复验。"""

        def reviser(objection: vdr.Objection, _answer):
            selected = next(a for a in agents if a.agent_id == selected_id)
            prompt = task.prompt + REVISION_SUFFIX.format(claim=objection.claim)
            response = selected.answer(prompt)          # ← 本臂**唯一**新增的模型调用
            trace.append("VDR 修正 -> " + selected_id + " 针对 " + objection.objection_id)
            if transports is None:
                return None
            statuses = self.inner._cross_check_phase(
                task, agents, selected_id, response.text, transports, trace
            )
            if any(status != "pass" for status in statuses.values()):
                trace.append("VDR 再验证 -> 不通过")
                return None
            trace.append("VDR 再验证 -> 通过")
            return response.text

        return reviser

    @staticmethod
    def _metric_line(record: vdr.VDRRecord | None) -> str:
        """把 VDR 指标写成**可被机器解析**的一行，方便从逐运行记录里聚合。"""
        if record is None:
            return "VDR detected=0 resolved=0 unresolved=0 disputed=0 rounds=0 attempts=0 rate=n/a"
        rate = record.detected_and_resolved_rate
        return "VDR detected={0} resolved={1} unresolved={2} disputed={3} rounds={4} attempts={5} rate={6}".format(
            record.detected_count,
            record.resolved_count,
            record.unresolved_at_lock,
            record.disputed,
            record.rounds,
            record.resolution_attempts,
            "n/a" if rate is None else "{0:.4f}".format(rate),
        )

    def _result(self, base: MethodResult, answer_text: str, decision: str, trace: list[str]) -> MethodResult:
        return MethodResult(
            method=self.name,
            task_id=base.task_id,
            answer_text=answer_text,
            selected_agent=base.selected_agent,
            decision=decision,
            statuses=dict(base.statuses),
            trace=trace,
            error=base.error,
        )
