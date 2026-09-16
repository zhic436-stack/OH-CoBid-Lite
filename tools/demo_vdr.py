#!/usr/bin/env python3
"""VDR 最小可运行 demo（离线、确定性、**不调用任何 LLM、不读写 results/**）。

它要证明的一件事（用户拍板的验收目标）：

    发现有效反对 → 修正 → 再验证 → 解除阻断     这个闭环成立

四个场景：
  A 闭环成立        ：可验证异议 → 修正 → 再验证通过 → 解除阻断 → 允许 Lock
  B 不可验证不阻断  ：validator 自身异常 → F3 → DISPUTED → 记录但**不阻断**
                      （对照：既有 G3 会把 DISPUTED 一律标成 lock_disputed）
  C 修正无效 → 阻断 ：异议有效但修正拿不出合格结果 → 未解决 → 不允许 Lock
  D 阈值语义（合成）：手工构造 severity=0.5 的已验证异议 → 权重不足 → 不阻断

用法：python tools/demo_vdr.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind  # noqa: E402
from ohcobid.protocol import vdr  # noqa: E402

LINE = "=" * 78
THIN = "-" * 78


def banner(title: str) -> None:
    print()
    print(LINE)
    print(title)
    print(LINE)


def json_array_validator(answer: Any) -> CheckOutcome:
    """真实场景里会有的规则校验器：答案必须是 JSON 数组。"""
    try:
        data = json.loads(answer) if isinstance(answer, str) else answer
    except Exception as exc:  # noqa: BLE001
        return CheckOutcome(ok=False, kind=FatalErrorKind.F1_SCHEMA, reason="不是合法 JSON：" + str(exc))
    if not isinstance(data, list):
        return CheckOutcome(ok=False, kind=FatalErrorKind.F1_SCHEMA, reason="顶层不是 JSON 数组")
    return CheckOutcome(ok=True)


def broken_validator(_answer: Any) -> CheckOutcome:
    """模拟校验器自己坏了：属于 F3 执行类问题，判为不可验证。"""
    raise RuntimeError("校验器不可用（模拟 F3）")


def show(record: vdr.VDRRecord, note: str = "") -> None:
    print()
    print("原方案 original proposal     : " + repr(record.original_answer))
    print("提出者 proposer              : " + record.proposer)
    print()
    print("异议 objections              :")
    if not record.objections:
        print("    （无）")
    for o in record.objections:
        print(
            "    {0}  {1} 对 {2}  [{3}]  severity={4:.2f}".format(
                o.objection_id, o.source_agent, o.target_agent, o.category, o.severity
            )
        )
        print("        主张: " + o.claim)
        print("        生命周期: " + " → ".join(o.history))
    print()
    print("修正 revision                : " + repr(record.revision))
    print("再验证 re-verification       : " + json.dumps(record.revalidation, ensure_ascii=False))
    print()
    print("轮数 rounds                  : {0}".format(record.rounds))
    print("修正尝试 resolution_attempts : {0}".format(record.resolution_attempts))
    print("已检出 detected              : {0}".format(record.detected_count))
    print("已解决 resolved              : {0}".format(record.resolved_count))
    rate = record.detected_and_resolved_rate
    print("检出-解决率 (主指标)         : {0}".format("n/a（无有效异议）" if rate is None else "{0:.0%}".format(rate)))
    print("锁定前未解决 unresolved      : {0}".format(record.unresolved_at_lock))
    print("不可验证分歧 disputed        : {0}".format(record.disputed))
    verdict = "允许 Lock（无未解决的有效反对）" if record.lock_allowed else "阻断 Lock（存在未解决的有效反对）"
    print("判定                         : " + verdict)
    if note:
        print("说明                         : " + note)


def g3_reference(has_objection: bool, has_disputed: bool) -> str:
    """既有 G3 在同输入下的行为（不 import cobid，只按 locking.py 的语义复述）。"""
    if has_objection or has_disputed:
        return "lock_disputed（锁定并标记异议，但不解决）"
    return "lock"


def main() -> int:
    print("VDR · Verifiable Disagreement Resolution（可验证分歧闭环）最小 demo")
    print("离线运行 · 不调用 LLM · 不读写 results/ · 纯规则判定")

    # ---------------- 场景 A ----------------
    banner("场景 A · 闭环成立：可验证异议 → 修正 → 再验证 → 解除阻断")
    rec_a = vdr.run_vdr(
        task_id="demo_rule_conflict",
        proposer="agent_A",
        original_answer="答案是 1 和 4",
        checkers=["agent_B", "agent_C"],
        validator=json_array_validator,
        revise=lambda _o, _a: '["1", "4"]',
    )
    show(rec_a)
    print()
    print("对照 G3（同输入）            : " + g3_reference(True, False))

    # ---------------- 场景 B ----------------
    banner("场景 B · 不可验证的反对：记录但不阻断（反对者举证原则）")
    rec_b = vdr.run_vdr(
        task_id="demo_validator_broken",
        proposer="agent_A",
        original_answer='["1", "4"]',
        checkers=["agent_B", "agent_C"],
        validator=broken_validator,
        revise=lambda _o, _a: '["1", "4"]',
    )
    show(rec_b, note="校验器自身异常 → F3 → 不可验证 → 不阻断：拿不出证据的反对不阻止收敛")
    print()
    print("对照 G3（同输入）            : " + g3_reference(False, True))

    # ---------------- 场景 C ----------------
    banner("场景 C · 修正拿不出合格结果：阻断 Lock")
    rec_c = vdr.run_vdr(
        task_id="demo_unresolved",
        proposer="agent_A",
        original_answer="答案是 1 和 4",
        checkers=["agent_B", "agent_C"],
        validator=json_array_validator,
        revise=lambda _o, _a: None,
    )
    show(rec_c, note="修正失败 → 异议归档且不可重开 → 未解决 → 不允许 Lock")

    # ---------------- 场景 D ----------------
    banner("场景 D · 阈值语义（合成样例：severity × reliability × domain_match）")
    synthetic = vdr.Objection(
        objection_id="O-synthetic",
        task_id="demo_threshold",
        source_agent="agent_B",
        target_agent="agent_A",
        round=1,
        category="synthetic",
        claim="合成样例：严重度不足的已验证异议",
        severity=0.5,
        verification_method="rule:synthetic",
        evidence_ref="synthetic",
        status=vdr.ObjectionStatus.VALIDATED,
        history=[
            vdr.ObjectionStatus.OPEN,
            vdr.ObjectionStatus.VERIFYING,
            vdr.ObjectionStatus.VALIDATED,
        ],
    )
    print()
    print("severity=0.50  reliability=1.00  domain_match=1.00 → effective_weight=0.50")
    print("threshold=0.60 → is_blocking = {0}".format(vdr.is_blocking(synthetic)))
    print("reliability=0.80（仅 G4_reliability 扩展臂口径）→ effective_weight=0.40 → is_blocking = {0}".format(
        vdr.is_blocking(synthetic, reliability=0.8)
    ))
    print()
    print("必须说清的边界：当前数据里 OBJECTION 的 severity 都 >= 0.6（F2=1.0 / F1=0.9 / F4=0.8），")
    print("所以 v1 的阻断门槛实际由「可验证性」把关，severity 的区分能力要等类别更细才生效。")
    print("这条已写进设计的残留反对，demo 里不假装它有效。")

    # ---------------- 汇总 ----------------
    banner("汇总：VDR 相对 G3 到底多做了什么")
    rows = [
        ("A 闭环成立", "lock_disputed（不解决）", "lock（异议 RESOLVED）", "1 次修正"),
        ("B 不可验证", "lock_disputed", "lock（DISPUTED 不阻断）", "0 次修正"),
        ("C 修正无效", "lock_disputed", "阻断 Lock（未解决 = 1）", "1 次修正"),
    ]
    print("{0:<12} {1:<26} {2:<28} {3}".format("场景", "G3 行为", "VDR 行为", "修正调用"))
    print(THIN)
    for row in rows:
        print("{0:<12} {1:<26} {2:<28} {3}".format(*row))
    print()
    print("结论：G3 是「检出并标记」，VDR 是「检出 → 修正 → 再验证 → 解除或确认阻断」。")
    print("      目标不是让所有 Agent 达成共识，而是要求关键有效反对被验证并闭环解决。")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
