"""2-2B CT-1..CT-18（可适用项）—— capability contract 回归。**real_provider_calls = 0。**

RC-C（CAPABILITY_TAXONOMY_CONTRACT_GAP）⇒ CT-7/CT-8（RC-A 专用）、CT-9（RC-B）、
CT-10（RC-E）不适用；其余逐项实现。CT-17/CT-18 属证据完整性，由
`finalize_2_2B.py` 机械核对（需要跨阶段前后对比）。
"""

import hashlib
import json
import os
import socket
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gateway                        # noqa: E402
import planner_dispatch as pd         # noqa: E402
import registry                       # noqa: E402
import team_builder as tb             # noqa: E402
import vdc_run                        # noqa: E402

FIX = os.path.join(HERE, "canary", "2-2", "fixtures")
RUN_2_2A = os.path.join(HERE, "canary", "2-2A", "2-2A-real-canary-20260928")
OBJECTIVE = open(os.path.join(FIX, "objective.txt"), encoding="utf-8").read()
REAL_CALLS = []


@pytest.fixture(autouse=True)
def _no_provider(monkeypatch):
    REAL_CALLS.clear()

    def _trip(*a, **kw):
        REAL_CALLS.append(1)
        raise AssertionError("ZERO_CALL_PREFLIGHT_LEAK")

    monkeypatch.setattr(gateway.request, "urlopen", _trip)
    monkeypatch.setattr(socket.socket, "connect", _trip)
    monkeypatch.setattr(socket.socket, "connect_ex", _trip)
    yield
    assert REAL_CALLS == []


def _site():
    doc, env = registry.load(), vdc_run.load_env()
    team, agents, _cfg = vdc_run.prepare(OBJECTIVE, forced_level=1)
    run_dir = json.load(open(os.path.join(RUN_2_2A, "evidence", "real-canary-result.json"),
                             encoding="utf-8"))["vdc"]["run_dir"]
    lock = json.load(open(os.path.join(run_dir, "result.json"), encoding="utf-8"))
    disp = json.load(open(os.path.join(run_dir, "orchestration", "dispatch.json"),
                          encoding="utf-8"))
    return doc, env, team, agents, lock, disp


def _avail(m):
    a = m.get("availability")
    return (a.get("status") if isinstance(a, dict) else a) == "AVAILABLE"


def test_CT1_CT2_CT3_replay_reproduces_T3_and_NO_ELIGIBLE_AGENT():
    """T3 的 required_capabilities 稳定复现；同一 validator 稳定判 NO_ELIGIBLE_AGENT。"""
    doc, _env, _team, _agents, lock, disp = _site()
    assert len(disp["tasks"]) == 6, "2-2A Planner 产出 6 个 task"
    t3 = next(t for t in disp["tasks"] if t["task_id"] == "T3")
    assert t3["required_capabilities"] == ["planning", "coding", "reasoning"]
    v = pd.validate_all(disp["tasks"], {}, lock.get("final_scheme") or "", doc,
                        lock.get("ledger") or [], worker_role="worker")
    nea = [i for i in v["issues"] if i["kind"] == "NO_ELIGIBLE_AGENT"]
    assert len(nea) == 1 and nea[0]["task_id"] == "T3"
    # CT-3：逐候选淘汰轨迹 —— deepseek-chat 精确只缺 planning
    need = set(t3["required_capabilities"])
    elim = {}
    for m in doc["models"]:
        miss = sorted(need - set(m.get("capabilities") or []))
        elim[m["model_id"]] = ("status_not_AVAILABLE" if not _avail(m) else
                               "role_not_worker" if (m.get("role_eligibility") or {}).get(
                                   "worker") is not True else
                               "missing_capabilities" if miss else None)
    assert elim["deepseek-chat"] == "missing_capabilities"
    assert sorted(need - set(next(m for m in doc["models"]
                                  if m["model_id"] == "deepseek-chat")["capabilities"])) == \
        ["planning"], "deepseek-chat 必须**只**缺 planning"
    assert elim["gpt-5.5"] == "role_not_worker"
    assert elim["glm-4-flash"] == "role_not_worker"


def test_CT4_CT5_replay_does_not_mutate_registry_or_team():
    doc, _env, team, agents, lock, disp = _site()
    before_doc = hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
    before_team = hashlib.sha256(json.dumps(team, sort_keys=True).encode()).hexdigest()
    before_agents = hashlib.sha256(json.dumps(agents, sort_keys=True).encode()).hexdigest()
    pd.validate_all(disp["tasks"], {}, lock.get("final_scheme") or "", doc,
                    lock.get("ledger") or [], worker_role="worker")
    tb.build(doc, OBJECTIVE, planner_id=None, has_machine_evidence=True)
    assert hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest() == before_doc
    assert hashlib.sha256(json.dumps(team, sort_keys=True).encode()).hexdigest() == before_team
    assert hashlib.sha256(json.dumps(agents, sort_keys=True).encode()).hexdigest() == \
        before_agents


