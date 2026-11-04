"""2-2A P1 + P11..P18：ZERO-REAL-CALL preflight、机械推导 call budget、生成新 freeze。

    python preflight_2_2A.py

**不发送任何模型请求。** 旧 2-2 证据只读保留；本脚本绝不写 2-2 目录。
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
import registry                      # noqa: E402
import run_store                     # noqa: E402
import vdc_resumable as vr           # noqa: E402
import vdc_run                       # noqa: E402

FIXTURES = os.path.join(HERE, "canary", "2-2", "fixtures")
OH_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT_FREEZE_DIGEST = "170a18bfbdb93dcf33515a698262760c0843c5d947b85382599bd89c07d59185"
PARENT_RUN_ID = "2-2-real-canary-20260928"
RUN_ID = "2-2A-real-canary-20260928"
OUT = os.path.join(HERE, "results", "2-2A-canary-freeze.json")
FROZEN_CORE = ["run_store.py", "workboard.py", "resource_locks.py", "worker_runtime.py",
               "review_gate.py", "planner_dispatch.py", "vdc_lite.py", "vdc_resumable.py",
               "vdc_run.py", "orchestrator.py", "gateway.py", "registry.py", "team_builder.py",
               "context_manager.py", "epoch_state.py"]


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    fails = []

    # ---- P1：2-2 immutable evidence 只读校验 ----
    parent_freeze_path = os.path.join(HERE, "results", "2-2-canary-freeze.json")
    parent_digest_now = json.load(open(parent_freeze_path, encoding="utf-8"))["freeze_digest"]
    p1 = {
        "parent_run_dir": os.path.join(HERE, "canary", "2-2", PARENT_RUN_ID).replace("\\", "/"),
        "parent_run_dir_exists": os.path.isdir(os.path.join(HERE, "canary", "2-2", PARENT_RUN_ID)),
        "parent_freeze_digest_declared": PARENT_FREEZE_DIGEST,
        "parent_freeze_digest_now": parent_digest_now,
        "parent_freeze_intact": parent_digest_now == PARENT_FREEZE_DIGEST,
        "parent_evidence_digest": sha(os.path.join(
            HERE, "canary", "2-2", PARENT_RUN_ID, "evidence", "real-canary-result.json")),
        "parent_artifact_digest": sha(os.path.join(
            HERE, "results", "2-2-real-provider-canary.json")),
        "this_script_writes_into_2_2": False,
    }
    if not p1["parent_freeze_intact"]:
        fails.append("FREEZE_IDENTITY_FALSE_CLAIM")

    # ---- 机械推导 call budget（禁止复制 46）----
    objective = open(os.path.join(FIXTURES, "objective.txt"), encoding="utf-8").read()
    doc, env = registry.load(), vdc_run.load_env()
    team, agents, _cfg = vdc_run.prepare(objective, forced_level=1)
    vdc_estimate = int(team.get("max_calls_estimate") or 0)
    VDC_OBSERVED_2_2 = 6
    vdc_max = max(vdc_estimate, VDC_OBSERVED_2_2)
    STEPS = 6
    n_tasks = 2
    planner_max = 1
    worker_max = n_tasks * STEPS
    repair_max = n_tasks * 2 * STEPS
    reviewer_max = n_tasks * 2
    logical = vdc_max + planner_max + worker_max + repair_max + reviewer_max
    budget = {
        "vdc_logical_max": vdc_max,
        "vdc_source": ("max(team.max_calls_estimate=%d, 2-2 实测 VDC 调用=%d)："
                       "估计值已被实测超过 ⇒ 以实测为下限" % (vdc_estimate, VDC_OBSERVED_2_2)),
        "planner_decomposer_max": planner_max,
        "worker_max": worker_max, "worker_formula": "2 tasks x %d steps" % STEPS,
        "bounded_repair_worker_max": repair_max,
        "bounded_repair_formula": "2 tasks x max_repair_rounds(2) x %d steps" % STEPS,
        "reviewer_max": reviewer_max,
        "reviewer_formula": "2 tasks x max_review_rounds(2)",
        "transport_retry": "既有 gateway.call(retries=1) ⇒ 单 logical call 至多 2 physical；"
                           "逐 call retry 计数 provider 未返回 ⇒ unknown",
        "safety_margin": 0,
        "safety_margin_note": "不加余量：各项已按协议上界取值",
        "budget_formula": ("vdc(%d) + planner(1) + worker(2x%d) + repair(2x2x%d) + reviewer(2x2)"
                           % (vdc_max, STEPS, STEPS)),
        "protocol_max_logical_calls": logical,
        "protocol_max_physical_requests": "unknown（≤2x logical，受既有 retries=1 限制，"
                                          "逐 call 实际重试数不可观测）",
        "happy_path_logical_calls_lower_bound": (vdc_max + planner_max + reviewer_max + n_tasks),
        "happy_path_note": "worker 实际步数未知，故只给下界",
        "budget_limit": logical,
    }
    if logical <= 0 or not budget["budget_formula"]:
        fails.append("CALL_BUDGET_UNDERIVED")

    # ---- P11：fingerprint / goldens ----
    goldens = {
        "memo_legacy_key": run_store.RunStore.call_key(
            "s1", "a1", "deepseek-chat", "deepseek",
            [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}],
            context_pack=cp.legacy()),
        "sf_v3": run_store.RunStore.call_identity(
            cp.make(cp.LAYERED_ID, cp.LAYERED_V3), "deepseek-chat", "deepseek")[0],
    }
    goldens["memo_v3_key"] = run_store.RunStore.call_key(
        "s1", "a1", "deepseek-chat", "deepseek",
        [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}],
        context_pack=cp.make(cp.LAYERED_ID, cp.LAYERED_V3),
        semantics_fingerprint=goldens["sf_v3"])
    goldens["unchanged"] = (
        goldens["memo_legacy_key"] == "c6b5e18f0798e35cecbe60761478ecd5"
        and goldens["sf_v3"] == "b70142cd3ef61c97715dce70abe0ce83023819aca17b06807e346fd0ae580587"
        and goldens["memo_v3_key"] == "a27fab7a157e97490e4ba25ff7cb17a1")
    wf = {"legacy": vr.wf_fingerprint(),
          "v3": vr.wf_fingerprint(cp.make(cp.LAYERED_ID, cp.LAYERED_V3))}

    by_id = {m["model_id"]: m for m in doc["models"]}
    role_map = {
        "vdc_proposer": team["planner"], "vdc_critics": team["critics"],
        "vdc_verifiers": team["verifiers"], "planner": team["planner"],
        "worker": "deepseek-chat", "reviewer": team["verifiers"][0],
    }
    exact = {k: {"agent_id": v if isinstance(v, str) else v,
                 "provider": (by_id.get(v) or {}).get("provider") if isinstance(v, str) else None,
                 "model": v if isinstance(v, str) else v,
                 "family": (by_id.get(v) or {}).get("family") if isinstance(v, str) else None,
                 "capabilities": (by_id.get(v) or {}).get("capabilities")
                 if isinstance(v, str) else None}
             for k, v in role_map.items() if isinstance(v, str)}

    oh_head = subprocess.run(["git", "-C", OH_REPO, "rev-parse", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
    ws = os.path.join(HERE, "canary", "2-2A", RUN_ID, "workspace").replace("\\", "/")

    freeze = {
        "schema_version": 1, "phase": "2-2A", "parent_phase": "2-2",
        "parent_evidence": "2-2", "parent_freeze_digest": PARENT_FREEZE_DIGEST,
        "parent_run_id": PARENT_RUN_ID,
        "pre_registered_differences": [
            "runner agent construction now reuses canonical vdc_run.prepare/build_agents",
            "approved additive observability only: provider 返回值里的 usage/latency/"
            "request-response digest/transport_retry=unknown 原样记录；不改请求、不改 retry、"
            "不改 memo key、不改 prompt",
            "new runner module run_real_provider_canary_2_2A.py（2-2 runner 原样保留）",
        ],
        "run_id": RUN_ID, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "objective_digest": sha(os.path.join(FIXTURES, "objective.txt")),
        "requirements_digest": sha(os.path.join(FIXTURES, "requirements.md")),
        "component_catalog_digest": sha(os.path.join(FIXTURES, "component_catalog.json")),
        "input_digests": {"objective.txt": sha(os.path.join(FIXTURES, "objective.txt")),
                          "requirements.md": sha(os.path.join(FIXTURES, "requirements.md")),
                          "component_catalog.json": sha(
                              os.path.join(FIXTURES, "component_catalog.json"))},
        "checker_digest": sha(os.path.join(HERE, "verify_real_canary.py")),
        "runner_digest": sha(os.path.join(HERE, "run_real_provider_canary_2_2A.py")),
        "runner_module": "run_real_provider_canary_2_2A.py",
        "workflow_fingerprint": wf,
        "canonical_builder_identity": "vdc_run.prepare / vdc_run.build_agents"
                                      "（planner_dispatch.py:396 同一 builder）",
        "canonical_builder_source_digest": sha(os.path.join(HERE, "vdc_run.py")),
        "registry_digest": hashlib.sha256(
            json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "team_digest": hashlib.sha256(
            json.dumps({k: team.get(k) for k in ("planner", "critics", "verifiers", "level",
                                                 "heterogeneity_degraded")},
                       sort_keys=True).encode()).hexdigest(),
        "team_assignment": {"level": team.get("level"), "planner": team["planner"],
                            "critics": team["critics"], "verifiers": team["verifiers"],
                            "worker": "deepseek-chat",
                            "heterogeneity_degraded": team.get("heterogeneity_degraded")},
        "role_to_agent_provider_model_family": exact,
        "term_to_agent": {"planner": team["planner"], "worker": "deepseek-chat",
                          "reviewer": team["verifiers"][0]},
        "capability_eligibility": {
            "worker_candidates": [m["model_id"] for m in doc["models"]
                                  if (m.get("role_eligibility") or {}).get("worker") is True],
            "available_models": [m["model_id"] for m in doc["models"]
                                 if str((m.get("availability") or {}).get("status")
                                        if isinstance(m.get("availability"), dict)
                                        else m.get("availability")) == "AVAILABLE"]},
        "heterogeneity_result": {"critic_families": team.get("critic_families"),
                                 "heterogeneity_degraded": team.get("heterogeneity_degraded")},
        "planner_id": team["planner"],
        "workspace": ws, "run_root": os.path.join(HERE, "canary", "2-2A", RUN_ID)
        .replace("\\", "/"),
        "allowed_writes": ["workspace/analysis.json", "workspace/execution_plan.json"],
        "forbidden_paths": ["CoBid-Desk core/tests/.project_memory", OH_REPO,
                            "canary 目录之外", "用户其他目录"],
        "max_active_workers": 1, "max_repair_rounds": 2, "max_review_rounds": 2,
        "worker_steps": STEPS, "model_temperature": 0.2,
        "timeout_policy": {"gateway_default_timeout_s": 120},
        "existing_retry_policy": {"gateway_call_retries": 1,
                                  "new_retry_added": False,
                                  "semantic_rerun": False, "whole_canary_rerun": False},
        "memo_policy": "沿用 memo；objective/input namespace 全新 ⇒ 关键角色应自然产生新 key",
        "context_policy": "context_policy.json（state_segment.enabled=false）",
        "call_budget": budget,
        "expected_deliverables": ["workspace/analysis.json", "workspace/execution_plan.json"],
        "success_criteria": "见 contract §23；须 checker PASS + 全 task DONE + derive_run_status=SUCCESS",
        "stop_criteria": ["FREEZE_IDENTITY_FALSE_CLAIM", "ZERO_CALL_PREFLIGHT_LEAK",
                          "AGENT_MAP_CONTRACT_INVALID", "PLANNER_BINDING_INVALID",
                          "REAL_TEAM_NOT_CONFIGURED", "CANARY_PREFLIGHT_REGRESSION",
                          "CALL_BUDGET_EXCEEDED", "CANARY_FREEZE_DRIFT",
                          "UNAUTHORIZED_SIDE_EFFECT", "OH_REPO_WRITE_VIOLATION",
                          "SECRET_EXPOSURE_BLOCKER", "RECOVERY_REQUIRED"],
        "observability_additions": ["usage(input/output) 原样记录", "latency",
                                    "request/response digest", "transport_retry_count=unknown",
                                    "memo_hit=unknown", "logical_call_id"],
        "workflow_digest_note": "runner 不在 MODULES 内 ⇒ workflow_fingerprint 预期不变；"
                                "但 freeze 仍显式记录 runner_digest，"
                                "绝不声称与 2-2 freeze digest 相同",
        "frozen_core_hashes": {n: sha(os.path.join(HERE, n)) for n in FROZEN_CORE},
        "oh_repo_head_baseline": oh_head,
        "p1_parent_evidence": p1, "goldens": goldens,
        "wiring_proof_required": "WP-1..WP-8 必须全 PASS 才允许真实调用",
        "real_provider_calls_during_preflight": 0,
    }
    freeze["freeze_digest"] = hashlib.sha256(
        json.dumps({k: v for k, v in freeze.items() if k != "freeze_digest"},
                   sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if freeze["freeze_digest"] == PARENT_FREEZE_DIGEST:
        fails.append("FREEZE_IDENTITY_FALSE_CLAIM")

    if not goldens["unchanged"]:
        fails.append("UNEXPECTED_MEMO_SEMANTICS_DRIFT")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(freeze, f, ensure_ascii=False, indent=2)
    with open(OUT + ".sha256", "w", encoding="utf-8") as f:
        f.write(freeze["freeze_digest"] + "  2-2A-canary-freeze.json\n")

    # P17：freeze 后重新校验所有 digest
    recheck = {"fixtures": all(sha(os.path.join(FIXTURES, n)) == d
                              for n, d in freeze["input_digests"].items()),
               "checker": sha(os.path.join(HERE, "verify_real_canary.py"))
               == freeze["checker_digest"],
               "runner": sha(os.path.join(HERE, "run_real_provider_canary_2_2A.py"))
               == freeze["runner_digest"],
               "frozen_core": all(sha(os.path.join(HERE, n)) == d
                                  for n, d in freeze["frozen_core_hashes"].items())}
    if not all(recheck.values()):
        fails.append("CANARY_FREEZE_DRIFT")

    print(json.dumps({"phase": "2-2A", "failures": fails, "run_id": RUN_ID,
                      "parent_freeze_digest": PARENT_FREEZE_DIGEST,
                      "freeze_digest": freeze["freeze_digest"],
                      "digests_differ": freeze["freeze_digest"] != PARENT_FREEZE_DIGEST,
                      "budget_limit": budget["budget_limit"],
                      "budget_formula": budget["budget_formula"],
                      "protocol_max_physical": budget["protocol_max_physical_requests"],
                      "goldens_unchanged": goldens["unchanged"],
                      "wf": wf, "recheck": recheck,
                      "real_provider_calls": 0}, ensure_ascii=False, indent=2))
    return 0 if not fails else 2


if __name__ == "__main__":
    sys.exit(main())
