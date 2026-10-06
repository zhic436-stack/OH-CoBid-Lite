"""2-1A Execution Correctness Debt Closure 的验收。

只覆盖两件事：
  D1 `RUNSTORE_OPEN_DOES_NOT_RESTORE_SEQ` —— RunStore resume 序列正确性
  D2 `NO_KEYS` —— 空资源集合的执行语义

外加 2-1 的 claim/probe contract 钉子（CP-1..6）、zero-resource E2E、旧 run 读兼容。
**0 次真实 provider 调用。**
"""

import hashlib
import json
import os
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import orchestrator as orch          # noqa: E402
import resource_locks                # noqa: E402
import run_store                     # noqa: E402
import vdc_resumable as vr           # noqa: E402
import workboard as wb_mod           # noqa: E402
from test_orchestration import (FakeProvider, PLAN_REF_A, _install, board_of,   # noqa: E402
                                make_env, run_orch, task_a, task_b, task_c)

OLD_CLEAN_RUN = os.path.join(HERE, "demo-runs", "20260924-004050-81c6b5ec")


# ---------------- 工具 ----------------


def _store(root, run_id="r1"):
    s = run_store.RunStore(root, run_id=run_id)
    s.start(meta={})
    return s


def _steps_dir(root, run_id="r1"):
    return os.path.join(root, run_id, "steps")


def _hashes(d):
    return {n: hashlib.sha256(open(os.path.join(d, n), "rb").read()).hexdigest()
            for n in sorted(os.listdir(d))}


def _rewrite_manifest(root, run_id="r1", **changes):
    p = os.path.join(root, run_id, "manifest.json")
    man = run_store.read_checked_json(p)
    man.update(changes)
    run_store.atomic_write_json(p, run_store._with_checksum(man))


# ================= D1：RunStore reopen hard gates =================


def test_RS1_normal_reopen_next_seq_is_max_plus_one(tmp_path):
    root = str(tmp_path)
    s = _store(root)
    s.commit_step("a", {}, {})
    s.commit_step("b", {}, {})
    r = run_store.RunStore.open(root, "r1")
    assert r._seq == 2
    assert r.seq_recovery["durable_max_seq"] == 2 and r.seq_recovery["next_seq"] == 3
    r.commit_step("c", {}, {})
    assert [x["seq"] for x in r.valid_steps()] == [1, 2, 3]


def test_RS2_repeated_reopen_is_strictly_monotonic(tmp_path):
    root = str(tmp_path)
    s = _store(root)
    s.commit_step("s1", {}, {})
    seqs = [1]
    for i in (2, 3):
        r = run_store.RunStore.open(root, "r1")
        r.commit_step("s%d" % i, {}, {})
        seqs = [x["seq"] for x in r.valid_steps()]
    assert seqs == [1, 2, 3], seqs


def test_RS3_different_step_id_after_reopen_has_no_duplicate_seq(tmp_path):
    root = str(tmp_path)
    s = _store(root)
    s.commit_step("a", {}, {})
    r = run_store.RunStore.open(root, "r1")
    r.commit_step("totally-different", {}, {})
    seqs = [x["seq"] for x in r.valid_steps()]
    assert seqs == sorted(set(seqs)) == [1, 2]
    assert sorted(os.listdir(_steps_dir(root))) == ["0001-a.json", "0002-totally-different.json"]


def test_RS4_same_step_id_after_reopen_does_not_overwrite(tmp_path):
    root = str(tmp_path)
    s = _store(root)
    s.commit_step("a", {}, {"v": 1})
    d = _steps_dir(root)
    old = _hashes(d)
    r = run_store.RunStore.open(root, "r1")
    r.commit_step("a", {}, {"v": 2})
    assert sorted(os.listdir(d)) == ["0001-a.json", "0002-a.json"]
    assert _hashes(d)["0001-a.json"] == old["0001-a.json"], "历史 step 被覆盖"
    assert run_store.read_checked_json(os.path.join(d, "0001-a.json"))["state_after"] == {"v": 1}


