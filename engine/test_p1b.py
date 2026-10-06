"""P1-B 验收：workboard + resource_locks（判据用户 2026-09-23 预先登记，跑完不改）。

 1. 两个进程同时 claim 同一个 READY task，恰好一个成功
 2. dependency 未完成时 claim 必须失败
 3. lease 未过期不能抢占；过期后可以唯一接管
 4. 两个进程争同一资源，恰好一个获得
 5. 多资源获取满足 all-or-nothing
 6. [A,B] 与 [B,A] 的并发获取不会死锁
 7. 进程猝死后，过期 task claim 和 resource lock 都可恢复
 8. 非 owner 不能 release
 9. 状态不能逆流（DONE -> RUNNING 必须拒绝）
10. 全程不调用模型、零 token、零新增第三方依赖
"""

import ast
import json
import os
import subprocess
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import resource_locks as rl_mod     # noqa: E402
import workboard as wb_mod          # noqa: E402

PY = sys.executable
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")


# ---------------- 工具 ----------------

def dispatch_ready():
    def t(tid, deps):
        return {"task_id": tid, "objective": "o", "deliverables": ["d"],
                "dependencies": deps, "required_capabilities": ["coding"],
                "required_tools": [], "evidence": ["pytest"], "affected_resources": ["src/a.py"],
                "plan_refs": ["方案原文片段很长很长"]}
    return {"status": "DISPATCH_READY", "dispatch_ok": True,
            "tasks": [t("T1", []), t("T2", ["T1"])], "topo_order": ["T1", "T2"]}


def make_board(tmp_path, lease=300.0):
    db = str(tmp_path / "state.db")
    wb = wb_mod.Workboard(db, lease_seconds=lease)
    wb.load_dispatch(dispatch_ready())
    return db, wb


def make_locks(tmp_path, lease=300.0, root=None):
    db = str(tmp_path / "state.db")
    return db, rl_mod.ResourceLocks(db, lease_seconds=lease, root=root or str(tmp_path))


def spawn_pair(cmds, barrier, cwd=HERE):
    """同时起两个子进程，等 barrier 文件出现后再让它们动手。"""
    procs = [subprocess.Popen(c, cwd=cwd, env=ENV,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) for c in cmds]
    time.sleep(0.4)
    open(barrier, "w").close()
    out = []
    for p in procs:
        o, e = p.communicate(timeout=60)
        out.append({"rc": p.returncode, "out": o.decode("utf-8", "replace"),
                    "err": e.decode("utf-8", "replace")})
    return out


def wb_cmd(db, *args, barrier=""):
    c = [PY, os.path.join(HERE, "workboard.py"), "--db", db] + list(args)
    if barrier:
        c += ["--barrier", barrier]
    return c


def rl_cmd(db, *args, barrier="", root=""):
    c = [PY, os.path.join(HERE, "resource_locks.py"), "--db", db] + list(args)
    if root:
        c += ["--root", root]
    if barrier:
        c += ["--barrier", barrier]
    return c


# ---------------- 判据 1 ----------------

def test_c1_exactly_one_process_wins_the_claim(tmp_path):
    db, wb = make_board(tmp_path)
    barrier = str(tmp_path / "go")
    res = spawn_pair([wb_cmd(db, "claim", "--task", "T1", "--agent", "A", barrier=barrier),
                      wb_cmd(db, "claim", "--task", "T1", "--agent", "B", barrier=barrier)],
                     barrier)
    oks = [json.loads(r["out"]) for r in res if r["rc"] == 0]
    losers = [json.loads(r["out"]) for r in res if r["rc"] != 0]
    assert len(oks) == 1, res
    assert len(losers) == 1, res
    assert losers[0]["ok"] is False and losers[0]["reason"] == "LEASE_HELD"
    row = wb.get("T1")
    # claim 会把 READY 推进到 CLAIMED：既记下"谁负责"，也推进状态机
    assert row["owner"] == oks[0]["agent_id"] and row["state"] == wb_mod.CLAIMED


# ---------------- 判据 2 ----------------

def test_c2_cannot_claim_before_dependencies_are_done(tmp_path):
    db, wb = make_board(tmp_path)
    r = wb.claim("T2", "A")
    assert r["ok"] is False and r["reason"] == "DEPS_NOT_DONE"
    assert wb.get("T2")["owner"] is None
    wb.claim("T1", "A")                      # READY -> CLAIMED
    wb.transition("T1", wb_mod.RUNNING, agent_id="A")
    wb.transition("T1", wb_mod.REVIEW, agent_id="A")
    wb.transition("T1", wb_mod.DONE, agent_id="A")
    assert wb.claim("T2", "B")["ok"] is True


