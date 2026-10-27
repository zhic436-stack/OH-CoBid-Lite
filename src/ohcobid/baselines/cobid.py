"""G3：OH-CoBid Lite —— 本方案提出的轻量协作方法。

流程（方案第四节）：

    Bid -> Calibration -> Allocation -> Cross-check -> Lock -> Execution

三个必须守住的设计约束：

1. **所有协作消息真的经过 Transport 层**。如果在函数内直调，通信成本指标就是假的，
   "质量–成本权衡"这个研究命题也随之失去意义。
2. **不设中心协调者**。所有节点广播 Bid，各自用同一份确定性分配规则本地计算，
   得到相同结论——既符合分布式语义，也让分配过程可复现、可重放。
3. **通信开销必须被认真对待**（2026-09-13 优化）。初版把 Bid 逐个发送给每个节点、
   每条消息都要 ACK、每个 checker 无论通过与否都回传结论，导致 G3 的通信量竟然高于
   单轮 Debate，直接把 H2 证伪了。现在的做法：

   - Bid 与 Result 用 ``Transport.broadcast``：**一次广播算一条消息**
     （DSoftBus 的 ``PublishLNN`` 语义）；
   - Bid 的 ``reason`` 属本地解释，**不参与传输**；
   - Cross-check **只有异议才回传**，沉默即通过。

消融变体通过构造参数切换，而不是复制代码：``use_calibration`` / ``use_cross_check``。
"""

from __future__ import annotations

from functools import partial
from typing import Mapping, Sequence

from ..agents.agent import Agent
from ..agents.bid import Bid, BidWeights, MalformedBid
from ..protocol.allocator import ExplorationPolicy, allocate
from ..protocol.cross_check import (
    CheckStatus,
    CrossCheckResult,
    cross_check,
    evaluate_answer,
)
# 2026-10-28：收到的 CrossCheck 必须做**业务身份绑定**才能采信。
# 只解析 payload 防不住冒充 —— 冒充者会把自己的载荷写得自洽。
from ..protocol.cross_check_trust import (
    CrossCheckTrustPolicy,
    verify_incoming_cross_check,
)
from ..protocol.locking import lock
from ..tasks.schemas import TaskSpec
from ..tasks.validators import run_validator
from ..transport.base import Message, MessageKind, Transport
from .base import BaseMethod, MethodResult

__all__ = ["CoBidMethod"]

#: 广播地址：``Transport.broadcast`` 会把它展开为各个接收者
BROADCAST = "*"


