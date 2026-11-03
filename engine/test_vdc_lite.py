"""VDC-Lite v1 离线单测：全部用 mock，不产生真实模型调用。"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vdc_lite as vdc


class FakeChat:
    def __init__(self, plan="P0", objections=None, verdicts=None):
        self.plan = plan
        self.objections = objections or {}
        self.verdicts = verdicts or {}
        self.calls = []

    def __call__(self, agent, messages, temperature=0.3, **kw):
        sysm = messages[0]["content"] if messages[0].get("role") == "system" else ""
        aid = agent["agent_id"]
        self.calls.append(aid)
        if sysm == vdc.SYS_PLAN:
            return self.plan, {"prompt_tokens": 10, "completion_tokens": 5}
        if sysm == vdc.SYS_CRITIQUE:
            return json.dumps(self.objections.get(aid, []), ensure_ascii=False), {}
        if sysm == vdc.SYS_REPAIR:
            return self.plan + " / 已修订", {}
        v = self.verdicts.get(aid, "REJECTED")
        if isinstance(v, list):
            v = v.pop(0) if v else "REJECTED"
        return json.dumps({"verdict": v, "reason": "mock"}, ensure_ascii=False), {}


def mk_agents():
    def a(i, fam):
        return {"agent_id": i, "model": "m", "family": fam, "base": "http://x", "key": "k"}
    return {"p": a("p", "openai-gpt"), "c1": a("c1", "openai-gpt"),
            "c2": a("c2", "zhipu-glm"), "v1": a("v1", "zhipu-glm"),
            "v2": a("v2", "openai-gpt"), "v3": a("v3", "openai-gpt")}


def mk_cfg(critics=None):
    return {"planner": "p", "critics": ["c1", "c2"] if critics is None else critics,
            "verifiers": ["v1", "v2", "v3"],
            "policy": {"max_escalation": 1, "max_repair_rounds": 2,
                       "allowed_kinds": ["command", "rule", "none"],
                       "command_allow_prefix": ["python "],
                       "command_denylist": ["rm ", "|"],
                       "command_timeout_s": 10}}


def obj(sev="major", ev=None, raiser="c2", claim="这里有缺陷"):
    return {"claim": claim, "severity": sev, "evidence": ev or {"kind": "none"}}


def quiet(*a, **k):
    pass


# ---------- 硬约束 1：异构按族算 ----------

def test_same_family_critics_abort():
    r = vdc.run_vdc("T", mk_cfg(["c1", "v2"]), mk_agents(), FakeChat(), log=quiet)
    assert r["state"] == "ABORTED"
    assert "同族" in r["reason"]


def test_critics_must_be_at_least_one():
    r = vdc.run_vdc("T", mk_cfg([]), mk_agents(), FakeChat(), log=quiet)
    assert r["state"] == "ABORTED"
    assert "至少需要 1 个" in r["reason"]


def test_single_critic_is_allowed():
    # Level 1 就是 1 个 Critic，不能因为数量不是 2 就拒绝。
    fc = FakeChat(objections={"c2": [obj(ev={"kind": "none"})]},
                  verdicts={"v1": ["VALIDATED", "REJECTED"]})
    r = vdc.run_vdc("T", mk_cfg(["c2"]), mk_agents(), fc, log=quiet)
    assert r["state"] == "LOCK_RESOLVED"


# ---------- Evidence Gate ----------

def test_evidence_check():
    p = mk_cfg()["policy"]
    assert vdc.evidence_check({"kind": "none"}, p)[0] is True

    assert vdc.evidence_check({"kind": "sql"}, p)[0] is False

    assert vdc.evidence_check({"kind": "rule", "target": "no_placeholder"}, p)[0] is True

    assert vdc.evidence_check({"kind": "rule", "target": "nope"}, p)[0] is False

    assert vdc.evidence_check({"kind": "command", "target": "python -c 1"}, p)[0] is True

    assert vdc.evidence_check({"kind": "command", "target": "rm -rf /"}, p)[0] is False

    assert vdc.evidence_check({"kind": "command", "target": "python x | grep y"}, p)[0] is False

    assert vdc.evidence_check({"kind": "command", "target": "node x.js"}, p)[0] is False


def test_illegal_evidence_downgrades_to_none():
    o = obj(ev={"kind": "command", "target": "rm -rf /"})
    o.update({"objection_id": "O-1", "raised_by": "c2", "verdicts": [],
              "evidence_eligible": None, "evidence_result": None, "reason": "", "repair_round": 0})
    vdc.verify_objection(o, "S", "T", list(mk_agents().values()), FakeChat(verdicts={"v1": "REJECTED"}),
                         vdc.new_counter(), mk_cfg()["policy"])
    assert o["evidence_eligible"] is False
    assert o["evidence_result"]["kind"] == "none"
    assert "不合法" in o["reason"]


def test_rule_evidence_executes():
    o = obj(ev={"kind": "rule", "target": "no_placeholder"})
    o.update({"objection_id": "O-1", "raised_by": "c2", "verdicts": [],
              "evidence_eligible": None, "evidence_result": None, "reason": "", "repair_round": 0})
    vdc.verify_objection(o, "干净方案", "T", list(mk_agents().values()), FakeChat(),
                         vdc.new_counter(), mk_cfg()["policy"])
    assert o["evidence_result"]["executed"] is True
    assert o["evidence_result"]["passed"] is True


# ---------- 科学口径：kind=none 永远不能叫 VERIFIED ----------

def test_kind_none_grade_is_reviewed_not_verified():
    fc = FakeChat(objections={"c2": [obj(ev={"kind": "none"})]},
                  verdicts={"v1": ["VALIDATED", "REJECTED"]})
    r = vdc.run_vdc("T", mk_cfg(), mk_agents(), fc, log=quiet)
    assert r["state"] == "LOCK_RESOLVED"
    assert r["verification_grade"] == "REVIEWED"
    assert r["verification_grade"] != "VERIFIED"


def test_machine_evidence_grade_is_verified():
    fc = FakeChat(objections={"c2": [obj(ev={"kind": "rule", "target": "no_placeholder"})]},
                  verdicts={"v1": "REJECTED"})
    r = vdc.run_vdc("T", mk_cfg(), mk_agents(), fc, log=quiet)
    assert r["objections_rejected"] == 1
    assert r["verification_grade"] == "VERIFIED"


# ---------- 终止条件与终态 ----------

def test_blocking_unresolved_blocks_execution():
    fc = FakeChat(objections={"c2": [obj(sev="blocking")]},
                  verdicts={"v1": "VALIDATED", "v2": "VALIDATED"})
    r = vdc.run_vdc("T", mk_cfg(), mk_agents(), fc, log=quiet)
    assert r["state"] == "LOCK_DISPUTED"
    assert r["execution_allowed"] is False
    assert len(r["unresolved_objections"]) == 1
    u = r["unresolved_objections"][0]
    for k in ("objection_id", "raised_by", "evidence_proposed", "evidence_result",
              "verdicts", "repair_rounds_done", "why_unresolved", "affected_part"):
        assert k in u, k
    assert u["repair_rounds_done"] == 2


def test_nonblocking_disputed_allows_execution():
    fc = FakeChat(objections={"c2": [obj(sev="major")]},
                  verdicts={"v1": "VALIDATED"})
    r = vdc.run_vdc("T", mk_cfg(), mk_agents(), fc, log=quiet)
    assert r["state"] == "LOCK_DISPUTED"
    assert r["execution_allowed"] is True


def test_repair_resolves_objection():
    fc = FakeChat(objections={"c2": [obj(ev={"kind": "rule", "target": "no_placeholder"})]},
                  verdicts={"v1": ["VALIDATED", "REJECTED"]})
    r = vdc.run_vdc("T", mk_cfg(), mk_agents(), fc, log=quiet)
    assert r["objections_resolved"] == 1
    assert r["state"] == "LOCK_RESOLVED"
    assert "已修订" in r["final_scheme"]


def test_no_objections():
    r = vdc.run_vdc("T", mk_cfg(), mk_agents(), FakeChat(), log=quiet)
    assert r["state"] == "LOCK_RESOLVED"
    assert r["verification_grade"] == "REVIEWED"
    assert r["objections_total"] == 0


# ---------- CONFLICTED 的出口 ----------

def test_conflict_escalates_to_third_judge():
    agents = mk_agents()
    o = obj(sev="blocking")
    o.update({"objection_id": "O-1", "raised_by": "c2", "verdicts": [],
              "evidence_eligible": None, "evidence_result": None, "reason": "", "repair_round": 0})
    fc = FakeChat(verdicts={"v1": "VALIDATED", "v2": "REJECTED", "v3": "VALIDATED"})
    vdc.verify_objection(o, "S", "T", [agents["v1"], agents["v2"], agents["v3"]],
                         fc, vdc.new_counter(), mk_cfg()["policy"])
    assert len(o["verdicts"]) == 3
    assert o["status"] == "VALIDATED"
    assert "升级" in o["reason"]


def test_conflict_without_budget_is_unresolved():
    agents = mk_agents()
    o = obj(sev="blocking")
    o.update({"objection_id": "O-1", "raised_by": "c2", "verdicts": [],
              "evidence_eligible": None, "evidence_result": None, "reason": "", "repair_round": 0})
    fc = FakeChat(verdicts={"v1": "VALIDATED", "v2": "REJECTED"})
    vdc.verify_objection(o, "S", "T", [agents["v1"], agents["v2"]],
                         fc, vdc.new_counter(), mk_cfg()["policy"])
    assert o["status"] == "UNRESOLVED"
    assert "无升级预算" in o["reason"]


# ---------- 成本记账 ----------

def test_cost_is_counted():
    fc = FakeChat(objections={"c2": [obj()]}, verdicts={"v1": "REJECTED"})
    r = vdc.run_vdc("T", mk_cfg(), mk_agents(), fc, log=quiet)
    assert r["cost"]["calls"] == len(fc.calls)
    assert r["cost"]["tokens_in"] >= 0
    assert "c2" in r["cost"]["per_agent"]


def test_critic_call_failure_aborts():
    class Boom(FakeChat):
        def __call__(self, agent, messages, temperature=0.3, **kw):
            sysm = messages[0]["content"] if messages[0].get("role") == "system" else ""
            if sysm == vdc.SYS_CRITIQUE and agent["agent_id"] == "c2":
                raise RuntimeError("404 Not Found")
            return FakeChat.__call__(self, agent, messages, temperature, **kw)

    r = vdc.run_vdc("T", mk_cfg(), mk_agents(), Boom(), log=quiet)
    assert r["state"] == "ABORTED"
    assert r["critic_errors"][0]["agent_id"] == "c2"
    assert "拒绝假装有异构" in r["reason"]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    ok = 0
    for fn in fns:
        try:
            fn()
            print("PASS  " + fn.__name__)
            ok += 1
        except Exception as e:
            import traceback
            print("FAIL  " + fn.__name__ + " :: " + repr(e))
            traceback.print_exc()
    print(str(ok) + "/" + str(len(fns)) + " passed")
    sys.exit(0 if ok == len(fns) else 1)
