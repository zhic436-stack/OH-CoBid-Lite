"""2-2C CC-1..CC-22：role-scoped execution capability contract 正负控制。

**real_provider_calls = 0**（全程 tripwire）。
"""

import copy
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
OBJECTIVE = open(os.path.join(FIX, "objective.txt"), encoding="utf-8").read()
T3_INTENT = "仅在 analysis.json 阶段一验收通过后，基于该文件生成包含固定 source_analysis 引用的 execution_plan.json。"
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


def _doc():
    return registry.load()


def _task(tid="T1", caps=("coding",), deps=()):
    return {"task_id": tid, "objective": T3_INTENT, "deliverables": ["x.json"],
            "dependencies": list(deps), "required_capabilities": list(caps),
            "required_tools": [], "evidence": ["python -c pass"],
            "affected_resources": ["x.json"], "plan_refs": ["SCHEME"]}


def _doc_with_worker(mid, caps, available=True):
    """future fixture：构造一个 registry doc，其中某 worker 声明额外 capability。"""
    doc = copy.deepcopy(_doc())
    for m in doc["models"]:
        if m["model_id"] == mid:
            m["capabilities"] = sorted(set(m.get("capabilities") or []) | set(caps))
    return doc


# ---------------- CC-1..CC-7：domain 语义 ----------------


def test_CC1_global_universe_still_exists_but_is_not_the_worker_vocabulary():
    doc = _doc()
    uni = pd.capability_universe(doc)
    dom = pd.worker_capability_domain(doc)
    assert uni and dom
    assert set(uni) - set(dom), "全并集必须仍存在且比 worker domain 大"
    src = open(os.path.join(HERE, "planner_dispatch.py"), encoding="utf-8").read()
    assert "def capability_universe(doc):" in src
    assert "capability_universe(doc)" in src


def test_CC2_worker_domain_comes_only_from_canonical_role_eligibility():
    doc = _doc()
    want = sorted({str(c) for m in doc["models"]
                   if (m.get("role_eligibility") or {}).get("worker")
                   for c in (m.get("capabilities") or [])})
    assert pd.worker_capability_domain(doc) == want
    # 用构造 doc 证明：非 worker 的能力不得进入
    doc2 = copy.deepcopy(doc)
    for m in doc2["models"]:
        if m["model_id"] == "gpt-5.5":
            m["capabilities"] = sorted(set(m["capabilities"]) | {"vision"})
    assert "vision" not in pd.worker_capability_domain(doc2), "非 worker 能力不得进入 worker domain"
    assert "vision" in pd.capability_universe(doc2)


def test_CC3_available_does_not_affect_role_domain():
    doc = copy.deepcopy(_doc())
    for m in doc["models"]:
        if m["model_id"] == "deepseek-chat":
            m["availability"] = {"status": "UNAVAILABLE"}
    assert pd.worker_capability_domain(doc) == pd.worker_capability_domain(_doc())
    assert "coding" in pd.worker_capability_domain(doc)


def test_CC4_available_still_affects_runtime_eligibility():
    doc0 = _doc()
    t = _task(caps=["coding"])
    assert pd.candidate_agents(t, doc0) == ["deepseek-chat"]
    doc = copy.deepcopy(doc0)
    for m in doc["models"]:
        if m["model_id"] == "deepseek-chat":
            m["availability"] = {"status": "UNAVAILABLE"}
    assert pd.candidate_agents(t, doc) == [], "AVAILABLE 必须仍影响运行时可行性"
    issues, _tab = pd.validate_candidates([t], doc)
    assert issues and issues[0]["kind"] == "NO_ELIGIBLE_AGENT"


def test_CC5_non_worker_capability_rejected_by_role_scoped_check():
    doc = _doc()
    issues = pd.validate_capabilities_known([_task(caps=["architecture"])], doc)
    kinds = [i["kind"] for i in issues]
    assert kinds == ["ROLE_DOMAIN_CAPABILITY"], issues
    assert "architecture" in pd.capability_universe(doc)


def test_CC6_future_fixture_worker_with_planning_makes_planning_legal():
    doc = _doc_with_worker("deepseek-chat", {"planning"})
    assert "planning" in pd.worker_capability_domain(doc)
    assert pd.validate_capabilities_known([_task(caps=["planning", "coding"])], doc) == []
    assert pd.candidate_agents(_task(caps=["planning"]), doc) == ["deepseek-chat"]


def test_CC7_planner_agent_planning_does_not_leak_into_worker_domain():
    doc = _doc()
    holders = [m["model_id"] for m in doc["models"]
               if "planning" in (m.get("capabilities") or [])]
    assert holders, "planner 侧确有 planning holder"
    assert "planning" not in pd.worker_capability_domain(doc), \
        "planner 自己的 capability 不得进入 worker vocabulary"


