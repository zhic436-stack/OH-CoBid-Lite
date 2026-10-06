"""2-2 正式 canary runner —— **极薄**：objective → 既有 VDC → 既有 orchestrator → terminal。

    python run_real_provider_canary.py --run-root canary/2-2/<run_id>

**它不是新的 authority**：不复制 VDC 逻辑、不构造 DAG、不裁定终态，只调用已有模块。
真实 provider 调用一律经既有 `gateway.call`（此处只做**计数包装**，不改协议）。

⚠️ 这是 **immutable single-run**：第一笔真实请求发出后本次 run 即证据，不得调参重跑。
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
import run_store                     # noqa: E402
import vdc_resumable as vr           # noqa: E402
import vdc_run                       # noqa: E402

FIXTURES = os.path.join(HERE, "canary", "2-2", "fixtures")
FREEZE = os.path.join(HERE, "results", "2-2-canary-freeze.json")


def sha256_file(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", required=True)
    ap.add_argument("--freeze", default=FREEZE)
    ap.add_argument("--steps", type=int, default=6)
    a = ap.parse_args(argv)
    run_root = os.path.abspath(a.run_root)
    ws = os.path.join(run_root, "workspace")
    os.makedirs(ws, exist_ok=True)
    os.makedirs(os.path.join(run_root, "logs"), exist_ok=True)
    os.makedirs(os.path.join(run_root, "evidence"), exist_ok=True)

    # ---- freeze drift check（第一笔真实请求之前）----
    freeze = json.load(open(a.freeze, encoding="utf-8"))
    drift = []
    for n, want in freeze["input_fixture_digests"].items():
        if sha256_file(os.path.join(FIXTURES, n)) != want:
            drift.append("fixture:" + n)
    if sha256_file(os.path.join(HERE, "verify_real_canary.py")) != freeze["checker_digest"]:
        drift.append("checker")
    for n, want in (freeze.get("frozen_core_hashes") or {}).items():
        if sha256_file(os.path.join(HERE, n)) != want:
            drift.append("core:" + n)
    if drift:
        print("CANARY_FREEZE_DRIFT " + json.dumps(drift))
        return 4

    # ---- 真实调用计数包装（不改协议、不新增 retry）----
    calls = []
    _orig_call = gateway.call

    def counting_call(entry, messages, **kw):
        t0 = time.time()
        rec = {"agent": (entry or {}).get("agent_id") or (entry or {}).get("model_id"),
               "model": (entry or {}).get("model_id"), "provider": (entry or {}).get("provider"),
               "family": (entry or {}).get("family"), "ok": None, "usage": None}
        try:
            out = _orig_call(entry, messages, **kw)
            rec["ok"] = True
            return out
        except Exception as e:                                    # noqa: BLE001
            rec["ok"] = False
            rec["error"] = repr(e)[:200]
            raise
        finally:
            rec["latency_s"] = round(time.time() - t0, 3)
            calls.append(rec)

    gateway.call = counting_call
    budget = int(freeze["real_call_budget"]["max_real_provider_calls"])

    def _budget_guard(*_a, **_k):
        if len(calls) > budget:
            raise RuntimeError("CALL_BUDGET_EXCEEDED " + str(len(calls)) + " > " + str(budget))

    objective = open(os.path.join(FIXTURES, "objective.txt"), encoding="utf-8").read()

    # ---- Step 9: 真实 VDC（既有 production path）----
    log_path = os.path.join(run_root, "logs", "vdc.log")
    vdc_out = []
    try:
        with open(log_path, "w", encoding="utf-8") as lf:
            rr = vr.ResumableRun(objective, forced_level=1,
                                 runs_root=os.path.join(run_root, "run"),
                                 log=lambda m: (lf.write(str(m) + "\n"), vdc_out.append(str(m))))
            vdc_res = rr.run()
        _budget_guard()
    except Exception as e:                                        # noqa: BLE001
        vdc_res = {"error": repr(e)[:400]}

    # 定位 VDC run 目录（含 result.json）
    runs_root = os.path.join(run_root, "run")
    run_dir = None
    for rid in sorted(os.listdir(runs_root)) if os.path.isdir(runs_root) else []:
        if os.path.exists(os.path.join(runs_root, rid, "result.json")):
            run_dir = os.path.join(runs_root, rid)
    lock = json.load(open(os.path.join(run_dir, "result.json"), encoding="utf-8")) \
        if run_dir else {}

    out = {"run_id": freeze["run_id"], "freeze_digest": freeze["freeze_digest"],
           "vdc": {"run_dir": run_dir, "state": lock.get("state"),
                   "execution_allowed": lock.get("execution_allowed"),
                   "ledger_size": len(lock.get("ledger") or []),
                   "final_scheme_chars": len(str(lock.get("final_scheme") or ""))},
           "real_calls_total": 0, "orchestration": None}

    # ---- Step 9 续: orchestrator（真实 planner chat + 真实 worker/reviewer）----
    if lock.get("execution_allowed") is not True:
        out["terminal"] = "DISPUTED"
        out["note"] = ("真实 VDC 未放行 ⇒ 0 downstream execution，这是正确行为"
                       "（REAL_PROVIDER_VDC_GATE_OBSERVED）")
    else:
        doc = registry.load()
        env = vdc_run.load_env()
        team = freeze["team_assignment"]
        agents = {}
        for m in doc["models"]:
            if m["model_id"] in {team.get("planner"), *(team.get("verifiers") or []),
                                 *(team.get("critics") or []), team.get("worker")}:
                agents[m["model_id"]] = registry.enrich(m, env)
        real_chat = vdc_run.make_chat()
        body_log = []
        try:
            with open(os.path.join(run_root, "logs", "orchestration.log"), "w",
                      encoding="utf-8") as lf:
                o = orch.Orchestrator(
                    run_dir=run_dir, workspace=ws, doc=doc, agents=agents,
                    planner_id=team.get("planner"), planner_chat_fn=real_chat,
                    worker_model=team.get("worker"),
                    reviewer_model=(team.get("verifiers") or [None])[0],
                    pack="legacy", steps=a.steps)
                with contextlib.redirect_stdout(lf):
                    res = o.run()
            out["orchestration"] = {"outcome": res["outcome"],
                                    "paths": res["paths"],
                                    "journal_run_dir": res["journal_run_dir"],
                                    "resource_blocked": sorted(o.resource_blocked or []),
                                    "lock_release_attempts": o.lock_release_attempts}
            out["terminal"] = res["outcome"]["status"]
        except Exception as e:                                    # noqa: BLE001
            out["terminal"] = "RUN_ERROR"
            out["orchestration"] = {"error": repr(e)[:400]}
        out["agents_used"] = sorted(agents.keys())

    out["real_calls_total"] = len(calls)
    out["real_calls"] = calls
    by = {}
    for c in calls:
        k = str(c.get("model"))
        by.setdefault(k, {"count": 0, "provider": c.get("provider"), "family": c.get("family")})
        by[k]["count"] += 1
    out["real_calls_by_model"] = by
    out["budget"] = {"max_real_provider_calls": budget, "used": len(calls),
                     "exceeded": len(calls) > budget}

    with open(os.path.join(run_root, "evidence", "real-canary-result.json"), "w",
              encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: out[k] for k in ("run_id", "terminal", "real_calls_total",
                                          "real_calls_by_model", "budget")},
                     ensure_ascii=False, indent=2))
    print("evidence: " + os.path.join(run_root, "evidence", "real-canary-result.json"))
    return 0 if out.get("terminal") else 1


if __name__ == "__main__":
    sys.exit(main())
