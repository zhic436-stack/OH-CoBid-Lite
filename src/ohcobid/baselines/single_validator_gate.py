"""G0+Gate：**一个 Agent + 同一道校验器 + 同一道门**。

## 这个基线回答什么问题

外部评审 P1：「接入不读取标准答案的在线校验器，**增加 Single＋Validator＋Gate 基线**」。

没有这条基线时，一个问题答不上来：

> G3（多 Agent + 交叉检查 + 门控）比 G0（单 Agent）安全 ——
> **这份安全性到底是「多 Agent 协商」带来的，还是「那道门」带来的？**

**这条基线把「多 Agent」整个拿掉，只留下「门」**：

    一个 Agent 作答 → 同一个校验器判它 → 同一道 lock 门决定放行还是阻断

如果它和 G3 的「错误执行率」一样低，而 LLM 调用只有 1 次，
那么**安全性来自门，不来自协商** —— 这个结论对本项目是**不利但必须说**的，
因为我们的核心主张是「有未解决的有效异议就锁不上」，而不是「三个 Agent 更聪明」。

## 与相邻基线的关系

| 方法 | Agent 数 | 谁判答案 | 门 |
|---|---:|---|---|
| `G0_single` | 1 | 只有离线评分器 | 无 |
| **`G0_single_gate`（本文件）** | **1** | **同一校验器 + 门** | **有** |
| `G1_independent` | 3 | 多数投票 | 无 |
| `G3_ohcobid_full` | 3 | 交叉检查 + 一致性规则 | 有 |

## 它**不**声称什么

- 不声称「一个 Agent 就够了」—— 它只隔离「门」这一个变量；
- 不声称「多 Agent 无用」—— 多 Agent 的价值可能在成本之外（覆盖率、鲁棒性），本基线不测。

## 实现要点

校验器用的是**评分器同一个** `run_validator`（`task.expected` 参与）。
**这不是「不读标准答案」的检出能力** —— 那是 `self_prove` 的事。
本基线只是把「门」单独拎出来，所以必须与其他基线**用同一套判据**才算公平。
"""

from __future__ import annotations

from typing import Mapping, Sequence

from ..agents.agent import Agent
from ..protocol.cross_check import CheckStatus, CrossCheckResult
from ..protocol.locking import lock
from ..tasks.schemas import TaskSpec
from ..tasks.validators import run_validator
from ..transport.base import Transport
from .base import BaseMethod, MethodResult


class SingleValidatorGateMethod(BaseMethod):
    """单 Agent + 校验器 + 门控。"""

    name = "G0_single_gate"

    def run(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        *,
        seed: int = 0,
        transports: Mapping[str, Transport] | None = None,
    ) -> MethodResult:
        if not agents:
            raise ValueError("G0_single_gate 至少需要一个 Agent")

        agent = agents[0]
        response = agent.answer(task.prompt)

        # ① 校验器判它 —— **与评分器同一个函数**，这是为了让「门」这一个变量可隔离
        outcome = run_validator(
            task.validator, response.text, task.expected, task.metadata
        )

        # ② 门：不通过就阻断（等价于「有未解决的有效异议」）
        check = CrossCheckResult(
            checker="validator",
            target=agent.agent_id,
            status=CheckStatus.PASS if outcome.ok else CheckStatus.OBJECTION,
            objection=None if outcome.ok else outcome.reason,
        )
        decision = lock(task.task_id, agent.agent_id, [check])

        return MethodResult(
            method=self.name,
            task_id=task.task_id,
            answer_text=response.text,
            selected_agent=agent.agent_id,
            # **决策来自门，不是来自「谁赢」** —— 单 Agent 没有竞争
            decision=decision.decision,
            statuses={"validator": check.status},
            trace=[
                f"{agent.agent_id}（设备 {agent.device_id}）独立作答",
                f"校验器：{'通过' if outcome.ok else '不通过'} —— {outcome.reason}",
                f"门控决策：{decision.decision}",
                f"LLM 调用耗时 {response.latency_ms:.1f} ms",
            ],
            error=response.error,
        )


__all__ = ["SingleValidatorGateMethod"]
