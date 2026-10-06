"""2-1 Autonomous Execution Orchestrator 验收（用户 2026-09-28 裁定 §十四~§十七）。

全部用 **fake provider**（在真正的网络边界替换）+ 真 WorkerRuntime / 真 ReviewGate /
真 Workboard / 真 ResourceLocks ⇒ `real_provider_calls = 0`，但**不是**"0 次模型调用"。

覆盖：happy path A→B→C、CTRL-1..10、G-4 lease characterization、probe/claim 等价性。
"""

import json
import os
import socket
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gateway                       # noqa: E402
import orchestrator as orch          # noqa: E402
import planner_dispatch as pd        # noqa: E402
import registry                      # noqa: E402
import resource_locks                # noqa: E402
import review_gate as rg             # noqa: E402
import run_store                     # noqa: E402
import vdc_run                       # noqa: E402
import workboard as wb_mod           # noqa: E402
import worker_runtime as wr          # noqa: E402

PLANNER = "deepseek-chat"
WORKER = "deepseek-chat"
REVIEWER = "gpt-5.5"
PLAN_REF_A = "SCHEME-ALPHA 这是方案第一段原文，必须逐字引用。"
PLAN_REF_B = "SCHEME-BETA 这是方案第二段原文，必须逐字引用。"
PLAN_REF_C = "SCHEME-GAMMA 这是方案第三段原文，必须逐字引用。"
SCHEME = PLAN_REF_A + PLAN_REF_B + PLAN_REF_C
CHECKER_OK = ("import sys\n"
              "a = open('sandbox/a.txt', encoding='utf-8').read()\n"
              "b = open('sandbox/b.txt', encoding='utf-8').read()\n"
              "sys.exit(0 if a == 'A-CONTENT\\n' and b == 'B-CONTENT\\n' else 1)\n")
CHECKER_FAIL = "import sys\nsys.exit(1)\n"
EVIDENCE_C = "python sandbox/check_ab.py"


def task_a():
    return {"task_id": "T-A", "objective": "TASK-A 写 sandbox/a.txt",
            "deliverables": ["sandbox/a.txt"], "dependencies": [],
            "required_capabilities": ["coding"], "required_tools": [],
            "evidence": ["python -c pass"], "affected_resources": ["sandbox/a.txt"],
            "plan_refs": [PLAN_REF_A]}


def task_b():
    return {"task_id": "T-B", "objective": "TASK-B 读 a.txt 并写 sandbox/b.txt",
            "deliverables": ["sandbox/b.txt"], "dependencies": ["T-A"],
            "required_capabilities": ["coding"], "required_tools": [],
            "evidence": ["python -c pass"], "affected_resources": ["sandbox/b.txt"],
            "plan_refs": [PLAN_REF_B]}


def task_c():
    return {"task_id": "T-C", "objective": "TASK-C 运行确定性 evidence 验收 a/b 并写验证日志",
            "deliverables": ["sandbox/verify.log"], "dependencies": ["T-B"],
            "required_capabilities": ["verify"], "required_tools": [],
            "evidence": [EVIDENCE_C], "affected_resources": ["sandbox/verify.log"],
            "plan_refs": [PLAN_REF_C]}


def _submit(deliverables, changed, content="DONE"):
    return json.dumps({"action": "submit", "deliverables": deliverables,
                       "changed_resources": changed, "evidence_claims": [],
                       "unresolved_issues": []}, ensure_ascii=False)


A_SCRIPT = [json.dumps({"action": "write_file", "path": "sandbox/a.txt",
                        "content": "A-CONTENT\n"}),
            json.dumps({"action": "run_command", "command": "python -c pass"}),
            _submit(["sandbox/a.txt"], ["sandbox/a.txt"])]
B_SCRIPT = [json.dumps({"action": "read_file", "path": "sandbox/a.txt"}),
            json.dumps({"action": "write_file", "path": "sandbox/b.txt",
                        "content": "B-CONTENT\n"}),
            json.dumps({"action": "run_command", "command": "python -c pass"}),
            _submit(["sandbox/b.txt"], ["sandbox/b.txt"])]
C_SCRIPT = [json.dumps({"action": "write_file", "path": "sandbox/verify.log",
                        "content": "C-VERIFY-LOG\n"}),
            json.dumps({"action": "run_command", "command": EVIDENCE_C}),
            _submit(["sandbox/verify.log"], ["sandbox/verify.log"])]


