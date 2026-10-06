"""严格版 A 接线：judge_objection(dispute_verifier=...) 作为**证据生产者/执行者**。

授权边界（HUMAN 裁决原文）：
  * 只处理：blocking objection + (kind=none / evidence_eligible=false)
  * 结果只有三类：机器证据支持 ⇒ VALIDATED（仍阻断）；
                  机器证据反驳 ⇒ REJECTED（不阻断）；
                  无法机械证明任一边 ⇒ 保持 UNRESOLVED + blocking（**不得自动降级**）
  * 优先复用**已有确定性事实**（pre_accept / workspace / deliverables / evidence_results …），
    事实足够时**不花任何模型调用**；
  * dispute_verifier **不是**第二 Reviewer / 第二 ReviewGate / 第二 terminal authority，
    只产出机器可检证据提案，由既有 run_evidence 执行；
  * 不改动 C11b 冻结测试；每条 objection 最多一次 dispute verification。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
G = os.path.join(BASE, "review_gate.py")
s = io.open(G, encoding="utf-8").read()

HELPERS = '''
# ---------- dispute verification：证据生产者（非第二 Reviewer / 非第二权威） ----------

_MISS_MARKERS = ("为空", "不存在", "未提供", "缺失", "没有提供", "空文件",
                 "empty", "missing", "not exist", "does not exist", "no such", "absent")


def _deliverable_state(ws, names):
    """确定性交付物事实：存在性 / 是否文件 / 大小（零模型调用）。"""
    out = {}
    for n in names:
        n = str(n).strip()
        if not n:
            continue
        p = None
        try:
            p = ws.resolve(n)
        except Exception:                                       # noqa: BLE001
            p = None
        if not p:
            continue
        ex = os.path.exists(p)
        out[n] = {"exists": ex, "is_file": os.path.isfile(p),
                  "size": (os.path.getsize(p) if (ex and os.path.isfile(p)) else None)}
    return out


def dispute_verify_from_facts(obj, pre=None, contract=None, ws=None):
    """优先用**已有确定性事实**裁定（零模型调用）。

    outcome ∈ {"supported","refuted","undetermined"}
      supported   : 机器事实支持该 objection  ⇒ VALIDATED（仍阻断）
      refuted     : 机器事实反驳该 objection  ⇒ REJECTED（不阻断）
      undetermined: 现有事实不足以判定任一边 ⇒ 保持 UNRESOLVED（不降级）
    """
    claim = str(obj.get("claim") or "")
    if not claim:
        return {"outcome": "undetermined", "source": None, "check": None,
                "detail": "无 claim 可核查"}
    low = claim.lower()
    contract = contract or {}
    names = [str(x) for x in ((contract.get("deliverables") or [])
                              + (contract.get("changed_resources") or []))]
    state = _deliverable_state(ws, names) if (ws is not None and names) else {}
    if any(m in low for m in _MISS_MARKERS) and state:
        present = [k for k, v in state.items() if v.get("exists") and (v.get("size") or 0) > 0]
        absent = [k for k, v in state.items()
                  if (not v.get("exists")) or (v.get("size") or 0) == 0]
        pre_ok = bool((pre or {}).get("ok"))
        kinds = [str(i.get("kind")) for i in ((pre or {}).get("issues") or [])]
        if present and pre_ok and ("EMPTY_ARTIFACT" not in kinds) and ("NO_DELIVERABLE" not in kinds):
            return {"outcome": "refuted", "source": "workspace+pre_accept",
                    "check": ("deliverable_state=%s ; pre_accept.ok=True ; pre_issues=%s"
                              % (json.dumps(state, ensure_ascii=False), kinds)),
                    "detail": "预验收与 workspace 已机械证明交付物存在且非空，与该主张相矛盾"}
        if absent and not present:
            return {"outcome": "supported", "source": "workspace",
                    "check": "deliverable_state=%s" % json.dumps(state, ensure_ascii=False),
                    "detail": "workspace 机械确认交付物缺失或为空"}
    return {"outcome": "undetermined", "source": None, "check": None,
            "detail": "现有确定性事实不足以判定任一边"}


def _dispute_record(obj, source, check, outcome, provenance, extra=None):
    rec = {"objection_id": obj.get("objection_id"), "claim": obj.get("claim"),
           "requested": "dispute_verification", "source": source, "check": check,
           "result": outcome, "provenance": provenance, "final_status": None}
    if extra:
        rec.update(extra)
    obj["dispute"] = rec
    return rec


def _apply_dispute(obj, v):
    """把 dispute 结论落到 objection 状态（只有三类，绝不自动降级）。"""
    rec = _dispute_record(obj, v.get("source"), v.get("check"), v.get("outcome"),
                          "review_gate.dispute_verify_from_facts")
    if v["outcome"] == "supported":
        obj["status"] = OBJ_VALIDATED
        obj["reason"] += "机器事实支持这条异议（dispute verification：%s）" % v.get("check")
    elif v["outcome"] == "refuted":
        obj["status"] = OBJ_REJECTED
        obj["reason"] += "机器事实反驳这条异议（dispute verification：%s）" % v.get("check")
    else:
        obj["status"] = OBJ_UNRESOLVED
        obj["reason"] += "dispute verification 无法机械证明任一边 ⇒ 保持 UNRESOLVED（不降级）"
    rec["final_status"] = obj["status"]
    return obj
'''

if "def dispute_verify_from_facts" not in s:
    i = s.find("def judge_objection(")
    assert i != -1, "judge_objection not found"
    s = s[:i] + HELPERS.strip() + "\n\n\n" + s[i:]

# --- (1) judge_objection：签名 + UNRESOLVED 分支 ---
s = s.replace(
    "def judge_objection(obj, artifact_text, policy, cwd=None, dispute_verifier=None):",
    "def judge_objection(obj, artifact_text, policy, cwd=None, dispute_verifier=None,\n"
    "                    pre=None, contract=None, ws=None):", 1)

OLD_BRANCH = '''    if ev.get("kind") == "none" or not obj["evidence_result"].get("executed"):
        obj["status"] = OBJ_UNRESOLVED
        obj["reason"] += "没有可执行机器证据，程序不能判定它成立，也不会悄悄丢掉它"
        if dispute_verifier is not None:
            obj["reason"] += "（存在 dispute verifier，但本轮未启用）"
        return obj'''
assert s.count(OLD_BRANCH) == 1, "unresolved branch anchor"
NEW_BRANCH = '''    if ev.get("kind") == "none" or not obj["evidence_result"].get("executed"):
        # 严格版 dispute verification：只产出/复用**机器证据**，不表达意见。
        # 1) 复用已有确定性事实（零模型调用）
        _v = dispute_verify_from_facts(obj, pre=pre, contract=contract, ws=ws)
        if _v["outcome"] != "undetermined":
            return _apply_dispute(obj, _v)
        # 2) 有界证据生产者：blocking 异议最多一次，且只能产出机器可检证据提案
        if (dispute_verifier is not None and obj.get("severity") == "blocking"
                and not obj.get("dispute_attempted")):
            obj["dispute_attempted"] = 1
            _prop = None
            try:
                _prop = dispute_verifier(obj)
            except Exception as _e:                              # noqa: BLE001
                _prop = None
                obj["reason"] += "（dispute verifier 异常：%r）" % (_e,)
            _pev = (_prop or {}).get("evidence") if isinstance(_prop, dict) else None
            if _pev:
                _okp, _whyp = vdc_lite.evidence_check(_pev, policy)
                if _okp:
                    _res = run_evidence(_pev, artifact_text, policy, cwd=cwd)
                    if _res.get("executed"):
                        _out = ("supported" if _res.get("passed") is False else "refuted")
                        rec = _dispute_record(obj, "dispute_verifier",
                                              json.dumps(_pev, ensure_ascii=False), _out,
                                              "review_gate.judge_objection(dispute_verifier)",
                                              extra={"evidence_result": _res})
                        if _out == "supported":
                            obj["status"] = OBJ_VALIDATED
                            obj["reason"] += "dispute verifier 产出的机器证据支持这条异议"
                        else:
                            obj["status"] = OBJ_REJECTED
                            obj["reason"] += "dispute verifier 产出的机器证据反驳这条异议"
                        rec["final_status"] = obj["status"]
                        return obj
        # 3) 无法机械证明任一边 ⇒ 保持 UNRESOLVED + blocking（**不得自动降级**）
        obj["status"] = OBJ_UNRESOLVED
        obj["reason"] += ("没有可执行机器证据，且 dispute verification 无法机械证明任一边 ⇒ "
                          "保持 UNRESOLVED（不降级），程序既不判定它成立，也不会悄悄丢掉它")
        if "dispute" not in obj:
            _dispute_record(obj, None, None, "undetermined",
                            "review_gate.judge_objection", extra={"final_status": OBJ_UNRESOLVED})
            obj["dispute"]["final_status"] = OBJ_UNRESOLVED
        return obj'''
s = s.replace(OLD_BRANCH, NEW_BRANCH, 1)

# --- (2) 调用点：传入 dispute_verifier / pre / contract / ws ---
CALL_OLD = "            judge_objection(o, artifact_text, self.policy, cwd=ws.root)"
assert s.count(CALL_OLD) == 1, "call site anchor"
s = s.replace(CALL_OLD,
              "            judge_objection(o, artifact_text, self.policy, cwd=ws.root,\n"
              "                            dispute_verifier=self.dispute_verifier,\n"
              "                            pre=getattr(self, \"_pre\", None),\n"
              "                            contract=self.contract, ws=ws)", 1)

# --- (3) ReviewGate.__init__：接收并保存 dispute_verifier ---
s = s.replace("                 worker_steps=8, log_fn=print, policy=None):",
              "                 worker_steps=8, log_fn=print, policy=None, dispute_verifier=None):", 1)
s = s.replace("        self.policy = policy or vdc_run.default_policy()",
              "        self.policy = policy or vdc_run.default_policy()\n"
              "        self.dispute_verifier = dispute_verifier\n"
              "        self._pre = None", 1)

# --- (4) 记录 pre_accept 结果（供 dispute 复用已有确定性事实） ---
tree = ast.parse(s)
ins_at = None
for node in ast.walk(tree):
    if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
        f = node.value.func
        nm = getattr(f, "id", None) or getattr(f, "attr", None)
        if nm == "pre_accept":
            ins_at = node.end_lineno
lines = s.splitlines()
assert ins_at, "pre_accept assignment not found"
lines.insert(ins_at, "        self._pre = pre")
s = "\n".join(lines) + "\n"

ast.parse(s)
io.open(G, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", G], capture_output=True, text=True)
print("[patch] dispute verification wired; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-200:] if r.returncode else ""))

# --- 快速自检：R106 形态应被机器事实反驳；不可判定者保持 UNRESOLVED ---
sys.path.insert(0, BASE)
import json                                                    # noqa: E402
import tempfile                                                # noqa: E402
import review_gate as rg                                       # noqa: E402


class _WS:
    def __init__(self, root):
        self.root = root

    def resolve(self, rel, must_exist=False):
        return os.path.join(self.root, rel)


tmp = tempfile.mkdtemp(prefix="dispute_ws_")
os.makedirs(os.path.join(tmp, "src"), exist_ok=True)
with io.open(os.path.join(tmp, "src", "cli.py"), "w", encoding="utf-8") as f:
    f.write("print('ok')\n")

obj_refute = {"objection_id": "R-0001", "severity": "blocking", "claim": "最终交付工件为空，未提供 src/cli.py",
              "evidence": {"kind": "none"}, "reason": ""}
v = rg.dispute_verify_from_facts(obj_refute, pre={"ok": True, "issues": []},
                                 contract={"deliverables": ["src/cli.py"]}, ws=_WS(tmp))
print("R106 形态 ->", v["outcome"], "|", v["check"][:110])
assert v["outcome"] == "refuted", "交付物存在非空 ⇒ 必须机械反驳"

obj_undet = {"objection_id": "R-0002", "severity": "blocking",
             "claim": "TypeError 回退路径会使 AUTO_APPLY_TO_SOURCE=False 无法保证",
             "evidence": {"kind": "none"}, "reason": ""}
v2 = rg.dispute_verify_from_facts(obj_undet, pre={"ok": True, "issues": []},
                                  contract={"deliverables": ["src/cli.py"]}, ws=_WS(tmp))
print("不可判定形态 ->", v2["outcome"])
assert v2["outcome"] == "undetermined", "证据不足 ⇒ 必须保持 undetermined（不降级）"

tmp2 = tempfile.mkdtemp(prefix="dispute_ws2_")
v3 = rg.dispute_verify_from_facts(obj_refute, pre={"ok": True, "issues": []},
                                  contract={"deliverables": ["src/cli.py"]}, ws=_WS(tmp2))
print("交付物确实缺失 ->", v3["outcome"])
assert v3["outcome"] == "supported", "确实缺失 ⇒ 机器事实支持异议（仍阻断）"
print("[check] 三类结果语义正确（supported / refuted / undetermined）")
