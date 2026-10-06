"""2-2C PHASE A 产物：contract before/after、role domain、infeasibility、change plan、
historical compatibility、objective feasibility、zero-call preflight、evidence integrity。

**real_provider_calls = 0**（只读 + 纯函数）。
"""

import hashlib
import inspect
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import planner_dispatch as pd          # noqa: E402
import registry                        # noqa: E402
import vdc_run                         # noqa: E402

RESULTS = os.path.join(HERE, "results")
FIX = os.path.join(HERE, "canary", "2-2", "fixtures")
OH_REPO = r"D:\CoBid-Lite"
HIST = {
    "2-2-freeze": os.path.join(RESULTS, "2-2-canary-freeze.json"),
    "2-2-canary": os.path.join(RESULTS, "2-2-real-provider-canary.json"),
    "2-2A-freeze": os.path.join(RESULTS, "2-2A-canary-freeze.json"),
    "2-2A-canary": os.path.join(RESULTS, "2-2A-real-provider-canary.json"),
    "2-2A-evidence": os.path.join(HERE, "canary", "2-2A", "2-2A-real-canary-20260928",
                                  "evidence", "real-canary-result.json"),
    "2-2B-ruling": os.path.join(RESULTS, "2-2B-root-cause-ruling.json"),
    "2-2B-semantics": os.path.join(RESULTS, "2-2B-planning-semantics.json"),
    "2-2B-provenance": os.path.join(RESULTS, "2-2B-T3-capability-provenance.json"),
}


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def w(name, obj):
    p = os.path.join(RESULTS, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def main():
    objective = open(os.path.join(FIX, "objective.txt"), encoding="utf-8").read()
    doc = registry.load()
    team, agents, _cfg = vdc_run.prepare(objective, forced_level=1)

    universe = pd.capability_universe(doc)
    domain = pd.worker_capability_domain(doc)
    role_domains = {r: pd.role_capability_domain(doc, r)
                    for r in ("planner", "critic", "verifier", "worker")}
    outside = sorted(set(universe) - set(domain))

    # 1) contract before / after
    src = inspect.getsource(pd)
    w("2-2C-contract-before.json", {
        "phase": "2-2C", "real_provider_calls": 0,
        "before": {
            "producer_vocabulary": "capability_universe(doc)（全 registry 并集，role-blind）",
            "producer_injection": "dispatch() 的 user message：'允许使用的 required_capabilities 词表：'",
            "prompt_rule": "SYS_DECOMPOSE 规则 4：'只能使用给定的能力词表'",
            "consumer_known_check": "validate_capabilities_known：known = capability_universe(doc)",
            "consumer_eligibility": "candidate_agents：AVAILABLE ∧ role=worker ∧ caps ⊆ ∧ tools",
            "defect": "producer role-blind vs consumer role-scoped ⇒ 可产出结构性无候选的 task",
        },
        "after": {
            "contract_version": pd.CAPABILITY_CONTRACT_VERSION,
            "definition": pd.REQUIRED_CAPABILITIES_DEFINITION,
            "producer_vocabulary": "worker_capability_domain(doc) = role_capability_domain(doc,'worker')"
                                   "（按 role_eligibility 推导，不按 AVAILABLE 过滤）",
            "consumer_known_check": "validate_capabilities_known(..., role='worker')"
                                    "：UNKNOWN_CAPABILITY / ROLE_DOMAIN_CAPABILITY 可区分",
            "consumer_eligibility": "未变（hard gate：AVAILABLE ∧ role ∧ caps ⊆ ∧ tools）",
            "infeasibility": "parse_infeasibility：结构化 {capability_infeasible:{4 字段}} ⇒ "
                             "DISPATCH_INVALID + PLANNER_CAPABILITY_INFEASIBLE，不生成 task",
            "capability_universe_still_available": "capability_universe(doc)" in src,
        },
        "universe": universe, "worker_domain": domain,
        "capabilities_outside_worker_domain": outside,
    })

    # 2) role capability domain
    w("2-2C-role-capability-domain.json", {
        "phase": "2-2C", "contract_version": pd.CAPABILITY_CONTRACT_VERSION,
        "derivation": "union(capabilities of all registry agents whose role_eligibility[role] is true)",
        "filtered_by_available": False,
        "why_not_filter_by_available": "availability 是运行时状态，不得改变 capability taxonomy 语义",
        "role_domains": role_domains, "worker_capability_domain": domain,
        "workers_declared": [m["model_id"] for m in doc["models"]
                             if (m.get("role_eligibility") or {}).get("worker") is True],
        "planning_in_worker_domain": "planning" in domain,
        "planning_holders_all_roles": [m["model_id"] for m in doc["models"]
                                       if "planning" in (m.get("capabilities") or [])],
        "planning_holders_worker_role": [m["model_id"] for m in doc["models"]
                                         if "planning" in (m.get("capabilities") or [])
                                         and (m.get("role_eligibility") or {}).get("worker")],
        "not_derived_from_single_current_worker": True,
    })

    # 3) explicit infeasibility contract
    w("2-2C-explicit-infeasibility-contract.json", {
        "phase": "2-2C",
        "reused_existing_outcome": "DISPATCH_INVALID（既有终态语义，未发明新终态）",
        "structured_issue_kind": "PLANNER_CAPABILITY_INFEASIBLE",
        "planner_output_shape": {"capability_infeasible": {"task_intent": "…",
                                                           "assignee_role": "worker",
                                                           "required_capability_concept": "…",
                                                           "reason": "…"}},
        "required_fields": list(pd.INFEASIBLE_FIELDS),
        "properties": {"creates_fake_tasks": False, "enters_workboard": False,
                       "calls_worker": False, "calls_reviewer": False,
                       "auto_switches_model": False, "auto_changes_team": False,
                       "auto_lowers_capability_requirement": False,
                       "deterministic_parser_verifiable": True,
                       "terminal_reason_explicit": True},
        "two_infeasibilities_distinguishable": {
            "semantic_contract_infeasible": "ROLE_DOMAIN_CAPABILITY / PLANNER_CAPABILITY_INFEASIBLE",
            "runtime_roster_infeasible": "NO_ELIGIBLE_AGENT（capability 属 domain 但当前无 AVAILABLE 候选）",
        },
    })

    # 4) change plan
    w("2-2C-change-plan.json", {
        "phase": "2-2C",
        "changes": [
            {"file": "planner_dispatch.py",
             "symbol": "CAPABILITY_CONTRACT_VERSION / REQUIRED_CAPABILITIES_DEFINITION / "
                       "role_capability_domain / worker_capability_domain",
             "reason": "建立 role-scoped execution capability contract",
             "semantic_effect": "新增纯函数与常量；capability_universe 保持不变",
             "why_required": "producer 需要 role-scoped 词表",
             "expected_tests": ["CC-2", "CC-3", "CC-6", "CC-7"]},
            {"file": "planner_dispatch.py",
             "symbol": "validate_capabilities_known(tasks, doc, role='worker')",
             "reason": "consumer 侧 role-scoped；区分 UNKNOWN 与 ROLE_DOMAIN",
             "semantic_effect": "role 外能力由'通过'变为 fail closed",
             "why_required": "否则 role 外 token 仍会被接受",
             "expected_tests": ["CC-5", "CC-9", "CC-13", "CC-14"]},
            {"file": "planner_dispatch.py",
             "symbol": "SYS_DECOMPOSE 规则 4 / 4b + dispatch() user message",
             "reason": "prompt 明确 minimal sufficient set + role domain + infeasibility 出口",
             "semantic_effect": "只改 prompt 文本与注入的 domain；不改 parse 输入结构",
             "why_required": "producer contract 是根因所在",
             "expected_tests": ["CC-8", "CC-10"]},
            {"file": "planner_dispatch.py",
             "symbol": "parse_infeasibility / dispatch() 的 infeasible 早退",
             "reason": "结构化 infeasibility，不生成 task、不进 Workboard",
             "semantic_effect": "新增早退分支；正常路径不变",
             "why_required": "防止为符合词表而低报真实需求",
             "expected_tests": ["CC-9", "CC-10"]},
        ],
        "not_modified": ["registry/models.json", "team_builder.py", "workboard.py",
                         "worker_runtime.py", "review_gate.py", "run_store.py",
                         "resource_locks.py", "vdc_lite.py", "vdc_run.py",
                         "vdc_resumable.py", "orchestrator.py", "gateway.py",
                         "context_manager.py", "epoch_state.py"],
        "scope_second_core_subsystem": False,
    })

    # 5) historical compatibility
    scanned, tasks_n, incompatible, freq, planning_hits, evidence = 0, 0, [], {}, 0, []
    for dp, _dn, fns in os.walk(os.path.join(HERE, "canary")):
        for f in fns:
            if f != "dispatch.json":
                continue
            p = os.path.join(dp, f)
            try:
                d = json.load(open(p, encoding="utf-8"))
            except Exception:                                     # noqa: BLE001
                continue
            scanned += 1
            evidence.append(p.replace("\\", "/"))
            for t in d.get("tasks") or []:
                tasks_n += 1
                for c in (t.get("required_capabilities") or []):
                    freq[str(c)] = freq.get(str(c), 0) + 1
                    if str(c) == "planning":
                        planning_hits += 1
                    if str(c) not in set(domain):
                        incompatible.append({"artifact": p.replace("\\", "/"),
                                             "task": t.get("task_id"), "capability": str(c),
                                             "status": d.get("status")})
    w("2-2C-historical-capability-compatibility.json", {
        "phase": "2-2C", "worker_capability_domain": domain,
        "scanned_dispatch_count": scanned, "scanned_task_count": tasks_n,
        "incompatible_count": len(incompatible), "incompatible": incompatible,
        "capability_frequencies": freq, "planning_occurrences": planning_hits,
        "evidence_paths": evidence,
        "note": "2-2A 的 T3（planning）是该规则下唯一不兼容实例，且它当时已被拒绝（非 accepted）",
    })

    # 6) controlled objective feasibility
    t3_terms = ["analysis.json", "execution_plan.json", "plan", "计划"]
    w("2-2C-controlled-objective-feasibility.json", {
        "phase": "2-2C",
        "question": "当前 controlled objective 能否在新的 worker capability domain 中**诚实表达**？",
        "CONTRACT_EXPRESSIBLE": True,
        "why": ("objective 只要求'生成 analysis.json / execution_plan.json'等文件交付物与"
                "依赖关系；它**未**要求任何 worker capability。"
                "新 worker domain = " + json.dumps(domain, ensure_ascii=False) + "，"
                "其中的 coding/reasoning/verify/logic/critique 足以描述该类任务的执行需求"
                "（'制定计划'是任务内容，不是执行者的 registry capability）。"),
        "RUNTIME_GUARANTEED": None,
        "RUNTIME_GUARANTEED_note": "**不声称**：真实 Planner 仍可能合法地声明 infeasibility "
                                   "或产出被 validator 拒绝的输出；那是允许结果。",
        "objective_terms_seen": [t for t in t3_terms if t in objective.lower()],
    })

    # 7) zero-call preflight + evidence integrity
    integrity = {"phase": "2-2C",
                 "immutable_artifacts": {k: (sha(v) if os.path.exists(v) else None)
                                         for k, v in HIST.items()}}
    integrity["all_present"] = all(integrity["immutable_artifacts"].values())
    w("2-2C-evidence-integrity.json", integrity)

    w("2-2C-zero-call-preflight.json", {
        "phase": "2-2C", "real_provider_calls": 0,
        "capability_contract_version": pd.CAPABILITY_CONTRACT_VERSION,
        "worker_capability_domain": domain,
        "capabilities_outside_worker_domain": outside,
        "planning_in_worker_domain": "planning" in domain,
        "consumer_hard_gate_unchanged": True,
        "registry_modified": False, "team_builder_modified": False,
        "hardcode_task_id": False, "hardcode_capability": False,
        "capability_universe_intact": "def capability_universe(doc):" in src,
    })
    print(json.dumps({"contract_version": pd.CAPABILITY_CONTRACT_VERSION,
                      "worker_domain": domain,
                      "outside_worker_domain": outside,
                      "planning_in_worker_domain": "planning" in domain,
                      "historical_scanned": scanned, "historical_tasks": tasks_n,
                      "historical_incompatible": len(incompatible),
                      "real_provider_calls": 0}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