class _Resp:
    def __init__(self, content):
        self._c = content

    def read(self):
        return json.dumps({"choices": [{"message": {"content": self._c}}],
                           "usage": {"prompt_tokens": 11, "completion_tokens": 3}}
                          ).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeProvider:
    """只活在 `gateway.request.urlopen` 这一层。按任务 marker 回放确定性动作。"""

    def __init__(self, scripts=None, reviewer_reply='{"objections": []}'):
        self.scripts = scripts if scripts is not None else {"TASK-A": A_SCRIPT,
                                                            "TASK-B": B_SCRIPT,
                                                            "TASK-C": C_SCRIPT}
        self.reviewer_reply = reviewer_reply
        self.idx = {}
        self.calls = []

    def urlopen(self, req, timeout=None):
        body = json.loads(req.data.decode("utf-8"))
        msgs = body.get("messages") or []
        sysmsg = str((msgs[0] or {}).get("content") or "")
        brief = str((msgs[1] or {}).get("content") or "") if len(msgs) > 1 else ""
        if sysmsg.startswith(rg.SYS_REVIEWER[:30]):
            content = self.reviewer_reply
            self.calls.append({"kind": "reviewer"})
        else:
            marker = next((m for m in self.scripts if m in brief), None)
            if marker is None:
                raise AssertionError("FakeProvider 无法识别任务 marker；brief=" + brief[:300])
            n = self.idx.get(marker, 0)
            self.idx[marker] = n + 1
            script = self.scripts[marker]
            content = script[min(n, len(script) - 1)]
            self.calls.append({"kind": "worker", "marker": marker, "n": n})
        return _Resp(content)


def _install(monkeypatch, provider):
    monkeypatch.setattr(gateway.request, "urlopen", provider.urlopen)

    def _no_socket(*a, **kw):                                  # pragma: no cover
        raise AssertionError("测试期间发生了真实网络连接 —— 这不该发生")

    monkeypatch.setattr(socket.socket, "connect", _no_socket)
    monkeypatch.setattr(socket.socket, "connect_ex", _no_socket)


def _planner_chat(tasks, status_override=None):
    def chat(agent, messages, temperature=0.2):
        payload = {"tasks": tasks, "coverage": {}}
        return json.dumps(payload, ensure_ascii=False), {"prompt_tokens": 1,
                                                        "completion_tokens": 1}
    return chat


def make_env(tmp_path, *, allowed=True, state="LOCK_RESOLVED", tasks=None,
             checker=CHECKER_OK, planner_chat=None):
    run_dir = tmp_path / "run"
    (run_dir).mkdir(parents=True, exist_ok=True)
    ws = tmp_path / "ws"
    (ws / "sandbox").mkdir(parents=True, exist_ok=True)
    (ws / "sandbox" / "check_ab.py").write_text(checker, encoding="utf-8")
    lock = {"state": state, "execution_allowed": allowed, "final_scheme": SCHEME,
            "ledger": [], "team": {"planner": PLANNER}}
    (run_dir / "result.json").write_text(json.dumps(lock, ensure_ascii=False), encoding="utf-8")
    doc = registry.load()
    env = vdc_run.load_env()
    # ★ 2-2B §12：fake fixture 必须走 **canonical agent contract**（`vdc_run.build_agents`），
    #   不再手工 `registry.enrich` 拼 map。2-2A 证明那种 map 缺 `agent_id`，
    #   只因这里的 fake chat 忽略 agent 才没暴露 —— 不得让 fake harness 掩盖 production drift。
    _team = {"planner": PLANNER, "critics": ["gpt-5.5"], "verifiers": ["glm-4-flash"],
             "level": 1, "heterogeneity_degraded": False}
    agents = vdc_run.build_agents(doc, env, _team)
    for _mid, _e in agents.items():
        _miss = [k for k in ("agent_id", "model", "family", "provider", "base", "key")
                 if k not in _e]
        if _miss:
            raise AssertionError("canonical agent %s 缺 %s（fixture 必须 fail 而不是掩盖）"
                                 % (_mid, _miss))
    return {"run_dir": str(run_dir), "ws": str(ws), "doc": doc, "agents": agents,
            "planner_chat_fn": planner_chat or _planner_chat(tasks or _default_tasks())}


def _default_tasks():
    return [task_a(), task_b(), task_c()]