def test_RS5_empty_run_baseline_and_first_commit(tmp_path):
    root = str(tmp_path)
    _store(root)
    r = run_store.RunStore.open(root, "r1")
    assert r._seq == 0 and r.seq_recovery["durable_max_seq"] == 0
    r.commit_step("first", {}, {})
    assert sorted(os.listdir(_steps_dir(root))) == ["0001-first.json"]
    assert [x["seq"] for x in r.valid_steps()] == [1]


def test_RS6_manifest_behind_steps_does_not_rewind_seq(tmp_path):
    root = str(tmp_path)
    s = _store(root)
    s.commit_step("a", {}, {})
    s.commit_step("b", {}, {})
    _rewrite_manifest(root, latest_seq=1, step_count=1)
    r = run_store.RunStore.open(root, "r1")
    assert r._seq == 2, "不得把 runtime seq 回退到落后的 manifest"
    assert r.seq_recovery["manifest_behind"] is True
    assert r.seq_recovery["source_of_truth"] == "steps/"
    assert r.seq_recovery["manifest_rewritten_at_open"] is False
    r.commit_step("c", {}, {})                     # 下一次 commit 自然自愈
    assert int(r._manifest["latest_seq"]) == 3 and int(r._manifest["step_count"]) == 3


def test_RS7_manifest_ahead_of_steps_fails_closed(tmp_path):
    root = str(tmp_path)
    s = _store(root)
    s.commit_step("a", {}, {})
    _rewrite_manifest(root, latest_seq=5, step_count=5)
    with pytest.raises(run_store.CorruptCheckpoint) as e:
        run_store.RunStore.open(root, "r1")
    assert "凭空前跳" in str(e.value)


def test_RS8_duplicate_seq_fails_closed(tmp_path):
    root = str(tmp_path)
    s = _store(root)
    s.commit_step("a", {}, {})
    d = _steps_dir(root)
    dup = run_store._with_checksum({
        "schema_version": run_store.SCHEMA_VERSION, "run_id": "r1", "step_id": "b",
        "seq": 1, "parent_step_id": None, "workflow_fingerprint": None,
        "context_pack": {"id": "legacy-full-history", "version": 1},
        "state_before": {}, "state_after": {}, "status": "OK", "created_at": 0.0,
        "extra": {}})
    run_store.atomic_write_json(os.path.join(d, "0001-b.json"), dup)
    _rewrite_manifest(root, latest_seq=1, step_count=2)
    with pytest.raises(run_store.CorruptCheckpoint) as e:
        run_store.RunStore.open(root, "r1")
    assert "重复 seq" in str(e.value)


def test_RS9_corrupt_step_is_excluded_from_recovery_but_never_overwritten(tmp_path):
    """RS-9：坏 step **不得参与 seq 恢复**，但**遵从既有 corruption 哲学**不得升级为拒绝。

    既有哲学（`test_run_store.py::test_c6_...` 钉住）：坏文件跳过、不算 valid state。
    本测试同时证明安全侧：即使坏文件的编号更高，新 commit 也**不会覆盖**它。
    """
    root = str(tmp_path)
    s = _store(root)
    s.commit_step("a", {}, {})
    d = _steps_dir(root)
    # 伪造一个编号更高、但 checksum 坏掉的 step
    bad = run_store._with_checksum({
        "schema_version": run_store.SCHEMA_VERSION, "run_id": "r1", "step_id": "later",
        "seq": 7, "parent_step_id": None, "workflow_fingerprint": None,
        "context_pack": {"id": "legacy-full-history", "version": 1},
        "state_before": {}, "state_after": {}, "status": "OK", "created_at": 0.0, "extra": {}})
    bad["state_after"] = {"tampered": True}                  # 破坏 checksum
    run_store.atomic_write_json(os.path.join(d, "0007-later.json"), bad)

    r = run_store.RunStore.open(root, "r1")                  # 不得抛错
    assert [c["file"] for c in r.corrupt] == ["0007-later.json"]
    assert r.seq_recovery["durable_max_seq"] == 1, "损坏记录不得参与恢复"
    assert r.seq_recovery["highest_occupied_seq"] == 7
    assert r.seq_recovery["next_seq"] == 8, "下一个编号必须避开已占用编号"
    assert r.seq_recovery["corrupt_raises"] is False
    before = open(os.path.join(d, "0007-later.json"), "rb").read()
    r.commit_step("next", {}, {})
    assert open(os.path.join(d, "0007-later.json"), "rb").read() == before, "坏文件被覆盖了"
    assert [x["seq"] for x in r.valid_steps()] == [1, 8]


