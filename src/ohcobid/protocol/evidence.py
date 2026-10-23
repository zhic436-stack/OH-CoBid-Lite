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

import json
import re
from dataclasses import dataclass
from enum import IntEnum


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