"""G2：Debate —— 多轮讨论基线。

对应方案第十、十一节。与 OH-CoBid Lite 的差别集中在三点：

| | Debate | OH-CoBid Lite |
|---|---|---|
| 轮数 | 固定多轮讨论 | 一轮 Bid + 一次 Cross-check |
| 交换内容 | 完整答案与推理，可反复修改 | 结构化结论（Bid / 校验状态） |
| 通信量 | 高 | 低 |

实现约定（为了与 G3 的成本口径可比）：

- Agent 之间的答案交换**必须经过 Transport**，与 G3 用同一套计量；
- 轮数由 ``rounds`` 固定，**不随结果变化**（对应方案第二十一节的 W4 禁令）；
- 最终结论用**多数投票**，与 G1 采用同一汇总规则——这样 G1 与 G2 的差别就只剩下
  "中间那几轮讨论"，对照才干净。

**mock 下的局限（必须如实说明）**：离线 mock 不模拟"被他人说服"这一行为，
因此 G2 在本仓库的 mock 实验里只体现**通信与推理成本**，不体现 Debate 可能带来的
质量增益。真实的质量对比必须接入真实模型后重跑。
"""

from __future__ import annotations

from typing import Mapping, Sequence

from ..agents.agent import Agent
from ..tasks.schemas import TaskSpec
from ..transport.base import Message, MessageKind, Transport
from .base import BaseMethod, MethodResult
from .independent import majority_vote

__all__ = ["DebateMethod"]

#: 广播地址：``Transport.broadcast`` 会把它展开为各个接收者
BROADCAST = "*"


class DebateMethod(BaseMethod):
    """固定轮数的多 Agent 讨论。

    LLM 调用次数是确定的：``agent 数 × (1 + rounds)``。
    取 ``rounds=1``、3 个 Agent 时正好是 6 次调用，与方案第十九节的 profile 一致。
    """

    name = "G2_debate"

    def __init__(self, *, name: str = "G2_debate", rounds: int = 1, recv_timeout: float = 2.0) -> None:
        if rounds < 0:
            raise ValueError("rounds 不能为负")
        self.name = name
        self.rounds = rounds
        self.recv_timeout = recv_timeout

    def run(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        *,
        seed: int = 0,
        transports: Mapping[str, Transport] | None = None,
    ) -> MethodResult:
        if not agents:
            raise ValueError("Debate 至少需要一个 Agent")
        if transports is None:
            raise ValueError(
                "Debate 需要 transports：Agent 之间的答案交换必须经过传输层"
            )

        trace: list[str] = []

        # 第 0 轮：各自独立作答
        answers = {agent.agent_id: agent.answer(task.prompt).text for agent in agents}
        for agent in agents:
            trace.append(f"{agent.agent_id} 初始作答")

        # 固定轮数的讨论；每轮：广播当前答案 → 收齐他人答案 → 重新作答
        for round_index in range(1, self.rounds + 1):
            self._broadcast(task, agents, answers, round_index, transports)
            peers_by_agent = self._collect_peers(agents, transports)

            answers = {
                agent.agent_id: agent.answer(
                    self._debate_prompt(task.prompt, peers_by_agent[agent.agent_id])
                ).text
                for agent in agents
            }
            trace.append(f"第 {round_index} 轮讨论完成")

        final_answer = majority_vote(list(answers.values()))
        distinct = len({text.strip() for text in answers.values()})
        trace.append(f"最终汇总：多数投票（{distinct} 种不同答案）")

        return MethodResult(
            method=self.name,
            task_id=task.task_id,
            answer_text=final_answer,
            selected_agent=None,
            trace=trace,
        )

    # ------------------------------------------------------------------ 子步骤
    def _broadcast(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        answers: Mapping[str, str],
        round_index: int,
        transports: Mapping[str, Transport],
    ) -> None:
        """每个节点把自己的答案广播给其余节点。

        用 ``broadcast`` 而非逐个 ``send``：一次投递算一条消息，与 G3 使用**同一套
        口径**——否则两个方法的通信成本不可比，对照就失去意义。
        """
        agent_ids = [agent.agent_id for agent in agents]
        for sender in agents:
            transports[sender.agent_id].broadcast(
                Message(
                    kind=MessageKind.RESULT,
                    sender=sender.agent_id,
                    receiver=BROADCAST,
                    task_id=task.task_id,
                    payload={
                        "answer": answers[sender.agent_id],
                        "round": round_index,
                    },
                ),
                agent_ids,
            )

    def _collect_peers(
        self, agents: Sequence[Agent], transports: Mapping[str, Transport]
    ) -> dict[str, dict[str, str]]:
        """每个节点收齐其余节点的答案。"""
        expected = len(agents) - 1
        peers_by_agent: dict[str, dict[str, str]] = {agent.agent_id: {} for agent in agents}

        for agent in agents:
            received = 0
            while received < expected:
                message = transports[agent.agent_id].recv(timeout=self.recv_timeout)
                if message is None:
                    break
                if message.kind != MessageKind.RESULT:
                    continue
                received += 1
                if message.sender != agent.agent_id:
                    peers_by_agent[agent.agent_id][message.sender] = str(
                        message.payload.get("answer", "")
                    )
        return peers_by_agent

    @staticmethod
    def _debate_prompt(task_prompt: str, peers: Mapping[str, str]) -> str:
        """把其他 Agent 的答案拼进提示词。

        注意：新提示词**以原任务开头**，因此离线 mock 仍能通过前缀匹配取到
        该 Agent 自己的答案（见 ``ScriptedMockLLM._lookup``）。
        """
        if not peers:
            return task_prompt
        lines = [f"{agent_id}：{text}" for agent_id, text in sorted(peers.items())]
        return (
            task_prompt
            + chr(10)
            + chr(10)
            + "其他 Agent 给出的答案如下："
            + chr(10)
            + chr(10).join(lines)
            + chr(10)
            + "请参考他人意见，给出你修正后的最终答案。"
        )