def test_CT6_planning_semantics_classified_by_contract():
    """CT-6：分类必须唯一，且证据是机械的。"""
    doc, _env, _team, _agents, _lock, _disp = _site()
    universe = pd.capability_universe(doc)
    assert "planning" in universe, "词表（producer）提供了 planning"
    holders = [m["model_id"] for m in doc["models"]
               if "planning" in (m.get("capabilities") or [])]
    worker_holders = [m["model_id"] for m in doc["models"]
                      if "planning" in (m.get("capabilities") or [])
                      and (m.get("role_eligibility") or {}).get("worker") is True]
    assert holders, "存在 planning holders"
    assert worker_holders == [], "**没有任何** registry 条目是 worker+planning"
    sem = json.load(open(os.path.join(HERE, "results", "2-2B-planning-semantics.json"),
                         encoding="utf-8"))
    assert sem["classification"] == "PLANNING_SEMANTICS_AMBIGUOUS"
    ruling = json.load(open(os.path.join(HERE, "results", "2-2B-root-cause-ruling.json"),
                            encoding="utf-8"))
    assert ruling["classification"] == "RC-C"
    assert ruling["phase_b_allowed"] is False and ruling["stop_code"] == \
        "CAPABILITY_TAXONOMY_CONTRACT_GAP"
    assert ruling["pre_registered_production_files_to_modify"] == []


def test_CT11_missing_capability_always_fails_closed():
    doc, _env, _team, _agents, lock, disp = _site()
    needless = [dict(t) for t in disp["tasks"]]
    needless[0] = dict(needless[0], required_capabilities=["planning", "coding", "reasoning"])
    v = pd.validate_all(needless, {}, lock.get("final_scheme") or "", doc,
                        lock.get("ledger") or [], worker_role="worker")
    assert any(i["kind"] == "NO_ELIGIBLE_AGENT" for i in v["issues"]), \
        "缺能力必须 fail closed，不得 fallback"


def test_CT12_unknown_capability_still_fails_closed():
    doc = registry.load()
    bad = {"task_id": "TX", "objective": "x", "deliverables": ["x"], "dependencies": [],
           "required_capabilities": ["teleportation"], "required_tools": [],
           "evidence": ["python -c pass"], "affected_resources": ["x"], "plan_refs": ["y"]}
    issues = pd.validate_capabilities_known([bad], doc)
    assert any(i["kind"] == "UNKNOWN_CAPABILITY" for i in issues), issues


def test_CT13_heterogeneity_hard_gates_unchanged():
    doc = registry.load()
    team = tb.build(doc, OBJECTIVE, planner_id=None, has_machine_evidence=True)
    by_id = {m["model_id"]: m for m in doc["models"]}
    assert team["ok"] and team["heterogeneity_degraded"] is False
    for c in team["critics"]:
        assert by_id[c]["family"] != by_id[team["planner"]]["family"]


def test_CT14_CT15_authority_unchanged_at_source_level():
    orch_src = open(os.path.join(HERE, "orchestrator.py"), encoding="utf-8").read()
    assert ".claim(" not in orch_src, "orchestrator 不得拥有 claim 权威"
    wr_src = open(os.path.join(HERE, "worker_runtime.py"), encoding="utf-8").read()
    assert "board.claim(" in wr_src, "claim 权威仍属 WorkerRuntime"
    assert "wb_mod.DONE" not in wr_src.replace("wb_mod.REVIEW", ""), \
        "WorkerRuntime 不得直接转 DONE"
    rg_src = open(os.path.join(HERE, "review_gate.py"), encoding="utf-8").read()
    assert "DONE if ok else BLOCKED" in rg_src, "ReviewGate 仍是唯一 DONE authority"


def test_CT16_zero_real_provider_calls():
    assert REAL_CALLS == []


def test_CT_make_env_uses_canonical_agent_contract():
    """§12：orchestration fake fixture 必须走 canonical agent contract（不再手工拼 map）。"""
    from test_orchestration import make_env, PLANNER
    import tempfile
    from pathlib import Path
    env = make_env(Path(tempfile.mkdtemp()))
    for mid, e in env["agents"].items():
        for k in ("agent_id", "model", "family", "provider", "base", "key"):
            assert k in e, "canonical agent %s 缺 %s" % (mid, k)
        assert e["agent_id"] == mid
    assert PLANNER in env["agents"]
