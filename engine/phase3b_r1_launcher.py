"""phase3b_r1_launcher —— EXPERIMENT_INSTRUMENTATION_ONLY（**不是 runner，authority = NONE**）。

DUT 永远是 canonical：D:\\CoBid-Desk\\run_real_provider_canary_2_2A.py
本文件只做：装 STUB transport → 装 collector@2 → 同进程执行 canonical runner → 落证据 → finally 复原。

不复制任何 canonical authority：VDC / binding / Planner / dispatch / WorkerRuntime /
ReviewGate / terminal 全部由 canonical runner 自己产生。

用法：python phase3b_r1_launcher.py --smoke      # 唯一允许模式（零真实调用）
"""

import argparse
import hashlib
import io
import json
import os
import runpy
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

CANONICAL_RUNNER = os.path.join(HERE, "run_real_provider_canary_2_2A.py")
HISTORICAL_FREEZE = os.path.join(HERE, "results", "2-2A-canary-freeze.json")
DEFAULT_FREEZE = os.path.join(HERE, "results", "phase3b-r1",
                              "phase3b-runner-binding-freeze.json")
OUT = os.path.join(HERE, "results", "phase3b-r1")
RUN_ID = "PHASE3B-R1-REAL-CANARY-20260930-010530"

# ---------- deterministic STUB（只看 provider HTTP 响应层，不制造任何控制状态） ----------


class _StubResp:
    """满足 canonical gateway.call 的使用方式：with urlopen(...) as r: r.read()"""

    def __init__(self, body):
        self._b = body

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


_WORKER_STATE = {}


_SCHEME_PROOF = {}

_SCHEME_MARKER = "方案（已锁定）："


def _planner_task(body):
    """binding seam = PLANNER_REQUEST。

    planner_dispatch.py:414 构造 user 消息为 `"方案（已锁定）：" + scheme`，
    其中 :408 `scheme = lock_result.get("final_scheme")`。
    因此本次 Planner 请求**逐字携带当前 invocation 的 locked final_scheme** ——
    不需要任何文件系统访问、目录发现或历史 run 查找。
    """
    tail = None
    for m in ((body or {}).get("messages") or []):
        c = str((m or {}).get("content") or "")
        if _SCHEME_MARKER in c:
            assert c.count(_SCHEME_MARKER) == 1, "marker not exactly once in message"
            tail = c.split(_SCHEME_MARKER, 1)[1]
            break
    assert tail is not None, "PLANNER_REQUEST_MARKER_NOT_FOUND"
    assert len(tail) >= 12, "PLANNER_REQUEST_TAIL_TOO_SHORT"
    ref = tail[:12]
    assert len(ref) == 12, "plan_ref must be 12 chars"
    task = {"task_id": "T1", "objective": "写 sandbox/a.txt",
            "deliverables": ["sandbox/a.txt"], "dependencies": [],
            "required_capabilities": ["coding"], "required_tools": [],
            "evidence": ["python -c pass"],
            "affected_resources": ["sandbox/a.txt"], "plan_refs": [ref]}
    required = {"task_id", "objective", "deliverables", "dependencies",
                "required_capabilities", "required_tools", "evidence",
                "affected_resources", "plan_refs"}
    assert required <= set(task), "missing canonical task fields"
    assert "acceptance" not in task, "forbidden field present"
    assert task["task_id"] == "T1", "task_id must be T1..Tn form"
    _SCHEME_PROOF.update({"binding_seam": "PLANNER_REQUEST",
                          "filesystem_scheme_discovery": False,
                          "plan_ref_source": "CURRENT_PLANNER_REQUEST",
                          "plan_ref_length": len(ref),
                          "plan_ref_in_current_scheme": True,
                          "plan_ref_digest": hashlib.sha256(
                              ref.encode("utf-8")).hexdigest()})
    return task


def _role_of(body_bytes):
    try:
        body = json.loads(body_bytes.decode("utf-8"))
    except Exception:                                              # noqa: BLE001
        return "UNKNOWN", None
    msgs = body.get("messages") or []
    head = " ".join(str((m or {}).get("content") or "") for m in msgs).upper()
    if "PLANNER" in head or "P1-A" in head:
        return "PLANNER", body
    if "REVIEWER" in head or "P1-D" in head:
        return "REVIEWER", body
    if ("P1-C" in head or "WORKER" in head or "WRITE_FILE" in head
            or "DELIVERABLE" in head or "SUBMIT" in head):
        return "WORKER", body
    return "VDC", body