def test_RS10_reopen_then_commit_leaves_every_old_step_byte_identical(tmp_path):
    """最重要的反向 control：旧 step bytes 必须逐个不变。"""
    root = str(tmp_path)
    s = _store(root)
    for i in range(4):
        s.commit_step("s%d" % i, {"i": i}, {"i": i})
    d = _steps_dir(root)
    before = _hashes(d)
    assert len(before) == 4
    r = run_store.RunStore.open(root, "r1")
    for i in (10, 11):
        r.commit_step("new%d" % i, {}, {})
    after = _hashes(d)
    for n, h in before.items():
        assert after.get(n) == h, n + " 被改写"
    # 新文件追加在更晚的 seq 上
    assert sorted(after) == sorted(before) + ["0005-new10.json", "0006-new11.json"]


# ================= D2：空资源集合语义 =================


def _locks(tmp_path):
    return resource_locks.ResourceLocks(str(tmp_path / "locks.db"), root=str(tmp_path / "ws"))


def _lock_rows(db_path):
    import sqlite3
    con = sqlite3.connect(db_path)
    try:
        return con.execute("SELECT key, owner FROM locks").fetchall()
    finally:
        con.close()


def test_NK1_NK2_empty_resource_acquire_is_success_noop_without_phantom_rows(tmp_path):
    lk = _locks(tmp_path)
    a = lk.acquire("A", [])
    assert a["ok"] is True, a
    assert a["reason"] == "NO_RESOURCES_REQUIRED"
    assert a["keys"] == [] and a["lease_expires_at"] is None
    assert _lock_rows(str(tmp_path / "locks.db")) == [], "不得产生 phantom lock row"


def test_NK3_two_empty_resource_owners_do_not_conflict(tmp_path):
    lk = _locks(tmp_path)
    assert lk.acquire("A", [])["ok"] is True
    assert lk.acquire("B", [])["ok"] is True, "空资源之间不得互相冲突"
    assert _lock_rows(str(tmp_path / "locks.db")) == []


def test_NK4_nonempty_mutual_exclusion_unchanged(tmp_path):
    lk = _locks(tmp_path)
    assert lk.acquire("A", ["x"])["ok"] is True
    b = lk.acquire("B", ["x"])
    assert b["ok"] is False and b["reason"] == "RESOURCE_BUSY", b
    assert [r[0] for r in _lock_rows(str(tmp_path / "locks.db"))] == \
        [lk_root_key(lk, "x")]


def lk_root_key(lk, rel):
    return resource_locks.normalize_keys([rel], root=lk.root)[0]


def test_NK5_multi_resource_all_or_none_unchanged(tmp_path):
    lk = _locks(tmp_path)
    assert lk.acquire("A", ["x", "y"])["ok"] is True
    b = lk.acquire("B", ["y", "z"])
    assert b["ok"] is False and b["reason"] == "RESOURCE_BUSY", b
    held = sorted(r[0] for r in _lock_rows(str(tmp_path / "locks.db")))
    assert held == sorted([lk_root_key(lk, "x"), lk_root_key(lk, "y")]), "z 不得被部分占用"


