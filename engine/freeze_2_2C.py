"""2-2C PHASE B：机械推导 call budget + 生成新 freeze（**ZERO REAL CALL**）。

freeze 的键名与既有 runner（`run_real_provider_canary_2_2A.py`）的期望一致，
因此 Canary #3 复用同一份 production-path runner，只换 `--freeze`。
"""

import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import context_pack as cp            # noqa: E402
import planner_dispatch as pd        # noqa: E402
import registry                      # noqa: E402
import run_store                     # noqa: E402
import vdc_resumable as vr           # noqa: E402
import vdc_run                       # noqa: E402

FIX = os.path.join(HERE, "canary", "2-2", "fixtures")
RESULTS = os.path.join(HERE, "results")
OH_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT_2_2A = "918a42534c65e74b39f423b412ae9d1fb6d77b8477c66cc20737e2e8c60d9661"
RUN_ID = "2-2C-real-canary-20260928"
RUNNER = "run_real_provider_canary_2_2A.py"
FROZEN_CORE = ["run_store.py", "workboard.py", "resource_locks.py", "worker_runtime.py",
               "review_gate.py", "planner_dispatch.py", "vdc_lite.py", "vdc_resumable.py",
               "vdc_run.py", "orchestrator.py", "gateway.py", "registry.py", "team_builder.py",
               "context_manager.py", "epoch_state.py"]


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    objective = open(os.path.join(FIX, "objective.txt"), encoding="utf-8").read()
    doc, env = registry.load(), vdc_run.load_env()
    team, agents, _cfg = vdc_run.prepare(objective, forced_level=1)
    domain = pd.worker_capability_domain(doc)

    # ---- §16/§28：机械推导（不复制 47，也不因上次 13 而设 13）----
    STEPS, N_TASKS, REPAIR_MAX, REVIEW_MAX = 6, 2, 2, 2
    vdc_est = int(team.get("max_calls_estimate") or 0)
    VDC_OBSERVED_2_2A = 12
    vdc_max = max(vdc_est, VDC_OBSERVED_2_2A)
    planner_max = 1
    worker_max = N_TASKS * STEPS
    repair_max = N_TASKS * REPAIR_MAX * STEPS
    reviewer_max = N_TASKS * REVIEW_MAX
    logical = vdc_max + planner_max + worker_max + repair_max + reviewer_max
    budget = {
        "phase": "2-2C",
        "vdc_logical_max": vdc_max,
        "vdc_source": ("max(team.max_calls_estimate=%d, 2-2A 实测 VDC=%d)：既有 VDC 协议含"
                       "bounded repair，估计值为下界且已被实测超过" % (vdc_est, VDC_OBSERVED_2_2A)),
        "planner_decomposer_max": planner_max,
        "task_count_bound": N_TASKS,
        "worker_per_task_max": STEPS,
        "worker_max": worker_max,
        "review_per_task_max": REVIEW_MAX,
        "reviewer_max": reviewer_max,
        "repair_max_rounds": REPAIR_MAX,
        "bounded_repair_max": repair_max,
        "logical_max": logical,
        "theoretical_logical_max": logical,
        "expected_happy_path_logical_calls": ("unknown（worker 实际步数与 VDC 是否触发返修不可预知）；"
                                              "下界 = vdc(≥6) + planner(1) + reviewer(2×1) "
                                              "+ worker(2×≥1) = 11"),
        "transport_retry_semantics": ("既有 gateway.call(retries=1)：同一 logical call 至多 2 次"
                                      "physical request；逐 call 实际重试数不可观测"),
        "physical_request_envelope": "unknown（≤2× logical = %d）" % (2 * logical),
        "unknown_fields": ["physical_requests_per_call", "transport_retry_count",
                           "cached_tokens", "memo_hit"],
        "safety_margin": 0,
        "budget_limit": logical,
        "budget_formula": "vdc(%d) + planner(1) + worker(2x%d) + repair(2x2x%d) + reviewer(2x2)" % (
            vdc_max, STEPS, STEPS),
        "historical_calls_not_counted": {"2-2": 6, "2-2A": 13},
    }
    with open(os.path.join(RESULTS, "2-2C-call-budget.json"), "w", encoding="utf-8") as f:
        json.dump(budget, f, ensure_ascii=False, indent=2)

    # ---- freeze ----
    goldens = {}
    goldens["memo_legacy_key"] = run_store.RunStore.call_key(
        "s1", "a1", "deepseek-chat", "deepseek",
        [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}],
        context_pack=cp.legacy())
    goldens["sf_v3"] = run_store.RunStore.call_identity(
        cp.make(cp.LAYERED_ID, cp.LAYERED_V3), "deepseek-chat", "deepseek")[0]
    goldens["memo_v3_key"] = run_store.RunStore.call_key(
        "s1", "a1", "deepseek-chat", "deepseek",
        [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}],
        context_pack=cp.make(cp.LAYERED_ID, cp.LAYERED_V3),
        semantics_fingerprint=goldens["sf_v3"])
    goldens["unchanged"] = (
        goldens["memo_legacy_key"] == "c6b5e18f0798e35cecbe60761478ecd5"
        and goldens["sf_v3"] == "b70142cd3ef61c97715dce70abe0ce83023819aca17b06807e346fd0ae580587"
        and goldens["memo_v3_key"] == "a27fab7a157e97490e4ba25ff7cb17a1")

    by_id = {m["model_id"]: m for m in doc["models"]}
    oh_head = subprocess.run(["git", "-C", OH_REPO, "rev-parse", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
    ruling_digest = sha(os.path.join(RESULTS, "2-2B-root-cause-ruling.json"))
    fixtures = {n: sha(os.path.join(FIX, n)) for n in
                ("objective.txt", "requirements.md", "component_catalog.json")}
    prompt_digest = hashlib.sha256(pd.SYS_DECOMPOSE.encode("utf-8")).hexdigest()

    freeze = {
        "schema_version": 1, "phase": "2-2C", "parent_phase": "2-2A",
        "parent_freeze_digest": PARENT_2_2A,
        "parent_2_2b_root_cause_ruling_digest": ruling_digest,
        "parent_2_2b_classification": "RC-C",
        "run_id": RUN_ID, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "objective_digest": fixtures["objective.txt"],
        "input_digests": fixtures,
        "checker_digest": sha(os.path.join(HERE, "verify_real_canary.py")),
        "runner_digest": sha(os.path.join(HERE, RUNNER)),
        "runner_module": RUNNER,
        "capability_contract_version": pd.CAPABILITY_CONTRACT_VERSION,
        "capability_contract_digest": hashlib.sha256(
            (pd.CAPABILITY_CONTRACT_VERSION + pd.REQUIRED_CAPABILITIES_DEFINITION
             + json.dumps(domain)).encode()).hexdigest(),
        "capability_taxonomy_digest": hashlib.sha256(
            json.dumps({"universe": pd.capability_universe(doc), "worker": domain},
                       sort_keys=True).encode()).hexdigest(),
        "worker_capability_domain": domain,
        "planner_prompt_digest": prompt_digest,
        "role_eligibility_digest": hashlib.sha256(json.dumps(
            {m["model_id"]: m.get("role_eligibility") for m in doc["models"]},
            sort_keys=True).encode()).hexdigest(),
        "registry_digest": hashlib.sha256(
            json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "team_digest": hashlib.sha256(json.dumps(
            {k: team.get(k) for k in ("planner", "critics", "verifiers", "level",
                                      "heterogeneity_degraded")}, sort_keys=True).encode()
        ).hexdigest(),
        "team_assignment": {"level": team.get("level"), "planner": team["planner"],
                            "critics": team["critics"], "verifiers": team["verifiers"],
                            "worker": "deepseek-chat",
                            "heterogeneity_degraded": team.get("heterogeneity_degraded")},
        "term_to_agent": {"planner": team["planner"], "worker": "deepseek-chat",
                          "reviewer": team["verifiers"][0]},
        "role_provider_model_map": {k: {"model": v, "provider": (by_id.get(v) or {}).get("provider"),
                                        "family": (by_id.get(v) or {}).get("family"),
                                        "real": True}
                                    for k, v in (("planner", team["planner"]),
                                                 ("worker", "deepseek-chat"),
                                                 ("reviewer", team["verifiers"][0]))},
        "heterogeneity_proof": {"critic_families": team.get("critic_families"),
                                "heterogeneity_degraded": team.get("heterogeneity_degraded"),
                                "reviewer_family": (by_id.get(team["verifiers"][0]) or {}
                                                    ).get("family"),
                                "worker_family": (by_id.get("deepseek-chat") or {}).get("family")},
        "workflow_fingerprint": {"legacy": vr.wf_fingerprint(),
                                 "v3": vr.wf_fingerprint(cp.make(cp.LAYERED_ID,
                                                                 cp.LAYERED_V3))},
        "memo_call_key_baseline": goldens,
        "workspace": os.path.join(HERE, "canary", "2-2C", RUN_ID,
                                  "workspace").replace("\\", "/"),
        "run_root": os.path.join(HERE, "canary", "2-2C", RUN_ID).replace("\\", "/"),
        "allowed_writes": ["workspace/analysis.json", "workspace/execution_plan.json"],
        "forbidden_paths": ["CoBid-Desk core/tests/.project_memory", OH_REPO,
                            "canary 目录之外", "用户其他目录"],
        "max_active_workers": 1, "repair_bound": REPAIR_MAX, "review_rounds": REVIEW_MAX,
        "worker_steps": STEPS,
        "retry_policy": {"gateway_transport_retry": "既有 retries=1，不新增",
                         "semantic_rerun": False, "whole_canary_rerun": False},
        "memo_policy": "沿用 memo；新 objective/fixture namespace ⇒ 关键角色应自然产生新 key",
        "context_policy": "context_policy.json（state_segment.enabled=false）",
        "call_budget": budget,
        "terminal_rules": ["derive_run_status() 纯函数",
                           "DISPUTED/INVALID/BLOCKED/SUCCESS/RECOVERY_REQUIRED"],
        "expected_deliverables": ["workspace/analysis.json", "workspace/execution_plan.json"],
        "evidence_labels": ["REAL_PROVIDER_VDC_CONTROL_GATE_OBSERVED",
                            "REAL_PROVIDER_PLANNER_PATH_OBSERVED",
                            "REAL_PROVIDER_DISPATCH_CONTROL_PATH_OBSERVED",
                            "REAL_PROVIDER_WORKER_EXECUTION_PATH_OBSERVED",
                            "REAL_PROVIDER_REVIEW_GATE_OBSERVED",
                            "REAL_PROVIDER_AUTONOMOUS_CONTROL_PATH_OBSERVED"],
        "stop_rules": ["CAPABILITY_CONTRACT_REGRESSION", "CAPABILITY_FREEZE_DRIFT",
                       "CANARY_FREEZE_DRIFT", "ZERO_CALL_PREFLIGHT_LEAK",
                       "FULL_REGRESSION_FAILED", "EVIDENCE_INTEGRITY_VIOLATION",
                       "REAL_TEAM_NOT_CONFIGURED", "HETEROGENEITY_GATE_FAILED",
                       "SECRET_EXPOSURE_BLOCKER", "REAL_WORKER_SANDBOX_NOT_PROVEN",
                       "CANARY_MEMO_REPLAYED_CRITICAL_ROLE", "CALL_BUDGET_EXCEEDED",
                       "UNAUTHORIZED_SIDE_EFFECT", "OH_REPO_WRITE_VIOLATION",
                       "RECOVERY_REQUIRED", "WORKFLOW_FINGERPRINT_DRIFT_DURING_RUN",
                       "REAL_PROVIDER_TRANSPORT_FAILURE"],
        "pre_registered_differences_from_2_2A": [
            "capability contract 由 role-blind 全局并集改为 role-scoped "
            "worker_capability_domain（role-scoped-execution-capabilities@1）",
            "Planner prompt 增加 minimal sufficient set 规则与结构化 infeasibility 出口",
            "新增 parse_infeasibility + DISPATCH_INVALID/PLANNER_CAPABILITY_INFEASIBLE 早退",
            "新增 role domain / infeasibility / compatibility 等 2-2C artifact 与 CC 测试",
        ],
        "frozen_core_hashes": {n: sha(os.path.join(HERE, n)) for n in FROZEN_CORE},
        "oh_repo_head_baseline": oh_head,
        "real_provider_calls_during_freeze": 0,
    }
    freeze["freeze_digest"] = hashlib.sha256(json.dumps(
        {k: v for k, v in freeze.items() if k != "freeze_digest"},
        sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    out = os.path.join(RESULTS, "2-2C-canary-freeze.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(freeze, f, ensure_ascii=False, indent=2)
    with open(out + ".sha256", "w", encoding="utf-8") as f:
        f.write(freeze["freeze_digest"] + "  2-2C-canary-freeze.json\n")

    recheck = {"fixtures": all(sha(os.path.join(FIX, n)) == d for n, d in fixtures.items()),
               "checker": sha(os.path.join(HERE, "verify_real_canary.py")) == freeze["checker_digest"],
               "runner": sha(os.path.join(HERE, RUNNER)) == freeze["runner_digest"],
               "frozen_core": all(sha(os.path.join(HERE, n)) == d
                                  for n, d in freeze["frozen_core_hashes"].items()),
               "goldens_unchanged": goldens["unchanged"],
               "digest_differs_from_parent": freeze["freeze_digest"] != PARENT_2_2A}
    ok = all(recheck.values())
    print(json.dumps({"run_id": RUN_ID, "freeze_digest": freeze["freeze_digest"],
                      "parent_2_2A": PARENT_2_2A,
                      "budget_limit": budget["budget_limit"],
                      "budget_formula": budget["budget_formula"],
                      "recheck": recheck, "all_ok": ok,
                      "real_provider_calls": 0}, ensure_ascii=False, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
