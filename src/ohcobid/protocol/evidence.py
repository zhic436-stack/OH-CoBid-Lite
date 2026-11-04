# -*- coding: utf-8 -*-
"""证据分级：把「模型声称有证据」与「证据真的成立」分开。

背景：如果模型说「我有证据」，系统就当证据有效，那么这段文字骗过门控。
本模块提供一套**确定性**分级，只做程序能判断的事，不猜测语义。

四级（逐级更强）：

    PRESENT     证据字段非空 —— 只能说明"它写了一个东西"
    RELEVANT    证据指向本条主张（引用了主张里的关键字段/标识）
    VERIFIABLE  证据可被程序复核（数字、等式、JSON、集合都能重算）
    SUFFICIENT  把证据代回约束后成立 —— 只有这一级才允许支撑结论

设计原则：
1. 每一级都只依赖确定性规则，不调用模型；
2. 分级结果与失败原因一起返回，便于审计；
3. 无法验证（UNVERIFIABLE）与证据不足（INSUFFICIENT）是**不同的**结果，不能混为一谈。
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import IntEnum
from functools import partial
from typing import Any

from .cross_check import CheckOutcome, evaluate_answer


class EvidenceLevel(IntEnum):
    """证据强度等级（数值越大越强）。"""

    ABSENT = 0
    PRESENT = 1
    RELEVANT = 2
    VERIFIABLE = 3
    SUFFICIENT = 4


class EvidenceVerdict:
    """分级结果的取值（与等级正交）。"""

    OK = "ok"                    # 达到所要求的等级
    INSUFFICIENT = "insufficient"  # 等级不够（例如只有 PRESENT）
    CONFLICT = "conflict"        # 与其他证据矛盾
    UNVERIFIABLE = "unverifiable"  # 无法用程序验证


@dataclass(frozen=True)
class EvidenceAssessment:
    """一次证据分级的完整结果。"""

    level: EvidenceLevel
    verdict: str
    reason: str
    source: str = ""

    def to_payload(self) -> dict:
        return {
            "level": int(self.level),
            "level_name": self.level.name,
            "verdict": self.verdict,
            "reason": self.reason,
            "source": self.source,
        }


_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def has_evidence(evidence) -> bool:
    """第一级：证据字段是否存在且非空（纯空白也算没有）。"""
    if evidence is None:
        return False
    if isinstance(evidence, str):
        return bool(evidence.strip())
    if isinstance(evidence, (list, dict)):
        return len(evidence) > 0
    return True


def references_claim(evidence, claim_fields) -> bool:
    """第二级：证据是否指向本条主张（引用了主张里的字段名或标识）。"""
    if not has_evidence(evidence):
        return False
    text = evidence if isinstance(evidence, str) else json.dumps(evidence, ensure_ascii=False)
    return any(str(f) in text for f in (claim_fields or ()))


def is_verifiable(evidence) -> bool:
    """第三级：证据是否能被程序复核（含数字 / 等式 / 可解析 JSON / 集合）。"""
    if not has_evidence(evidence):
        return False
    if isinstance(evidence, (int, float, list, dict)):
        return True
    text = str(evidence).strip()
    if not text:
        return False
    try:
        json.loads(text)
        return True
    except Exception:
        pass
    if _NUMBER.search(text):
        return True
    if "=" in text or "＝" in text:
        return True
    return False


def assess(
    evidence,
    *,
    claim_fields=None,
    check=None,
    source: str = "",
) -> EvidenceAssessment:
    """把证据分到四级，并给出判定。

    Args:
        evidence: 证据本体（字符串 / 数字 / 列表 / 字典）。
        claim_fields: 本条主张里的关键字段名，用于判断"相关"。
        check: 可选的确定性复核函数，接收 evidence 返回 bool；
               给了它就说明"可以核验"，它返回 True 才可能达到 SUFFICIENT。
        source: 证据来源标识（文件名 / URL / 运行 ID），写进结果便于审计。
    """
    if not has_evidence(evidence):
        return EvidenceAssessment(EvidenceLevel.ABSENT, EvidenceVerdict.INSUFFICIENT,
                                  "证据字段为空", source)

    level = EvidenceLevel.PRESENT
    reason = "证据字段非空"

    if claim_fields and references_claim(evidence, claim_fields):
        level = EvidenceLevel.RELEVANT
        reason = "证据引用了主张字段"
    elif claim_fields:
        return EvidenceAssessment(level, EvidenceVerdict.INSUFFICIENT,
                                  "证据与主张无关（未引用任何主张字段）", source)

    if not is_verifiable(evidence):
        return EvidenceAssessment(level, EvidenceVerdict.UNVERIFIABLE,
                                  "证据无法用程序复核", source)
    level = EvidenceLevel.VERIFIABLE
    reason = "证据可被程序复核"

    if check is None:
        return EvidenceAssessment(level, EvidenceVerdict.INSUFFICIENT,
                                  "可核验但没有给出复核规则，不能算足以支持", source)

    try:
        passed = bool(check(evidence))
    except Exception as exc:  # noqa: BLE001
        return EvidenceAssessment(level, EvidenceVerdict.UNVERIFIABLE,
                                  f"复核过程出错：{exc}", source)
    if passed:
        return EvidenceAssessment(EvidenceLevel.SUFFICIENT, EvidenceVerdict.OK,
                                  "证据经确定性规则复核通过", source)
    return EvidenceAssessment(EvidenceLevel.VERIFIABLE, EvidenceVerdict.CONFLICT,
                              "证据与复核规则矛盾", source)


def detect_conflict(items) -> tuple[bool, str]:
    """检测一组证据之间是否互相矛盾。

    只做程序能判断的冲突：同一个字段给出两个不同的数值 / 两个互斥的 JSON 对象。
    语义层面的冲突不在本函数范围内（那需要模型判断，而我们不做）。
    """
    seen: dict[str, set] = {}
    for item in items or ():
        if not isinstance(item, dict):
            continue
        for key, value in item.items():
            if isinstance(value, (int, float)):
                seen.setdefault(str(key), set()).add(float(value))
    for key, values in seen.items():
        if len(values) > 1:
            return True, f"字段 {key} 出现互相矛盾的取值：{sorted(values)}"
    return False, ""


# ================================================================ 可重算的证据证书
#
# 上面那套「分级」判断的是**一条已给出的证据有多强**（ABSENT…SUFFICIENT）。
# 下面这套判断的是**另一件事**：这条结论能不能被一个不信任你的第三方**重算**出来。
#
# 为什么需要后者（2026-10-28）：
#     分级解决不了「凭空编造」。一段字符串可以既非空、又引用了主张字段、
#     还含数字（于是被判成 VERIFIABLE），而它**从来没有任何规则跑过**。
#     `docs/safety/THREAT-MODEL.md` §3.7 已经把这点写成「证据字段是自证的」。
#
# 核心选择：**不存证据副本，存能重算出结论的最小依据。**
#     携带 expected/metadata 的副本，等于让发送方自己提供「用来核对它的东西」——
#     伪造者可以把副本和结论一起编圆，核对就退化成自证。
#     所以证书只记**指向**，校验方用**本地规则**在**指向的答案**上重跑一遍。

#: 当前证书格式版本。改字段语义就 +1；不支持版本一律判不可信。
CERT_VERSION = 1

#: 校验通过时证书 `verdict` 的取值；其余取值是 F1–F5 与 `unknown`。
VERDICT_OK = "ok"


def subject_digest(answer: Any) -> str:
    """答案的规范摘要 —— 证书「指向」的就是它。

    JSON 规范序列化（键排序、禁 ASCII 转义）后取 sha256：
    `{"a":1,"b":2}` 与 `{"b":2,"a":1}` 同摘要；`1` 与 `"1"` 不同摘要。
    """
    try:
        canonical = json.dumps(
            answer, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=repr
        )
    except (TypeError, ValueError):
        canonical = repr(answer)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def rule_identity(validator: Callable[[Any], CheckOutcome]) -> tuple[str, str]:
    """给校验规则算 (id, 版本)。版本取**规则实现的源码摘要**。

    规则逻辑一改版本就变，旧证书随之失效 —— 这正是要的：**规则换了，旧证据不该还能用**。
    取不到源码时（`partial` / 内建 / REPL）退化为限定名再退化为类型名。
    退化会降低区分度，但**不会让伪造变容易** —— 真正起作用的是重跑那一道。
    """
    target: Any = validator
    while isinstance(target, partial):
        target = target.func

    module = getattr(target, "__module__", "") or ""
    qualname = getattr(target, "__qualname__", "") or type(target).__name__
    rule_id = f"{module}.{qualname}" if module else qualname

    try:
        source = inspect.getsource(target)
    except (OSError, TypeError):
        source = f"{rule_id}:{repr(target)}"
    return rule_id, "v" + hashlib.sha256(source.encode("utf-8")).hexdigest()[:12]


def verdict_of(outcome: CheckOutcome) -> str:
    """把 `CheckOutcome` 归一成可比较的字符串结论。"""
    return VERDICT_OK if outcome.ok else (outcome.kind or "unknown")


class MalformedCertificate(ValueError):
    """证书字段不全 / 类型不对 / 版本不支持 —— **一律不可信**，不降级采信。"""


@dataclass(frozen=True)
class EvidenceCertificate:
    """一小段**能被不信任的第三方重算**的证据。"""

    task_id: str
    subject_digest: str
    rule_id: str
    rule_version: str
    verdict: str
    verifiable: bool
    producer: str
    cert_version: int = CERT_VERSION

    def to_payload(self) -> dict[str, Any]:
        return {
            "cert_version": self.cert_version,
            "task_id": self.task_id,
            "subject_digest": self.subject_digest,
            "rule_id": self.rule_id,
            "rule_version": self.rule_version,
            "verdict": self.verdict,
            "verifiable": self.verifiable,
            "producer": self.producer,
        }

    @classmethod
    def from_payload(cls, payload: Any) -> "EvidenceCertificate":
        """严格解析。**不支持版本直接拒** —— 解析到一半的证书比没有更危险。"""
        if not isinstance(payload, dict):
            raise MalformedCertificate("证据证书必须是 JSON 对象")
        required = (
            "cert_version", "task_id", "subject_digest", "rule_id",
            "rule_version", "verdict", "verifiable", "producer",
        )
        missing = [k for k in required if k not in payload]
        if missing:
            raise MalformedCertificate(f"证据证书缺字段: {missing}")

        version = payload["cert_version"]
        if not isinstance(version, int) or version != CERT_VERSION:
            raise MalformedCertificate(
                f"不支持的证据证书版本 {version!r}（本实现只认 {CERT_VERSION}）"
            )
        for name in (
            "task_id", "subject_digest", "rule_id", "rule_version", "verdict", "producer"
        ):
            value = payload[name]
            if not isinstance(value, str) or not value.strip():
                raise MalformedCertificate(
                    f"证据证书.{name} 必须是非空字符串，实际 {value!r}"
                )
        if not isinstance(payload["verifiable"], bool):
            raise MalformedCertificate(
                f"证据证书.verifiable 必须是布尔值，实际 {payload['verifiable']!r}"
            )
        return cls(
            task_id=payload["task_id"],
            subject_digest=payload["subject_digest"],
            rule_id=payload["rule_id"],
            rule_version=payload["rule_version"],
            verdict=payload["verdict"],
            verifiable=payload["verifiable"],
            producer=payload["producer"],
            cert_version=version,
        )

    def digest(self) -> str:
        """证书自身指纹（不含 `producer`，便于比对「同一条证据」）。"""
        body = json.dumps(
            {k: v for k, v in self.to_payload().items() if k != "producer"},
            sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        )
        return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()


def issue_evidence(
    *,
    task_id: str,
    answer: Any,
    outcome: CheckOutcome,
    validator: Callable[[Any], CheckOutcome],
    producer: str,
) -> EvidenceCertificate:
    """由**校验器一侧**签发证据。

    `producer` 是产出这条证据的校验者身份；它不是自由字段 ——
    校验时会比对它是否在本任务指派的校验者集合里。
    """
    rule_id, rule_version = rule_identity(validator)
    return EvidenceCertificate(
        task_id=task_id,
        subject_digest=subject_digest(answer),
        rule_id=rule_id,
        rule_version=rule_version,
        verdict=verdict_of(outcome),
        verifiable=bool(outcome.verifiable),
        producer=producer,
    )


@dataclass(frozen=True)
class EvidenceCheck:
    """一次证据校验的结果。`problems` 为空才算通过。"""

    ok: bool
    problems: tuple[str, ...] = field(default_factory=tuple)

    def __bool__(self) -> bool:  # 允许 `if check:`
        return self.ok

    def summary(self) -> str:
        return "通过" if self.ok else "；".join(self.problems)


def verify_evidence(
    cert: EvidenceCertificate,
    *,
    answer: Any,
    validator: Callable[[Any], CheckOutcome],
    task_id: str,
    allowed_producers: frozenset[str] | None = None,
) -> EvidenceCheck:
    """**重算**这条证据：答案摘要、规则身份与版本、以及结论本身。

    重放走 `evaluate_answer`（不是直接调 `validator`），
    这样 `None` / 空串这类前置判定与签发时**完全一致**。
    """
    problems: list[str] = []

    if cert.cert_version != CERT_VERSION:
        problems.append(f"证书版本 {cert.cert_version} 不支持（只认 {CERT_VERSION}）")

    if cert.task_id != task_id:
        problems.append(f"证书属于任务 {cert.task_id!r}，当前任务 {task_id!r}")

    if allowed_producers is not None and cert.producer not in allowed_producers:
        problems.append(
            f"证书产出者 {cert.producer!r} 不是本任务指派的校验者"
            f"（指派的是 {sorted(allowed_producers)}）"
        )

    # **张冠李戴**：证书指的是不是这个答案
    expected_subject = subject_digest(answer)
    if cert.subject_digest != expected_subject:
        problems.append(
            f"证据指向的答案摘要 {cert.subject_digest[:24]}… 与实际答案 "
            f"{expected_subject[:24]}… 不符"
        )

    # **换规则**：是不是同一条规则、同一个版本
    rule_id, rule_version = rule_identity(validator)
    if cert.rule_id != rule_id:
        problems.append(f"证据来自规则 {cert.rule_id!r}，当前规则 {rule_id!r}")
    if cert.rule_version != rule_version:
        problems.append(
            f"证据来自规则版本 {cert.rule_version}，当前是 {rule_version}（规则被改过）"
        )

    # **凭空编造**：在本地重跑这条规则
    if not problems:  # 前面已不可信时不再跑，避免给出误导性的第二个结论
        try:
            replayed = evaluate_answer(answer, validator)
        except Exception as exc:  # noqa: BLE001 - 规则自己崩了也是证据不成立
            problems.append(f"重算时规则异常：{exc}")
        else:
            actual = verdict_of(replayed)
            if actual != cert.verdict:
                problems.append(f"重算得到 {actual!r}，证据声称 {cert.verdict!r}")
            if bool(replayed.verifiable) != cert.verifiable:
                problems.append(
                    f"重算得到 verifiable={replayed.verifiable}，证据声称 {cert.verifiable}"
                )

    return EvidenceCheck(ok=not problems, problems=tuple(problems))
