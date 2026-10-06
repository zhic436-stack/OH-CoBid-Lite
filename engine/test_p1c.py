"""P1-C 验收：Worker Runtime（受控 workspace + 真执行 + 事件日志 + 完成契约）。"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import event_log          # noqa: E402
import resource_locks     # noqa: E402
import worker_runtime as wr   # noqa: E402
import workboard as wb_mod    # noqa: E402
import workspace as ws_mod    # noqa: E402

SEED_UTIL = "DEFAULT_PORT = 8080\n\n\ndef get_port(config):\n    return int(config.get('port') or DEFAULT_PORT)\n"
FIXED_UTIL = ("DEFAULT_PORT = 8080\n\n\ndef get_port(config):\n    p = config.get('port')\n"
              "    return DEFAULT_PORT if p is None else int(p)\n")
CHECKER = ("import os, sys\nsys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n"
           "from port_util import get_port\n"
           "assert get_port({}) == 8080\n"
           "assert get_port({'port': None}) == 8080\n"
           "assert get_port({'port': 0}) == 0\n"
           "print('PASS')\n")


def script(actions):
    it = iter(actions)

    def chat(agent, messages, temperature=0.2):
        try:
            a = next(it)
        except StopIteration:
            a = {"action": "submit", "deliverables": ["x"], "changed_resources": [],
                 "evidence_claims": [], "unresolved_issues": ["没做完"]}
        return json.dumps(a, ensure_ascii=False), {"prompt_tokens": 3, "completion_tokens": 3}
    return chat


TASK = {"task_id": "T1", "objective": "修好 get_port",
        "deliverables": ["port_util.py 修复版"], "dependencies": [],
        "required_capabilities": ["coding"], "required_tools": ["tools"],
        "evidence": ["python test_port.py"], "affected_resources": ["port_util.py"]}


def setup_ws(tmp_path, task=None, lease=300.0, with_board=False):
    root = str(tmp_path / "ws")
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "port_util.py"), "w", encoding="utf-8") as f:
        f.write(SEED_UTIL)
    with open(os.path.join(root, "test_port.py"), "w", encoding="utf-8") as f:
        f.write(CHECKER)
    db = str(tmp_path / "state.db")
    locks = resource_locks.ResourceLocks(db, lease_seconds=lease, root=root)
    board = wb_mod.Workboard(db, lease_seconds=lease) if with_board else None
    if board is not None:
        board.load_dispatch({"status": "DISPATCH_READY", "tasks": [task or TASK],
                             "topo_order": ["T1"]})
        board.claim("T1", "W")
    ws = ws_mod.Workspace(root, task_id="T1",
                          declared_resources=(task or TASK)["affected_resources"],
                          locks=locks, owner="W", require_lock=True)
    log = event_log.EventLog(str(tmp_path / "log"), stream_id="T1")
    agent = {"agent_id": "W", "model": "stub", "family": "stub"}
    return ws, log, locks, board, agent, root


# ---------------- 1. Workspace 边界 ----------------

def test_workspace_blocks_path_escape(tmp_path):
    ws, _, _, _, _, root = setup_ws(tmp_path)
    for bad in ("../x.py", "..\\x.py", "a/../../x.py"):
        with pytest.raises(ws_mod.OutOfBounds):
            ws.resolve(bad)
    assert ws.authorize_write("../x.py")[0] is False
    assert ws.authorize_write(str(tmp_path / "outside.py"))[0] is False


def test_workspace_requires_declaration_and_lock(tmp_path):
    ws, _, locks, _, _, root = setup_ws(tmp_path)
    ok, why = ws.authorize_write("port_util.py")
    assert not ok and "LOCK_NOT_HELD" in why, "声明了但没拿锁，也不能写"
    locks.acquire("W", ["port_util.py"])
    ok2, _ = ws.authorize_write("port_util.py")
    assert ok2 is True
    ok3, why3 = ws.authorize_write("test_port.py")
    assert not ok3 and "NOT_DECLARED" in why3, "没声明的文件一律不许改"


def test_directory_resource_authorizes_children(tmp_path):
    ws, _, locks, _, _, root = setup_ws(
        tmp_path, task={"task_id": "T1", "objective": "o", "deliverables": ["d"],
                        "dependencies": [], "required_capabilities": ["coding"],
                        "required_tools": [], "evidence": ["python test_port.py"],
                        "affected_resources": ["sub/"]})
    locks.acquire("W", ["sub/"])
    ok, why = ws.authorize_write("sub/new.py")
    assert ok, why
    assert ws.authorize_write("other.py")[0] is False


# ---------------- 2. Worker 真执行 ----------------

def test_worker_writes_runs_evidence_and_submits(tmp_path):
    ws, log, locks, board, agent, root = setup_ws(tmp_path, with_board=True)
    locks.acquire("W", ["port_util.py"])
    chat = script([
        {"action": "read_file", "path": "port_util.py"},
        {"action": "write_file", "path": "port_util.py", "content": FIXED_UTIL},
        {"action": "run_command", "command": "python test_port.py"},
        {"action": "submit", "deliverables": ["port_util.py 修复版"],
         "changed_resources": ["port_util.py"],
         "evidence_claims": [{"evidence": "python test_port.py", "result": "PASS"}],
         "unresolved_issues": []},
    ])
    rt = wr.WorkerRuntime(TASK, "方案", ws, log, agent, chat, board=board, task_id="T1",
                          log_fn=lambda *a: None)
    out = rt.run()
    assert out["ok"] and out["status"] == "SUBMITTED"
    assert out["changed_resources"] == ["port_util.py"]
    assert out["evidence_results"][0]["passed"] is True
    assert "DEFAULT_PORT if p is None" in open(os.path.join(root, "port_util.py"), encoding="utf-8").read()


def test_worker_cannot_write_outside_declared_resources(tmp_path):
    ws, log, locks, _, agent, root = setup_ws(tmp_path)
    locks.acquire("W", ["port_util.py"])
    chat = script([
        {"action": "write_file", "path": "test_port.py", "content": "print('hacked')"},
        {"action": "submit", "deliverables": ["d"], "changed_resources": [],
         "evidence_claims": [], "unresolved_issues": []},
    ])
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent, chat, log_fn=lambda *a: None)
    out = rt.run()
    denied = [e for e in log.derive(["denied"])]
    assert denied and "NOT_DECLARED" in denied[0]["payload"]["reason"]
    assert "print('hacked')" not in open(os.path.join(root, "test_port.py"), encoding="utf-8").read()


def test_command_policy_blocks_dangerous_commands():
    for bad in ("rm -rf /", "curl http://x", "echo hi > f.txt", "del x", "powershell -c 1"):
        assert wr.command_allowed(bad)[0] is False, bad
    for good in ("python -m pytest x.py -q", "pytest", "echo hi", "dir"):
        assert wr.command_allowed(good)[0] is True, good


# ---------------- 3. 完成契约 ----------------

def test_submit_is_rejected_when_changed_resources_disagree(tmp_path):
    ws, log, locks, board, agent, root = setup_ws(tmp_path, with_board=True)
    locks.acquire("W", ["port_util.py"])
    chat = script([
        {"action": "write_file", "path": "port_util.py", "content": FIXED_UTIL},
        {"action": "submit", "deliverables": ["d"], "changed_resources": [],   # 说谎
         "evidence_claims": [], "unresolved_issues": []},
        {"action": "submit", "deliverables": ["d"], "changed_resources": ["port_util.py"],
         "evidence_claims": [], "unresolved_issues": []},
    ])
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent, chat, board=board, task_id="T1",
                          log_fn=lambda *a: None)
    out = rt.run()
    assert out["ok"] is True
    rejects = log.derive(["submit_rejected"])
    assert len(rejects) == 1 and "不一致" in rejects[0]["payload"]["problems"][0]
    assert board.get("T1")["state"] == wb_mod.REVIEW


def test_submit_is_rejected_when_evidence_claim_contradicts_the_program(tmp_path):
    ws, log, locks, _, agent, root = setup_ws(tmp_path)
    locks.acquire("W", ["port_util.py"])
    # 故意写一个仍然坏的实现，却声称验收 PASS
    chat = script([
        {"action": "write_file", "path": "port_util.py", "content": SEED_UTIL},
        {"action": "submit", "deliverables": ["d"], "changed_resources": ["port_util.py"],
         "evidence_claims": [{"evidence": "python test_port.py", "result": "PASS"}],
         "unresolved_issues": []},
        {"action": "submit", "deliverables": ["d"], "changed_resources": ["port_util.py"],
         "evidence_claims": [{"evidence": "python test_port.py", "result": "FAIL"}],
         "unresolved_issues": ["port=0 还没修好"]},
    ])
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent, chat, log_fn=lambda *a: None)
    out = rt.run()
    rejects = log.derive(["submit_rejected"])
    assert rejects and "矛盾" in rejects[0]["payload"]["problems"][0]
    assert out["evidence_results"][0]["passed"] is False


def test_empty_deliverables_is_rejected(tmp_path):
    ws, log, locks, _, agent, root = setup_ws(tmp_path)
    locks.acquire("W", ["port_util.py"])
    chat = script([{"action": "submit", "deliverables": [], "changed_resources": [],
                    "evidence_claims": [], "unresolved_issues": []}])
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent, chat, max_steps=1, log_fn=lambda *a: None)
    out = rt.run()
    assert out["ok"] is False and out["status"] == "UNRESOLVED"
    assert "deliverables 为空" in log.derive(["submit_rejected"])[0]["payload"]["problems"][0]


# ---------------- 4. 状态机：只到 REVIEW ----------------

def test_success_stops_at_review_never_done(tmp_path):
    ws, log, locks, board, agent, root = setup_ws(tmp_path, with_board=True)
    locks.acquire("W", ["port_util.py"])
    chat = script([
        {"action": "write_file", "path": "port_util.py", "content": FIXED_UTIL},
        {"action": "submit", "deliverables": ["d"], "changed_resources": ["port_util.py"],
         "evidence_claims": [{"evidence": "python test_port.py", "result": "PASS"}],
         "unresolved_issues": []},
    ])
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent, chat, board=board, task_id="T1",
                          log_fn=lambda *a: None)
    out = rt.run()
    assert out["board_transition"]["ok"] and out["board_transition"]["to"] == wb_mod.REVIEW
    assert board.get("T1")["state"] == wb_mod.REVIEW
    assert board.get("T1")["state"] != wb_mod.DONE, "Worker 不能自己把任务判成 DONE"


def test_budget_exhausted_goes_to_blocked(tmp_path):
    ws, log, locks, board, agent, root = setup_ws(tmp_path, with_board=True)
    locks.acquire("W", ["port_util.py"])
    chat = script([{"action": "read_file", "path": "port_util.py"}] * 3)
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent, chat, board=board, task_id="T1",
                          max_steps=3, log_fn=lambda *a: None)
    out = rt.run()
    assert out["ok"] is False and out["status"] == "UNRESOLVED"
    assert out["board_transition"]["to"] == wb_mod.BLOCKED
    assert board.get("T1")["state"] == wb_mod.BLOCKED


# ---------------- 5. Event Log 不是裁决权威 ----------------

def test_event_log_is_not_the_authority(tmp_path):
    ws, log, locks, board, agent, root = setup_ws(tmp_path, with_board=True)
    locks.acquire("W", ["port_util.py"])
    chat = script([{"action": "read_file", "path": "port_util.py"}] * 2)
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent, chat, board=board, task_id="T1",
                          max_steps=2, log_fn=lambda *a: None)
    rt.run()
    state_before = board.get("T1")["state"]
    # 往日志里塞一条"我成功了"
    log.append("task_finished", {"ok": True, "status": "SUBMITTED", "note": "日志里说的话不算数"})
    assert board.get("T1")["state"] == state_before, "event log 不能改任务状态"
    assert log.verify()["ok"] is True


def test_event_log_detects_tampering(tmp_path):
    ws, log, locks, _, agent, root = setup_ws(tmp_path)
    log.append("read_file", {"path": "port_util.py"})
    log.append("write_file", {"path": "port_util.py"})
    assert log.verify()["ok"] is True
    p = os.path.join(log.events_dir, sorted(os.listdir(log.events_dir))[-1])
    raw = open(p, "r", encoding="utf-8").read().replace("port_util.py", "evil.py")
    with open(p, "w", encoding="utf-8") as f:
        f.write(raw)
    v = log.verify()
    assert v["ok"] is False and v["corrupt"], "被改过的事件必须能被发现"


def test_event_log_chain_and_derived_facts(tmp_path):
    ws, log, locks, _, agent, root = setup_ws(tmp_path)
    locks.acquire("W", ["port_util.py"])
    chat = script([
        {"action": "write_file", "path": "port_util.py", "content": FIXED_UTIL},
        {"action": "run_command", "command": "python test_port.py"},
        {"action": "submit", "deliverables": ["d"], "changed_resources": ["port_util.py"],
         "evidence_claims": [], "unresolved_issues": []},
    ])
    wr.WorkerRuntime(TASK, "", ws, log, agent, chat, log_fn=lambda *a: None).run()
    assert log.derived_changed_resources() == ["port_util.py"]
    assert [c["command"] for c in log.derived_commands()] == ["python test_port.py"]
    assert log.verify()["ok"] is True
    assert log.summary()["kinds"]["write_file"] == 1


# ---------------- 6. 依赖 ----------------

def test_p1c_modules_use_only_stdlib_and_local():
    import ast
    std = set(sys.stdlib_module_names)
    local = {"workspace", "event_log", "worker_runtime", "workboard", "resource_locks",
             "run_store", "gateway", "registry", "vdc_lite", "vdc_run", "fake_models",
             "desk", "config", "planner_dispatch", "vdc_resumable",
             # 1-1 新增的本地模块（上下文装配与 pack 版本语义，不是第三方依赖）
             "context_manager", "context_pack"}
    for name in ("workspace.py", "event_log.py", "worker_runtime.py"):
        tree = ast.parse(open(os.path.join(HERE, name), encoding="utf-8").read())
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    mods.add(a.name.split(".")[0])
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                mods.add(n.module.split(".")[0])
        assert mods - std - local == set(), name
