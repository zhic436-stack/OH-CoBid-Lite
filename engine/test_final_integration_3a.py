"""Phase 3A Final Integration —— 生产控制链三段式（D1/D2/D3/D4 组合验收）。

生产组件（不 fake）：Planner dispatch、raw persistence、workspace materialization、
Workboard 转移、WorkerRuntime submission gate、deliverable discovery、ReviewGate authority、
依赖调度、derive_run_status / is_terminal_run_status。
仅 fake：provider/model cognition（gateway.request.urlopen 层）+ Worker 行为脚本 + Reviewer 回复。

计数语义（严格分开）：
  review_gate_invocations —— 控制权是否真的经过 ReviewGate
  reviewer_model_calls    —— ReviewGate 内部实际花的模型调用
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gateway                          # noqa: E402
import orchestrator as orch             # noqa: E402
import planner_dispatch as pd           # noqa: E402
import review_gate as rg                # noqa: E402
import workboard as wb                  # noqa: E402
import worker_runtime as wr             # noqa: E402
import workspace_materialization as wm   # noqa: E402
import test_orchestration as to          # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "results", "phase3a-engineering-closure")


def _tid_of(argv):
    for i, a in enumerate(argv):
        if a == "--task" and i + 1 < len(argv):
            return os.path.basename(argv[i + 1]).replace(".json", "")
    return None


class Counter:
    def __init__(self):
        self.gate = []
        self.worker = []
        self.pre_review_state = {}      # 生产权威转换证据：Gate 被调用时该任务的 board state
        self.pre_worker_state = {}


def _build(env, counter, trace, max_passes=40):
    kw = {"run_dir": env["run_dir"], "workspace": env["ws"], "doc": env["doc"],
          "planner_chat_fn": env["planner_chat_fn"]}
    if env.get("agents") is not None:
        kw["agents"] = env["agents"]
    pid = env.get("planner_id") or (next(iter(env["agents"])) if env.get("agents") else None)
    if pid:
        kw["planner_id"] = pid

    o = orch.Orchestrator(**kw, worker_model="deepseek-chat", reviewer_model="gpt-5.5",
                          steps=8, max_passes=max_passes,
                          pass_hook=lambda o: trace.append(
                              {t["task_id"]: t["state"] for t in o.board.all_tasks()}))

    def _row(tid):
        return next((t for t in o.board.all_tasks() if t["task_id"] == tid), None)

    def _review(argv):
        tid = _tid_of(argv)
        counter.gate.append(tid)
        row = _row(tid)
        counter.pre_review_state[tid] = row["state"] if row else None
        return rg.main(argv)

    def _worker(argv):
        tid = _tid_of(argv)
        counter.worker.append(tid)
        row = _row(tid)
        counter.pre_worker_state[tid] = row["state"] if row else None
        return wr.main(argv)

    # 生产控制权经过的接缝：真实 WorkerRuntime + 真实 ReviewGate（仅计数/取证，不改变行为）
    o.worker_runner = _worker
    o.review_runner = _review
    return o


def _canonical(o):
    return orch.derive_run_status(vdc_result={"execution_allowed": True},
                                  dispatch_status=pd.DISPATCH_READY,
                                  tasks=o.board.all_tasks())


def _reviewer_calls(provider):
    return sum(1 for c in provider.calls if c.get("kind") == "reviewer")


def _states(o):
    return {t["task_id"]: t["state"] for t in o.board.all_tasks()}


def _saw(trace, tid, state):
    return any(row.get(tid) == state for row in trace)


def _binding(o):
    out = {}
    for t in o.board.all_tasks():
        out[t["task_id"]] = json.loads(t.get("payload") or "{}").get("evidence")
    return out


def _dump(name, obj):
    os.makedirs(OUT, exist_ok=True)
    with io.open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=str)


import io   # noqa: E402


# ================= A. Happy：T-A → T-B → T-C =================

def test_happy_three_task_e2e(tmp_path, monkeypatch):
    provider = to.FakeProvider()
    to._install(monkeypatch, provider)
    env = to.make_env(tmp_path, tasks=[to.task_a(), to.task_b(), to.task_c()])
    c, trace = Counter(), []
    o = _build(env, c, trace)
    o.run()

    states = _states(o)
    st = _canonical(o)

    # (2) authoritative final board
    assert states == {"T-A": wb.DONE, "T-B": wb.DONE, "T-C": wb.DONE}, states
    # (1) transition evidence（生产权威）：Gate 被调用时任务必须已处于 REVIEW
    for tid in ("T-A", "T-B", "T-C"):
        assert c.pre_review_state.get(tid) == wb.REVIEW, \
            "%s 进入 Gate 时不在 REVIEW：%r" % (tid, c.pre_review_state)
    # (1b) 生产者边界不变量：编排器调用 Worker 时任务**尚未被 claim**（仍 READY）——
    #      因为 claim 权威属于 WorkerRuntime 自己，不属于编排器（刻意的权限分离）。
    #      随后该任务必然以 REVIEW 态出现在 Gate 前（由 (1) 证明），即 claim→RUNNING→REVIEW 真实发生。
    for tid in ("T-A", "T-B", "T-C"):
        assert c.pre_worker_state.get(tid) == wb.READY, c.pre_worker_state
    # (3) authority evidence：Gate 被调用 3 次（每个任务各一次）
    assert sorted(x for x in c.gate if x) == ["T-A", "T-B", "T-C"], c.gate
    # (4) run-level authority：canonical SUCCESS
    assert st["status"] == orch.SUCCESS, st
    assert orch.is_terminal_run_status(st["status"]) is True
    # 实际工件（Worker 产出）
    for rel in ("sandbox/a.txt", "sandbox/b.txt", "sandbox/verify.log"):
        p = os.path.join(env["ws"], rel)
        assert os.path.isfile(p) and os.path.getsize(p) > 0, rel
    assert wm.discover(env["ws"], ["sandbox/a.txt", "sandbox/b.txt",
                                   "sandbox/verify.log"])["count"] == 3
    _dump("e2e-happy-path.json", {
        "states": states, "review_gate_invocations": len([x for x in c.gate if x]),
        "review_gate_tasks": c.gate, "worker_invocations": c.worker,
        "reviewer_model_calls": _reviewer_calls(provider),
        "pre_review_state": c.pre_review_state, "trace": trace, "run_status": st,
        "note": "reviewer_model_calls 与 review_gate_invocations 严格分开统计"})


# ================= B. Upstream blocked：T-A CHECKER_FAIL =================

def test_upstream_blocked_descendants_never_admitted(tmp_path, monkeypatch):
    provider = to.FakeProvider()
    to._install(monkeypatch, provider)
    ta = to.task_a()
    ta["evidence"] = ["python sandbox/check_ab.py"]        # ← 只让 T-A 的验收失败
    tb = to.task_b()                                        # python -c pass (PASS)
    tc = to.task_c()
    tc["evidence"] = ["python -c pass"]                     # 显式 PASS（且它不应被执行）
    env = to.make_env(tmp_path, tasks=[ta, tb, tc], checker=to.CHECKER_FAIL)
    c, trace = Counter(), []
    o = _build(env, c, trace)
    o.run()

    states = _states(o)
    st = _canonical(o)
    bind = _binding(o)

    # checker assignment 必须机械可证
    assert bind["T-A"] == ["python sandbox/check_ab.py"], bind
    assert bind["T-B"] == ["python -c pass"], bind
    assert bind["T-C"] == ["python -c pass"], bind

    # T-A 完整轨迹
    assert c.pre_review_state.get("T-A") == wb.REVIEW, \
        "T-A 进入 Gate 时不在 REVIEW：%r" % c.pre_review_state
    assert states.get("T-A") == wb.BLOCKED, states
    # 上游阻塞后下游从未被 admit（**不要求物理 state = BLOCKED**）
    for tid in ("T-B", "T-C"):
        assert states.get(tid) != wb.DONE, states
        assert c.worker.count(tid) == 0, ("%s 被执行" % tid, c.worker)
        assert c.gate.count(tid) == 0, ("%s 进入 ReviewGate" % tid, c.gate)
    # run-level 终态由 canonical 得出
    assert st["status"] == orch.BLOCKED, st
    assert orch.is_terminal_run_status(st["status"]) is True
    assert "T-A" in (st["root_blockers"] + st["causally_blocked"]), st
    # 具体控制路径事实：程序预验收失败 ⇒ Gate 被调用但 0 次模型调用
    assert len([x for x in c.gate if x]) == 1, c.gate
    assert _reviewer_calls(provider) == 0, provider.calls
    _dump("e2e-blocked-path.json", {
        "checker_binding": bind, "states": states, "trace": trace,
        "review_gate_invocations": len([x for x in c.gate if x]),
        "review_gate_tasks": c.gate, "worker_invocations": c.worker,
        "reviewer_path_invocations": _reviewer_calls(provider),
        "provider_transport": "deterministic_fake", "real_provider_calls": 0,
        "descendants_executed": [t for t in ("T-B", "T-C") if c.worker.count(t)],
        "run_status": st,
        "note": "task physical state 与 run-level causal blockage 保持分离；"
                "不要求 T-B/T-C 物理变为 BLOCKED"})


# ================= C. Empty output：Runtime fail-closed =================

def test_empty_output_never_reaches_review_gate(tmp_path, monkeypatch):
    empty = json.dumps({"action": "submit", "deliverables": [],
                        "changed_resources": [], "evidence_claims": [],
                        "unresolved_issues": []})
    provider = to.FakeProvider(scripts={"TASK-A": [empty], "TASK-B": [empty],
                                        "TASK-C": [empty]})
    to._install(monkeypatch, provider)
    env = to.make_env(tmp_path, tasks=[to.task_a(), to.task_b(), to.task_c()])
    c, trace = Counter(), []
    o = _build(env, c, trace)
    o.run()
    states = _states(o)

    assert len([x for x in c.gate if x]) == 0, c.gate
    assert not any(v == wb.DONE for v in states.values()), states
    assert not c.pre_review_state, c.pre_review_state
    _dump("test-summary.json", {"empty_output_gate_invocations": 0,
                                "states": states})


# ================= D4 =================

def test_d4_raw_artifact_produced_by_real_dispatch(tmp_path, monkeypatch):
    import hashlib
    provider = to.FakeProvider()
    to._install(monkeypatch, provider)
    env = to.make_env(tmp_path, tasks=[to.task_a()])
    c, trace = Counter(), []
    o = _build(env, c, trace)
    o.run()
    raw_dir = os.path.join(env["run_dir"], "planner-raw")
    files = sorted(os.listdir(raw_dir)) if os.path.isdir(raw_dir) else []
    assert files, "真实 dispatch 未产生 raw artifact"
    rec = json.load(io.open(os.path.join(raw_dir, files[0]), encoding="utf-8"))
    assert rec["authority"] == "provenance_only_not_executable"
    assert rec["sha256"] == hashlib.sha256(rec["raw_text"].encode("utf-8")).hexdigest()
    assert rec["raw_text"].strip().startswith("{")
    _dump("planner-raw-persistence-proof.json", {
        "raw_dir": raw_dir, "files": files, "record": {k: rec[k] for k in
        ("run_id", "call_seq", "provider", "model", "sha256", "authority")},
        "digest_recomputed_ok": True})


def test_raw_sink_is_isolated_between_sequential_runs(tmp_path, monkeypatch):
    provider = to.FakeProvider()
    to._install(monkeypatch, provider)
    ea = to.make_env(tmp_path, tasks=[to.task_a()])
    _build(ea, Counter(), [])
    pd.get_raw_sink()(text="RUN-A-RAW")
    da = os.path.join(ea["run_dir"], "planner-raw")
    fa = sorted(os.listdir(da))
    eb = to.make_env(tmp_path / "b", tasks=[to.task_a()])
    _build(eb, Counter(), [])
    pd.get_raw_sink()(text="RUN-B-RAW")
    db = os.path.join(eb["run_dir"], "planner-raw")
    fb = sorted(os.listdir(db))
    a_all = "".join(io.open(os.path.join(da, f), encoding="utf-8").read() for f in fa)
    b_all = "".join(io.open(os.path.join(db, f), encoding="utf-8").read() for f in fb)
    assert "RUN-B-RAW" not in a_all
    assert "RUN-A-RAW" not in b_all
    assert "RUN-A-RAW" in a_all and "RUN-B-RAW" in b_all
