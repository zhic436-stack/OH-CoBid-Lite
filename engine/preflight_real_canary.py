"""2-2 ZERO-CALL preflight + freeze。

    python preflight_real_canary.py --run-root canary/2-2/<run_id>

**不发送任何模型请求**（real_provider_calls = 0）。全过后写
`results/2-2-canary-freeze.json`（含 digest）。任一 hard 项失败 ⇒ 具名 STOP，不进行正式 canary。

Credential 规则：只检查 present / absent，**绝不打印值**；发现日志里出现 secret ⇒
`SECRET_EXPOSURE_BLOCKER` 并停止。
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import context_pack as cp            # noqa: E402
import registry                      # noqa: E402
import run_store                     # noqa: E402
import team_builder as tb            # noqa: E402
import vdc_run                       # noqa: E402
import vdc_resumable as vr           # noqa: E402

FIXTURES = os.path.join(HERE, "canary", "2-2", "fixtures")
OH_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRET_HINTS = ("sk-", "api_key=", "authorization:", "bearer ")
BUDGET_DERIVATION = ("VDC max_calls_estimate={vdc} + planner 1 + worker {tasks}x{steps}"
                     " + reviewer/repair 2x(2 review + 2x{steps} worker)"
                     " = {total}")


def sha256_file(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def sha256_dir_files(root, rels):
    return {r: sha256_file(os.path.join(root, r)) if os.path.exists(os.path.join(root, r))
            else None for r in rels}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", required=True)
    ap.add_argument("--steps", type=int, default=6)
    ap.add_argument("--out", default=os.path.join(HERE, "results", "2-2-canary-freeze.json"))
    a = ap.parse_args(argv)

    run_root = os.path.abspath(a.run_root)
    ws = os.path.join(run_root, "workspace")
    checks, failures = {}, []

    def put(k, ok, detail=None):
        checks[k] = {"ok": bool(ok), "detail": detail}
        if not ok:
            failures.append(k)

    doc = registry.load()
    env = vdc_run.load_env()
    objective = open(os.path.join(FIXTURES, "objective.txt"), encoding="utf-8").read()

    avail = [m for m in doc["models"]
             if str((m.get("availability") or {}).get("status")
                    if isinstance(m.get("availability"), dict) else m.get("availability"))
             == "AVAILABLE"]
    put("1_registry_available_agents", len(avail) >= 2,
        {"available": [m["model_id"] for m in avail],
         "total": len(doc["models"])})

    workers = [m["model_id"] for m in avail
               if (m.get("role_eligibility") or {}).get("worker") is True]
    put("2_worker_eligibility", len(workers) == 1, {"workers": workers})

    team = tb.build(doc, objective, planner_id=None, has_machine_evidence=True)
    put("3_team_build_ok", team.get("ok") is True, {"reason": team.get("reason")})
    put("4_heterogeneity_not_degraded",
        team.get("ok") is True and team.get("heterogeneity_degraded") is False,
        {"heterogeneity_degraded": team.get("heterogeneity_degraded"),
         "critic_families": team.get("critic_families"), "notes": team.get("notes")})

    planner, critics = team.get("planner"), team.get("critics") or []
    verifiers = team.get("verifiers") or []
    by_id = {m["model_id"]: m for m in doc["models"]}
    pfam = (by_id.get(planner) or {}).get("family")
    put("5_planner_eligibility",
        bool(planner) and (by_id.get(planner) or {}).get("role_eligibility", {}).get("planner"),
        {"planner": planner, "family": pfam})
    put("6_critic_heterogeneous",
        bool(critics) and all((by_id.get(c) or {}).get("family") != pfam for c in critics),
        {"critics": critics, "families": [(by_id.get(c) or {}).get("family")
                                          for c in critics]})
    put("7_reviewer_heterogeneous_vs_worker",
        bool(verifiers) and all((by_id.get(v) or {}).get("family")
                                != (by_id.get(workers[0]) or {}).get("family")
                                for v in verifiers) if workers and verifiers else False,
        {"reviewer_candidates": verifiers,
         "worker_family": (by_id.get(workers[0]) or {}).get("family") if workers else None})

    env_names = sorted(env.keys()) if isinstance(env, dict) else []
    needed = {"DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "LINGYU_API_KEY", "LINGYU_BASE_URL",
              "ZHIPU_API_KEY", "ZHIPU_BASE_URL"}
    missing = sorted(needed - set(env_names))
    put("8_credentials_present", not missing,
        {"env_key_names": env_names, "missing": missing, "values_recorded": False,
         "note": "只检查 present/absent；值绝不落盘/打印"})

    put("9_workspace_isolated",
        run_root.startswith(os.path.join(HERE, "canary")) and not run_root.startswith(OH_REPO),
        {"run_root": run_root.replace("\\", "/"), "fixtures": FIXTURES.replace("\\", "/")})

    # 真实准备 workspace（只拷 fixture；这是 preflight 唯一写动作，仍在隔离目录内）
    os.makedirs(os.path.join(ws, "input"), exist_ok=True)
    for n in ("requirements.md", "component_catalog.json"):
        shutil.copy2(os.path.join(FIXTURES, n), os.path.join(ws, "input", n))
    probe = os.path.join(ws, ".write_probe")
    try:
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        writable = True
    except Exception:                                             # noqa: BLE001
        writable = False
    put("10_output_paths_writable", writable, {"workspace": ws.replace("\\", "/")})

    oh_head = subprocess.run(["git", "-C", OH_REPO, "rev-parse", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
    put("11_oh_repo_readonly_baseline", len(oh_head) == 40, {"oh_head": oh_head})

    memos = {
        "memo_legacy_key": run_store.RunStore.call_key(
            "s1", "a1", "deepseek-chat", "deepseek",
            [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}],
            context_pack=cp.legacy()),
        "sf_v3": run_store.RunStore.call_identity(
            cp.make(cp.LAYERED_ID, cp.LAYERED_V3), "deepseek-chat", "deepseek")[0],
        "memo_v3_key": run_store.RunStore.call_key(
            "s1", "a1", "deepseek-chat", "deepseek",
            [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}],
            context_pack=cp.make(cp.LAYERED_ID, cp.LAYERED_V3),
            semantics_fingerprint=run_store.RunStore.call_identity(
                cp.make(cp.LAYERED_ID, cp.LAYERED_V3), "deepseek-chat", "deepseek")[0]),
    }
    golden = memos["memo_legacy_key"] == "c6b5e18f0798e35cecbe60761478ecd5" \
        and memos["sf_v3"] == "b70142cd3ef61c97715dce70abe0ce83023819aca17b06807e346fd0ae580587" \
        and memos["memo_v3_key"] == "a27fab7a157e97490e4ba25ff7cb17a1"
    put("12_memo_golden_unchanged", golden, memos)

    fixture_digests = {"requirements.md": sha256_file(os.path.join(FIXTURES, "requirements.md")),
                       "component_catalog.json":
                           sha256_file(os.path.join(FIXTURES, "component_catalog.json")),
                       "objective.txt": sha256_file(os.path.join(FIXTURES, "objective.txt"))}
    checker_digest = sha256_file(os.path.join(HERE, "verify_real_canary.py"))
    put("13_fixture_digests", all(fixture_digests.values()), fixture_digests)
    put("14_checker_digest", len(checker_digest) == 64, {"verify_real_canary.py": checker_digest})

    frozen_core = ["run_store.py", "workboard.py", "resource_locks.py", "worker_runtime.py",
                   "review_gate.py", "planner_dispatch.py", "vdc_lite.py", "vdc_resumable.py",
                   "orchestrator.py", "gateway.py", "registry.py", "team_builder.py"]
    core_hashes = sha256_dir_files(HERE, frozen_core)
    put("15_frozen_core_baseline", all(core_hashes.values()),
        {"files": len(core_hashes), "digest_of_digests":
            hashlib.sha256(json.dumps(core_hashes, sort_keys=True).encode()).hexdigest()})

    wf = {"legacy": vr.wf_fingerprint(),
          "v3": vr.wf_fingerprint(cp.make(cp.LAYERED_ID, cp.LAYERED_V3))}
    put("16_workflow_fingerprint", all(wf.values()), wf)

    # secret 泄漏自检（只扫本文件的可见输出面）
    blob = json.dumps({"checks": checks, "fixtures": fixture_digests}, ensure_ascii=False).lower()
    leak = [h for h in SECRET_HINTS if h in blob]
    put("17_no_secret_in_preflight_artifact", not leak, {"hits": leak})

    vdc_calls = int(team.get("max_calls_estimate") or 0)
    steps = int(a.steps)
    reviewer_max = 2 * (2 + 2 * steps)
    total = vdc_calls + 1 + 2 * steps + reviewer_max
    budget = {"max_real_provider_calls": total,
              "derivation": BUDGET_DERIVATION.format(vdc=vdc_calls, tasks=2, steps=steps,
                                                     total=total),
              "components": {"vdc": vdc_calls, "planner": 1, "worker_2tasks": 2 * steps,
                             "reviewer_and_repair_2tasks": reviewer_max}}

    freeze = {
        "run_id": os.path.basename(run_root),
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "objective_digest": fixture_digests["objective.txt"],
        "input_fixture_digests": fixture_digests,
        "checker_digest": checker_digest,
        "workflow_fingerprint": wf,
        "registry_digest": hashlib.sha256(
            json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "team_assignment": {"level": team.get("level"), "planner": planner,
                            "critics": critics, "verifiers": verifiers,
                            "worker": workers[0] if workers else None,
                            "heterogeneity_degraded": team.get("heterogeneity_degraded")},
        "role_provider_model_map": {
            "vdc_proposer": {"model": planner, "provider": (by_id.get(planner) or {}).get("provider"),
                             "family": pfam, "real": True},
            "vdc_critic": [{"model": c, "provider": (by_id.get(c) or {}).get("provider"),
                            "family": (by_id.get(c) or {}).get("family"), "real": True}
                           for c in critics],
            "vdc_verifier": [{"model": v, "provider": (by_id.get(v) or {}).get("provider"),
                              "family": (by_id.get(v) or {}).get("family"), "real": True}
                             for v in verifiers],
            "planner": {"model": planner, "real": True},
            "worker": {"model": workers[0] if workers else None, "real": True},
            "reviewer": {"model": verifiers[0] if verifiers else None, "real": True},
            "programmatic_gates": ["evidence_gate", "pre_accept", "dag_validation",
                                   "workboard", "derive_run_status"],
        },
        "planner_id": planner,
        "workspace": ws.replace("\\", "/"),
        "allowed_write_paths": ["analysis.json", "execution_plan.json"],
        "forbidden_paths": ["CoBid-Desk core/tests/.project_memory", OH_REPO,
                            "任何 canary workspace 之外的位置"],
        "max_active_workers": 1,
        "model_parameters": {"temperature": 0.2, "worker_steps": steps,
                             "max_repair_rounds": 2, "max_review_rounds": 2},
        "timeout_retry_policy": {"gateway_transport_retries": "existing only (counted)",
                                 "semantic_rerun": False, "whole_canary_rerun": False},
        "memo_policy": "沿用 memo；objective/input 全新 ⇒ 关键角色应自然产生新 call key",
        "context_policy": "context_policy.json（state_segment.enabled=false，observation_tail 默认）",
        "real_call_budget": budget,
        "expected_evidence": ["analysis.json", "execution_plan.json",
                              "run/<vdc_run>/result.json", "workboard states", "gate decisions"],
        "terminal_rules": ["derive_run_status() 纯函数",
                           "SUCCESS/DISPUTED/INVALID/BLOCKED/RECOVERY_REQUIRED"],
        "frozen_core_hashes": core_hashes,
        "oh_repo_head_baseline": oh_head,
        "preflight_checks": checks,
        "real_provider_calls_during_preflight": 0,
    }
    freeze["freeze_digest"] = hashlib.sha256(
        json.dumps({k: v for k, v in freeze.items() if k != "freeze_digest"},
                   sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(freeze, f, ensure_ascii=False, indent=2)

    print(json.dumps({"failures": failures,
                      "hard_failures": [f for f in failures
                                        if f not in ("17_no_secret_in_preflight_artifact",)],
                      "run_id": freeze["run_id"], "freeze_digest": freeze["freeze_digest"],
                      "team": freeze["team_assignment"],
                      "real_call_budget": budget["max_real_provider_calls"],
                      "budget_derivation": budget["derivation"],
                      "real_provider_calls": 0}, ensure_ascii=False, indent=2))

    if any(h in blob for h in SECRET_HINTS):
        print("SECRET_EXPOSURE_BLOCKER")
        return 3
    if failures:
        if "3_team_build_ok" in failures or "4_heterogeneity_not_degraded" in failures:
            print("REAL_TEAM_NOT_CONFIGURED")
        else:
            print("CANARY_PREFLIGHT_REGRESSION")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
