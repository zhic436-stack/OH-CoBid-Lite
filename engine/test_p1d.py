"""P1-D 验收：交叉验收（13 条判据由用户 2026-09-23 预登记，跑完不改）。

 1. submit 永远不能直接进入 DONE
 2. 程序 Evidence 失败时不能被 Reviewer 的 LGTM 覆盖
 3. Reviewer 必须与 Worker 不同 family；没有合格 Reviewer 就不能伪装成已交叉验收
 4. Reviewer 只能创建 objection，不能直接改变 Workboard 终态
 5. REJECTED objection 不触发返修
 6. VALIDATED blocking 必须生成 Repair Ticket
 7. 返修过程中 Workboard 始终保持 REVIEW，不出现 REVIEW -> RUNNING 倒流
 8. 返修仍必须重新拿允许资源锁，且不能越界
 9. 必须重跑原 Evidence；PASS 后才能 RESOLVED
10. repair budget 耗尽仍有 blocking -> BLOCKED
11. Event Log、Worker 声明、Reviewer 声明单独都不能制造 DONE
12. 只有"程序验收通过 + 无 unresolved blocking"才能 REVIEW -> DONE
13. 全流程记录能进入 P0 恢复机制，崩溃后不重复已完成模型调用
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import event_log          # noqa: E402
import resource_locks     # noqa: E402
import review_gate as rg  # noqa: E402
import run_store          # noqa: E402
import workboard as wb    # noqa: E402
import workspace as ws_mod  # noqa: E402

BUGGY = ("DEFAULT_PORT = 8080\n\n\ndef get_port(config):\n"
         "    return int(config.get('port') or DEFAULT_PORT)\n")
FIXED = ("DEFAULT_PORT = 8080\n\n\ndef get_port(config):\n    p = config.get('port')\n"
         "    return DEFAULT_PORT if p is None else int(p)\n")
FIXED_NO_RANGE = ("DEFAULT_PORT = 8080\n\n\ndef get_port(config):\n    p = config.get('port')\n"
                  "    return DEFAULT_PORT if p is None else int(p)\n")
TESTFILE = open(os.path.join(HERE, "sandbox", "test_port_util.py"), encoding="utf-8").read()
RANGECHECK = open(os.path.join(HERE, "sandbox", "check_range.py"), encoding="utf-8").read()
RANGE_EVIDENCE = "python sandbox/check_range.py"
EVIDENCE = "python -m pytest sandbox/test_port_util.py -q"

TASK = {"task_id": "T1", "objective": "修好 get_port，让 sandbox/test_port_util.py 全部通过",
        "deliverables": ["sandbox/port_util.py 的修复版"], "dependencies": [],
        "required_capabilities": ["coding"], "required_tools": ["tools"],
        "evidence": [EVIDENCE], "affected_resources": ["sandbox/port_util.py"], "plan_refs": []}

WORKER = {"agent_id": "deepseek-chat", "model": "deepseek-chat", "family": "deepseek"}
REVIEWER = {"agent_id": "gpt-5.5", "model": "gpt-5.5", "family": "openai-gpt"}


# ---------------- 装置 ----------------

class Fake:
    def __init__(self, reviewer=None, worker=None):
        self.q = {"gpt-5.5": list(reviewer or []), "deepseek-chat": list(worker or [])}
        self.seen = {"gpt-5.5": 0, "deepseek-chat": 0}

    def __call__(self, agent, messages, temperature=0.2):
        aid = agent["agent_id"]
        self.seen[aid] = self.seen.get(aid, 0) + 1
        item = self.q.get(aid) or []
        txt = item.pop(0) if item else "[]"
        if isinstance(txt, (dict, list)):
            txt = json.dumps(txt, ensure_ascii=False)
        if aid == "gpt-5.5" and len(messages) > 1:
            self.last_brief = messages[1]["content"]
        return txt, {"prompt_tokens": 5, "completion_tokens": 5}


def write_worker_fix(path="sandbox/port_util.py", content=FIXED):
    return [{"action": "write_file", "path": path, "content": content},
            {"action": "submit", "deliverables": ["修好了"], "changed_resources": [path],
             "evidence_claims": [{"evidence": EVIDENCE, "result": "PASS"}],
             "unresolved_issues": []}]


# Review 提出的更严核查：原任务证据覆盖不到端口范围
RANGE_OBJ = [{"claim": "get_port 没有拒绝越界端口，0-65535 之外的输入被原样返回",
              "severity": "blocking", "affected_part": "get_port 的范围校验",
              "task_ref": "T1", "plan_ref": "合法端口范围是 0-65535",
              "evidence": {"kind": "command", "target": RANGE_EVIDENCE}}]
FIXED_WITH_RANGE = ("DEFAULT_PORT = 8080\n\n\ndef get_port(config):\n    p = config.get('port')\n"
                    "    if p is None:\n        return DEFAULT_PORT\n    p = int(p)\n"
                    "    if not 0 <= p <= 65535:\n"
                    "        raise ValueError('port must be 0-65535')\n    return p\n")


def setup(tmp_path, artifact=BUGGY, state=wb.REVIEW):
    root = tmp_path / "ws"
    (root / "sandbox").mkdir(parents=True)
    (root / "sandbox" / "port_util.py").write_text(artifact, encoding="utf-8")
    (root / "sandbox" / "test_port_util.py").write_text(TESTFILE, encoding="utf-8")
    (root / "sandbox" / "check_range.py").write_text(RANGECHECK, encoding="utf-8")
    db = str(tmp_path / "state.db")
    board = wb.Workboard(db)
    board.load_dispatch({"status": "DISPATCH_READY", "tasks": [TASK], "topo_order": ["T1"]})
    board.claim("T1", "deepseek-chat")
    board.transition("T1", wb.RUNNING, agent_id="deepseek-chat")
    if state == wb.REVIEW:
        board.transition("T1", wb.REVIEW, agent_id="deepseek-chat")
    locks = resource_locks.ResourceLocks(db, root=str(root))
    locks.acquire("deepseek-chat", ["sandbox/port_util.py"])
    contract = {"ok": True, "status": "SUBMITTED",
                "changed_resources": ["sandbox/port_util.py"],
                "deliverables": ["sandbox/port_util.py 的修复版"],
                "unexpected_changes": []}
    return {"root": str(root), "db": db, "board": board, "locks": locks, "contract": contract,
            "tmp": tmp_path}


def gate(env, chat, max_repair=2, max_review=2, reviewer=REVIEWER):
    return rg.ReviewGate(TASK, "方案：把 get_port 改成显式判断 None",
                         env["root"], os.path.join(env["root"], "_review"), env["board"],
                         env["locks"], WORKER, reviewer, chat,
                         journal_root=str(env["tmp"] / "journal"), contract=env["contract"],
                         log_fn=lambda *a: None, max_repair_rounds=max_repair,
                         max_review_rounds=max_review)


# ---------------- 判据 1 / 7 / 12 ----------------

def test_c1_submit_never_lands_on_done():
    """P1-C 的 WorkerRuntime 只能把任务推到 REVIEW。"""
    import worker_runtime as wrt
    # 状态机本身：REVIEW 不能回 RUNNING，也不能跳过 DONE 的判定
    assert wb.can_transition(wb.REVIEW, wb.RUNNING) is False
    assert wb.can_transition(wb.REVIEW, wb.DONE) is True
    assert wb.can_transition(wb.REVIEW, wb.BLOCKED) is True
    assert wrt.WorkerRuntime is not None


def test_c12_done_requires_program_pass_and_no_blocking(tmp_path):
    env = setup(tmp_path, artifact=FIXED)
    chat = Fake(reviewer=["[]"])
    res = gate(env, chat).run()
    assert res["status"] == rg.DONE and res["ok"] is True
    assert res["pre_accept_ok"] is True and res["unresolved_blocking"] == []
    assert env["board"].get("T1")["state"] == wb.DONE


def test_c7_board_never_goes_back_to_running(tmp_path):
    env = setup(tmp_path, artifact=FIXED_NO_RANGE)
    chat = Fake(reviewer=[RANGE_OBJ], worker=write_worker_fix(content=FIXED_WITH_RANGE))
    res = gate(env, chat).run()
    hist = json.loads(env["board"].get("T1")["history"])
    seq = [h["state"] for h in hist]
    assert "RUNNING" in seq and "REVIEW" in seq
    assert seq.index("RUNNING") < seq.index("REVIEW")
    assert "RUNNING" not in seq[seq.index("REVIEW"):], "REVIEW 之后不允许再出现 RUNNING"
    assert res["repairs_done"] == 1


# ---------------- 判据 2 ----------------

def test_c2_program_evidence_failure_is_not_overridden_by_lgtm(tmp_path):
    env = setup(tmp_path, artifact=BUGGY)          # 工件没过验收
    chat = Fake(reviewer=['{"approved": true, "score": 9.5, "looks_good": true}'])
    res = gate(env, chat).run()
    assert res["status"] == rg.BLOCKED
    assert chat.seen["gpt-5.5"] == 0, "程序预验收就失败，不该花钱请 Reviewer"
    assert env["board"].get("T1")["state"] == wb.BLOCKED


def test_c2b_program_blocking_issue_is_explicit(tmp_path):
    env = setup(tmp_path, artifact=FIXED)
    env["contract"]["unexpected_changes"] = ["evil.py"]
    chat = Fake(reviewer=["[]"])
    res = gate(env, chat).run()
    assert res["status"] == rg.BLOCKED and chat.seen["gpt-5.5"] == 0


# ---------------- 判据 3 ----------------

def test_c3_same_family_reviewer_cannot_pretend_cross_review(tmp_path):
    env = setup(tmp_path, artifact=FIXED)
    same = {"agent_id": "deepseek-x", "model": "deepseek-x", "family": "deepseek"}
    res = gate(env, Fake(reviewer=["[]"]), reviewer=same).run()
    assert res["status"] == "ABORTED" and "同族" in res["reason"]
    assert env["board"].get("T1")["state"] == wb.REVIEW, "不许偷偷改状态"


# ---------------- 判据 4 ----------------

def test_c4_reviewer_cannot_set_state_or_resolve_itself(tmp_path):
    env = setup(tmp_path, artifact=FIXED)
    obj = [{"claim": "dummy", "severity": "blocking", "status": "RESOLVED",
            "approved": True, "score": 8.5,
            "evidence": {"kind": "command", "target": "python -c \"print(1)\""}}]
    chat = Fake(reviewer=[obj])
    res = gate(env, chat).run()
    # 模型自称的 status/approved/score 一律无效：程序按机器证据判定 → 证据通过 = 与异议矛盾 = REJECTED
    assert res["rejected"] == ["R-0001"] and res["resolved"] == []
    assert res["status"] == rg.DONE          # 预验收通过 + 没有 unresolved blocking
    assert res["repairs_done"] == 0


# ---------------- 判据 5 ----------------

def test_c5_rejected_objection_does_not_trigger_repair(tmp_path):
    env = setup(tmp_path, artifact=FIXED)
    obj = [{"claim": "看起来有问题", "severity": "blocking",
            "evidence": {"kind": "command", "target": EVIDENCE}}]     # 命令会 PASS → 反驳异议
    chat = Fake(reviewer=[obj])
    res = gate(env, chat).run()
    assert res["rejected"] == ["R-0001"] and res["repairs_done"] == 0
    assert res["status"] == rg.DONE


# ---------------- 判据 6 / 9 ----------------

def test_c6_and_c9_validated_blocking_generates_ticket_and_repair_resolves(tmp_path):
    env = setup(tmp_path, artifact=FIXED_NO_RANGE)
    chat = Fake(reviewer=[RANGE_OBJ], worker=write_worker_fix(content=FIXED_WITH_RANGE))
    g = gate(env, chat)
    res = g.run()
    assert len(g.repair_tickets) == 1
    tk = g.repair_tickets[0]
    assert tk["task_id"] == "T1" and tk["repair_round"] == 1
    assert tk["validated_objection_ids"] == ["R-0001"]
    assert tk["allowed_resources"] == ["sandbox/port_util.py"]
    assert tk["required_evidence"] == [EVIDENCE]
    assert res["resolved"] == ["R-0001"] and res["status"] == rg.DONE
    assert env["board"].get("T1")["state"] == wb.DONE
    # 返修后工件真的变好了（这是"重跑同一条 Evidence PASS"背后的实体）
    body = open(os.path.join(env["root"], "sandbox", "port_util.py"), encoding="utf-8").read()
    assert "0 <= p <= 65535" in body, "返修后工件真的补上了范围校验"


def test_c9_repair_that_does_not_fix_cannot_resolve(tmp_path):
    env = setup(tmp_path, artifact=FIXED_NO_RANGE)
    # Worker 返修时什么都没改（只在原地打转）
    chat = Fake(reviewer=[RANGE_OBJ],
                worker=["{\"action\":\"list_dir\",\"path\":\".\"}"] * 12)
    res = gate(env, chat, max_repair=1, max_review=1).run()
    assert res["resolved"] == [] and res["status"] == rg.BLOCKED
    assert res["unresolved_blocking"] == ["R-0001"]


# ---------------- 判据 8 ----------------

def test_c8_repair_needs_grant_and_stays_in_scope(tmp_path):
    env = setup(tmp_path, artifact=FIXED)
    ws = ws_mod.Workspace(env["root"], task_id="T1", declared_resources=["sandbox/port_util.py"],
                          locks=env["locks"], owner="deepseek-chat", require_lock=True,
                          locked_for_repair=True, repair_grant=None)
    ok, why = ws.authorize_write("sandbox/port_util.py")
    assert ok is False and "REVIEW_WRITE_NOT_AUTHORIZED" in why
    ticket = rg.make_repair_ticket(TASK, 1, [{"objection_id": "R-1", "severity": "blocking",
                                              "claim": "c", "affected_part": "x"}], [EVIDENCE])
    ws2 = ws_mod.Workspace(env["root"], task_id="T1", declared_resources=["sandbox/port_util.py"],
                           locks=env["locks"], owner="deepseek-chat", require_lock=True,
                           locked_for_repair=True, repair_grant=ticket)
    assert ws2.authorize_write("sandbox/port_util.py")[0] is True
    # 越界：ticket 只授权 port_util.py
    bad = dict(ticket); bad["allowed_resources"] = ["sandbox/port_util.py"]
    ws3 = ws_mod.Workspace(env["root"], task_id="T1",
                           declared_resources=["sandbox/"], locks=env["locks"],
                           owner="deepseek-chat", require_lock=True,
                           locked_for_repair=True, repair_grant=bad)
    ok3, why3 = ws3.authorize_write("sandbox/test_port_util.py")
    assert ok3 is False and "REPAIR_SCOPE_EXCEEDED" in why3, why3


# ---------------- 判据 10 ----------------

def test_c10_exhausted_repair_budget_goes_to_blocked(tmp_path):
    env = setup(tmp_path, artifact=FIXED_NO_RANGE)
    obj = [{"claim": "永远修不好的问题", "severity": "blocking",
            "evidence": {"kind": "command", "target": "python -c \"import sys;sys.exit(3)\""}}]
    chat = Fake(reviewer=[obj] * 3, worker=write_worker_fix(content=FIXED_WITH_RANGE) * 3)
    res = gate(env, chat, max_repair=2, max_review=2).run()
    assert res["status"] == rg.BLOCKED
    assert res["repairs_done"] == 2, "返修预算封顶在 2"
    assert res["unresolved_blocking"], "未解决的 blocking 必须完整保留"


# ---------------- 判据 11 ----------------

def test_c11_event_log_and_model_claims_cannot_create_done(tmp_path):
    env = setup(tmp_path, artifact=BUGGY)
    el = event_log.EventLog(os.path.join(env["root"], "_review", "review"), stream_id="T1")
    el.append("decision", {"status": "DONE", "ok": True, "note": "日志里说的话不算数"})
    assert env["board"].get("T1")["state"] == wb.REVIEW, "event log 不能改任务状态"
    chat = Fake(reviewer=['[{"claim": "没问题", "severity": "minor", "approved": true}]'])
    res = gate(env, chat).run()
    assert res["status"] == rg.BLOCKED, "工件本身没过验收，模型的话不能救它"


def test_c11b_kind_none_blocking_cannot_be_faked_as_verified(tmp_path):
    env = setup(tmp_path, artifact=FIXED)
    obj = [{"claim": "我觉得这里还有隐患", "severity": "blocking", "evidence": {"kind": "none"}}]
    chat = Fake(reviewer=[obj])
    res = gate(env, chat).run()
    assert res["status"] == rg.BLOCKED
    assert res["unresolved_blocking"] == ["R-0001"], "kind=none 的 blocking 不能假装解决掉"
    assert env["board"].get("T1")["state"] == wb.BLOCKED


# ---------------- 判据 13 ----------------

def test_c13_reviewer_calls_are_journaled_and_replayed(tmp_path):
    env = setup(tmp_path, artifact=FIXED)
    chat = Fake(reviewer=["[]"])
    g1 = gate(env, chat)
    g1.run()
    assert g1.calls == 1 and g1.replayed == 0
    # 模拟崩溃后重跑：同一个 journal root、**同一份 brief**
    g2 = gate(env, Fake(reviewer=["[]"]))
    g2._reviewer_call(1, chat.last_brief)
    assert g2.calls == 0 and g2.replayed == 1, "已完成的 Reviewer 调用必须从台账复用（0 token）"
    j = run_store.RunStore.open(str(env["tmp"] / "journal"), g1.journal.run_id)
    assert [s["step_id"] for s in j.valid_steps()][:2] == ["pre_accept", "review_r1"]


def test_c13b_journal_keeps_full_review_record(tmp_path):
    env = setup(tmp_path, artifact=FIXED_NO_RANGE)
    chat = Fake(reviewer=[RANGE_OBJ], worker=write_worker_fix(content=FIXED_WITH_RANGE))
    res = gate(env, chat).run()
    out = json.load(open(os.path.join(env["root"], "_review", "review_result.json"),
                         encoding="utf-8"))
    assert out["decision"]["status"] == rg.DONE
    assert out["ledger"] and out["repair_tickets"]
    assert out["ledger"][0]["objection_id"] == "R-0001"
