"""Phase 4B：严格版 dispute verification 的确定性回归（HUMAN 授权 A·严格版）。

必须**同时**成立的两条：
  (1) R106 形态：pre_accept 已机械证明交付物存在非空 + Reviewer 无证据主张"交付物为空"
      ⇒ dispute verification 使用 authoritative fact ⇒ objection **REJECTED**（不再阻断）；
  (2) C11b 冻结语义：无证据且**无法机械证明/反驳**的 blocking objection
      ⇒ 保持 **UNRESOLVED + blocking**（**不得**自动降级为 non-blocking）。

不引入第二 Reviewer / 第二 ReviewGate / 第二 terminal authority；不修改 C11b 冻结测试。
"""

import io
import os
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import review_gate as rg                                                    # noqa: E402
import vdc_run                                                              # noqa: E402

POLICY = vdc_run.default_policy()


class WS:
    def __init__(self, root):
        self.root = root

    def resolve(self, rel, must_exist=False):
        return os.path.join(self.root, rel)


def _ws_with_cli(size_ok=True):
    root = tempfile.mkdtemp(prefix="dispute_test_ws_")
    os.makedirs(os.path.join(root, "src"), exist_ok=True)
    p = os.path.join(root, "src", "cli.py")
    with io.open(p, "w", encoding="utf-8") as f:
        f.write("print('cli')\n" if size_ok else "")
    return WS(root)


def _obj(claim, oid="R-0001", severity="blocking"):
    return {"objection_id": oid, "severity": severity, "claim": claim,
            "affected_part": "deliverables: src/cli.py", "evidence": {"kind": "none"}, "reason": ""}


def _pre_ok():
    return {"ok": True, "issues": [], "notes": [], "evidence_results": []}


CONTRACT = {"deliverables": ["src/cli.py"], "changed_resources": ["src/cli.py"]}


# ---------------- (1) R106 案例：机械反驳 ⇒ REJECTED ----------------

def test_r106_unsubstantiated_missing_claim_is_mechanically_refuted():
    ws = _ws_with_cli()
    o = _obj("最终交付工件为空，未提供任务契约要求的 `src/cli.py`")
    rg.judge_objection(o, "", POLICY, cwd=ws.root, dispute_verifier=None,
                       pre=_pre_ok(), contract=CONTRACT, ws=ws)
    assert o["status"] == rg.OBJ_REJECTED, ("交付物存在且非空 + pre_accept.ok ⇒ 必须 REJECTED", o)
    d = o["dispute"]
    assert d["result"] == "refuted" and d["source"] == "workspace+pre_accept"
    assert d["provenance"] == "review_gate.dispute_verify_from_facts"
    assert d["final_status"] == rg.OBJ_REJECTED
    for k in ("objection_id", "claim", "requested", "source", "check", "result",
              "provenance", "final_status"):
        assert k in d, ("dispute provenance 必须完整记录 %s" % k, d)


def test_refuted_objection_does_not_block_decision():
    """REJECTED 的 objection 不得出现在 unresolved_blocking 里（ReviewGate 仍自行裁决）。"""
    ws = _ws_with_cli()
    o = _obj("交付物为空")
    rg.judge_objection(o, "", POLICY, cwd=ws.root, pre=_pre_ok(), contract=CONTRACT, ws=ws)
    blocking = [x for x in [o] if x["severity"] == "blocking"
                and x["status"] in (rg.OBJ_VALIDATED, rg.OBJ_UNRESOLVED, rg.OBJ_OPEN)]
    assert blocking == [], ("REJECTED 不得阻断", blocking)


# ---------------- (2) C11b 冻结语义必须原样保留 ----------------

def test_c11b_unverifiable_objection_stays_unresolved_and_blocking():
    ws = _ws_with_cli()
    o = _obj("TypeError 回退路径会使 AUTO_APPLY_TO_SOURCE=False 无法由 CLI 保证")
    calls = {"n": 0}

    def _verifier(_obj):
        calls["n"] += 1
        return None                      # 无法产出机器证据

    rg.judge_objection(o, "", POLICY, cwd=ws.root, dispute_verifier=_verifier,
                       pre=_pre_ok(), contract=CONTRACT, ws=ws)
    assert o["status"] == rg.OBJ_UNRESOLVED, ("无法机械判定 ⇒ 保持 UNRESOLVED", o)
    assert o["severity"] == "blocking"
    assert calls["n"] == 1, "每条 objection 最多一次 dispute verification"
    d = o["dispute"]
    assert d["result"] == "undetermined" and d["final_status"] == rg.OBJ_UNRESOLVED
    blocking = [x for x in [o] if x["severity"] == "blocking"
                and x["status"] in (rg.OBJ_VALIDATED, rg.OBJ_UNRESOLVED, rg.OBJ_OPEN)]
    assert len(blocking) == 1, "无证据且不可判定的 blocking 异议必须仍然阻断"


def test_dispute_is_bounded_to_one_attempt_per_objection():
    ws = _ws_with_cli()
    o = _obj("无法判定的主张")
    calls = {"n": 0}

    def _verifier(_obj):
        calls["n"] += 1
        return None

    rg.judge_objection(o, "", POLICY, cwd=ws.root, dispute_verifier=_verifier,
                       pre=_pre_ok(), contract=CONTRACT, ws=ws)
    # 同一 objection 对象再次判定：不得重复 dispute
    rg.judge_objection(o, "", POLICY, cwd=ws.root, dispute_verifier=_verifier,
                       pre=_pre_ok(), contract=CONTRACT, ws=ws)
    assert calls["n"] == 1, ("同一条 objection 不得重复 dispute（除非实质变化）", calls)


# ---------------- (3) 证据生产者：只产出机器证据，两类结果 ----------------

def test_verifier_evidence_supporting_objection_validates_it():
    ws = _ws_with_cli()
    o = _obj("CLI 对未知参数会静默忽略而不是报错")

    def _verifier(_obj):
        return {"evidence": {"kind": "command", "target": "python -c \"raise SystemExit(1)\""}}

    rg.judge_objection(o, "", POLICY, cwd=ws.root, dispute_verifier=_verifier,
                       pre=_pre_ok(), contract=CONTRACT, ws=ws)
    assert o["status"] == rg.OBJ_VALIDATED, ("机器证据失败 ⇒ 支持异议 ⇒ 仍阻断", o)
    assert o["dispute"]["result"] == "supported"


def test_verifier_evidence_refuting_objection_rejects_it():
    ws = _ws_with_cli()
    o = _obj("CLI 对未知参数会静默忽略而不是报错")

    def _verifier(_obj):
        return {"evidence": {"kind": "command", "target": "python -c \"pass\""}}

    rg.judge_objection(o, "", POLICY, cwd=ws.root, dispute_verifier=_verifier,
                       pre=_pre_ok(), contract=CONTRACT, ws=ws)
    assert o["status"] == rg.OBJ_REJECTED, ("机器证据通过 ⇒ 反驳异议 ⇒ 不阻断", o)
    assert o["dispute"]["result"] == "refuted"


# ---------------- (4) 交付物确实缺失时：机器事实支持 ⇒ 仍阻断 ----------------

def test_genuinely_missing_deliverable_supports_objection():
    ws = _ws_with_cli(size_ok=False)     # 空文件
    o = _obj("最终交付工件为空")
    rg.judge_objection(o, "", POLICY, cwd=ws.root, pre={"ok": True, "issues": []},
                       contract=CONTRACT, ws=ws)
    assert o["status"] == rg.OBJ_VALIDATED, ("交付物为空 ⇒ 机器事实支持异议", o)
    assert o["dispute"]["result"] == "supported"
