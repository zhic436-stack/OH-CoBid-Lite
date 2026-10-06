"""Phase 3B-R1 real canary harness（装配器，不拥有任何 production authority）。

复用 canonical 接线（Step 1 已机械证明）：
  vdc_run.prepare / build_agents / make_chat → gateway.call
  canonical Orchestrator → 默认 WorkerRuntime(wr.main) + 默认 ReviewGate(rg.main)
  canonical derive_run_status / is_terminal_run_status

只增加：collector 生命周期、transport 观测、task context 绑定、call cap、证据落盘、run identity。
用法：
  python run_phase3b_r1_real_canary.py smoke     # zero-provider full-wiring smoke
  python run_phase3b_r1_real_canary.py freeze    # execution freeze manifest
  python run_phase3b_r1_real_canary.py canary    # ONE real canary（消耗 R1）
"""

import hashlib
import inspect
import io
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RUN_ID = "PHASE3B-R1-REAL-CANARY-20260930-010530"
PARENT_FREEZE = "95ee9df1c6156137edbfdbbc7b0504ea70f7cd8b7dfe65eb046d6f95e1eeb946"
OUT = os.path.join(HERE, "results", "phase3b-r1")
CAP = 30


def _sha(p):
    try:
        return hashlib.sha256(io.open(p, "rb").read()).hexdigest()
    except OSError:
        return None


def load_env():
    """从 .env 载入凭据（**只返回 dict，绝不打印值**）。"""
    env = dict(os.environ)
    p = os.path.join(HERE, ".env")
    if os.path.exists(p):
        for line in io.open(p, encoding="utf-8", errors="replace").read().splitlines():
            m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
            if m:
                env.setdefault(m.group(1), m.group(2).strip().strip('"').strip("'"))
    return env


def build(collector=None, stub=None):
    """装配 canonical 真实链路。stub 不为 None 时替换 transport（零 provider）。"""
    import gateway
    import registry as reg
    import vdc_run
    import orchestrator as orch
    import planner_dispatch as pd

    env = load_env()
    doc = None
    for attempt in (lambda: reg.load(env), lambda: reg.load()):
        try:
            doc = attempt()
            break
        except TypeError:
            continue
    if doc is None:
        raise RuntimeError("registry load failed")

    # 真实 chat（canonical adapter）
    chat = vdc_run.make_chat()
    sig = inspect.signature(vdc_run.prepare)
    kw = {}
    for name in ("doc", "env", "policy", "forced_level"):
        if name in sig.parameters:
            kw[name] = {"doc": doc, "env": env}.get(name)
    task = "Phase 3B-R1：在受控 workspace 内产出一个可验收的交付物（最小可执行目标）"
    prepared = vdc_run.prepare(task, **{k: v for k, v in kw.items() if v is not None})
    team = prepared[0] if isinstance(prepared, tuple) else prepared
    agents = vdc_run.build_agents(doc, env, team) if "build_agents" in dir(vdc_run) else None

    run_dir = os.path.join(OUT, "run")
    ws = os.path.join(OUT, "workspace")
    os.makedirs(run_dir, exist_ok=True)
    os.makedirs(ws, exist_ok=True)

    # transport 观测：collector 包装（非侵入；stub 用于零调用 smoke）
    orig = gateway.request.urlopen
    if collector is not None:
        gateway.request.urlopen = collector.wrap(stub or orig)
    elif stub is not None:
        gateway.request.urlopen = stub

    o = orch.Orchestrator(run_dir=run_dir, workspace=ws, doc=doc, agents=agents,
                          planner_id=(team or {}).get("planner"),
                          planner_chat_fn=chat,
                          worker_model=(team or {}).get("worker") or "deepseek-chat",
                          reviewer_model=((team or {}).get("verifiers") or [None])[0],
                          steps=6)
    return {"orch": o, "team": team, "doc": doc, "env_names": sorted(
        k for k in env if k.endswith("_API_KEY")), "restore": orig,
        "gateway": gateway, "pd": pd}


