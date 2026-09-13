"""交叉校验：非负责 Agent 对结果做**一次**可验证检查。

对应方案第八、九节。关键约束：

- 只做一次，不重新生成完整答案，不无限讨论；
- 对开放式问题，校验方**不允许凭主观意见推翻答案**，只能返回
  ``PASS`` / ``OBJECTION`` / ``DISPUTED``；
- 只有四类可验证错误才算 fatal error（F1–F4）。

这样做的目的：让"异议"本身也是可审计的——每一条 objection 都必须能指回
一个可复核的证据（validator 名称或违反的约束编号）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


class FatalErrorKind:
    """正式实验中认可的验证错误类型（方案第九节）。"""

    F1_SCHEMA = "F1_schema"          # 输出不符合规定格式
    F2_EMPTY = "F2_empty"            # 空回答 / placeholder / 明显未完成
    F3_EXECUTION = "F3_execution"    # timeout、设备不可用、通信失败、程序异常
    F4_VERIFIABLE = "F4_verifiable"  # 可由程序或明确规则验证的错误


class CheckStatus:
    """交叉校验的三种结论。"""

    PASS = "pass"
    OBJECTION = "objection"
    DISPUTED = "disputed"


@dataclass(frozen=True)
class CheckOutcome:
    """一次校验的原始结论（来自任务 validator）。"""

    ok: bool
    kind: str | None = None
    reason: str | None = None
    verifiable: bool = True

    def to_payload(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "kind": self.kind,
            "reason": self.reason,
            "verifiable": self.verifiable,
        }


@dataclass(frozen=True)
class CrossCheckResult:
    """交叉校验结论（会作为消息在设备间传递）。"""

    checker: str
    target: str
    status: str
    objection: str | None = None
    evidence: str | None = None

    def to_payload(self) -> dict[str, Any]:
        return {
            "checker": self.checker,
            "target": self.target,
            "status": self.status,
            "objection": self.objection,
            "evidence": self.evidence,
        }

    @classmethod
    def from_payload(cls, payload: Any) -> "CrossCheckResult":
        if not isinstance(payload, dict):
            raise ValueError("CrossCheckResult payload 必须是 JSON 对象")
        missing = [name for name in ("checker", "target", "status") if name not in payload]
        if missing:
            raise ValueError(f"CrossCheckResult 缺少字段: {missing}")
        return cls(
            checker=str(payload["checker"]),
            target=str(payload["target"]),
            status=str(payload["status"]),
            objection=payload.get("objection"),
            evidence=payload.get("evidence"),
        )


Validator = Callable[[Any], CheckOutcome]


def evaluate_answer(answer: Any, validator: Validator) -> CheckOutcome:
    """对答案做通用前置检查，再交给任务 validator。

    前置检查覆盖 F2（空输出）与 F3（validator 自身异常）；结构类错误（F1）
    由具体任务的 validator 负责判定并返回 ``kind=F1_SCHEMA``。
    """
    if answer is None:
        return CheckOutcome(ok=False, kind=FatalErrorKind.F2_EMPTY, reason="空回答")
    if isinstance(answer, str) and not answer.strip():
        return CheckOutcome(ok=False, kind=FatalErrorKind.F2_EMPTY, reason="空回答")
    try:
        return validator(answer)
    except Exception as exc:  # noqa: BLE001 - validator 崩溃按执行错误处理
        return CheckOutcome(
            ok=False,
            kind=FatalErrorKind.F3_EXECUTION,
            reason=f"validator 异常: {exc}",
            verifiable=False,
        )


def cross_check(checker: str, target: str, outcome: CheckOutcome) -> CrossCheckResult:
    """把校验结论转换成 PASS / OBJECTION / DISPUTED。"""
    if outcome.ok:
        return CrossCheckResult(
            checker=checker,
            target=target,
            status=CheckStatus.PASS,
            evidence="符合验证规则",
        )
    if outcome.verifiable:
        return CrossCheckResult(
            checker=checker,
            target=target,
            status=CheckStatus.OBJECTION,
            objection=outcome.reason or "结果不符合验证规则",
            evidence=outcome.kind,
        )
    return CrossCheckResult(
        checker=checker,
        target=target,
        status=CheckStatus.DISPUTED,
        objection=outcome.reason or "无法用明确规则判定",
        evidence=outcome.kind,
    )