def run_orch(env, **kw):
    kw.setdefault("worker_model", WORKER)
    kw.setdefault("reviewer_model", REVIEWER)
    kw.setdefault("steps", 6)
    o = orch.Orchestrator(run_dir=env["run_dir"], workspace=env["ws"], doc=env["doc"],
                          agents=env["agents"], planner_id=PLANNER,
                          planner_chat_fn=env["planner_chat_fn"], **kw)
    return o, o.run()


def board_of(env):
    return wb_mod.Workboard(os.path.join(env["run_dir"], "orchestration", "workboard.db"))


def hist_of(env, tid):
    return json.loads((board_of(env).get(tid) or {}).get("history") or "[]")


def _at(history, states):
    for h in history:
        if h.get("state") in states:
            return h.get("at")
    return None


def _ev_at(history, event):
    """按**事件名**取时间。注意：`claim` 写进 history 的 `state` 是**领取前**的状态
    （READY），事件名才是 `CLAIM`，所以不能按 state 找。"""
    for h in history:
        if h.get("event") == event:
            return h.get("at")
    return None


# ---------------- 主事件：one command → A→B→C → SUCCESS ----------------


def test_happy_path_one_command_reaches_SUCCESS(tmp_path, monkeypatch):
    env = make_env(tmp_path)
    prov = FakeProvider()
    _install(monkeypatch, prov)
    o, res = run_orch(env)

    assert res["outcome"]["status"] == orch.SUCCESS, res["outcome"]
    board = board_of(env)
    states = {r["task_id"]: r["state"] for r in board.all_tasks()}
    assert states == {"T-A": "DONE", "T-B": "DONE", "T-C": "DONE"}, states
    # 真实产物真的落盘
    assert (tmp_path / "ws" / "sandbox" / "a.txt").read_text(encoding="utf-8") == "A-CONTENT\n"
    assert (tmp_path / "ws" / "sandbox" / "b.txt").read_text(encoding="utf-8") == "B-CONTENT\n"
    # 零真实 provider 调用；模型调用发生在被替换的边界内
    assert res["real_provider_calls"] == 0
    assert res["exactly_once_claim"] is False
    assert res["recovery_principle"] == orch.RECOVERY_PRINCIPLE
    assert any(c["kind"] == "worker" for c in prov.calls)
    assert any(c["kind"] == "reviewer" for c in prov.calls)
    # 终态由程序推导并已 commit
    steps = {s["step_id"] for s in o.journal.valid_steps()}
    assert "run_terminal_committed" in steps
    assert o.journal._manifest["status"] == orch.SUCCESS


def test_happy_path_dependency_order_is_enforced_by_program(tmp_path, monkeypatch):
    """B 不得早于 A DONE；C 不得早于 B DONE —— 用 Workboard 自己的 history 时间戳证明。"""
    env = make_env(tmp_path)
    _install(monkeypatch, FakeProvider())
    _o, res = run_orch(env)
    assert res["outcome"]["status"] == orch.SUCCESS
    a_done = _at(hist_of(env, "T-A"), {wb_mod.DONE})
    b_claim = _ev_at(hist_of(env, "T-B"), "CLAIM")
    b_done = _at(hist_of(env, "T-B"), {wb_mod.DONE})
    c_claim = _ev_at(hist_of(env, "T-C"), "CLAIM")
    assert a_done is not None and b_claim is not None and b_done is not None and c_claim
    assert b_claim >= a_done, "T-B 在 T-A DONE 之前就被 claim 了"
    assert c_claim >= b_done, "T-C 在 T-B DONE 之前就被 claim 了"


# ---------------- CTRL-1..CTRL-10 ----------------


def test_CTRL1_disputed_does_nothing(tmp_path, monkeypatch):
    env = make_env(tmp_path, allowed=False, state="LOCK_DISPUTED")
    prov = FakeProvider()
    _install(monkeypatch, prov)
    _o, res = run_orch(env)
    assert res["outcome"]["status"] == orch.DISPUTED
    board = board_of(env)
    assert board.all_tasks() == [], "不得 admission"
    assert prov.calls == [], "不得有任何模型调用（含 dispatch）"
    assert not os.path.exists(os.path.join(env["run_dir"], "orchestration", "dispatch.json"))


