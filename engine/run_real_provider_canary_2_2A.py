"""2-2A 正式 canary runner（**修好 wiring 的版本**）。

    python run_real_provider_canary_2_2A.py --run-root canary/2-2A/<run_id>

与 2-2 的唯一功能性差异（预注册）：
  `canonical_binding()` 改用 production path 既有的 **`vdc_run.prepare()` / `build_agents()`**
  来构造 team 与 agents 表，**不再手工拼 map**（2-2 的 `KeyError('agent_id')` 根因）。

它是**极薄** harness，不是 authority：不造 locked result、不造 DAG、不 mark DONE、
不替 Worker claim、不跳过 ReviewGate、不修模型输出。

⚠️ immutable single-run：第一笔真实请求之后不得改任何配置再跑。
"""

import argparse
import contextlib
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gateway                       # noqa: E402
import orchestrator as orch          # noqa: E402
import registry                      # noqa: E402
import vdc_resumable as vr           # noqa: E402
import vdc_run                       # noqa: E402

FIXTURES = os.path.join(HERE, "canary", "2-2", "fixtures")
FREEZE = os.path.join(HERE, "results", "2-2A-canary-freeze.json")


def sha256_file(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def canonical_binding(objective, forced_level=1):
    """**唯一**允许的 agent/team 构造路径 —— 复用 production VDC path。

    返回 (doc, env, team, agents, chat)。`agents` 必须来自 canonical builder，
    否则 `make_chat()` 消费 `agent["agent_id"]/["model"]/["base"]/["key"]` 时会 KeyError。
    """
    doc = registry.load()
    env = vdc_run.load_env()
    team, agents, _cfg = vdc_run.prepare(objective, forced_level=forced_level)
    if not team.get("ok"):
        raise RuntimeError("REAL_TEAM_NOT_CONFIGURED: " + str(team.get("reason")))
    # 机械校验：canonical builder 的产物必须含 consumer 实际读取的字段
    need = ("agent_id", "model", "family", "provider", "base", "key")
    for mid in [team["planner"]] + list(team["critics"]) + list(team["verifiers"]):
        e = agents.get(mid)
        if e is None:
            raise RuntimeError("PLANNER_BINDING_INVALID: agents 缺 " + str(mid))
        miss = [k for k in need if k not in e]
        if miss:
            raise RuntimeError("AGENT_MAP_CONTRACT_INVALID: %s 缺 %s" % (mid, miss))
    return doc, env, team, agents, vdc_run.make_chat()


def _bind_freeze(team, freeze):
    """2-2A 正式 run 必须使用**冻结点所声明的**同一份 assignment。"""
    fa = freeze["team_assignment"]
    same = (team.get("planner") == fa.get("planner")
            and list(team.get("critics") or []) == list(fa.get("critics") or [])
            and list(team.get("verifiers") or []) == list(fa.get("verifiers") or [])
            and bool(team.get("heterogeneity_degraded")) is bool(fa.get("heterogeneity_degraded")))
    if not same:
        raise RuntimeError("PLANNER_BINDING_INVALID: 现算 team 与 freeze 不一致 "
                           + json.dumps({"now": {k: team.get(k) for k in
                                                 ("planner", "critics", "verifiers")},
                                         "freeze": fa}, ensure_ascii=False))
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", required=True)
    ap.add_argument("--freeze", default=FREEZE)
    ap.add_argument("--steps", type=int, default=6)
    a = ap.parse_args(argv)
    run_root = os.path.abspath(a.run_root)
    ws = os.path.join(run_root, "workspace")
    for d in ("workspace", "logs", "evidence", "run"):
        os.makedirs(os.path.join(run_root, d), exist_ok=True)

    freeze = json.load(open(a.freeze, encoding="utf-8"))
    # ---- freeze drift check（第一笔真实请求之前）----
    drift = []
    for n, want in freeze["input_digests"].items():
        if sha256_file(os.path.join(FIXTURES, n)) != want:
            drift.append("fixture:" + n)
    if sha256_file(os.path.join(HERE, "verify_real_canary.py")) != freeze["checker_digest"]:
        drift.append("checker")
    if sha256_file(os.path.abspath(__file__)) != freeze["runner_digest"]:
        drift.append("runner")
    for n, want in (freeze.get("frozen_core_hashes") or {}).items():
        if sha256_file(os.path.join(HERE, n)) != want:
            drift.append("core:" + n)
    if drift:
        print("CANARY_FREEZE_DRIFT " + json.dumps(drift))
        return 4

    objective = open(os.path.join(FIXTURES, "objective.txt"), encoding="utf-8").read()
    doc, env, team, agents, chat = canonical_binding(objective, forced_level=1)
    _bind_freeze(team, freeze)

    worker_id = freeze["term_to_agent"]["worker"]
    reviewer_id = freeze["term_to_agent"]["reviewer"]
    if worker_id not in agents or reviewer_id not in agents:
        print("PLANNER_BINDING_INVALID: worker/reviewer 不在 canonical agents map")
        return 4

    # ---- additive observability：只**读**已有返回值，不改请求 ----
    calls = []
    _orig = gateway.call

    def observed_call(entry, messages, **kw):
        t0 = time.time()
        rec = {"logical_call_id": len(calls) + 1,
               "agent_id": (entry or {}).get("model_id"),
               "provider": (entry or {}).get("provider"),
               "model": (entry or {}).get("model"),
               "family": (entry or {}).get("family"),
               "request_digest": hashlib.sha256(
                   json.dumps(messages, sort_keys=True, ensure_ascii=False).encode()
               ).hexdigest()[:32]}
        try:
            res = _orig(entry, messages, **kw)
            rec["ok"] = bool(res.get("ok"))
            u = res.get("usage") or {}
            rec["usage"] = {"input": u.get("input"), "output": u.get("output"),
                            "cached": u.get("cached", "unknown")}
            rec["response_digest"] = hashlib.sha256(
                str(res.get("content") or "").encode("utf-8")).hexdigest()[:32]
            rec["source"] = "provider"
            rec["memo_hit"] = "unknown"
            rec["transport_retry_count"] = ("unknown"
                                            if "retries" not in (res or {}) else res["retries"])
            return res
        except Exception as e:                                    # noqa: BLE001
            rec["ok"] = False
            rec["error"] = repr(e)[:200]
            raise
        finally:
            rec["latency_s"] = round(time.time() - t0, 3)
            rec["timestamp"] = time.time()
            calls.append(rec)

    gateway.call = observed_call
    budget = int(freeze["call_budget"]["budget_limit"])
    if len(calls) > budget:
        print("CALL_BUDGET_EXCEEDED before start")
        return 5

    # ---- 正式 VDC（既有 production path，真实 provider）----
    lf = open(os.path.join(run_root, "logs", "vdc.log"), "w", encoding="utf-8")
    try:
        rr = vr.ResumableRun(objective, forced_level=1,
                             runs_root=os.path.join(run_root, "run"),
                             log=lambda m: (lf.write(str(m) + "\n"), lf.flush()))
        rr.run()
    except Exception as e:                                        # noqa: BLE001
        vdc_err = repr(e)[:400]
    else:
        vdc_err = None
    finally:
        lf.close()

    runs_root = os.path.join(run_root, "run")
    run_dir = None
    for rid in (sorted(os.listdir(runs_root)) if os.path.isdir(runs_root) else []):
        if os.path.exists(os.path.join(runs_root, rid, "result.json")):
            run_dir = os.path.join(runs_root, rid)
    lock = json.load(open(os.path.join(run_dir, "result.json"), encoding="utf-8")) \
        if run_dir else {}

    out = {"phase": "2-2A", "run_id": freeze["run_id"],
           "freeze_digest": freeze["freeze_digest"],
           "parent_freeze_digest": freeze["parent_freeze_digest"],
           "vdc": {"run_dir": run_dir, "state": lock.get("state"),
                   "execution_allowed": lock.get("execution_allowed"),
                   "ledger_size": len(lock.get("ledger") or []),
                   "final_scheme_chars": len(str(lock.get("final_scheme") or "")),
                   "error": vdc_err},
           "canonical_binding": {"builder": "vdc_run.prepare -> vdc_run.build_agents",
                                 "planner": team["planner"], "critics": team["critics"],
                                 "verifiers": team["verifiers"],
                                 "heterogeneity_degraded": team.get("heterogeneity_degraded"),
                                 "agents_key_count": len(agents),
                                 "planner_has_agent_id": "agent_id" in agents[team["planner"]]},
           "orchestration": None, "terminal": None}

    if lock.get("execution_allowed") is not True:
        out["terminal"] = "DISPUTED"
        out["note"] = "真实 VDC 未放行 ⇒ 0 downstream execution（REAL_PROVIDER_VDC_CONTROL_GATE_OBSERVED）"
    else:
        try:
            with open(os.path.join(run_root, "logs", "orchestration.log"), "w",
                      encoding="utf-8") as ol:
                o = orch.Orchestrator(run_dir=run_dir, workspace=ws, doc=doc, agents=agents,
                                      planner_id=team["planner"], planner_chat_fn=chat,
                                      worker_model=worker_id, reviewer_model=reviewer_id,
                                      pack="legacy", steps=a.steps)
                with contextlib.redirect_stdout(ol):
                    res = o.run()
            out["orchestration"] = {"outcome": res["outcome"], "paths": res["paths"],
                                    "journal_run_dir": res["journal_run_dir"],
                                    "resource_blocked": sorted(o.resource_blocked or []),
                                    "lock_release_attempts": o.lock_release_attempts}
            out["terminal"] = res["outcome"]["status"]
        except Exception as e:                                    # noqa: BLE001
            out["terminal"] = "RUN_ERROR"
            out["orchestration"] = {"error": repr(e)[:400]}

    out["real_calls_total"] = len(calls)
    out["real_calls"] = calls
    by = {}
    for c in calls:
        k = str(c.get("model"))
        by.setdefault(k, {"count": 0, "provider": c.get("provider"),
                          "family": c.get("family")})
        by[k]["count"] += 1
    out["real_calls_by_model"] = by
    tot_in = sum((c.get("usage") or {}).get("input") or 0 for c in calls)
    tot_out = sum((c.get("usage") or {}).get("output") or 0 for c in calls)
    out["usage_totals"] = {"input": tot_in, "output": tot_out,
                           "cached": "unknown",
                           "note": "来自 provider 返回值原样记录；provider 未返回的字段记 unknown"}
    out["budget"] = {"formula": freeze["call_budget"]["budget_formula"],
                     "limit": budget, "used_logical": len(calls),
                     "exceeded": len(calls) > budget}

    with open(os.path.join(run_root, "evidence", "real-canary-result.json"), "w",
              encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: out[k] for k in ("run_id", "terminal", "real_calls_total",
                                          "real_calls_by_model", "usage_totals", "budget")},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
