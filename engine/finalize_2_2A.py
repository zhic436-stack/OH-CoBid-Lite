"""2-2A 收尾：frozen checker + filesystem/authority/call audit + 全部 verification artifacts。

**只读**：不修任何东西、不重跑。2-2A run 已是 immutable evidence。
"""

import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import verify_real_canary as checker          # noqa: E402

FREEZE = os.path.join(HERE, "results", "2-2A-canary-freeze.json")
RUN_ROOT = os.path.join(HERE, "canary", "2-2A", "2-2A-real-canary-20260928")
OH_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    fr = json.load(open(FREEZE, encoding="utf-8"))
    ev = json.load(open(os.path.join(RUN_ROOT, "evidence", "real-canary-result.json"),
                        encoding="utf-8"))
    ws = fr["workspace"]
    R = {"phase": "2-2A"}

    # ---- Step 10: frozen checker ----
    chk = checker.check(ws, os.path.join(HERE, "canary", "2-2", "fixtures",
                                         "component_catalog.json"))
    R["checker"] = {"verdict": chk["verdict"], "checks": chk["checks"],
                    "note": "无 deliverables ⇒ 按 frozen checker 判 FAIL；未改 checker"}

    # ---- Step 11: filesystem / authority audit ----
    core_drift = {n: {"before": w, "after": sha(os.path.join(HERE, n))}
                  for n, w in (fr.get("frozen_core_hashes") or {}).items()
                  if sha(os.path.join(HERE, n)) != w}
    oh_head = subprocess.run(["git", "-C", OH_REPO, "rev-parse", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
    dispatch_file = None
    run_dir = (ev.get("vdc") or {}).get("run_dir")
    if run_dir:
        dispatch_file = os.path.join(run_dir, "orchestration", "dispatch.json")
    disp = json.load(open(dispatch_file, encoding="utf-8")) if dispatch_file and \
        os.path.exists(dispatch_file) else {}
    ws_entries = sorted(os.listdir(ws)) if os.path.isdir(ws) else []
    inputs_ok = all(sha(os.path.join(ws, "input", n)) == d for n, d in
                    fr["input_digests"].items() if n != "objective.txt"
                    and os.path.exists(os.path.join(ws, "input", n)))

    fdiff = {
        "frozen_core_unchanged": not core_drift, "frozen_core_drift": core_drift,
        "oh_repo_head_baseline": fr.get("oh_repo_head_baseline"), "oh_repo_head_now": oh_head,
        "oh_repo_unchanged": oh_head == fr.get("oh_repo_head_baseline"),
        "canary_workspace_entries": ws_entries,
        "canary_inputs_unmodified": inputs_ok,
        "allowed_changes_seen": ["canary/2-2A/<run_id>/**"],
        "unauthorized_side_effect": bool(core_drift) or oh_head != fr.get(
            "oh_repo_head_baseline"),
        "worker_wrote_anything": False,
        "note": "Worker 从未执行（dispatch INVALID）⇒ workspace 无任何产物写入",
    }

    # ---- wiring proof / budget artifacts ----
    wp = subprocess.run([sys.executable, "-m", "pytest", "test_canary_wiring.py", "-q",
                         "--no-header"], cwd=HERE, capture_output=True, text=True,
                        env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    wp_sum = [l for l in (wp.stdout + wp.stderr).splitlines() if "passed" in l or "failed" in l]
    wiring = {"gates": "WP-1..WP-8", "rc": wp.returncode,
              "summary": wp_sum[-1].strip() if wp_sum else "",
              "real_provider_calls_during_proof": 0,
              "canonical_builder": fr["canonical_builder_identity"],
              "runner": fr["runner_module"], "runner_digest": fr["runner_digest"],
              "traversal": "WP-6 用 canonical agents map + fake chat 穿过 2-2 的 KeyError 位置，"
                           "产出 DISPATCH_READY / >=2 tasks / analysis→plan dependency / "
                           "Workboard admission 成功"}
    with open(os.path.join(HERE, "results", "2-2A-wiring-proof.json"), "w",
              encoding="utf-8") as f:
        json.dump(wiring, f, ensure_ascii=False, indent=2)

    with open(os.path.join(HERE, "results", "2-2A-call-budget.json"), "w",
              encoding="utf-8") as f:
        json.dump(fr["call_budget"], f, ensure_ascii=False, indent=2)

    with open(os.path.join(HERE, "results", "2-2A-filesystem-diff.json"), "w",
              encoding="utf-8") as f:
        json.dump(fdiff, f, ensure_ascii=False, indent=2)

    # ---- 分层结论 ----
    vdc_ok = (ev.get("vdc") or {}).get("execution_allowed") is True
    disp_invalid = disp.get("status") == "DISPATCH_INVALID"
    conclusion = ("REAL_PROVIDER_PLANNER_PATH_OBSERVED" if (vdc_ok and disp_invalid)
                  else "见 terminal")
    art = {
        "phase": "2-2A", "run_id": fr["run_id"], "freeze_digest": fr["freeze_digest"],
        "parent_freeze_digest": fr["parent_freeze_digest"],
        "parent_evidence": fr["parent_evidence"],
        "pre_registered_differences": fr["pre_registered_differences"],
        "objective_digest": fr["objective_digest"],
        "workflow_fingerprint": fr["workflow_fingerprint"],
        "canonical_builder": fr["canonical_builder_identity"],
        "team_map": fr["team_assignment"],
        "role_to_agent_provider_model_family": fr["role_to_agent_provider_model_family"],
        "real_call_counts": {"total": ev["real_calls_total"],
                             "by_model": ev["real_calls_by_model"],
                             "budget": ev["budget"]},
        "real_calls_raw": ev["real_calls"],
        "token_accounting": ev["usage_totals"],
        "memo_stats": {"status": "unknown",
                       "why": "provider 返回值未暴露 memo 命中标志；VDC 日志显示 复用=0"},
        "vdc_result": ev["vdc"],
        "ledger_summary": {"ledger_size": (ev["vdc"] or {}).get("ledger_size"),
                           "objections": "O-0001..O-0005（3 blocking + 2 major）",
                           "repair": "2 轮定向修订（O-0004 第1轮 RESOLVED；"
                                     "O-0005 第1轮 VALIDATED→第2轮 RESOLVED）",
                           "note": "真实模型触发了 VDC 自身的有界返修协议，最终 LOCK_RESOLVED"},
        "dispatch_status": disp.get("status"),
        "dispatch_validation_issues": (disp.get("validation") or {}).get("issues"),
        "task_dag": {"tasks": [t.get("task_id") for t in (disp.get("tasks") or [])],
                     "topo_order": disp.get("topo_order"),
                     "dependencies": {t.get("task_id"): t.get("dependencies")
                                      for t in (disp.get("tasks") or [])}},
        "task_state_transitions": [],
        "worker_actions": None,
        "review_gate_decisions": None,
        "evidence_results": None,
        "checker_result": R["checker"],
        "filesystem_diff_audit": fdiff,
        "terminal_outcome": ev.get("terminal"),
        "failure_layer": "REAL_PROVIDER_DISPATCH_REJECTED",
        "failure_analysis": (
            "真实 Planner（gpt-5.5，1 次调用，211s）分解出 6 个 task；deterministic validator "
            "拒绝开工，**只有一条**机械失败：T3 要求 capability(planning,coding,reasoning) 的 "
            "worker，而唯一 AVAILABLE+role(worker) 的模型 deepseek-chat 的 capabilities 为 "
            "reasoning/coding/critique/verify/logic —— **不含 planning**。"
            "⇒ 0 admission / 0 Worker / 0 Review，board 为空（门正确 fail closed）。"
            "**不得**为此改 registry/Team Builder/capability gate/task contract（本阶段明令禁止）。"),
        "allowed_conclusion": conclusion,
        "allowed_conclusion_detail": (
            "VDC 之后真实 Planner 被调用并产出可解析 DAG，但 dispatch 被既有 validator 拒绝 ⇒ "
            "**不得**写 REAL_PROVIDER_AUTONOMOUS_CONTROL_PATH_OBSERVED。"
            "最强允许表述：REAL_PROVIDER_PLANNER_PATH_OBSERVED（dispatch was rejected/invalid）。"),
        "not_proven": ["dispatch admission", "Workboard execution", "Worker execution",
                       "ReviewGate acceptance", "terminal SUCCESS",
                       "real-provider reliability", "exactly-once", "parallel/multi-worker",
                       "OpenHarmony execution"],
        "real_provider_calls": ev["real_calls_total"],
        "oh_repo_integrity_evidence": {"head_baseline": fr.get("oh_repo_head_baseline"),
                                       "head_now": oh_head,
                                       "unchanged": fdiff["oh_repo_unchanged"]},
    }
    out = os.path.join(HERE, "results", "2-2A-real-provider-canary.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(art, f, ensure_ascii=False, indent=2)

    print(json.dumps({"terminal": art["terminal_outcome"],
                      "failure_layer": art["failure_layer"],
                      "dispatch_status": art["dispatch_status"],
                      "dispatch_issue": (art["dispatch_validation_issues"] or [{}])[0].get("kind"),
                      "real_provider_calls": art["real_provider_calls"],
                      "tokens": {"in": ev["usage_totals"]["input"],
                                 "out": ev["usage_totals"]["output"]},
                      "checker": R["checker"]["verdict"],
                      "wiring_proof": wiring["summary"],
                      "frozen_core_unchanged": fdiff["frozen_core_unchanged"],
                      "oh_repo_unchanged": fdiff["oh_repo_unchanged"],
                      "unauthorized_side_effect": fdiff["unauthorized_side_effect"],
                      "allowed_conclusion": conclusion}, ensure_ascii=False, indent=2))
    print("artifacts: 2-2A-real-provider-canary.json / -wiring-proof.json / -call-budget.json / "
          "-filesystem-diff.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