def test_NK6_empty_lifecycle_is_coherent_and_leaves_no_lease(tmp_path):
    lk = _locks(tmp_path)
    assert lk.acquire("A", [])["ok"] is True
    assert lk.renew("A", [])["ok"] is True
    rel = lk.release("A", [])
    assert rel["ok"] is True and rel["reason"] == "NO_RESOURCES_REQUIRED", rel
    assert lk.holders() == []
    assert _lock_rows(str(tmp_path / "locks.db")) == []


def test_NK7_expiry_and_takeover_semantics_unchanged(tmp_path):
    lk = resource_locks.ResourceLocks(str(tmp_path / "locks.db"), lease_seconds=0.2,
                                      root=str(tmp_path / "ws"))
    assert lk.acquire("A", ["x"])["ok"] is True
    assert lk.acquire("B", ["x"])["reason"] == "RESOURCE_BUSY"
    time.sleep(0.35)
    assert lk.acquire("B", ["x"])["ok"] is True, "过期后 takeover 语义必须不变"
    assert [r[1] for r in _lock_rows(str(tmp_path / "locks.db"))] == ["B"]


def _zero_resource_task():
    # ★ §九核查结论：validator 只要求 `deliverables`/`evidence` 非空，
    #   **没有任何 validator 要求 `affected_resources` 非空** ⇒ 空资源集在现有 task contract 里合法。
    return {"task_id": "T-Z", "objective": "TASK-Z 无声明资源的只读校验",
            "deliverables": ["只读校验结论：验收命令通过"], "dependencies": [],
            "required_capabilities": ["verify"], "required_tools": [],
            "evidence": ["python -c pass"], "affected_resources": [],
            "plan_refs": [PLAN_REF_A]}


def _zero_resource_scripts():
    return {"TASK-Z": [json.dumps({"action": "run_command", "command": "python -c pass"}),
                       json.dumps({"action": "submit",
                                   "deliverables": ["只读校验结论：验收命令通过"],
                                   "changed_resources": [], "evidence_claims": [],
                                   "unresolved_issues": []})]}


def _states_in_history(hist):
    return [h.get("state") for h in hist if h.get("event") == "TRANSITION"]


def test_NK1_zero_resource_task_passes_resource_gate_and_reaches_REVIEW(tmp_path, monkeypatch):
    """NK-1：合法空资源 task 在 Worker `--db` 路径下必须能
    claim → RUNNING → execute → REVIEW，**不得卡在 resource acquire**。

    这是 D2 的真实验收：修复前 `locks.acquire(model, [])` 返回 `NO_KEYS`（被当作失败）
    ⇒ Worker `release` + rc=4 ⇒ 永远到不了 RUNNING。
    """
    env = make_env(tmp_path, tasks=[_zero_resource_task()])
    prov = FakeProvider(scripts=_zero_resource_scripts())
    _install(monkeypatch, prov)
    o, res = run_orch(env)

    hist = json.loads((board_of(env).get("T-Z") or {}).get("history") or "[]")
    reached = _states_in_history(hist)
    assert "RUNNING" in reached, reached
    assert "REVIEW" in reached, reached
    assert o.resource_blocked == set(), "不得因为空资源集合被判成资源拿不到"
    assert _lock_rows(o.paths.db) == [], "NK-2：空资源不得留下 phantom lock row"
    assert res["outcome"]["status"] != orch.DISPUTED


