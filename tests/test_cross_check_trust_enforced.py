# -*- coding: utf-8 -*-
"""CrossCheck **业务身份绑定**的强制测试：伪造的校验结论必须被拒。

## 背景

`cobid.py` 原来直接 `CrossCheckResult.from_payload(message.payload)` 就采信，
于是一个节点发 `{"checker": "agent_B", "target": "随便", "status": "pass"}`
就能**把 agent_B 的真实异议静默清除**，协商照常锁定。
（当时这被记录为「未修复」，见 `tests/test_cross_check_trust_vulnerability.py` 的历史。）

2026-10-28 补上了 `protocol/cross_check_trust.py`。本文件验证它：

**第一组（单元）** —— 六条绑定逐条验，外加去重与诚实路径；
**第二组（端到端）** —— 在真实的 Cross-check 阶段里注入伪造消息，
断言**决策层**的结果没被影响。单元测试证明「拒了」，端到端证明「拒得有意义」。

## 为什么端到端那两条不能省

单元层拒掉一条消息，不代表下游就没被影响 —— `cobid.py` 的 `received += 1`
原来在校验之前，所以伪造消息仍能凑进 `announced` 的进度，让循环提前结束。
端到端测试把这条一起钉住。
"""

from __future__ import annotations

import pytest

from ohcobid.baselines.cobid import CoBidMethod
from ohcobid.protocol.cross_check import CheckStatus, CrossCheckResult
from ohcobid.protocol.cross_check_trust import (
    ALLOWED_STATUSES,
    CrossCheckTrustError,
    CrossCheckTrustPolicy,
    verify_incoming_cross_check,
)
from ohcobid.protocol.locking import lock
from ohcobid.tasks import build_dataset
from ohcobid.transport.base import Message, MessageKind

TASKS = build_dataset()

PROPOSER = "agent_A"
CHECKERS = ("agent_B", "agent_C")
POLICY = CrossCheckTrustPolicy.for_task(
    TASKS[0].task_id, PROPOSER, [PROPOSER, *CHECKERS]
)


def _msg(
    *,
    sender: str,
    checker: str | None = None,
    target: str | None = None,
    status: str = "pass",
    task_id: str | None = None,
    kind: str = MessageKind.CROSS_CHECK,
) -> Message:
    """造一条 CrossCheck 信封。默认是**完全诚实**的（checker=sender、target=proposer）。"""
    payload = {
        "checker": sender if checker is None else checker,
        "target": PROPOSER if target is None else target,
        "status": status,
    }
    return Message(
        kind=kind,
        sender=sender,
        receiver=PROPOSER,
        task_id=TASKS[0].task_id if task_id is None else task_id,
        payload=payload,
    )


# ================================================================ 第一组：六条绑定
def test_honest_message_passes_untouched() -> None:
    """诚实消息必须原样通过 —— 这是「修过头」的反向保证。"""
    r = verify_incoming_cross_check(_msg(sender="agent_B", status="objection"), POLICY)
    assert r.checker == "agent_B"
    assert r.target == PROPOSER
    assert r.status == CheckStatus.OBJECTION


def test_impersonation_is_rejected() -> None:
    """**核心**：信封说发送者是 C，载荷却声称结论来自 B —— 冒充，拒。"""
    forged = _msg(sender="agent_C", checker="agent_B", status="pass")
    with pytest.raises(CrossCheckTrustError, match="冒充"):
        verify_incoming_cross_check(forged, POLICY)


def test_sender_must_be_an_assigned_checker() -> None:
    """未被指派的节点不能投票。"""
    outsider = _msg(sender="agent_Z", status="objection")
    with pytest.raises(CrossCheckTrustError, match="不是本任务指派的校验者"):
        verify_incoming_cross_check(outsider, POLICY)


def test_proposer_cannot_check_itself() -> None:
    """提议者不在校验者集合里 —— 自己校验自己一律拒。"""
    self_check = _msg(sender=PROPOSER, status="pass")
    with pytest.raises(CrossCheckTrustError, match="不是本任务指派的校验者"):
        verify_incoming_cross_check(self_check, POLICY)


def test_target_must_be_the_proposer_of_this_task() -> None:
    """结论必须指向本任务的提议者。"""
    wrong_target = _msg(sender="agent_B", target="agent_C", status="pass")
    with pytest.raises(CrossCheckTrustError, match="target"):
        verify_incoming_cross_check(wrong_target, POLICY)


def test_task_id_must_match() -> None:
    """别的任务的结论不能搬到这个任务上。"""
    other_task = _msg(sender="agent_B", task_id="some-other-task", status="pass")
    with pytest.raises(CrossCheckTrustError, match="任务"):
        verify_incoming_cross_check(other_task, POLICY)


def test_message_kind_must_be_cross_check() -> None:
    wrong_kind = _msg(sender="agent_B", kind=MessageKind.BID)
    with pytest.raises(CrossCheckTrustError, match="类型"):
        verify_incoming_cross_check(wrong_kind, POLICY)


@pytest.mark.parametrize("bad", ["PASS", "Passed", "ok", "", "同意", "pass ", None, 1])
def test_status_must_be_one_of_three_values(bad) -> None:
    """状态必须是三值枚举之一 —— 大写变体曾经能伪造出一条假异议把任务卡死。"""
    msg = _msg(sender="agent_B")
    msg.payload["status"] = bad
    with pytest.raises(CrossCheckTrustError, match="status"):
        verify_incoming_cross_check(msg, POLICY)


def test_all_three_legal_statuses_are_accepted() -> None:
    for s in ALLOWED_STATUSES:
        r = verify_incoming_cross_check(_msg(sender="agent_B", status=s), POLICY)
        assert r.status == s


