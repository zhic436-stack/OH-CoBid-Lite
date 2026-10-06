"""Phase 3A / D2 + D3 targeted tests —— run 终态推导与传递阻塞。

六个 DAG（Phase 3A checkpoint 定义）：
    A  T1/T2/T3 全 DONE                    → SUCCESS
    B  T1 BLOCKED, T2←T1, T3←T2            → BLOCKED（传递闭包）
    C  T1 DONE, T2 BLOCKED, T3←T2          → BLOCKED
    D  T1→T2 BLOCKED, T1→T3 DONE           → BLOCKED
    E  T1→T2 BLOCKED, T1→T3 READY          → NONTERMINAL（★ 不得因存在 BLOCKED 就判 BLOCKED）
    F  存在 REVIEW / live RUNNING          → NONTERMINAL

D3：runner 必须只认 `is_terminal_run_status` 单一 helper。
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orchestrator as orch          # noqa: E402
import planner_dispatch as pd        # noqa: E402
import workboard as wb               # noqa: E402


def T(tid, state, deps=(), owner=None, lease_expires_at=None):
    return {"task_id": tid, "state": state, "deps": json.dumps(list(deps)),
            "owner": owner, "lease_expires_at": lease_expires_at}


def derive(tasks, **kw):
    return orch.derive_run_status(vdc_result={"execution_allowed": True},
                                  dispatch_status=pd.DISPATCH_READY, tasks=tasks, **kw)


# ---------------- A ----------------

def test_A_all_done_is_success():
    r = derive([T("T1", wb.DONE), T("T2", wb.DONE, ["T1"]), T("T3", wb.DONE, ["T2"])])
    assert r["status"] == orch.SUCCESS
    assert orch.is_terminal_run_status(r["status"]) is True


# ---------------- B ----------------

def test_B_root_blocked_propagates_transitively():
    r = derive([T("T1", wb.BLOCKED), T("T2", wb.READY, ["T1"]), T("T3", wb.READY, ["T2"])])
    assert r["status"] == orch.BLOCKED, r
    # ★ 修正前 T3 不在 causally_blocked 里 ⇒ 会错误返回 WAITING
    assert "T2" in r["causally_blocked"] and "T3" in r["causally_blocked"]
    assert orch.is_terminal_run_status(r["status"]) is True


# ---------------- C ----------------

def test_C_mid_blocked_propagates():
    r = derive([T("T1", wb.DONE), T("T2", wb.BLOCKED, ["T1"]), T("T3", wb.READY, ["T2"])])
    assert r["status"] == orch.BLOCKED, r
    assert "T3" in r["causally_blocked"]


# ---------------- D ----------------

def test_D_branch_one_blocked_no_other_work():
    r = derive([T("T1", wb.DONE), T("T2", wb.BLOCKED, ["T1"]), T("T3", wb.DONE, ["T1"])])
    assert r["status"] == orch.BLOCKED, r


# ---------------- E ----------------

def test_E_blocked_branch_with_runnable_sibling_is_nonterminal():
    """★ 关键反例：存在 BLOCKED task 不等于 run BLOCKED。"""
    r = derive([T("T1", wb.DONE), T("T2", wb.BLOCKED, ["T1"]), T("T3", wb.READY, ["T1"])])
    assert r["status"] != orch.BLOCKED, r
    assert orch.is_terminal_run_status(r["status"]) is False
    assert r["status"] in (orch.RUNNING, orch.WAITING)


# ---------------- F ----------------

def test_F_review_in_flight_is_nonterminal():
    r = derive([T("T1", wb.REVIEW), T("T2", wb.READY, ["T1"])])
    assert orch.is_terminal_run_status(r["status"]) is False, r


def test_F2_live_running_lease_is_nonterminal():
    now = time.time()
    r = derive([T("T1", wb.RUNNING, [], owner="w1", lease_expires_at=now + 300)])
    assert r["status"] == orch.WAITING
    assert orch.is_terminal_run_status(r["status"]) is False


# ---------------- 既有语义不得被破坏 ----------------

def test_vdc_denied_is_disputed_not_progress():
    r = orch.derive_run_status(vdc_result={"execution_allowed": False},
                               dispatch_status=pd.DISPATCH_READY, tasks=[T("T1", wb.READY)])
    assert r["status"] == orch.DISPUTED
    assert orch.is_terminal_run_status(r["status"]) is True


def test_dispatch_not_ready_is_invalid():
    r = orch.derive_run_status(vdc_result={"execution_allowed": True},
                               dispatch_status="SOMETHING_ELSE", tasks=[T("T1", wb.READY)])
    assert r["status"] == orch.INVALID
    assert orch.is_terminal_run_status(r["status"]) is True


def test_dangling_intent_is_recovery_required():
    r = derive([T("T1", wb.RUNNING, [], owner="w1", lease_expires_at=time.time() + 300)],
               dangling_worker=("T1",))
    assert r["status"] == orch.RECOVERY_REQUIRED
    assert orch.is_terminal_run_status(r["status"]) is True


def test_cycle_does_not_hang_and_is_conservatively_blocked():
    """成环时保守判不可达，且不得无限递归。"""
    r = derive([T("T1", wb.BLOCKED, ["T2"]), T("T2", wb.READY, ["T1"])])
    assert r["status"] in (orch.BLOCKED, orch.WAITING)


# ---------------- D3：单一权威 ----------------

def test_d3_terminal_set_is_single_source():
    assert orch.is_terminal_run_status(orch.SUCCESS) is True
    assert orch.is_terminal_run_status(orch.BLOCKED) is True
    assert orch.is_terminal_run_status(orch.INVALID) is True
    assert orch.is_terminal_run_status(orch.RECOVERY_REQUIRED) is True
    assert orch.is_terminal_run_status(orch.RUNNING) is False
    assert orch.is_terminal_run_status(orch.WAITING) is False
    assert len(orch.TERMINAL_RUN_STATUSES) == 5