def test_CTRL2_invalid_dispatch_stops_before_any_worker(tmp_path, monkeypatch):
    bad = _default_tasks()
    bad[1]["plan_refs"] = ["这段话不在方案原文里"]          # plan_scope 校验必然失败
    env = make_env(tmp_path, tasks=bad)
    prov = FakeProvider()
    _install(monkeypatch, prov)
    _o, res = run_orch(env)
    assert res["outcome"]["status"] == orch.INVALID, res["outcome"]
    assert board_of(env).all_tasks() == [], "INVALID 不得 admission"
    assert [c for c in prov.calls if c["kind"] == "worker"] == [], "不得执行任何 Worker"


def test_CTRL3_deps_not_done_is_skip_not_error(tmp_path, monkeypatch):
    """`READY != runnable`：B 在 A 未 DONE 时被判 DEPS_NOT_DONE ⇒ skip（不是 error）。"""
    env = make_env(tmp_path)
    _install(monkeypatch, FakeProvider())
    board = board_of(env)
    board.load_dispatch({"status": "DISPATCH_READY",
                         "tasks": [task_a(), task_b()],
                         "topo_order": ["T-A", "T-B"]})
    probe = orch.probe_claim(board, "T-B")
    assert probe["ok"] is False and probe["reason"] == "DEPS_NOT_DONE"
    # 调度器把 B 跳过、去跑 A：整条 run 仍然是 RUNNING（nonterminal），而不是被当成失败
    st = orch.derive_run_status(vdc_result={"execution_allowed": True},
                                dispatch_status=pd.DISPATCH_READY,
                                tasks=board.all_tasks())
    assert st["status"] == orch.RUNNING          # B 不可运行，但 A 可运行 ⇒ nonterminal
    assert "T-A" in st["runnable"]


def test_CTRL4_resource_lock_held_means_no_side_effect_and_not_blocked(tmp_path, monkeypatch):
    env = make_env(tmp_path)
    _install(monkeypatch, FakeProvider())
    o, res = None, None

    # 外部 owner 先占住 A 需要的资源（用既有 API，不新造第二套 lock）
    db = os.path.join(env["run_dir"], "orchestration", "workboard.db")
    os.makedirs(os.path.dirname(db), exist_ok=True)
    locks = resource_locks.ResourceLocks(db, root=env["ws"])
    acq = locks.acquire("outsider", ["sandbox/a.txt"])
    assert acq["ok"] is True, acq

    o, res = run_orch(env)
    assert not os.path.exists(os.path.join(env["ws"], "sandbox", "a.txt")), "副作用必须为 0"
    assert res["outcome"]["status"] in (orch.WAITING, orch.RUNNING), res["outcome"]
    assert res["outcome"]["status"] != orch.BLOCKED, "transient ownership 不得 terminalize 成 BLOCKED"
    assert "T-A" in o.resource_blocked, o.resource_blocked


def test_CTRL5_reviewer_rejects_task_never_done(tmp_path, monkeypatch):
    env = make_env(tmp_path, checker=CHECKER_FAIL)
    obj = json.dumps({"objections": [{"objection_id": "R-1", "claim": "验收命令未通过",
                                      "severity": "F2", "affected_part": "sandbox/b.txt",
                                      "evidence": {"kind": "command",
                                                   "target": EVIDENCE_C}}]})
    prov = FakeProvider(reviewer_reply=obj)
    _install(monkeypatch, prov)
    _o, res = run_orch(env)
    board = board_of(env)
    states = {r["task_id"]: r["state"] for r in board.all_tasks()}
    assert states.get("T-C") != "DONE", states
    assert res["outcome"]["status"] == orch.BLOCKED, res["outcome"]
    assert res["outcome"]["root_blockers"], res["outcome"]


def test_CTRL6_no_eligible_worker_is_rejected_by_existing_authority(tmp_path, monkeypatch):
    bad = _default_tasks()
    bad[0]["required_capabilities"] = ["no-such-capability"]     # 无人合格
    env = make_env(tmp_path, tasks=bad)
    prov = FakeProvider()
    _install(monkeypatch, prov)
    _o, res = run_orch(env)
    assert res["outcome"]["status"] == orch.INVALID, res["outcome"]
    assert board_of(env).all_tasks() == []
    assert [c for c in prov.calls if c["kind"] == "worker"] == []
    # 不得 fallback：planner 也没被当成 worker 用
    assert all(c.get("marker") is None for c in prov.calls if c["kind"] == "worker")