# ---------------- 判据 3 ----------------

def test_c3_lease_blocks_takeover_until_it_expires(tmp_path):
    db, wb = make_board(tmp_path, lease=0.3)
    assert wb.claim("T1", "A")["ok"] is True
    r = wb.claim("T1", "B")
    assert r["ok"] is False and r["reason"] == "LEASE_HELD"
    time.sleep(0.45)
    r2 = wb.claim("T1", "B")
    assert r2["ok"] is True and r2["reason"] == "TAKEOVER" and r2["takeover_from"] == "A"
    assert wb.get("T1")["owner"] == "B"
    # 接管不是状态逆流：状态仍停在原处（CLAIMED），不会倒回 READY
    assert wb.get("T1")["state"] == wb_mod.CLAIMED


def test_c3b_running_task_can_be_taken_over_without_going_backwards(tmp_path):
    db, wb = make_board(tmp_path, lease=0.3)
    wb.claim("T1", "A")                      # -> CLAIMED
    wb.transition("T1", wb_mod.RUNNING, agent_id="A")
    assert wb.claim("T1", "B")["ok"] is False
    time.sleep(0.45)
    r = wb.claim("T1", "B")
    assert r["ok"] is True
    assert wb.get("T1")["state"] == wb_mod.RUNNING, "接管不得把状态倒回 CLAIMED"


# ---------------- 判据 4 ----------------

def test_c4_exactly_one_process_gets_the_resource(tmp_path):
    db, locks = make_locks(tmp_path)
    barrier = str(tmp_path / "go")
    res = spawn_pair([rl_cmd(db, "acquire", "--owner", "A", "--keys", "src/a.py",
                             barrier=barrier, root=str(tmp_path)),
                      rl_cmd(db, "acquire", "--owner", "B", "--keys", "src/a.py",
                             barrier=barrier, root=str(tmp_path))],
                     barrier)
    oks = [json.loads(r["out"]) for r in res if r["rc"] == 0]
    bad = [json.loads(r["out"]) for r in res if r["rc"] != 0]
    assert len(oks) == 1 and len(bad) == 1, res
    assert bad[0]["reason"] == "RESOURCE_BUSY" and bad[0]["blocked_by"][0]["key"].endswith("src/a.py")
    assert len(locks.holders(["src/a.py"])) == 1


# ---------------- 判据 5 ----------------

def test_c5_multi_resource_acquire_is_all_or_nothing(tmp_path):
    db, locks = make_locks(tmp_path)
    assert locks.acquire("A", ["src/b.py"])["ok"] is True
    r = locks.acquire("B", ["src/a.py", "src/b.py"])
    assert r["ok"] is False and r["reason"] == "RESOURCE_BUSY"
    # ★ 关键：B 不能"拿到了 a.py、卡在 b.py、但 a.py 还占着"
    assert locks.holders(["src/a.py"]) == [], "半成功：a.py 被 B 占住了"
    assert locks.holders(["src/b.py"])[0]["owner"] == "A"


# ---------------- 判据 6 ----------------

def test_c6_opposite_order_acquisition_does_not_deadlock(tmp_path):
    # 顺序无关：规范化 + 排序后，[A,B] 与 [B,A] 是同一个申请序列
    assert rl_mod.normalize_keys(["src/b.py", "src/a.py"]) == \
        rl_mod.normalize_keys(["src/a.py", "src/b.py"])
    db, locks = make_locks(tmp_path)
    barrier = str(tmp_path / "go")
    t0 = time.time()
    res = spawn_pair([rl_cmd(db, "acquire", "--owner", "A", "--keys", "src/a.py,src/b.py",
                             barrier=barrier, root=str(tmp_path)),
                      rl_cmd(db, "acquire", "--owner", "B", "--keys", "src/b.py,src/a.py",
                             barrier=barrier, root=str(tmp_path))],
                     barrier)
    elapsed = time.time() - t0
    assert elapsed < 30, "疑似死锁"
    oks = [r for r in res if r["rc"] == 0]
    assert len(oks) == 1, res                       # 一个拿到全部，另一个全失败
    winner = json.loads(oks[0]["out"])["owner"]
    held = {h["key"].split("/")[-1]: h["owner"] for h in locks.holders()}
    assert held == {"a.py": winner, "b.py": winner}, "不能出现各持一半"
    # 失败者拿到 0 把锁
    loser = [json.loads(r["out"]) for r in res if r["rc"] != 0][0]
    assert loser["reason"] == "RESOURCE_BUSY"


# ---------------- 判据 7 ----------------