def test_NK1b_zero_resource_task_is_executable_but_gate_requires_material_change(tmp_path,
                                                                                monkeypatch):
    """**登记项（不修）**：空资源 task 可执行，但过不了预验收。

    精确位置：`review_gate.pre_accept` 的 `if not changed: NO_CHANGE (blocking)`。
    空资源 task 不能写任何文件（它没声明资源）⇒ `changed_resources` 必为空
    ⇒ 必然 `NO_CHANGE` ⇒ BLOCKED。

    这是**任务模型/验收模型的约束**，不是 ResourceLocks 的 bug（D2 已在 NK-1 证明修好）。
    按 §十五 不得为此重开 ReviewGate 设计，故只登记、不修。
    """
    env = make_env(tmp_path, tasks=[_zero_resource_task()])
    _install(monkeypatch, FakeProvider(scripts=_zero_resource_scripts()))
    o, res = run_orch(env)
    assert (board_of(env).get("T-Z") or {}).get("state") == "BLOCKED"
    assert res["outcome"]["status"] == orch.BLOCKED
    rv_path = os.path.join(o.paths.review_log("T-Z"), "review-out.json")
    assert os.path.exists(rv_path), "ReviewGate 应当已运行并落盘裁决"
    rv = json.load(open(rv_path, encoding="utf-8"))
    assert rv["status"] == "BLOCKED"
    assert rv["board_transition"]["from"] == "REVIEW"
    # 没有请 Reviewer ⇒ 失败发生在**程序预验收**（0 模型调用）
    assert rv["reviewer_calls_this_process"] == 0, "预验收就拦下了，不该花钱请 Reviewer"

    # 精确复算这条规则（直接对真实 contract 调 pre_accept）
    import review_gate as rg

    class _WsStub:
        root = env["ws"]

        @staticmethod
        def resolve(rel, must_exist=True):                       # pragma: no cover
            raise AssertionError("本场景不该解析任何 changed 路径")

    class _LogStub:                     # pre_accept 用的是 append(kind, payload)
        def __init__(self):
            self.items = []

        def append(self, kind, payload):
            self.items.append((kind, payload))

    contract = json.load(open(o.paths.worker_out("T-Z"), encoding="utf-8"))
    pre = rg.pre_accept(_zero_resource_task(), contract, _WsStub(), _LogStub())
    kinds = [i["kind"] for i in pre["blocking"]]
    assert pre["ok"] is False and "NO_CHANGE" in kinds, kinds


# ================= CP-1..CP-6：claim / probe contract =================


def _board_snapshot(board):
    return json.dumps([[r["task_id"], r["state"], r["owner"], r["lease_expires_at"]]
                       for r in board.all_tasks()], sort_keys=True)


def test_CP1_CP2_CP3_probe_is_read_only(tmp_path):
    board = wb_mod.Workboard(str(tmp_path / "b.db"), lease_seconds=300.0)
    board.load_dispatch({"status": "DISPATCH_READY", "tasks": [task_a()],
                         "topo_order": ["T-A"]})
    before = _board_snapshot(board)
    assert orch.probe_claim(board, "T-A")["ok"] is True
    assert _board_snapshot(board) == before, "CP-1：probe 不得修改 Workboard"
    assert (board.get("T-A") or {}).get("owner") is None, "CP-2：probe 不得取得 lease"
    assert _lock_rows(str(tmp_path / "b.db")) == [], "CP-3：probe 不得取资源锁"


def test_CP4_orchestrator_obeys_authoritative_claim_over_probe(tmp_path, monkeypatch):
    """probe 说 runnable，但真正 claim 被拒（LEASE_HELD）⇒ 必须服从 claim。"""
    env = make_env(tmp_path, tasks=[task_a()])
    prov = FakeProvider(scripts={"TASK-A": [json.dumps(
        {"action": "submit", "deliverables": ["sandbox/a.txt"],
         "changed_resources": [], "evidence_claims": [], "unresolved_issues": []})]})
    _install(monkeypatch, prov)
    db = os.path.join(env["run_dir"], "orchestration", "workboard.db")
    os.makedirs(os.path.dirname(db), exist_ok=True)
    board = wb_mod.Workboard(db, lease_seconds=300.0)

    def racing_runner(argv):
        # 在 Worker 真正 claim 之前，让另一个 owner 抢到一把活租约
        board.claim("T-A", "outside-owner")
        import worker_runtime as wr
        return wr.main(argv)

    o, res = run_orch(env, worker_runner=racing_runner)
    assert (board.get("T-A") or {}).get("state") != "DONE", "probe 结果不得覆盖 authoritative claim"
    assert res["outcome"]["status"] in (orch.WAITING, orch.RUNNING), res["outcome"]