def test_CTRL7_crash_after_A_done_resumes_without_rerunning_A(tmp_path, monkeypatch):
    env = make_env(tmp_path)
    _install(monkeypatch, FakeProvider())

    class Crash(Exception):
        pass

    calls = []

    def counting_runner(argv):
        task_file = argv[argv.index("--task") + 1]
        tid = json.load(open(task_file, encoding="utf-8"))["task_id"]
        calls.append(tid)
        return wr.main(argv)

    def die_after_first_pass(self):
        if calls == ["T-A"]:
            raise Crash("模拟：A DONE 之后、B 开始之前进程死亡")

    with pytest.raises(Crash):
        run_orch(env, worker_runner=counting_runner, pass_hook=die_after_first_pass)
    assert calls == ["T-A"], calls

    # restart：A 不得重复执行
    board_before = {r["task_id"]: r["state"] for r in board_of(env).all_tasks()}
    assert board_before["T-A"] == "DONE"
    _o2, res2 = run_orch(env, worker_runner=counting_runner)
    assert res2["outcome"]["status"] == orch.SUCCESS, res2["outcome"]
    assert calls.count("T-A") == 1, "A 被重复执行了：" + str(calls)
    assert calls.count("T-B") == 1 and calls.count("T-C") == 1, calls


def test_CTRL8_model_says_DONE_has_zero_terminal_authority(tmp_path, monkeypatch):
    """模型输出 "DONE" 但契约不成立 ⇒ Workboard 的 task 绝不能是 DONE。"""
    bad_submit = ("任务完成 DONE —— 我已全部做完\n"
                  + _submit(["sandbox/a.txt"], ["sandbox/NOT-DECLARED.txt"]))
    scripts = {"TASK-A": [json.dumps({"action": "write_file", "path": "sandbox/a.txt",
                                      "content": "A-CONTENT\n"}), bad_submit],
               "TASK-B": B_SCRIPT, "TASK-C": C_SCRIPT}
    env = make_env(tmp_path)
    prov = FakeProvider(scripts=scripts)
    _install(monkeypatch, prov)
    _o, res = run_orch(env, steps=4)
    states = {r["task_id"]: r["state"] for r in board_of(env).all_tasks()}
    assert states["T-A"] != "DONE", states
    assert res["outcome"]["status"] != orch.SUCCESS, res["outcome"]


def test_CTRL9_orphan_RUNNING_is_RECOVERY_REQUIRED_not_replayed(tmp_path, monkeypatch):
    env = make_env(tmp_path)
    prov = FakeProvider()
    _install(monkeypatch, prov)
    # 先正常跑一遍拿到合法的 dispatch + board
    _o, res = run_orch(env)
    assert res["outcome"]["status"] == orch.SUCCESS

    # 人为构造 orphan RUNNING：lease 已过期 + dangling worker_intent
    board = board_of(env)
    with board.con:
        board.con.execute("UPDATE tasks SET state=?, owner=?, lease_expires_at=?"
                          " WHERE task_id=?", (wb_mod.RUNNING, "dead-owner", 1.0, "T-A"))
    jroot = os.path.join(env["run_dir"], "orchestration", "journal")
    # ★ 2-1A D1 之后：RunStore.open() 自己从 durable steps 恢复 seq，
    #   编排器只用 public contract —— 这里只断言基线，不做任何修正。
    js = run_store.RunStore.open(jroot, orch.ORCH_RUN_ID)
    orch.verify_journal_seq(js)
    js.commit_step("worker_intent-T-A", {}, {"task_id": "T-A", "task_digest": "x"})
    js.commit_step("worker_returned-T-A", {}, {"task_id": "T-A", "rc": 0})
    js.commit_step("worker_intent-T-A", {}, {"task_id": "T-A", "task_digest": "x2"})

    before = len([c for c in prov.calls if c["kind"] == "worker"])
    _o2, res2 = run_orch(env)
    assert res2["outcome"]["status"] == orch.RECOVERY_REQUIRED, res2["outcome"]
    after = len([c for c in prov.calls if c["kind"] == "worker"])
    assert after == before, "ambiguous side-effect 绝不允许自动 replay"
    assert res2["outcome"]["dangling_worker"] == ["T-A"]