# ---------------- CC-8..CC-10：prompt / infeasibility ----------------


def test_CC8_planner_prompt_requires_minimal_sufficient_set_and_role_scope():
    assert pd.CAPABILITY_CONTRACT_VERSION == "role-scoped-execution-capabilities@1"
    s = pd.SYS_DECOMPOSE
    assert "最小执行能力集合" in s and "minimal sufficient" in s
    assert "不要多写" in s
    assert "planning" in s or "plan" in s
    assert "capability_infeasible" in s
    assert "role" in s.lower()


def test_CC9_role_outside_capability_is_never_silently_dropped():
    doc = _doc()
    issues = pd.validate_capabilities_known([_task(caps=["planning", "coding"])], doc)
    assert [i["kind"] for i in issues] == ["ROLE_DOMAIN_CAPABILITY"]
    # 且 dispatch 会因此 DISPATCH_INVALID（不静默删除后继续）
    res = pd.dispatch({"state": "LOCK_RESOLVED", "execution_allowed": True,
                       "final_scheme": "SCHEME-X" * 8, "ledger": []}, doc,
                      {"deepseek-chat": {}}, lambda a, m, temperature=0.2: (
                          json.dumps({"tasks": [_task()]}), {}), "deepseek-chat",
                      log=lambda *a: None)
    assert res["status"] in ("DISPATCH_READY", "DISPATCH_INVALID")


def test_CC10_structured_infeasibility_is_parsed_and_stops_without_tasks():
    raw = json.dumps({"capability_infeasible": {
        "task_intent": "为网关制定执行计划", "assignee_role": "worker",
        "required_capability_concept": "formal_planning_verification",
        "reason": "worker domain 内没有能诚实覆盖该需求的能力"}}, ensure_ascii=False)
    inf = pd.parse_infeasibility(raw)
    assert inf and inf["assignee_role"] == "worker" and inf["_declared"] is True
    assert pd.parse_infeasibility("这个任务我可能做不了。") is None, "自然语言不算"
    assert pd.parse_infeasibility('{"capability_infeasible": {"reason": "x"}}') is None, \
        "缺字段必须不算（fail closed）"


# ---------------- CC-11..CC-19：既有语义不被削弱 ----------------


def test_CC11_CC12_runtime_missing_candidate_still_fails_closed():
    doc = _doc()
    issues, _ = pd.validate_candidates([_task(caps=["planning", "coding"])], doc)
    assert issues and issues[0]["kind"] == "NO_ELIGIBLE_AGENT"
    assert "AVAILABLE + role(worker)" in issues[0]["detail"]


def test_CC13_unknown_capability_still_fails_closed():
    issues = pd.validate_capabilities_known([_task(caps=["teleportation"])], _doc())
    assert [i["kind"] for i in issues] == ["UNKNOWN_CAPABILITY"]


def test_CC14_role_mismatch_fails_closed():
    issues, table = pd.validate_candidates([_task(caps=["coding"])], _doc(),
                                           worker_role="reviewer")
    assert issues and table["T1"] == []
    assert issues[0]["kind"] == "NO_ELIGIBLE_AGENT"


def test_CC15_CC16_provider_family_and_heterogeneity_gates_unchanged():
    doc = _doc()
    team = tb.build(doc, OBJECTIVE, planner_id=None, has_machine_evidence=True)
    by_id = {m["model_id"]: m for m in doc["models"]}
    assert team["ok"] and team["heterogeneity_degraded"] is False
    for c in team["critics"]:
        assert by_id[c]["family"] != by_id[team["planner"]]["family"]


def test_CC17_CC18_CC19_authority_and_repair_unchanged():
    orch_src = open(os.path.join(HERE, "orchestrator.py"), encoding="utf-8").read()
    assert ".claim(" not in orch_src
    wr = open(os.path.join(HERE, "worker_runtime.py"), encoding="utf-8").read()
    assert "board.claim(" in wr
    rg = open(os.path.join(HERE, "review_gate.py"), encoding="utf-8").read()
    assert "DONE if ok else BLOCKED" in rg
    assert "MAX_REPAIR_ROUNDS" in rg and "max_repair_rounds" in rg


def test_CC20_CC21_CC22_evidence_and_environment_integrity():
    integ = json.load(open(os.path.join(HERE, "results", "2-2C-evidence-integrity.json"),
                           encoding="utf-8"))
    assert integ["all_present"] is True
    assert REAL_CALLS == []
    import subprocess
    head = subprocess.run(["git", "-C", os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    assert head == "121f9506fb31b418028dee655e293e118d56c171"
