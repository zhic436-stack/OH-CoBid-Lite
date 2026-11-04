"""2-2C 终审交账：核验验收摘要中的事实断言 + 固化全阶段 findings ledger。

**只读**：不改任何历史 run / 不重跑 / 不新增架构。
"""

import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
canary = os.path.join(HERE, "canary", "2-2C", "2-2C-real-canary-20260928")
OH_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    ev = json.load(open(os.path.join(canary, "evidence", "real-canary-result.json"),
                        encoding="utf-8"))
    run_dir = ev["vdc"]["run_dir"]
    lock = json.load(open(os.path.join(run_dir, "result.json"), encoding="utf-8"))
    vdc_log = open(os.path.join(canary, "logs", "vdc.log"), encoding="utf-8").read()
    orch_log = open(os.path.join(canary, "logs", "orchestration.log"),
                    encoding="utf-8").read()

    # ---- 核验：VDC 8 条异议的逐条判定 ----
    verdicts = re.findall(r"(O-\d{4})\s*\[(\w+)\]\s*(\S+)\s*->\s*(\w+)", vdc_log)
    counts = {}
    for _oid, _sev, _fam, v in verdicts:
        counts[v] = counts.get(v, 0) + 1
    vdc_detail = {"ledger_size": ev["vdc"]["ledger_size"],
                  "objection_verdict_lines": [{"id": a, "severity": b, "family": c, "verdict": d}
                                              for a, b, c, d in verdicts],
                  "verdict_counts": counts,
                  "claimed_in_acceptance_summary": "8 条异议均被 Evidence Gate 驳回",
                  "verified": None,
                  "correction": None}
    if verdicts and all(v == "REJECTED" for *_x, v in verdicts):
        vdc_detail["verified"] = True
    else:
        vdc_detail["verified"] = False
        vdc_detail["correction"] = ("VDC 的 8 条 ledger 并非全部 REJECTED："
                                    + json.dumps(counts, ensure_ascii=False)
                                    + "；与 2-2A 同构（部分异议被 VALIDATED 并触发返修）。")

    # ---- 核验：到底几个 task 被真实执行 ----
    wl = os.path.join(run_dir, "orchestration", "worker-logs")
    ran = sorted(os.listdir(wl)) if os.path.isdir(wl) else []
    steps = {t: len(re.findall(r"step \d+ -> ", orch_log.split("task=" + t)[-1].split(
        "=====")[0])) if ("task=" + t) in orch_log else 0 for t in ran}
    task_exec = {"worker_log_dirs": ran, "tasks_that_really_ran": ran,
                 "claimed_in_acceptance_summary": "T1–T3 各执行 6 步",
                 "correction": ("只有 **T1** 进入真实 Worker 执行（6 步）；T2/T3 始终 READY，"
                                "被依赖阻塞（T2 deps T1、T3 deps T2），**未执行**。")
                 if ran == ["T1"] else None}

    # ---- 核验：拦截发生在哪一层 ----
    layer = {"claimed_in_acceptance_summary": "ReviewGate 阻止 ⇒ BLOCKED",
             "verified": False,
             "correction": ("拦下 Worker 的是**程序契约**（`deliverables 为空` 被打回，"
                            "worker_runtime 的 submit 校验），**ReviewGate 从未运行**"
                            "（无 review-logs 裁决、0 次 Reviewer 调用）。"
                            "review-logs 目录存在但无裁决文件。")}

    findings = [
        {"id": "CANARY3_WORKSPACE_NOT_SEEDED", "phase": "2-2C", "severity": "high",
         "status": "OPEN（未修，未重跑）", "layer": "harness/preflight",
         "detail": "2-2C freeze 脚本未把 fixtures 拷进 workspace/input/（2-2 preflight 做过）"
                   "⇒ 真实 Worker 无输入可读 ⇒ changed=[]、deliverables 为空被契约打回。",
         "evidence": "workspace_entries=[]；orchestration.log 中 test -s input/... 步失败"},
        {"id": "DERIVE_RUN_STATUS_BLOCKAGE_NOT_TRANSITIVE", "phase": "2-2C", "severity": "medium",
         "status": "OPEN", "layer": "orchestrator.derive_run_status",
         "detail": "causal blocking 非传递闭包（T3→T2→T1(BLOCKED) 只标到 T2）⇒ 误报非终态 WAITING，"
                   "正确应为 BLOCKED。",
         "evidence": "results/2-2C-real-provider-canary.json#correct_terminal_if_derive_were_correct"},
        {"id": "RUNNER_TREATS_NONTERMINAL_AS_TERMINAL", "phase": "2-2C", "severity": "low",
         "status": "OPEN", "layer": "runner（**不是** run-store）",
         "detail": "runner 把非终态 WAITING 当 terminal 汇报；orchestrator 语义是'不 commit 终态'。"},
        {"id": "PLANNER_RAW_RESPONSE_NOT_PERSISTED", "phase": "2-2B/2-2C", "severity": "low",
         "status": "OPEN（登记为 observability debt）", "layer": "planner_dispatch/dispatch path",
         "detail": "production path 不持久化 Decomposer 原始文本；本轮未做 additive observability"
                   "（避免侵入 Gateway）。"},
        {"id": "ZERO_RESOURCE_NO_CHANGE_INTERACTION_OBSERVED", "phase": "2-1A", "severity": "low",
         "status": "OPEN（收窄表述）", "layer": "task/acceptance 模型",
         "detail": "仅观察到该具体 zero-resource fixture 因 NO_CHANGE 未过预验收；"
                   "**不得**推广成 resources=[] ⇒ 结构上不能产生文件变化。"},
        {"id": "NO_KEYS_zero_resource_task_cannot_run", "phase": "2-1A→已修", "severity": "high",
         "status": "CLOSED（2-1A D2 已修）", "layer": "resource_locks",
         "detail": "acquire/renew/release 对空集合改为 coherent no-op（NO_RESOURCES_REQUIRED），"
                   "不创建 phantom row；非空互斥语义不变。"},
        {"id": "RUNSTORE_OPEN_DOES_NOT_RESTORE_SEQ", "phase": "2-1A→已修", "severity": "high",
         "status": "CLOSED（2-1A D1 已修）", "layer": "P0 RunStore",
         "detail": "open() 从 durable steps 恢复 _seq；manifest 落后以 steps 为准、超前 fail closed；"
                   "损坏 step 遵既有哲学跳过且编号避让不覆盖；orchestrator _aligned workaround 已删除。"},
        {"id": "LEASE_LIVENESS_DEBT", "phase": "2-1", "severity": "low", "status": "OPEN（登记）",
         "layer": "Workboard lease", "detail": "Worker 失败后 task claim lease 依赖 expiry 接管；"
                                               "不改 Workboard lease protocol。"},
        {"id": "T5_OBSERVED_VALUE_NEVER_COMPUTED", "phase": "1-5", "severity": "low",
         "status": "OPEN（登记）", "layer": "epoch_state._stats",
         "detail": "steps_remaining 恒为 None ⇒ T5 永不触发（reset 默认关闭，无生产影响）。"},
        {"id": "PRODUCTION_RESET_REACHABILITY_BROKEN", "phase": "1-4→1-5 已修", "severity": "high",
         "status": "CLOSED（REACHABLE_BUT_DEFAULT_DISABLED）", "layer": "context_manager/epoch_state",
         "detail": "state_segment 配置通路已接通，默认显式关闭。"},
    ]
    ledger = {
        "phase": "2-2C-final-review-handoff",
        "architecture_mainline": "CoBid-Desk 架构主线在此收口（不再 2-2D / 2-3 / 并行 / 新增 Agent）",
        "canary_history": {"2-2": {"terminal": "RUN_ERROR", "calls": 6},
                           "2-2A": {"terminal": "INVALID", "calls": 13},
                           "2-2B": {"terminal": "n/a（PHASE A，未发 canary）", "calls": 0},
                           "2-2C": {"terminal": "WAITING（记录）/应为 BLOCKED", "calls": 17}},
        "total_real_provider_calls": 36,
        "strongest_evidence_labels": {"2-2": "REAL_PROVIDER_VDC_CONTROL_GATE_OBSERVED (partial)",
                                      "2-2A": "REAL_PROVIDER_PLANNER_PATH_OBSERVED",
                                      "2-2C": "REAL_PROVIDER_WORKER_EXECUTION_PATH_OBSERVED"},
        "never_observed": ["REAL_PROVIDER_AUTONOMOUS_CONTROL_PATH_OBSERVED",
                           "REAL_PROVIDER_REVIEW_GATE_OBSERVED",
                           "terminal SUCCESS", "parallel/multi-worker", "dynamic DAG",
                           "OpenHarmony execution", "competition complete"],
        "acceptance_summary_verifications": {
            "vdc_objection_verdicts": vdc_detail,
            "which_tasks_really_executed": task_exec,
            "which_layer_blocked": layer,
        },
        "findings": findings,
        "evidence_integrity": {
            "2-2-freeze": sha(os.path.join(RESULTS, "2-2-canary-freeze.json")),
            "2-2A-freeze": sha(os.path.join(RESULTS, "2-2A-canary-freeze.json")),
            "2-2B-ruling": sha(os.path.join(RESULTS, "2-2B-root-cause-ruling.json")),
            "2-2C-freeze": sha(os.path.join(RESULTS, "2-2C-canary-freeze.json")),
            "2-2C-canary": sha(os.path.join(RESULTS, "2-2C-real-provider-canary.json")),
        },
        "oh_repo": {"head": subprocess.run(["git", "-C", OH_REPO, "rev-parse", "HEAD"],
                                           capture_output=True, text=True).stdout.strip(),
                    "written_by_this_session": False},
        "next_mainline": {"name": "COMPETITION_EVIDENCE_CLOSURE", "registered": True,
                          "executed": False,
                          "scope": ["L4 Evidence Audit", "Submission-Version Binding",
                                    "Platform Positioning",
                                    "OpenHarmony 6.0.0.1 Evidence Gap Decision"]},
        "not_started_on_purpose": ["PPT / 答辩材料（用户既有裁定：留到最后阶段再写；"
                                   "2-2C 指令 §27 亦列为禁止项）",
                                   "competition packaging",
                                   "任何 CoBid-Desk 架构扩展"],
    }
    out = os.path.join(RESULTS, "2-2C-final-review-handoff.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=2)

    print(json.dumps({
        "vdc_verdicts": counters_prep(vdc_detail),
        "tasks_really_ran": ran,
        "blocked_by_layer": "worker_runtime 程序契约（ReviewGate 未运行）",
        "open_findings": [f["id"] for f in findings if f["status"].startswith("OPEN")],
        "closed_findings": [f["id"] for f in findings if f["status"].startswith("CLOSED")],
        "total_real_provider_calls": ledger["total_real_provider_calls"],
        "ledger": out,
    }, ensure_ascii=False, indent=2))
    return 0


def counters_prep(v):
    return {"ledger_size": v["ledger_size"], "verdict_counts": v["verdict_counts"],
            "verified_all_rejected": v["verified"], "correction": v["correction"]}


if __name__ == "__main__":
    sys.exit(main())
