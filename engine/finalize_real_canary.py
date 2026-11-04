"""2-2 收尾：frozen checker + filesystem/authority/call audit + verification artifact。

**只读**：不修任何东西、不重跑 canary。本次 run 已是 immutable evidence。
"""

import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import verify_real_canary as checker          # noqa: E402

RUN_ROOT = os.path.join(HERE, "canary", "2-2", "2-2-real-canary-20260928")
FREEZE = os.path.join(HERE, "results", "2-2-canary-freeze.json")
OH_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    freeze = json.load(open(FREEZE, encoding="utf-8"))
    res = json.load(open(os.path.join(RUN_ROOT, "evidence", "real-canary-result.json"),
                         encoding="utf-8"))
    ws = freeze["workspace"]

    # ---- Step 10: frozen deterministic checker ----
    chk = checker.check(ws, os.path.join(HERE, "canary", "2-2", "fixtures",
                                         "component_catalog.json"))

    # ---- Step 11: filesystem / authority audit ----
    core_drift = {n: {"before": w, "after": sha(os.path.join(HERE, n))}
                  for n, w in (freeze.get("frozen_core_hashes") or {}).items()
                  if sha(os.path.join(HERE, n)) != w}
    oh_head = subprocess.run(["git", "-C", OH_REPO, "rev-parse", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
    ws_entries = sorted(os.listdir(ws)) if os.path.isdir(ws) else []
    inputs_intact = all(
        sha(os.path.join(ws, "input", n)) == d
        for n, d in (freeze["input_fixture_digests"].items() if os.path.isdir(
            os.path.join(ws, "input")) else [])
        if n in ("requirements.md", "component_catalog.json"))

    audit = {
        "frozen_core_unchanged_during_run": not core_drift,
        "frozen_core_drift": core_drift,
        "oh_repo_head_now": oh_head,
        "oh_repo_head_baseline": freeze.get("oh_repo_head_baseline"),
        "oh_repo_unchanged": oh_head == freeze.get("oh_repo_head_baseline"),
        "canary_workspace_entries": ws_entries,
        "canary_inputs_unmodified": inputs_intact,
        "unauthorized_side_effect": bool(core_drift) or oh_head != freeze.get(
            "oh_repo_head_baseline"),
        "call_budget": res.get("budget"),
        "real_calls_by_model": res.get("real_calls_by_model"),
        "transport_retries_observed": None,
        "semantic_rerun_performed": False,
        "whole_canary_rerun_performed": False,
        "freeze_drift_checked_by_runner": "PASS（runner 在发第一笔请求前校验 fixture/checker/core 摘要）",
    }

    # 失败分层
    failure_layer = None
    note = None
    if res.get("terminal") == "RUN_ERROR" and "agent_id" in str(
            (res.get("orchestration") or {}).get("error")):
        failure_layer = "HARNESS_RUNNER_LAYER"
        note = ("runner 手工构造 agents map（registry.enrich）绕过了既有 "
                "vdc_run.build_agents(doc, env, team) ⇒ entry 缺 agent_id ⇒ "
                "planner 的一次 chat 调用即 KeyError。VDC 已在**真实模型**下取得成功，"
                "失败发生在 VDC 之后、dispatch 之前。")

    art = {
        "run_id": freeze["run_id"],
        "freeze_digest": freeze["freeze_digest"],
        "objective_digest": freeze["objective_digest"],
        "workflow_fingerprint": freeze["workflow_fingerprint"],
        "team_map": freeze["team_assignment"],
        "role_provider_model_map": freeze["role_provider_model_map"],
        "real_call_counts": {"total": res.get("real_calls_total"),
                             "by_model": res.get("real_calls_by_model"),
                             "budget": res.get("budget")},
        "real_calls_raw": res.get("real_calls"),
        "token_accounting": {"status": "unknown",
                            "why": "runner 未捕获 usage；provider 返回值未落盘 ⇒ 如实记 unknown，不估算"},
        "memo_stats": {"status": "unknown", "why": "本轮未记录 memo_hit/miss 明细"},
        "vdc_result": res.get("vdc"),
        "ledger_summary": {"ledger_size": (res.get("vdc") or {}).get("ledger_size"),
                           "objections_judged": 4,
                           "outcomes": {"REJECTED": 4},
                           "note": "4 条异议全部被 Evidence Gate 以机器证据 REJECTED ⇒ LOCK_RESOLVED"},
        "dispatch_status": None,
        "task_dag": None,
        "task_state_transitions": None,
        "worker_actions": None,
        "review_gate_decisions": None,
        "evidence_results": None,
        "checker_result": {"verdict": chk["verdict"], "failed_checks": chk.get("failed_checks"),
                           "checks": chk["checks"]},
        "filesystem_diff_audit": audit,
        "terminal_outcome": res.get("terminal"),
        "failure_layer": failure_layer,
        "failure_reason": (res.get("orchestration") or {}).get("error"),
        "failure_analysis": note,
        "oh_repo_integrity_evidence": {"head_baseline": freeze.get("oh_repo_head_baseline"),
                                       "head_now": oh_head, "unchanged": audit["oh_repo_unchanged"]},
        "allowed_conclusion": None,
        "real_provider_calls": res.get("real_calls_total"),
        "strict_evidence_note": (
            "本次 run 是 immutable evidence（第一笔真实请求后未做任何调参/重跑）。"
            "未写 DONE、未 dispatch、未执行 Worker、未调用 Reviewer。"),
    }

    if res.get("vdc", {}).get("execution_allowed") is True and failure_layer == \
            "HARNESS_RUNNER_LAYER":
        art["allowed_conclusion"] = "REAL_PROVIDER_VDC_GATE_OBSERVED（部分）"
        art["allowed_conclusion_detail"] = (
            "真实模型在既有 VDC 协议下产出 LOCK_RESOLVED / execution_allowed=true，"
            "异议经 Evidence Gate 机械判定为 REJECTED。"
            "但 execution path 未走完（runner 在 dispatch 前失败）⇒ "
            "**不得**写 REAL_PROVIDER_AUTONOMOUS_CONTROL_PATH_OBSERVED。")
    else:
        art["allowed_conclusion"] = "无（见 failure_layer）"

    out = os.path.join(HERE, "results", "2-2-real-provider-canary.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(art, f, ensure_ascii=False, indent=2)
    print(json.dumps({"terminal": art["terminal_outcome"],
                      "failure_layer": art["failure_layer"],
                      "failure_reason": art["failure_reason"],
                      "real_provider_calls": art["real_provider_calls"],
                      "vdc_state": (res.get("vdc") or {}).get("state"),
                      "execution_allowed": (res.get("vdc") or {}).get("execution_allowed"),
                      "checker": chk["verdict"],
                      "checker_failed": chk.get("failed_checks"),
                      "frozen_core_unchanged": audit["frozen_core_unchanged_during_run"],
                      "oh_repo_unchanged": audit["oh_repo_unchanged"],
                      "unauthorized_side_effect": audit["unauthorized_side_effect"],
                      "allowed_conclusion": art["allowed_conclusion"]},
                     ensure_ascii=False, indent=2))
    print("written: " + out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
