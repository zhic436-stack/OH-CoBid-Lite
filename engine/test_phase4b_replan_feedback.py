"""re-plan 反馈通道（F1/F2/F3）：定点回灌被判失败任务的具体取值。

背景（r171 真实失败）：`dispatch()` 的有界重规划只回灌 `kind + 固定 detail`，
模型只能盲改整份计划 —— 实测 plan002（refs 逐字命中 11/21）经一次重规划后
退化成 plan003（0/8）。同时重规划里给出的"合法证据范例"自己写着 `--objective o`，
与 `_MIN_EVIDENCE_OBJECTIVE_CHARS = 12` 自相矛盾：模型照抄范例即被判失败。

这三项都属**生产者契约/反馈通道**修复，validator 判定不放宽（`validate_plan_scope`
仍是精确子串匹配、`_MIN_EVIDENCE_OBJECTIVE_CHARS` 仍是 12）。
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import planner_dispatch as pd   # noqa: E402

SCHEME = ("## 2. 设计\n"
          "新建文件 `src/cli.py`，其中 parse_args 负责解析 --objective / "
          "--source-project-path。\n"
          "在 run() 中调用 canonical_composition 并透传 run_root 与 run_id。\n"
          "自动化测试放在 tests/test_cli_r7.py。\n")

REF = "新建文件 `src/cli.py`"
REF2 = "在 run() 中调用 canonical_composition 并透传 run_root 与 run_id"
OBJ_OK = "创建一个 README.md 占位文件"   # F13：不得复用交付目标

REF_PARAPHRASED = "新建文件 src/cli.py"          # 丢了反引号 ⇒ 精确子串匹配不到
# run_root 必须是**字面**绝对路径：`%TEMP%` 之类会被 cmd.exe 展开，而接受期判据按字面
# 字符串定位 run_root ⇒ 展开写法永远无法满足 R7（见 pd.check_evidence_run_root 的
# EVIDENCE_RUN_ROOT_NOT_LITERAL 与 test_phase4b_r7_satisfiability.py）。
EVIDENCE_SHORT = ("python -m src.cli --objective test --source-project-path . "
                  "--run-root C:\\cobid-runs\\r1 --run-id r1")
EVIDENCE_OK = "python -m src.cli --help"    # F18：快证据（四 flag 调用会给 300s 预验收超时）
# 计划期「接线证据」硬契约（always-on，见 pd.check_canonical_wiring_evidence）：
# 交付 CLI 的任务必须有一条证据逐字出现 canonical 组合根符号 run_autonomous_project。
WIRE_EVIDENCE = 'findstr /c:"run_autonomous_project" src/cli.py'

DOC = {"models": [{"model_id": "m-worker", "model": "m-worker", "family": "famA",
                   "availability": "AVAILABLE",
                   "role_eligibility": {"planner": True, "critic": True, "verifier": True,
                                        "worker": True},
                   "capabilities": ["coding"], "supports": {"tools": True, "json": True}}]}
AGENTS = {"p": {"agent_id": "p"}}


def _task(refs, evidence, resources, acceptance="pytest 全绿"):
    return {"task_id": "T1", "objective": "实现正式 CLI 并交付自动化测试",
            "deliverables": ["src/cli.py"],
            "dependencies": [], "required_capabilities": ["coding"], "required_tools": [],
            "evidence": list(evidence), "affected_resources": list(resources),
            "plan_refs": list(refs), "acceptance": acceptance}


# 一次失败同时触发三类 issue（与 r171 dispatch.json 的真实三类一致）
BAD = {"tasks": [_task([REF_PARAPHRASED], ["python -m pytest tests/test_cli_r7.py -q",
                                           EVIDENCE_SHORT],
                       ["src/cli.py"])]}
GOOD = {"tasks": [_task([REF, REF2],
                        ["python -m pytest tests/test_cli_r7.py -q",
                         "python -m src.cli --help", EVIDENCE_OK,
                         WIRE_EVIDENCE],
                        ["src/cli.py", "tests/test_cli_r7.py"])]}


class FakeChat:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = 0
        self.messages = []

    def __call__(self, agent, messages, temperature=0.2):
        payload = self.payloads[min(self.calls, len(self.payloads) - 1)]
        self.calls += 1
        self.messages.append(messages)
        return json.dumps(payload, ensure_ascii=False), {"prompt_tokens": 1,
                                                         "completion_tokens": 1}


def _dispatch(chat, monkeypatch):
    monkeypatch.setenv("DSH_PLANNER_PROTOCOL", "planner-protocol@2")
    monkeypatch.setenv("DSH_REPLAN_BUDGET", "2")
    lock = {"state": "LOCK_RESOLVED", "execution_allowed": True,
            "final_scheme": SCHEME, "ledger": []}
    return pd.dispatch(lock, DOC, AGENTS, chat, "p", log=lambda *a: None)


def test_bad_plan_triggers_replan_and_feedback_replays_actual_values(monkeypatch):
    chat = FakeChat([BAD, GOOD])
    res = _dispatch(chat, monkeypatch)
    assert chat.calls == 2, "首次不合规 ⇒ 恰好 1 次定点重规划"
    assert res["status"] == pd.DISPATCH_READY and res["dispatch_allowed"] is True
    assert chat.calls == res["cost"]["calls"]

    rep = res["replan"][0]
    assert rep["issues_before"] >= 3 and rep["issues_after"] == 0

    fb_user = chat.messages[1][1]["content"]
    # 三类 issue 原文回灌
    for kind in ("OUT_OF_SCOPE", "EVIDENCE_OBJECTIVE_TOO_SHORT", "ACCEPTANCE_RESOURCE_GAP"):
        assert kind in fb_user
    # F2：被判失败任务的**具体取值**必须回灌，否则模型只能盲改整份计划
    assert json.dumps([REF_PARAPHRASED], ensure_ascii=False) in fb_user
    assert json.dumps(EVIDENCE_SHORT, ensure_ascii=False) in fb_user
    assert json.dumps(["src/cli.py"], ensure_ascii=False) in fb_user
    # 定点修复要求：只改被点名的任务
    assert "只修改上面被点名的任务" in fb_user
    # F1：合法范例不得再写占位 objective（与 _MIN_EVIDENCE_OBJECTIVE_CHARS=12 自相矛盾）
    assert "--objective o" not in fb_user
    assert OBJ_OK in fb_user


def test_replan_prompt_keeps_verbatim_markdown_contract(monkeypatch):
    chat = FakeChat([BAD, BAD, BAD])
    res = _dispatch(chat, monkeypatch)
    assert res["status"] == pd.DISPATCH_INVALID and res["dispatch_allowed"] is False
    assert len(res["replan"]) == 2, "重规划次数必须受 DSH_REPLAN_BUDGET 约束"
    assert any(i["kind"] == "OUT_OF_SCOPE" for i in res["validation"]["issues"])

    fb_sys = chat.messages[1][0]["content"]
    # F3：markdown 记号属于原文、禁止概括、精确子串匹配 —— 必须在系统契约里说清
    assert "逐字复制" in fb_sys and "反引号" in fb_sys
    assert "精确子串匹配" in fb_sys


def test_compliant_plan_needs_no_replan(monkeypatch):
    chat = FakeChat([GOOD])
    res = _dispatch(chat, monkeypatch)
    assert chat.calls == 1, "合规计划不得触发任何重规划"
    assert res["status"] == pd.DISPATCH_READY and res["replan"] == []


def test_validator_still_rejects_paraphrased_ref(monkeypatch):
    """反馈通道变聪明 ≠ 判据放宽：去掉 markdown 记号的引用仍然判 OUT_OF_SCOPE。"""
    issues = pd.validate_plan_scope([_task([REF_PARAPHRASED], [EVIDENCE_OK],
                                           ["tests/x.py"])], SCHEME)
    assert [i["kind"] for i in issues] == ["OUT_OF_SCOPE"]
    assert pd.validate_plan_scope([_task([REF], [EVIDENCE_OK], ["tests/x.py"])], SCHEME) == []


def test_missing_wiring_evidence_triggers_one_replan(monkeypatch):
    """接线契约是 always-on：canonical 链路的 lock 里没有 objective（F4），
    `check_objective_coverage` 因此空转 —— 但缺接线证据仍必须被拦下一次重规划。"""
    plan = {"tasks": [_task([REF, REF2],
                            ["python -m pytest tests/test_cli_r7.py -q",
                             "python -m src.cli --help", EVIDENCE_OK],
                            ["src/cli.py", "tests/test_cli_r7.py"])]}
    # F4 事实：无 objective ⇒ objective 派生判据空转
    assert pd.check_objective_coverage(plan["tasks"], "") == []
    assert [i["requirement"] for i in pd.check_canonical_wiring_evidence(plan["tasks"])] \
        == ["REQ_CANONICAL_CALL_PATH"]

    chat = FakeChat([plan, GOOD])
    res = _dispatch(chat, monkeypatch)
    assert chat.calls == 2, "缺接线证据 ⇒ 恰好 1 次定点重规划"
    assert res["status"] == pd.DISPATCH_READY and res["dispatch_allowed"] is True
    rep = res["replan"][0]
    assert rep["issues_before"] == 1 and rep["issues_after"] == 0
    # 反馈必须回灌修法本身（模型不靠猜）
    fb_user = chat.messages[1][1]["content"]
    assert "REQ_CANONICAL_CALL_PATH" in fb_user and "findstr" in fb_user