def test_CTRL10_task_materialization_drift_fails_closed(tmp_path, monkeypatch):
    env = make_env(tmp_path)
    prov = FakeProvider()
    _install(monkeypatch, prov)
    tdir = os.path.join(env["run_dir"], "orchestration", "tasks")
    os.makedirs(tdir, exist_ok=True)
    with open(os.path.join(tdir, "T-A.json"), "w", encoding="utf-8") as f:
        f.write('{"task_id": "T-A", "objective": "被篡改的内容"}')
    with pytest.raises(orch.TaskMaterializationDrift):
        run_orch(env)
    assert [c for c in prov.calls if c["kind"] == "worker"] == [], "drift 时不得执行 Worker"


# ---------------- probe 与 claim 的等价性（防止探测漂移） ----------------


def test_probe_matches_authoritative_claim_on_the_same_state(tmp_path):
    board = wb_mod.Workboard(str(tmp_path / "b.db"))
    board.load_dispatch({"status": "DISPATCH_READY",
                         "tasks": [task_a(), task_b()], "topo_order": ["T-A", "T-B"]})
    # B 依赖未满足：probe 与 claim 必须给同一个 reason
    assert orch.probe_claim(board, "T-B")["reason"] == board.claim("T-B", "W1")["reason"]
    # A 可 claim：probe ok，且 claim 真的成功
    assert orch.probe_claim(board, "T-A")["ok"] is True
    assert board.claim("T-A", "W1")["ok"] is True
    # 活租约下：两者都判 LEASE_HELD
    assert orch.probe_claim(board, "T-A")["reason"] == "LEASE_HELD"
    assert board.claim("T-A", "W2")["reason"] == "LEASE_HELD"
    # 不存在的任务
    assert orch.probe_claim(board, "T-Z")["reason"] == board.claim("T-Z", "W1")["reason"]


# ---------------- 纯函数：终态推导 ----------------


def _rows(**states):
    return [{"task_id": k.replace("_", "-"), "state": v, "deps": "[]", "owner": None,
             "lease_expires_at": None} for k, v in states.items()]


def test_derive_run_status_vocabulary():
    ok = {"execution_allowed": True}
    bad = {"execution_allowed": False}
    assert orch.derive_run_status(vdc_result=bad, dispatch_status=pd.DISPATCH_READY,
                                  tasks=[])["status"] == orch.DISPUTED
    assert orch.derive_run_status(vdc_result=ok, dispatch_status=pd.DISPATCH_INVALID,
                                  tasks=[])["status"] == orch.INVALID
    assert orch.derive_run_status(vdc_result=ok, dispatch_status=pd.DISPATCH_READY,
                                  tasks=_rows(T_A=wb_mod.DONE))["status"] == orch.SUCCESS
    assert orch.derive_run_status(vdc_result=ok, dispatch_status=pd.DISPATCH_READY,
                                  tasks=_rows(T_A=wb_mod.READY))["status"] == orch.RUNNING
    assert orch.derive_run_status(vdc_result=ok, dispatch_status=pd.DISPATCH_READY,
                                  tasks=_rows(T_A=wb_mod.BLOCKED))["status"] == orch.BLOCKED
    # dangling intent ⇒ RECOVERY_REQUIRED，不是 BLOCKED、不是 INVALID
    assert orch.derive_run_status(vdc_result=ok, dispatch_status=pd.DISPATCH_READY,
                                  tasks=_rows(T_A=wb_mod.RUNNING),
                                  dangling_worker=["T-A"])["status"] == orch.RECOVERY_REQUIRED


def test_derive_run_status_causal_blocking_and_waiting():
    """A=BLOCKED（root），B 依赖 A ⇒ B 是 causally blocked ⇒ 整个 run BLOCKED。"""
    tasks = [{"task_id": "T-A", "state": wb_mod.BLOCKED, "deps": "[]", "owner": None,
              "lease_expires_at": None},
             {"task_id": "T-B", "state": wb_mod.READY, "deps": '["T-A"]', "owner": None,
              "lease_expires_at": None}]
    st = orch.derive_run_status(vdc_result={"execution_allowed": True},
                                dispatch_status=pd.DISPATCH_READY, tasks=tasks)
    assert st["status"] == orch.BLOCKED and st["root_blockers"] == ["T-A"]
    assert st["causally_blocked"] == ["T-B"]
    # 只有未过期 lease ⇒ WAITING（nonterminal，不得 terminalize）
    live = [{"task_id": "T-A", "state": wb_mod.RUNNING, "deps": "[]", "owner": "W",
             "lease_expires_at": 9e9}]
    st2 = orch.derive_run_status(vdc_result={"execution_allowed": True},
                                 dispatch_status=pd.DISPATCH_READY, tasks=live, now=1.0)
    assert st2["status"] == orch.WAITING