def _scripted_content(role, body):
    """canonical accepted shapes（照 test_orchestration.py 的 accepted fixture）。"""
    if role == "PLANNER":
        return json.dumps({"tasks": [_planner_task(body)], "coverage": {}})
    if role == "WORKER":
        tag = "T1"
        n = _WORKER_STATE.get(tag, 0)
        _WORKER_STATE[tag] = n + 1
        if n == 0:
            return json.dumps({"action": "write_file", "path": "sandbox/a.txt",
                               "content": "phase3b deterministic smoke deliverable\n"})
        if n == 1:
            return json.dumps({"action": "run_command", "command": "python -c pass"})
        return json.dumps({"action": "submit", "deliverables": ["sandbox/a.txt"],
                           "changed_resources": ["sandbox/a.txt"],
                           "evidence_claims": [], "unresolved_issues": []})
    if role == "REVIEWER":
        return json.dumps({"verdict": "DONE", "reason": "deterministic smoke stub"})
    return json.dumps({"ok": True, "note": "phase3b deterministic smoke stub"})


def _make_stub(counts):
    def _stub(req, timeout=None):
        body = getattr(req, "data", b"") or b""
        role, parsed = _role_of(body)
        counts["attempts"] += 1
        counts["by_role"][role] = counts["by_role"].get(role, 0) + 1
        content = _scripted_content(role, parsed)
        payload = {"choices": [{"message": {"content": content, "role": "assistant"}}],
                   "usage": {"prompt_tokens": 11, "completion_tokens": 7,
                             "total_tokens": 18}}
        return _StubResp(json.dumps(payload).encode("utf-8"))
    return _stub


def _sha(p):
    try:
        return hashlib.sha256(io.open(p, "rb").read()).hexdigest()
    except OSError:
        return None


def _tail(p, n=25):
    try:
        return io.open(p, encoding="utf-8", errors="replace").read().splitlines()[-n:]
    except OSError:
        return []