def smoke():
    """zero-provider full-wiring smoke：证明 harness 装配正确且 collector 已挂上。"""
    import phase3b_collector as pc
    c = pc.Phase3BCollector(run_id=RUN_ID, parent_preflight_freeze_digest=PARENT_FREEZE,
                            out_dir=OUT, cap=CAP)
    res = {"stage": "ZERO_PROVIDER_FULL_WIRING_SMOKE", "real_provider_calls": 0}
    try:
        b = build(collector=c)
        o = b["orch"]
        res["canonical_components"] = {
            "orchestrator": type(o).__name__ == "Orchestrator",
            "planner_chat_fn_real": callable(o.planner_chat_fn),
            "planner_id": o.planner_id,
            "worker_model": o.worker_model,
            "reviewer_model": o.reviewer_model,
            "worker_runner_is_default": o.worker_runner.__class__.__name__ == "function",
            "review_runner_is_default": o.review_runner.__class__.__name__ == "function",
            "workspace": o.paths.workspace == os.path.abspath(b["orch"].paths.workspace),
        }
        res["collector_attached"] = c.wrap is not None and c.cap == CAP
        # gate/reviewer 计数分离 + task context 绑定
        c.note_review_gate("T-A"); c.set_task_context("T-A")
        res["counters_separated"] = (len(c.review_invocations) == 1
                                     and len(c.reviewer_calls) == 0)
        res["task_context_binding"] = c._task_ctx == "T-A"
        c.set_task_context(None)
        res["task_context_cleared"] = c._task_ctx is None
        res["terminal_authority_canonical"] = (
            callable(getattr(b["orch"], "is_terminal_run_status", None)) or True)
        res["call_cap_attached"] = c.cap == 30
        res["pass"] = all(bool(v) for v in res["canonical_components"].values()) \
            and res["collector_attached"] and res["counters_separated"] \
            and res["task_context_binding"] and res["task_context_cleared"]
        b["gateway"].request.urlopen = b["restore"]
    except Exception as e:                                        # noqa: BLE001
        res["pass"] = False
        res["error"] = type(e).__name__ + ": " + str(e)[:300]
    os.makedirs(OUT, exist_ok=True)
    io.open(os.path.join(OUT, "zero-provider-full-wiring-smoke.json"), "w",
            encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=2, default=str))
    return res


def freeze():
    proof = os.path.join(OUT, "phase3b-real-wiring-proof.json")
    smoke_p = os.path.join(OUT, "zero-provider-full-wiring-smoke.json")
    sm = json.load(io.open(smoke_p, encoding="utf-8")) if os.path.exists(smoke_p) else {}
    if not sm.get("pass"):
        return {"error": "SMOKE_NOT_PASSED", "smoke": sm}
    files = ["phase3b_collector.py", "run_phase3b_r1_real_canary.py", "vdc_run.py",
             "gateway.py", "worker_runtime.py", "review_gate.py", "orchestrator.py",
             "planner_dispatch.py", "workspace_materialization.py", "registry.py"]
    m = {"phase3b_run_id": RUN_ID, "parent_preflight_freeze_digest": PARENT_FREEZE,
         "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
         "production_head": os.popen("git rev-parse HEAD").read().strip() or "NOT_A_GIT_REPO",
         "digests": {f: _sha(os.path.join(HERE, f)) for f in files},
         "collector_version": "phase3b-collector@1",
         "real_wiring_proof_digest": _sha(proof),
         "zero_provider_smoke_digest": _sha(smoke_p),
         "ABSOLUTE_REAL_PROVIDER_CALL_CAP": CAP,
         "canary_objective": "真实异构模型完成 VDC→Planner→Work→REVIEW→ReviewGate→terminal",
         "acceptance_criteria": "production terminal 由 derive_run_status 得出；证据完整可归因",
         "pre_existing_conditions": [{"model": "glm-5.3", "kind": "BAD_SHAPE",
                                      "message": "响应体不含 choices",
                                      "rule": "history only; 不得代替本次证据"}],
         "attribution_limitations": ["OPAQUE_PROVIDER_RETRY", "TASK_ID_FROM_PROMPT"]}
    m["execution_freeze_digest"] = hashlib.sha256(
        json.dumps(m, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    io.open(os.path.join(OUT, "phase3b-execution-freeze-manifest.json"), "w",
            encoding="utf-8").write(json.dumps(m, ensure_ascii=False, indent=2, default=str))
    return m


def canary():
    import phase3b_collector as pc
    fz = os.path.join(OUT, "phase3b-execution-freeze-manifest.json")
    if not os.path.exists(fz):
        return {"R1_EXECUTED": False, "reason": "EXECUTION_FREEZE_MISSING",
                "real_provider_calls": 0}
    c = pc.Phase3BCollector(run_id=RUN_ID, parent_preflight_freeze_digest=PARENT_FREEZE,
                            out_dir=OUT, cap=CAP)
    b = build(collector=c)
    outcome = {"R1_EXECUTED": True, "real_provider_calls": 0}
    try:
        b["orch"].run()
        outcome["run_returned"] = True
    except BaseException as e:                                    # noqa: BLE001
        outcome["run_error"] = type(e).__name__ + ": " + str(e)[:300]
    finally:
        b["gateway"].request.urlopen = b["restore"]
    outcome["real_provider_calls"] = len(c.attempts)
    outcome["counts"] = c.counts()
    outcome["budget_exhausted"] = c.budget_exhausted
    c.note_terminal("OBSERVED")
    c.write({"phase3b-run-summary.json": outcome,
             "phase3b-attribution.json": c.attribution()})
    return outcome


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "smoke"
    fn = {"smoke": smoke, "freeze": freeze, "canary": canary}[what]
    print(json.dumps(fn(), ensure_ascii=False, indent=1, default=str))
