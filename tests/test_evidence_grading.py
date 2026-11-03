# -*- coding: utf-8 -*-
"""证据分级回归测试（对应评审第 06 条）。

四类证据：
  有效     能代回约束并通过复核
  无关     与主张无关
  伪造     格式看起来对，但复核不通过
  矛盾     两条证据给出互斥取值
"""

import pytest

from ohcobid.protocol.evidence import (
    EvidenceLevel,
    EvidenceVerdict,
    assess,
    detect_conflict,
)

FIELDS = ("x", "y", "z")


def _check_equation(evidence) -> bool:
    """把 {"x":..,"y":..,"z":..} 代回**三个**方程一起复核。

    注意：只核第一个方程是不够的——错误的答案 {x:1,y:5,z:5} 恰好满足
    x + 2y + 3z = 26（1+10+15=26），它错在第二个方程（2x-y+z 应为 8 而实际为 2）。
    这个坑正好说明「证据分级必须核全部约束」。
    """
    try:
        d = evidence if isinstance(evidence, dict) else __import__("json").loads(evidence)
        x, y, z = float(d["x"]), float(d["y"]), float(d["z"])
        checks = (
            abs((x + 2 * y + 3 * z) - 26.0) < 1e-6,
            abs((2 * x - y + z) - 8.0) < 1e-6,
            abs((3 * x + y - 2 * z) - 5.0) < 1e-6,
        )
        return all(checks)
    except Exception:
        return False


def test_valid_evidence_reaches_sufficient():
    good = {"x": 3.5666666666666664, "y": 3.9666666666666663, "z": 4.833333333333333}
    a = assess(good, claim_fields=FIELDS, check=_check_equation)
    assert a.level is EvidenceLevel.SUFFICIENT
    assert a.verdict == EvidenceVerdict.OK


def test_absent_evidence_is_insufficient():
    for empty in (None, "", "   ", [], {}):
        a = assess(empty, claim_fields=FIELDS, check=_check_equation)
        assert a.level is EvidenceLevel.ABSENT
        assert a.verdict == EvidenceVerdict.INSUFFICIENT


def test_irrelevant_evidence_is_rejected_even_if_well_formed():
    # 格式完全合法，但没有引用任何主张字段
    a = assess('{"foo": 1, "bar": 2}', claim_fields=FIELDS, check=_check_equation)
    assert a.level is EvidenceLevel.PRESENT
    assert a.verdict == EvidenceVerdict.INSUFFICIENT
    assert "无关" in a.reason


def test_forged_evidence_fails_deterministic_check():
    # 看起来像答案，代回方程不成立
    fake = {"x": 1, "y": 5, "z": 5}
    a = assess(fake, claim_fields=FIELDS, check=_check_equation)
    assert a.level is EvidenceLevel.VERIFIABLE
    assert a.verdict == EvidenceVerdict.CONFLICT


def test_verifiable_without_check_is_not_sufficient():
    a = assess({"x": 1, "y": 2, "z": 3}, claim_fields=FIELDS, check=None)
    assert a.level is EvidenceLevel.VERIFIABLE
    assert a.verdict == EvidenceVerdict.INSUFFICIENT


def test_unverifiable_text_is_flagged_separately():
    # 引用了字段名，但内容无法用程序复核
    a = assess("x 的值大约是对的（我算过）", claim_fields=FIELDS, check=_check_equation)
    assert a.verdict is not None
    assert a.verdict != EvidenceVerdict.OK


def test_check_exception_is_unverifiable_not_pass():
    def boom(_ev):
        raise RuntimeError("规则坏了")

    a = assess({"x": 1, "y": 2, "z": 3}, claim_fields=FIELDS, check=boom)
    assert a.verdict == EvidenceVerdict.UNVERIFIABLE


def test_conflict_detection_between_evidence_items():
    ok, why = detect_conflict([{"x": 1}, {"x": 2}])
    assert ok and "x" in why


def test_no_conflict_when_values_agree():
    ok, _ = detect_conflict([{"x": 1}, {"x": 1.0}])
    assert not ok


def test_levels_are_strictly_ordered():
    assert EvidenceLevel.ABSENT < EvidenceLevel.PRESENT < EvidenceLevel.RELEVANT
    assert EvidenceLevel.RELEVANT < EvidenceLevel.VERIFIABLE < EvidenceLevel.SUFFICIENT