def test_c7_expired_claim_and_lock_are_recoverable_after_a_crash(tmp_path):
    db, wb = make_board(tmp_path, lease=0.4)
    _, locks = make_locks(tmp_path, lease=0.4)
    script = (
        "import sys;sys.path.insert(0,%r);"
        "import workboard,resource_locks;"
        "wb=workboard.Workboard(%r,lease_seconds=0.4);"
        "rl=resource_locks.ResourceLocks(%r,lease_seconds=0.4,root=%r);"
        "print(wb.claim('T1','A')['ok'], rl.acquire('A',['src/a.py'])['ok']);"
        "sys.stdout.flush();"
        "import os;os._exit(9)") % (HERE, db, db, str(tmp_path))
    p = subprocess.run([PY, "-c", script], cwd=HERE, env=ENV, capture_output=True, timeout=60)
    assert p.returncode == 9, p.stdout.decode("utf-8", "replace")
    assert wb.get("T1")["owner"] == "A"
    assert locks.holders(["src/a.py"])[0]["owner"] == "A"

    time.sleep(0.6)                                  # lease 过期
    assert wb.expired() and wb.expired()[0]["task_id"] == "T1"
    assert locks.expired() and locks.expired()[0]["owner"] == "A"
    r = wb.claim("T1", "B")
    assert r["ok"] is True and r["takeover_from"] == "A"
    r2 = locks.acquire("B", ["src/a.py"])
    assert r2["ok"] is True and locks.holders(["src/a.py"])[0]["owner"] == "B"


# ---------------- 判据 8 ----------------

def test_c8_non_owner_cannot_release(tmp_path):
    db, wb = make_board(tmp_path)
    wb.claim("T1", "A")
    r = wb.release("T1", "B")
    assert r["ok"] is False and r["reason"] == "NOT_OWNER"
    assert wb.get("T1")["owner"] == "A"
    assert wb.release("T1", "A")["ok"] is True and wb.get("T1")["owner"] is None

    _, locks = make_locks(tmp_path)
    locks.acquire("A", ["src/a.py"])
    r2 = locks.release("B", ["src/a.py"])
    assert r2["ok"] is False and r2["skipped"][0]["reason"] == "NOT_OWNER"
    assert locks.holders(["src/a.py"])[0]["owner"] == "A", "非 owner 不得释放别人的锁"


# ---------------- 判据 9 ----------------

def test_c9_state_cannot_flow_backwards(tmp_path):
    db, wb = make_board(tmp_path)
    wb.claim("T1", "A")                      # -> CLAIMED
    wb.transition("T1", wb_mod.RUNNING, agent_id="A")
    wb.transition("T1", wb_mod.REVIEW, agent_id="A")
    assert wb.transition("T1", wb_mod.DONE, agent_id="A")["ok"] is True
    bad = wb.transition("T1", wb_mod.RUNNING, agent_id="A")
    assert bad["ok"] is False and bad["reason"] == "ILLEGAL_TRANSITION"
    assert wb.get("T1")["state"] == wb_mod.DONE
    assert wb.transition("T2", wb_mod.DONE, agent_id="A")["ok"] is False   # READY -> DONE 也不行
    assert wb_mod.can_transition(wb_mod.DONE, wb_mod.REVIEW) is False


def test_c9b_dispatch_invalid_tasks_cannot_enter_the_workboard(tmp_path):
    db = str(tmp_path / "state.db")
    wb = wb_mod.Workboard(db)
    with pytest.raises(wb_mod.NotDispatchable):
        wb.load_dispatch({"status": "DISPATCH_INVALID", "tasks": [{"task_id": "T1"}]})
    assert wb.all_tasks() == []


def test_c9c_transition_requires_ownership(tmp_path):
    db, wb = make_board(tmp_path)
    wb.claim("T1", "A")                      # -> CLAIMED
    r = wb.transition("T1", wb_mod.RUNNING, agent_id="B")   # 合法目标，但 B 不是 owner
    assert r["ok"] is False and r["reason"] == "NOT_OWNER"


# ---------------- 判据 10 ----------------

def test_c10_no_model_calls_and_no_third_party_deps():
    std = set(sys.stdlib_module_names)
    local = {"workboard", "resource_locks", "gateway", "registry", "vdc_lite", "vdc_run",
             "run_store", "vdc_resumable", "planner_dispatch", "fake_models", "desk", "config"}
    for name in ("workboard.py", "resource_locks.py"):
        src = open(os.path.join(HERE, name), encoding="utf-8").read()
        tree = ast.parse(src)
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    mods.add(a.name.split(".")[0])
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                mods.add(n.module.split(".")[0])
        assert mods - std - local == set(), name
        # 这两个模块绝不碰模型调用层
        assert "gateway" not in mods and "registry" not in mods, name
