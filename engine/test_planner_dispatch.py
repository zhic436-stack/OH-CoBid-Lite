"""P1-A 验收：Plan Lock -> DAG Task（只分解与验证，不执行）。"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import planner_dispatch as pd   # noqa: E402

SCHEME = ("方案：把 get_port 改成显式判断 None；缺键或 None 时用 8080，"
          "其余情况 int(value)。PLAN_TEXT_MARKER_XXXX 到此结束。")
REF = "把 get_port 改成显式判断 None"


def make_doc(worker=True, caps=("coding", "reasoning"), avail="AVAILABLE", tools=True):
    return {"models": [
        {"model_id": "m-worker", "model": "m-worker", "family": "famA",
         "availability": avail,
         "role_eligibility": {"planner": True, "critic": True, "verifier": True,
                              "worker": worker},
         "capabilities": list(caps), "supports": {"tools": tools, "json": True}},
        {"model_id": "m-dead", "model": "m-dead", "family": "famB",
         "availability": "UNAVAILABLE",
         "role_eligibility": {"worker": True}, "capabilities": ["coding"],
         "supports": {"tools": True}},
    ]}


def task(tid="T1", deps=None, caps=("coding",), refs=None, ev=None, tools=None,
         objective="改 get_port 的默认值处理"):
    return {"task_id": tid, "objective": objective,
            "deliverables": ["port_util.py 的修复版"],
            "dependencies": list(deps or []),
            "required_capabilities": list(caps),
            "required_tools": list(tools or []),
            "evidence": ev if ev is not None else ["python -m pytest test_port.py"],
            "affected_resources": ["sandbox/port_util.py"],
            "plan_refs": refs if refs is not None else [REF]}


def lock_result(state="LOCK_RESOLVED", allowed=True, ledger=None, scheme=SCHEME):
    return {"state": state, "execution_allowed": allowed, "final_scheme": scheme,
            "ledger": ledger or []}


class FakeChat:
    def __init__(self, payload):
        self.payload = payload
        self.calls = 0

    def __call__(self, agent, messages, temperature=0.2):
        self.calls += 1
        return json.dumps(self.payload, ensure_ascii=False), {"prompt_tokens": 10,
                                                             "completion_tokens": 5}


def run_dispatch(payload, doc=None, ledger=None, **kw):
    chat = FakeChat(payload)
    res = pd.dispatch(lock_result(ledger=ledger), doc or make_doc(), {"p": {"agent_id": "p"}},
                      chat, "p", log=lambda *a: None, **kw)
    return res, chat


# ---------------- 入口闸门 ----------------

def test_aborts_when_plan_is_not_locked():
    chat = FakeChat({"tasks": [task()]})
    res = pd.dispatch(lock_result(state="LOCK_DISPUTED", allowed=False), make_doc(),
                      {"p": {}}, chat, "p", log=lambda *a: None)
    assert res["status"] == pd.ABORTED
    assert res["dispatch_allowed"] is False
    assert chat.calls == 0, "未锁定就不该调用任何模型"


def test_aborts_when_execution_not_allowed():
    chat = FakeChat({"tasks": [task()]})
    res = pd.dispatch(lock_result(allowed=False), make_doc(), {"p": {}}, chat, "p",
                      log=lambda *a: None)
    assert res["status"] == pd.ABORTED and chat.calls == 0


# ---------------- 硬门：没有合格 Agent 就不许开工 ----------------

def test_hard_gate_no_eligible_agent_when_nobody_is_worker_eligible():
    res, chat = run_dispatch({"tasks": [task()]}, doc=make_doc(worker=False))
    assert chat.calls == 1
    assert res["status"] == pd.DISPATCH_INVALID
    assert res["dispatch_allowed"] is False
    kinds = [i["kind"] for i in res["validation"]["issues"]]
    assert "NO_ELIGIBLE_AGENT" in kinds
    assert res["candidates"]["T1"] == []


def test_unavailable_model_is_not_a_candidate():
    doc = make_doc()
    doc["models"][0]["availability"] = "UNAVAILABLE"      # 唯一 worker 也下线了
    res, _ = run_dispatch({"tasks": [task()]}, doc=doc)
    assert res["status"] == pd.DISPATCH_INVALID
    assert res["candidates"]["T1"] == []


def test_candidate_must_cover_required_capabilities():
    res, _ = run_dispatch({"tasks": [task(caps=("coding", "vision"))]})
    assert res["status"] == pd.DISPATCH_INVALID
    assert any(i["kind"] == "NO_ELIGIBLE_AGENT" for i in res["validation"]["issues"])


def test_task_requiring_tools_needs_a_tool_capable_candidate():
    ok, _ = run_dispatch({"tasks": [task(tools=["tools"])]}, doc=make_doc(tools=True))
    assert ok["status"] == pd.DISPATCH_READY
    bad, _ = run_dispatch({"tasks": [task(tools=["tools"])]}, doc=make_doc(tools=False))
    assert bad["status"] == pd.DISPATCH_INVALID
    assert bad["candidates"]["T1"] == []


# ---------------- 结构校验 ----------------

def test_ready_when_everything_checks_out():
    res, chat = run_dispatch({"tasks": [task("T1"), task("T2", deps=["T1"])]})
    assert chat.calls == 1, "分解最多 1 次模型调用"
    assert res["status"] == pd.DISPATCH_READY and res["dispatch_allowed"] is True
    assert res["topo_order"] == ["T1", "T2"]
    assert res["candidates"]["T2"] == ["m-worker"]


def test_detects_missing_dependency():
    issues = pd.validate_dependencies([task("T1", deps=["T9"])])
    assert [i["kind"] for i in issues] == ["MISSING_DEPENDENCY"]


def test_detects_self_dependency():
    assert [i["kind"] for i in pd.validate_dependencies([task("T1", deps=["T1"])])] == \
        ["SELF_DEPENDENCY"]


def test_detects_cycle_and_keeps_topo_order_for_dags():
    a, b, c = task("T1", deps=["T3"]), task("T2", deps=["T1"]), task("T3", deps=["T2"])
    issues, order = pd.validate_acyclic([a, b, c])
    assert [i["kind"] for i in issues] == ["CYCLE"]
    assert order == []
    _, order2 = pd.validate_acyclic([task("T1"), task("T2", deps=["T1"]),
                                     task("T3", deps=["T1", "T2"])])
    assert order2.index("T1") < order2.index("T2") < order2.index("T3")


def test_detects_duplicate_task_id():
    assert [i["kind"] for i in pd.validate_ids([task("T1"), task("T1")])] == \
        ["DUPLICATE_TASK_ID"]


def test_detects_out_of_scope_reference():
    issues = pd.validate_plan_scope([task("T1", refs=["方案里根本没有的这句话"])], SCHEME)
    assert [i["kind"] for i in issues] == ["OUT_OF_SCOPE"]
    assert pd.validate_plan_scope([task("T1", refs=[REF])], SCHEME) == []
    # 太短的引用不算锚点
    assert [i["kind"] for i in pd.validate_plan_scope([task("T1", refs=["方案"])], SCHEME)] == \
        ["OUT_OF_SCOPE"]


def test_detects_unknown_capability():
    issues = pd.validate_capabilities_known([task(caps=("coding", "telepathy"))], make_doc())
    assert [i["kind"] for i in issues] == ["UNKNOWN_CAPABILITY"]


def test_task_must_carry_machine_checkable_evidence():
    assert "NO_EVIDENCE" in [i["kind"] for i in pd.validate_schema([task(ev=[])])]
    bad = [i["kind"] for i in pd.validate_schema([task(ev=["人工确认一下"])])]
    assert "UNMACHINEABLE_EVIDENCE" in bad


def test_missing_field_and_empty_objective_are_caught():
    t = task()
    del t["deliverables"]
    t["objective"] = "  "
    kinds = [i["kind"] for i in pd.validate_schema([t])]
    assert "MISSING_FIELD" in kinds and "EMPTY_OBJECTIVE" in kinds


# ---------------- 约束继承 ----------------

def test_resolved_objection_constraint_must_be_assigned_to_a_task():
    ledger = [{"objection_id": "O-0001", "severity": "major", "status": "RESOLVED",
               "claim": "port=0 会被当成未设置"},
              {"objection_id": "O-0002", "severity": "major", "status": "REJECTED",
               "claim": "这条没成立，不该变成约束"}]
    cons = pd.constraints_from_ledger(ledger)
    assert [c["objection_id"] for c in cons] == ["O-0001"]

    res, _ = run_dispatch({"tasks": [task("T1")], "constraint_coverage": {}}, ledger=ledger)
    assert res["status"] == pd.DISPATCH_INVALID
    assert any(i["kind"] == "CONSTRAINT_LOST" for i in res["validation"]["issues"])

    ok, _ = run_dispatch({"tasks": [task("T1")],
                          "constraint_coverage": {"O-0001": ["T1"]}}, ledger=ledger)
    assert ok["status"] == pd.DISPATCH_READY


# ---------------- 解析 ----------------

def test_parse_tasks_accepts_both_shapes():
    tasks, cov = pd.parse_tasks('{"tasks":[{"task_id":"T1"}],"constraint_coverage":{"O":["T1"]}}')
    assert tasks[0]["task_id"] == "T1" and cov == {"O": ["T1"]}
    tasks2, cov2 = pd.parse_tasks('[{"task_id":"T9"}]')
    assert tasks2[0]["task_id"] == "T9" and cov2 == {}
    assert pd.parse_tasks("完全不是 JSON") == ([], {})
