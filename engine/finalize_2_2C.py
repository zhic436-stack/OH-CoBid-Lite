"""2-2C 收尾：现场诊断 + frozen checker + filesystem audit + verification artifacts。

**只读**：不修任何东西、不重跑。Canary #3 已是 immutable evidence。
"""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import verify_real_canary as checker          # noqa: E402

RESULTS = os.path.join(HERE, "results")
FREEZE = os.path.join(RESULTS, "2-2C-canary-freeze.json")
RUN_ROOT = os.path.join(HERE, "canary", "2-2C", "2-2C-real-canary-20260928")
OH_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    fr = json.load(open(FREEZE, encoding="utf-8"))
    ev = json.load(open(os.path.join(RUN_ROOT, "evidence", "real-canary-result.json"),
                        encoding="utf-8"))
    ws = fr["workspace"]
    run_dir = (ev.get("vdc") or {}).get("run_dir")
    orch_dir = os.path.join(run_dir, "orchestration") if run_dir else None
    disp = {}
    if orch_dir and os.path.exists(os.path.join(orch_dir, "dispatch.json")):
        disp = json.load(open(os.path.join(orch_dir, "dispatch.json"), encoding="utf-8"))
    board = []
    if orch_dir and os.path.exists(os.path.join(orch_dir, "workboard.db")):
        con = sqlite3.connect(os.path.join(orch_dir, "workboard.db"))
        con.row_factory = sqlite3.Row
        board = [{"task_id": r["task_id"], "state": r["state"], "owner": r["owner"],
                  "deps": r["deps"], "lease": r["lease_expires_at"]}
                 for r in con.execute("SELECT * FROM tasks ORDER BY seq")]
        con.close()

    chk = checker.check(ws, os.path.join(HERE, "canary", "2-2", "fixtures",
                                        "component_catalog.json"))
    core_drift = {n: sha(os.path.join(HERE, n))
                  for n, want in (fr.get("frozen_core_hashes") or {}).items()
                  if sha(os.path.join(HERE, n)) != want}
    oh_head = subprocess.run(["git", "-C", OH_REPO, "rev-parse", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
    ws_entries = sorted(os.listdir(ws)) if os.path.isdir(ws) else []

    fdiff = {"phase": "2-2C", "frozen_core_unchanged": not core_drift,
             "frozen_core_drift": core_drift,
             "oh_repo_head_baseline": fr.get("oh_repo_head_baseline"),
             "oh_repo_head_now": oh_head,
             "oh_repo_unchanged": oh_head == fr.get("oh_repo_head_baseline"),
             "canary_workspace_entries": ws_entries,
             "unauthorized_side_effect": bool(core_drift) or oh_head != fr.get(
                 "oh_repo_head_baseline"),
             "allowed_changes_seen": ["canary/2-2C/<run_id>/**"]}
    with open(os.path.join(RESULTS, "2-2C-filesystem-diff.json"), "w",
              encoding="utf-8") as f:
        json.dump(fdiff, f, ensure_ascii=False, indent=2)

    # 分层结论
    terminal = ev.get("terminal")
    if board and all(b["state"] == "DONE" for b in board) and chk["verdict"] == "PASS":
        label = "REAL_PROVIDER_AUTONOMOUS_CONTROL_PATH_OBSERVED"
    elif any(b["state"] in ("DONE", "REVIEW", "RUNNING", "CLAIMED") for b in board):
        label = "REAL_PROVIDER_WORKER_EXECUTION_PATH_OBSERVED"
    elif disp.get("status") == "DISPATCH_READY":
        label = "REAL_PROVIDER_DISPATCH_CONTROL_PATH_OBSERVED"
    elif disp:
        label = "REAL_PROVIDER_PLANNER_PATH_OBSERVED"
    else:
        label = "REAL_PROVIDER_VDC_CONTROL_GATE_OBSERVED"

    art = {"phase": "2-2C", "run_id": fr["run_id"], "freeze_digest": fr["freeze_digest"],
           "parent_freeze_digest": fr["parent_freeze_digest"],
           "capability_contract_version": fr["capability_contract_version"],
           "worker_capability_domain": fr["worker_capability_domain"],
           "real_call_counts": {"total": ev["real_calls_total"],
                                "by_model": ev["real_calls_by_model"],
                                "budget": ev["budget"]},
           "real_calls_raw": ev["real_calls"],
           "token_accounting": ev["usage_totals"],
           "vdc_result": ev["vdc"],
           "dispatch_status": disp.get("status"),
           "dispatch_tasks": [{k: t.get(k) for k in ("task_id", "dependencies",
                                                     "required_capabilities",
                                                     "affected_resources")}
                              for t in (disp.get("tasks") or [])],
           "dispatch_issues": (disp.get("validation") or {}).get("issues"),
           "workboard_states": board,
           "checker_result": {"verdict": chk["verdict"], "checks": chk["checks"]},
           "filesystem_diff_audit": fdiff,
           "terminal_outcome": terminal,
           "terminal_is_nonterminal": terminal in ("WAITING", "RUNNING"),
           "runner_reporting_defect": (
               "runner 把非终态 WAITING 当作 terminal 汇报；orchestrator 的语义是"
               "'本次 invocation 等待，不 commit 终态'。已登记，未修。"),
           "allowed_conclusion": label,
           "real_provider_calls": ev["real_calls_total"],
           "oh_repo_integrity_evidence": {"head_baseline": fr.get("oh_repo_head_baseline"),
                                          "head_now": oh_head,
                                          "unchanged": fdiff["oh_repo_unchanged"]}}
    with open(os.path.join(RESULTS, "2-2C-real-provider-canary.json"), "w",
              encoding="utf-8") as f:
        json.dump(art, f, ensure_ascii=False, indent=2)

    print(json.dumps({
        "terminal": terminal,
        "vdc": {k: (ev["vdc"] or {}).get(k) for k in ("state", "execution_allowed",
                                                      "ledger_size", "final_scheme_chars")},
        "dispatch_status": disp.get("status"),
        "task_count": len(disp.get("tasks") or []),
        "dispatch_issues": (disp.get("validation") or {}).get("issues"),
        "task_caps": {t.get("task_id"): t.get("required_capabilities")
                      for t in (disp.get("tasks") or [])},
        "board": board,
        "checker": chk["verdict"],
        "workspace_entries": ws_entries,
        "real_calls_total": ev["real_calls_total"],
        "allowed_conclusion": label,
        "frozen_core_unchanged": fdiff["frozen_core_unchanged"],
        "oh_repo_unchanged": fdiff["oh_repo_unchanged"],
        "unauthorized_side_effect": fdiff["unauthorized_side_effect"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