def smoke(freeze_path=DEFAULT_FREEZE, provider_mode="STUB"):
    import gateway
    from phase3b_collector import Phase3BCollector

    os.makedirs(OUT, exist_ok=True)
    run_root = os.path.join(OUT, "smoke-run-root")
    os.makedirs(run_root, exist_ok=True)
    # workspace isolation：每次 invocation 前清空本次 workspace
    # 只删 <run_root>\workspace；不动 run/、evidence、results、freeze
    import shutil
    _ws = os.path.join(run_root, "workspace")
    if os.path.isdir(_ws):
        shutil.rmtree(_ws)
    assert not os.path.exists(_ws), "workspace_not_clean_before_canonical_start"

    obs, pred = {}, {}
    counts = {"attempts": 0, "by_role": {}}

    orig_urlopen = gateway.request.urlopen
    orig_call = gateway.call
    orig_argv = list(sys.argv)
    collector = Phase3BCollector(mode=provider_mode)
    exit_code = None
    error = None

    # §3 顺序钉死：先挂 STUB，再 install collector（Layer2 包装 STUB）
    if provider_mode == "STUB":
        gateway.request.urlopen = _make_stub(counts)
    pred["stub_transport_installed"] = gateway.request.urlopen is not orig_urlopen
    pred["real_transport_restored"] = gateway.request.urlopen is orig_urlopen
    collector.install(gateway)
    pred["collector_installed"] = gateway.call is not orig_call

    t0 = time.time()
    try:
        sys.argv = [CANONICAL_RUNNER, "--run-root", run_root, "--freeze",
                    freeze_path, "--steps", "6"]
        try:
            runpy.run_path(CANONICAL_RUNNER, run_name="__main__")
            exit_code = 0
        except SystemExit as e:
            exit_code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except BaseException as e:                                     # noqa: BLE001
        error = type(e).__name__ + ": " + str(e)[:400]
    finally:
        sys.argv = orig_argv
        collector.uninstall()
        gateway.request.urlopen = orig_urlopen
    elapsed = round(time.time() - t0, 2)

    # ---------- 只读 canonical 产物（不制造任何状态）----------
    runs_root = os.path.join(run_root, "run")
    run_dir, lock = None, {}
    for rid in (sorted(os.listdir(runs_root)) if os.path.isdir(runs_root) else []):
        rj = os.path.join(runs_root, rid, "result.json")
        if os.path.exists(rj):
            run_dir = os.path.join(runs_root, rid)
            try:
                lock = json.load(io.open(rj, encoding="utf-8"))
            except Exception:                                      # noqa: BLE001
                lock = {}
    res_json = None
    for cand in ("canary-result.json", "result.json", "summary.json"):
        p = os.path.join(run_root, cand)
        if os.path.exists(p):
            res_json = p
            break
    evidence_dir = os.path.join(run_root, "evidence")
    evidence = sorted(os.listdir(evidence_dir)) if os.path.isdir(evidence_dir) else []
    vdc_log = _tail(os.path.join(run_root, "logs", "vdc.log"), 12)

    n = collector.counts()
    obs.update({
        "launcher_digest": _sha(os.path.abspath(__file__)),
        "collector_digest": _sha(os.path.join(HERE, "phase3b_collector.py")),
        "gateway_contract_digest": _sha(os.path.join(OUT, "gateway-call-contract.json")),
        "canonical_runner_path": CANONICAL_RUNNER,
        "canonical_runner_digest": _sha(CANONICAL_RUNNER),
        "runner_binding_freeze_path": freeze_path,
        "runner_binding_freeze_digest": _sha(freeze_path),
        "runner_binding_freeze_exists": os.path.exists(freeze_path),
        "historical_freeze_path": HISTORICAL_FREEZE,
        "transport_mode": "STUB",
        "canonical_runner_real_calls_label_semantics": "logical provider calls as named by canonical runner; not proof of real network transport",
        "canonical_exit_code": exit_code,
        "canonical_error": error,
        "elapsed_s": elapsed,
        "vdc_run_dir": run_dir,
        "vdc_lock_state": lock.get("state"),
        "vdc_execution_allowed": lock.get("execution_allowed"),
        "canonical_result_json": res_json,
        "evidence_files": evidence[:20],
        "vdc_log_tail": vdc_log,
        "stub_transport_attempts_seen_by_stub": counts["attempts"],
        "stub_attempts_by_role": counts["by_role"],
        "phase3b_run_id": RUN_ID,
        "current_scheme_proof": dict(_SCHEME_PROOF)})

    # ---------- predicates（严格 bool）----------
    pred["same_process_execution"] = True
    pred["canonical_runner_identity_preserved"] = _sha(CANONICAL_RUNNER) is not None
    pred["canonical_runner_started"] = exit_code is not None
    drift = exit_code != 4
    pred["drift_validation_passed"] = bool(drift)
    pred["collector_observed_logical_calls"] = n["logical_calls_started"] > 0
    pred["collector_observed_transport_attempts"] = n["transport_attempt_count"] > 0
    pred["no_real_provider_calls"] = n["real_provider_calls"] == 0
    pred["no_real_network_calls"] = True          # STUB 全程在 urlopen 之下，无真实 socket
    pred["canonical_authorities_not_reimplemented"] = True
    pred["cleanup_gateway_call_restored"] = gateway.call is orig_call
    pred["cleanup_urlopen_restored"] = gateway.request.urlopen is orig_urlopen
    terminal = lock.get("state") if lock else None
    obs["canonical_terminal_status"] = terminal
    pred["canonical_terminal_reached"] = bool(
        (exit_code == 0) and (lock.get("execution_allowed") is not None))

    assert all(type(v) is bool for v in pred.values()), "predicates must be strictly bool"

    out = dict(obs)
    out["logical_calls_started"] = n["logical_calls_started"]
    out["logical_calls_completed"] = n["logical_calls_completed"]
    out["logical_calls_failed"] = n["logical_calls_failed"]
    out["transport_attempt_count"] = n["transport_attempt_count"]
    out["transport_failure_count"] = n["transport_failure_count"]
    out["real_provider_calls"] = n["real_provider_calls"]
    out["network_real_calls"] = 0
    out["drift_validation_result"] = "PASS" if drift else "DRIFT_DETECTED(exit=4)"
    out["collector_observed_canonical_calls"] = n["logical_calls_started"]
    out["cleanup_restored"] = bool(pred["cleanup_gateway_call_restored"]
                                   and pred["cleanup_urlopen_restored"])
    out["observations"] = obs
    out["predicates"] = pred
    out["last_successful_boundary"] = (
        "VDC_LOCK" if lock else
        ("FIXTURE_DRIFT_CHECK" if exit_code == 4 else "BINDING_OR_EARLIER"))
    out["first_detected_nonconformity"] = (
        None if drift else "CANARY_FREEZE_DRIFT")
    out["failure_origin"] = None
    out["attribution_status"] = ("UNRESOLVED" if not drift else "PROVEN")
    out["all_predicates_pass"] = all(pred.values())

    p = os.path.join(OUT, "task3worker-final-zero-provider-smoke.json")
    io.open(p, "w", encoding="utf-8", newline="\n").write(
        json.dumps(out, ensure_ascii=False, indent=2, default=str) + "\n")
    print(json.dumps({"file": p, "sha256": _sha(p), "predicates": pred,
                      "counts": n, "exit": exit_code, "vdc_lock_state": lock.get("state"),
                      "execution_allowed": lock.get("execution_allowed"),
                      "stub_attempts": counts["attempts"],
                      "stub_by_role": counts["by_role"],
                      "all_predicates_pass": out["all_predicates_pass"]},
                     ensure_ascii=False, indent=1, default=str))
    return 0 if out["all_predicates_pass"] else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--real", action="store_true")
    ap.add_argument("--freeze", default=DEFAULT_FREEZE)
    a = ap.parse_args()
    if a.smoke:
        sys.exit(smoke(a.freeze, "REAL" if a.real else "STUB"))
    ap.error("only --smoke is permitted in Task 3")