def test_CP5_deps_not_done_is_skip_not_error(tmp_path):
    board = wb_mod.Workboard(str(tmp_path / "b.db"))
    board.load_dispatch({"status": "DISPATCH_READY", "tasks": [task_a(), task_b()],
                         "topo_order": ["T-A", "T-B"]})
    p = orch.probe_claim(board, "T-B")
    assert p["reason"] == "DEPS_NOT_DONE"
    st = orch.derive_run_status(vdc_result={"execution_allowed": True},
                                dispatch_status="DISPATCH_READY", tasks=board.all_tasks())
    assert st["status"] == orch.RUNNING, "DEPS_NOT_DONE 只能是 skip，不是 ERROR/BLOCKED"


def test_CP6_orchestrator_has_no_authoritative_claim_path():
    """源码级钉子：orchestrator 不得再出现权威 claim 调用或私有 seq workaround。

    注意：构造 `wb_mod.Workboard(...)` **只读**看板是允许的（它不是 claim 路径）；
    文档里提到 `_aligned()` 也不算 —— 这里检查的是**定义与内部状态改写**是否存在。
    """
    src = open(os.path.join(HERE, "orchestrator.py"), encoding="utf-8").read()
    assert ".claim(" not in src, "orchestrator 出现了权威 claim 调用"
    assert "def _aligned" not in src, "私有 seq workaround 必须已删除"
    assert "store._seq =" not in src and "._seq =" not in src, \
        "orchestrator 不得修改 RunStore 内部 seq"
    assert "_manifest = " not in src, "orchestrator 不得改写 RunStore manifest"
    assert "verify_journal_seq" in src and "probe_claim" in src


# ================= 旧 run 读兼容（只读，禁止改历史文件） =================


def test_old_run_reopen_compatibility_is_read_only():
    if not os.path.isdir(OLD_CLEAN_RUN):
        pytest.skip("历史 fixture 不在本机")
    d = os.path.join(OLD_CLEAN_RUN, "steps")
    before = _hashes(d)
    s = run_store.RunStore.open(os.path.dirname(OLD_CLEAN_RUN),
                                os.path.basename(OLD_CLEAN_RUN))
    steps = s.valid_steps()
    assert len(steps) == len(before)
    assert s._seq == max(int(x["seq"]) for x in steps)
    assert s.seq_recovery["durable_max_seq"] == s._seq
    assert s.corrupt == []
    assert _hashes(d) == before, "只读兼容测试改动了历史 step"


def test_workflow_fingerprint_guard_is_a_separate_concern_from_persistence():
    """持久化兼容 ≠ 指纹兼容：显式指纹变更必须走既有 contract，不能偷偷绕过。"""
    if not os.path.isdir(OLD_CLEAN_RUN):
        pytest.skip("历史 fixture 不在本机")
    root, rid = os.path.dirname(OLD_CLEAN_RUN), os.path.basename(OLD_CLEAN_RUN)
    d = os.path.join(OLD_CLEAN_RUN, "steps")
    before = _hashes(d)
    # 1) 持久化层可读（不传指纹 ⇒ 不做指纹门）
    plain = run_store.RunStore.open(root, rid)
    assert plain.valid_steps()
    # 2) 指纹不匹配 ⇒ 拒绝静默 resume（既有 contract）
    with pytest.raises(run_store.WorkflowFingerprintMismatch):
        run_store.RunStore.open(root, rid, wf_fingerprint="deadbeef")
    # 3) 显式承担风险 ⇒ 放行
    risky = run_store.RunStore.open(root, rid, wf_fingerprint="deadbeef",
                                    allow_fingerprint_change=True)
    assert risky.valid_steps()
    assert _hashes(d) == before, "兼容性测试改动了历史 step"
    assert vr.wf_fingerprint() is not None