class CoBidMethod(BaseMethod):
    """OH-CoBid Lite 及其消融变体。"""

    def __init__(
        self,
        *,
        name: str = "G3_ohcobid_lite",
        use_calibration: bool = True,
        use_cross_check: bool = True,
        weights: BidWeights | None = None,
        recv_timeout: float = 2.0,
        exploration: ExplorationPolicy | None = None,
    ) -> None:
        self.name = name
        self.use_calibration = use_calibration
        self.use_cross_check = use_cross_check
        self.weights = weights
        self.recv_timeout = recv_timeout
        #: 探索配额，默认**开启**。真实模型实验证明（WORKLOG 第 14 次会话）：
        #: 纯按分数选会让自评低的 Agent 永远不被选中，校准也就永远修不了它——
        #: agent_B 在 30 次机会里一次都没被选中。想复现旧行为请显式传
        #: ``ExplorationPolicy(enabled=False)``（消融或对照实验会用到）。
        self.exploration = exploration if exploration is not None else ExplorationPolicy()

    @property
    def is_full(self) -> bool:
        """是否为完整机制（非消融）。"""
        return self.use_calibration and self.use_cross_check

    # ------------------------------------------------------------------ 主流程
    def run(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        *,
        seed: int = 0,
        transports: Mapping[str, Transport] | None = None,
    ) -> MethodResult:
        if not agents:
            raise ValueError("OH-CoBid 至少需要一个 Agent")
        if transports is None:
            raise ValueError(
                "OH-CoBid 需要 transports：协作消息必须经过传输层，否则通信成本指标不成立"
            )

        trace: list[str] = []

        # 1) 竞价：每个节点生成自己的 Bid 并广播给其他节点
        local_bids = {
            agent.agent_id: agent.propose_bid(
                task.task_id, seed=seed, task_prompt=task.prompt
            )
            for agent in agents
        }
        agent_ids = [agent.agent_id for agent in agents]
        for sender in agents:
            # 广播：一次投递算一条消息（DSoftBus 的 PublishLNN 语义）
            transports[sender.agent_id].broadcast(
                Message(
                    kind=MessageKind.BID,
                    sender=sender.agent_id,
                    receiver=BROADCAST,
                    task_id=task.task_id,
                    payload=local_bids[sender.agent_id].to_payload(),
                ),
                agent_ids,
            )
            trace.append(f"Bid {sender.agent_id} = {local_bids[sender.agent_id].bid:.4f}")

        # 2) 每个节点收集全网竞价（协作必须经过传输层）
        collected = self._collect_bids(agents, local_bids, transports, trace)

        # 3) 校准 + 规则化分配：各节点用同一份确定性规则独立算出同一结果
        profiles = (
            {agent.agent_id: agent.profile for agent in agents} if self.use_calibration else {}
        )
        allocation = allocate(
            task.task_id,
            list(collected.values()),
            profiles=profiles,
            weights=self.weights,
            exploration=self.exploration,
        )
        if allocation.selected_agent is None:
            return MethodResult(
                method=self.name,
                task_id=task.task_id,
                answer_text="",
                trace=trace,
                error="没有收到任何可用竞价",
            )

        selected_id = allocation.selected_agent
        for agent_id, score in sorted(allocation.scores.items()):
            trace.append(f"Score {agent_id} = {score:.4f}")
        trace.append(
            f"Allocation -> {selected_id}"
            + ("（探索配额）" if allocation.explored else "")
        )

        # 4) 被选中的 Agent 作答
        selected_agent = next(agent for agent in agents if agent.agent_id == selected_id)
        response = selected_agent.answer(task.prompt)
        answer_text = response.text

        # 5) 一次交叉校验（消融时跳过）
        statuses: dict[str, str] = {}
        if self.use_cross_check:
            statuses = self._cross_check_phase(
                task, agents, selected_id, answer_text, transports, trace
            )
        else:
            trace.append("消融：跳过 Cross-check")

        # 6) Lock（无论是否有异议都要锁定，不进入 rebid）
        checks = [
            CrossCheckResult(checker=checker_id, target=selected_id, status=status)
            for checker_id, status in statuses.items()
        ]
        decision = lock(task.task_id, selected_id, checks)
        trace.append(f"Lock -> {decision.decision}")

        return MethodResult(
            method=self.name,
            task_id=task.task_id,
            answer_text=answer_text,
            selected_agent=selected_id,
            decision=decision.decision,
            statuses=statuses,
            trace=trace,
            error=response.error,
        )

    # ------------------------------------------------------------------ 子阶段
    def _collect_bids(
        self,
        agents: Sequence[Agent],
        local_bids: Mapping[str, Bid],
        transports: Mapping[str, Transport],
        trace: list[str],
    ) -> dict[str, Bid]:
        """每个节点收齐其余节点的竞价。"""
        collected: dict[str, Bid] = dict(local_bids)
        expected = len(agents) - 1
        for agent in agents:
            received = 0
            while received < expected:
                message = transports[agent.agent_id].recv(timeout=self.recv_timeout)
                if message is None:
                    break
                if message.kind != MessageKind.BID:
                    continue
                received += 1
                try:
                    collected[message.sender] = Bid.from_payload(message.payload)
                except MalformedBid as exc:
                    trace.append(f"{agent.agent_id} 收到非法 Bid（F1）: {exc}")
        return collected

    def _cross_check_phase(
        self,
        task: TaskSpec,
        agents: Sequence[Agent],
        selected_id: str,
        answer_text: str,
        transports: Mapping[str, Transport],
        trace: list[str],
    ) -> dict[str, str]:
        """被选中者广播结果 -> 其他节点各校验一次 -> 回传结论。"""
        checkers = [agent for agent in agents if agent.agent_id != selected_id]
        statuses: dict[str, str] = {}
        if not checkers:
            return statuses

        transports[selected_id].broadcast(
            Message(
                kind=MessageKind.RESULT,
                sender=selected_id,
                receiver=BROADCAST,
                task_id=task.task_id,
                payload={"answer": answer_text},
            ),
            [checker.agent_id for checker in checkers],
        )

        validate = partial(
            run_validator,
            task.validator,
            expected=task.expected,
            metadata=task.metadata,
        )

        announced = 0
        for checker in checkers:
            message = transports[checker.agent_id].recv(timeout=self.recv_timeout)
            if message is None:
                statuses[checker.agent_id] = CheckStatus.DISPUTED
                trace.append(f"Cross-check {checker.agent_id}: 未收到结果（F3）")
                continue

            peer_answer = str(message.payload.get("answer", ""))
            outcome = evaluate_answer(peer_answer, validate)
            result = cross_check(checker.agent_id, selected_id, outcome)
            statuses[checker.agent_id] = result.status
            trace.append(f"Cross-check {checker.agent_id} -> {result.status}")

            # **只有异议才回传，沉默即通过**。常态下这能省掉大部分确认消息，
            # 也让通信量与"出错频率"直接挂钩：出错越多，通信越多。
            if result.status != CheckStatus.PASS:
                announced += 1
                self._send(
                    transports,
                    MessageKind.CROSS_CHECK,
                    checker.agent_id,
                    selected_id,
                    task.task_id,
                    result.to_payload(),
                )

        # **收到的结论必须能追溯到真实发送者与本任务，否则不采信。**
        #
        # 2026-10-28 修复：原来这里是
        #     result = CrossCheckResult.from_payload(message.payload)
        #     statuses[result.checker] = result.status
        # 而 `from_payload` 只看字段在不在 —— 于是任何能发消息的节点都可以发
        #     {"checker": "agent_B", "target": "随便写", "status": "pass"}
        # 把 agent_B 的异议静默清除。`lock()` 只看 results 里的 status，少一条异议
        # 就等于没有异议，协商照常锁定。
        #
        # 绑定规则（六条 + 去重）见 `protocol/cross_check_trust.py`。
        trust_policy = CrossCheckTrustPolicy.for_task(
            task.task_id, selected_id, [c.agent_id for c in checkers]
        )

        # ⚠️ 去重**不能拿 `statuses` 当 seen**：`statuses` 在上一段（checker 循环）
        # 就已经被各节点**自己算出的**结论预填了。拿它当 seen，会把每条诚实的
        # 回传都判成「重复提交」—— 写这版时实测踩到了，5 条诚实消息全被误拒。
        # 所以单独记「**收到过谁的**」。
        seen_senders: set[str] = set()
        received = 0
        while received < announced:
            message = transports[selected_id].recv(timeout=self.recv_timeout)
            if message is None:
                break
            if message.kind != MessageKind.CROSS_CHECK:
                continue
            try:
                result = verify_incoming_cross_check(
                    message, trust_policy, seen=seen_senders
                )
            except ValueError as exc:
                trace.append(f"非法 CrossCheck 消息（F1）: {exc}")
                continue
            # **计数放在校验之后**：伪造/重放的消息不能凑进 `announced` 的进度，
            # 否则一个节点连发几条就能让循环提前结束，而真正的校验者还没回。
            received += 1
            seen_senders.add(result.checker)
            statuses[result.checker] = result.status

        return statuses

    @staticmethod
    def _send(
        transports: Mapping[str, Transport],
        kind: str,
        sender: str,
        receiver: str,
        task_id: str,
        payload: dict,
    ) -> None:
        transports[sender].send(
            Message(
                kind=kind,
                sender=sender,
                receiver=receiver,
                task_id=task_id,
                payload=payload,
            )
        )
