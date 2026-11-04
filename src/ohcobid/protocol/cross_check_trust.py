# -*- coding: utf-8 -*-
"""CrossCheck 消息的**业务身份绑定**：收到的校验结论必须能追溯到真实发送者与本任务。

## 这个模块补的是什么洞

`cobid.py` 原来这样消费收到的校验结论：

    result = CrossCheckResult.from_payload(message.payload)
    statuses[result.checker] = result.status

`from_payload` 只检查三个字段**在不在**，于是任何能发消息的节点都可以发：

    {"checker": "agent_B", "target": "随便写", "status": "pass"}

效果：**agent_B 提出的异议被静默清除，协商照常锁定。**
而 `lock()` 只看 `results` 列表里的 status —— 少一条异议就等于没有异议。

## 为什么校验落在这里，而不是只改 `from_payload`

`from_payload` 只拿得到 payload，**拿不到信封**。而身份绑定必须比对信封与载荷：

    message.sender  ← 信封上写的是谁发的
    payload.checker ← 载荷里声称是谁判的

**这两个必须相等。** 只校验载荷内部，永远防不住冒充 —— 冒充者当然会把自己的
冒充对象填得自洽。所以真正的绑定只能发生在**看得到整个 Message 的地方**。

`from_payload` 那边也顺手收紧了（状态必须是三值枚举之一），那是**格式**校验；
本模块做的是**业务绑定**，两者互补。

## 绑定什么（六条，缺一条都不完整）

| # | 断言 | 防的攻击 |
|---|---|---|
| 1 | `message.kind == cross_check` | 拿别的消息类型混进来 |
| 2 | `message.task_id == 本任务` | 把别的任务的结论搬到这个任务上 |
| 3 | `message.sender ∈ 本任务指派的校验者` | 未被指派的节点投票 |
| 4 | `message.sender != 提议者` | 自己校验自己（自说自话） |
| 5 | **`payload["checker"] == message.sender`** | **冒充别人、清除别人的异议** |
| 6 | `payload["target"] == 本任务的提议者` | 结论指向别的目标 |

外加一条**去重**：同一个发送者只能给出一个结论 —— 否则一个节点连发三条，
`received < announced` 这个计数就会被它一个人凑满，而真正的校验者一条都没回。

## 为什么去重是「轮次绑定」的落地

本版（v1）每个任务只有**一次** Cross-check，没有轮次字段。
「结论属于哪一轮」在这一版退化成「同一个校验者在这次校验里只能有一个结论」——
多出来的那条必然是重放或凑数。

## 边界（必须说清，不能含糊）

- **它防不住「校验者撒谎」**：agent_B 明明该判 objection，却发 pass —— 那是它自己的
  结论，签名也救不了（没有可信第三方）。这一条靠的不是密码学，是**后果可审计**：
  每条异议都在 trace 里，事后能对。
- **它防不住「消息被丢弃」**：`cobid.py` 的设计是「只有异议才回传，沉默即通过」，
  所以让一条异议消息到不了，仍然能锁定。那是**设计取舍**，不是本模块的漏洞，
  已单独记在 `docs/safety/THREAT-MODEL.md`。
- **它不替代签名**：`transport/signed.py` 解决的是「链路层冒充」；
  本模块解决的是「应用层字段与信封不一致」。两层都要有。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..transport.base import Message, MessageKind
from .cross_check import CheckStatus, CrossCheckResult

#: 允许出现在 CrossCheck 结论里的状态值（枚举白名单）。
ALLOWED_STATUSES: frozenset[str] = frozenset(
    {CheckStatus.PASS, CheckStatus.OBJECTION, CheckStatus.DISPUTED}
)


class CrossCheckTrustError(ValueError):
    """收到的 CrossCheck 通不过身份/任务绑定 —— **必须拒绝，不能降级采信**。

    继承 `ValueError`：调用方原有的 `except ValueError` 会一并接住，
    不会因为引入本模块而改变异常处理结构。
    """


@dataclass(frozen=True)
class CrossCheckTrustPolicy:
    """一次 Cross-check 阶段的可信边界。

    :param task_id: 当前任务。结论必须属于这个任务。
    :param proposer: 本任务的提议者（被校验人）。结论的 `target` 必须是它。
    :param allowed_checkers: 本任务**指派的**校验者集合（应为「除提议者外的全部 Agent」）。
    """

    task_id: str
    proposer: str
    allowed_checkers: frozenset[str]

    @classmethod
    def for_task(
        cls, task_id: str, proposer: str, agent_ids: tuple[str, ...] | list[str]
    ) -> CrossCheckTrustPolicy:
        """按「除提议者外的全部 Agent」构造策略 —— 与 `cobid.py` 选 checkers 的规则一致。"""
        return cls(
            task_id=task_id,
            proposer=proposer,
            allowed_checkers=frozenset(a for a in agent_ids if a != proposer),
        )


def verify_incoming_cross_check(
    message: Message,
    policy: CrossCheckTrustPolicy,
    *,
    seen: dict[str, str] | set[str] | None = None,
) -> CrossCheckResult:
    """校验一条入站 CrossCheck 消息并返回**已验证**的结论。

    :param message: 完整的信封（`sender` / `task_id` / `payload` 都要用）。
    :param policy: 本任务的信任边界。
    :param seen: 已经收到过结论的校验者。传 `dict`（如 `statuses`）或 `set` 均可。
    :raises CrossCheckTrustError: 任何一条绑定不成立。
    """
    if message.kind != MessageKind.CROSS_CHECK:
        raise CrossCheckTrustError(
            f"消息类型不是 cross_check（实际 {message.kind!r}）"
        )

    if message.task_id != policy.task_id:
        raise CrossCheckTrustError(
            f"结论属于任务 {message.task_id!r}，本任务却是 {policy.task_id!r}"
        )

    sender = message.sender
    if sender not in policy.allowed_checkers:
        raise CrossCheckTrustError(
            f"发送者 {sender!r} 不是本任务指派的校验者"
            f"（指派的是 {sorted(policy.allowed_checkers)}）"
        )

    if sender == policy.proposer:
        raise CrossCheckTrustError(
            f"提议者 {sender!r} 不能校验自己"
        )

    payload = message.payload
    if not isinstance(payload, dict):
        raise CrossCheckTrustError("payload 必须是 JSON 对象")

    claimed = payload.get("checker")
    if claimed is None:
        raise CrossCheckTrustError("payload 缺少 checker 字段")
    if str(claimed) != sender:
        # **这是最关键的一条。** 冒充就是从这里进来的。
        raise CrossCheckTrustError(
            f"载荷声称结论来自 {claimed!r}，但信封上的发送者是 {sender!r} —— 冒充"
        )

    target = payload.get("target")
    if target is None:
        raise CrossCheckTrustError("payload 缺少 target 字段")
    if str(target) != policy.proposer:
        raise CrossCheckTrustError(
            f"结论的 target 是 {target!r}，本任务的提议者是 {policy.proposer!r}"
        )

    status = payload.get("status")
    if not isinstance(status, str) or status not in ALLOWED_STATUSES:
        raise CrossCheckTrustError(
            f"status {status!r} 不在允许的取值里（{sorted(ALLOWED_STATUSES)}）"
        )

    if seen is not None and sender in seen:
        raise CrossCheckTrustError(
            f"校验者 {sender!r} 已经给过结论，重复提交（重放或凑数）"
        )

    return CrossCheckResult(
        checker=sender,
        target=policy.proposer,
        status=status,
        objection=payload.get("objection"),
        evidence=payload.get("evidence"),
    )