# ---------------- G-4：lease characterization（先测清楚，再决定改不改） ----------------


def test_G4_worker_failure_lease_characterization(tmp_path, monkeypatch):
    """Worker 非 crash 失败后：task claim lease 与 resource lock 分别是什么状态？

    这是 **characterization**：先证明现状，再决定是否属于 liveness bug。
    """
    bad_submit = _submit(["sandbox/a.txt"], ["sandbox/NOT-DECLARED.txt"])
    scripts = {"TASK-A": [json.dumps({"action": "write_file", "path": "sandbox/a.txt",
                                      "content": "A-CONTENT\n"}), bad_submit],
               "TASK-B": B_SCRIPT, "TASK-C": C_SCRIPT}
    env = make_env(tmp_path)
    _install(monkeypatch, FakeProvider(scripts=scripts))
    o, res = run_orch(env, steps=4)
    board = board_of(env)
    row = board.get("T-A")
    results = {"task_state": row["state"], "owner": row["owner"],
               "lease_expires_at": row["lease_expires_at"],
               "locks_after_failure": locks_snapshot(env),
               "orchestrator_lock_release_attempts": o.lock_release_attempts}
    assert row["state"] == wb_mod.BLOCKED
    # 结论落成分类：task claim lease 残留（BLOCKED 后 owner 仍在）⇒ 属 LEASE_LIVENESS_DEBT；
    # 资源锁是否残留决定是否升级为 RESOURCE_LEASE_LIVENESS_BUG。
    legacy_debt = row["state"] == wb_mod.BLOCKED
    assert legacy_debt
    # 我们做了最小 additive 清理：既有 release API，协议未改
    if results["locks_after_failure"]:
        assert o.lock_release_attempts, "有残留锁时必须尝试既有 release 清理"


def locks_snapshot(env):
    locks = resource_locks.ResourceLocks(
        os.path.join(env["run_dir"], "orchestration", "workboard.db"), root=env["ws"])
    try:
        return locks.holders()
    except Exception:
        return None


# ---------------- frozen 原语缺陷的回归钉（未修，只绕过） ----------------


def test_D1_FIXED_runstore_open_restores_seq_from_durable_steps(tmp_path):
    """2-1A D1 修复后的行为：`open()` 自己从 durable steps 恢复 `_seq`。

    修复前（本测试原先钉住的缺陷）：`_seq` 归 0 ⇒ 下一次 commit 从 seq 1 重新编号
    ⇒ seq 重复 + manifest 计数回退；同 step_id 时更会**真覆盖**已有 checkpoint。
    现在：`next_seq = max_existing_seq + 1`，且旧文件字节不变。
    """
    root = str(tmp_path / "jr")
    os.makedirs(root, exist_ok=True)
    s = run_store.RunStore(root, run_id="r1")
    s.start(meta={})
    s.commit_step("a", {}, {})
    s.commit_step("b", {}, {})
    steps_dir = os.path.join(root, "r1", "steps")
    assert sorted(os.listdir(steps_dir)) == ["0001-a.json", "0002-b.json"]
    before = {n: open(os.path.join(steps_dir, n), "rb").read()
              for n in os.listdir(steps_dir)}

    r = run_store.RunStore.open(root, "r1")
    assert int(getattr(r, "_seq", 0) or 0) == 2, "open() 必须从 durable steps 恢复 seq"
    assert r.seq_recovery["source_of_truth"] == "steps/"
    assert r.seq_recovery["next_seq"] == 3

    r.commit_step("c", {}, {})
    ids = [(x["seq"], x["step_id"]) for x in r.valid_steps()]
    assert ids == [(1, "a"), (2, "b"), (3, "c")], ids
    assert sorted(os.listdir(steps_dir)) == ["0001-a.json", "0002-b.json", "0003-c.json"]
    assert int(r._manifest["step_count"]) == 3 and int(r._manifest["latest_seq"]) == 3
    # 旧 step 字节逐个不变
    for n, b in before.items():
        assert open(os.path.join(steps_dir, n), "rb").read() == b, n + " 被改动"

    # 同 step_id 复用也不得覆盖历史文件
    r.commit_step("a", {}, {})
    assert open(os.path.join(steps_dir, "0001-a.json"), "rb").read() == before["0001-a.json"]