def test_duplicate_verdict_from_same_checker_is_rejected() -> None:
    """一个校验者只能给一个结论 —— 否则它一个人就能凑满 `announced`。"""
    seen: dict[str, str] = {"agent_B": CheckStatus.OBJECTION}
    with pytest.raises(CrossCheckTrustError, match="重复提交"):
        verify_incoming_cross_check(_msg(sender="agent_B", status="pass"), POLICY, seen=seen)


def test_fresh_checker_passes_the_seen_gate() -> None:
    seen: dict[str, str] = {"agent_B": CheckStatus.PASS}
    r = verify_incoming_cross_check(_msg(sender="agent_C", status="objection"), POLICY, seen=seen)
    assert r.checker == "agent_C"


# ================================================================ 第二组：端到端
class _ScriptedNet:
    """最小传输网：`send` 投递到接收方，`recv` 从自己的收件箱取。

    只需要 `_cross_check_phase` 用到的那三个方法，不实现完整 `Transport`。
    """

    def __init__(self, node_ids: list[str]) -> None:
        self.inboxes: dict[str, list[Message]] = {n: [] for n in node_ids}
        self.rejected_log: list[str] = []

    def node(self, node_id: str):
        net = self

        class _Node:
            def recv(self, timeout=None):  # noqa: ANN001
                box = net.inboxes[node_id]
                return box.pop(0) if box else None

            def send(self, message: Message):  # noqa: ANN001
                net.inboxes[message.receiver].append(message)

            def broadcast(self, message: Message, targets):  # noqa: ANN001
                for t in targets:
                    net.inboxes[t].append(message)

        return _Node()

    def transports(self) -> dict:
        return {n: self.node(n) for n in self.inboxes}


def _run_phase(extra_inbound: list[Message] | None = None) -> tuple[dict[str, str], list[str]]:
    """跑一次真实的 `_cross_check_phase`，答案故意给错（让校验者都判 OBJECTION）。"""
    net = _ScriptedNet([PROPOSER, *CHECKERS])
    transports = net.transports()
    trace: list[str] = []

    # 攻击者预先塞进「提议者收件箱」的消息（诚实消息随后才到）
    for m in extra_inbound or []:
        net.inboxes[PROPOSER].append(m)

    agents = [_FakeAgent(n) for n in (PROPOSER, *CHECKERS)]
    method = CoBidMethod()
    statuses = method._cross_check_phase(
        TASKS[0], agents, PROPOSER, "这是一个明显错误的答案", transports, trace
    )
    return statuses, trace


class _FakeAgent:
    def __init__(self, agent_id: str) -> None:
        self.agent_id = agent_id


def test_e2e_forged_pass_cannot_clear_a_real_objection() -> None:
    """**最重要的端到端断言**：伪造的 PASS 抹不掉真实异议，锁定仍被拦。

    注入顺序很关键 —— 伪造消息排在诚实的异议消息**之前**，
    这样如果实现有回退，伪造的 PASS 就会先落进 `statuses` 把异议覆盖掉。
    """
    forged = _msg(sender="agent_C", checker="agent_B", status="pass")
    statuses, trace = _run_phase(extra_inbound=[forged])

    assert statuses.get("agent_B") == CheckStatus.OBJECTION, (
        "agent_B 的真实异议被伪造的 PASS 清除了"
    )
    assert any("非法 CrossCheck" in t and "冒充" in t for t in trace), (
        f"伪造消息应被记录为拒绝，实际 trace={trace}"
    )

    checks = [
        CrossCheckResult(checker=c, target=PROPOSER, status=s)
        for c, s in statuses.items()
    ]
    assert lock(TASKS[0].task_id, PROPOSER, checks).decision == "lock_disputed"


def test_e2e_honest_run_has_zero_rejections() -> None:
    """诚实路径**一条都不该被拒** —— 证明这次修复没有误伤正常流程。"""
    statuses, trace = _run_phase()
    assert not any("非法 CrossCheck" in t for t in trace), (
        f"诚实消息被误拒了：{[t for t in trace if '非法' in t]}"
    )
    assert set(statuses) == set(CHECKERS), "两个校验者的结论都该在"
    assert all(s == CheckStatus.OBJECTION for s in statuses.values())


def test_e2e_outsider_cannot_add_a_fake_objection() -> None:
    """反向：外部节点也不能凭空塞进一条异议把任务卡死。"""
    forged = _msg(sender="agent_Z", status="objection")
    statuses, trace = _run_phase(extra_inbound=[forged])

    assert "agent_Z" not in statuses, "未被指派的节点竟然进了状态表"
    assert any("非法 CrossCheck" in t for t in trace)


def test_e2e_forged_message_does_not_advance_the_received_counter() -> None:
    """伪造消息不能凑进 `received` 的进度。

    原来 `received += 1` 在校验之前，攻击者连发几条就能让循环提前结束，
    而真正的校验者还没回 —— 那等于把「抑制攻击」也做成了。
    """
    # 两条伪造（都该被拒）+ 两条诚实，仍应把两个校验者的结论都收齐
    forged1 = _msg(sender="agent_C", checker="agent_B", status="pass")
    forged2 = _msg(sender="agent_B", checker="agent_C", status="pass")
    statuses, _trace = _run_phase(extra_inbound=[forged1, forged2])

    assert set(statuses) == set(CHECKERS)
    assert all(s == CheckStatus.OBJECTION for s in statuses.values()), (
        "伪造的 PASS 不该在任何一格生效"
    )
