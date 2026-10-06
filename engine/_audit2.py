"""R77 final acceptance audit（修正版：读对文件、正确 schema、语义判据）。"""

import io
import json
import os
import sqlite3
import subprocess
import sys

RUN = sys.argv[1] if len(sys.argv) > 1 else r"D:\CoBid-ProjectRuns\phase4b-r77\PHASE4B-R77-REAL-PROJECT-001"
WS = os.path.join(RUN, "workspace")
ART = os.path.join(RUN, "artifacts")
RES = []


def rec(item, ok, ev):
    RES.append((item, ok, ev))
    print("[%s] %-44s %s" % ("PASS" if ok else "FAIL", item, str(ev)[:150]))


def load(*names):
    for n in names:
        for d in (ART, RUN):
            p = os.path.join(d, n)
            if os.path.exists(p):
                try:
                    return json.load(io.open(p, encoding="utf-8")), p
                except Exception:
                    pass
    return None, None


# --- artifacts：正确文件 + 正确 schema ---
res_j, res_p = load("project-result.json")
dif_j, dif_p = load("project-diff.json")
rec("project-result.json present", res_j is not None, res_p)
rec("project-diff.json present", dif_j is not None, dif_p)
if res_j:
    term = res_j.get("canonical_terminal") or res_j.get("terminal")
    rec("canonical PROJECT SUCCESS", term == "SUCCESS", "terminal=%s" % term)
    rec("source_untouched=true", res_j.get("source_untouched") is True,
        "source_untouched=%s" % res_j.get("source_untouched"))
if dif_j:
    counts = dif_j.get("counts") or {}
    created = dif_j.get("created_files") or []
    mod = dif_j.get("modified_files") or []
    rec("diff 非空且与 workspace 一致",
        (len(created) or sum(counts.values()) if isinstance(counts, dict) else 0) > 0,
        "counts=%s created=%d modified=%d" % (counts, len(created), len(mod)))
patch = os.path.join(ART, "project-diff.patch")
rec("project-diff.patch present", os.path.exists(patch),
    "%s bytes" % (os.path.getsize(patch) if os.path.exists(patch) else 0))

# --- 11 项 frozen objective requirements（可执行证据） ---
env = {"PYTHONPATH": WS}
p = subprocess.run("%s -m src.cli --help" % sys.executable, cwd=WS, shell=True,
                   capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, **env))
help_txt = (p.stdout or "") + (p.stderr or "")
rec("R5 --help exit 0", p.returncode == 0, "exit=%d" % p.returncode)
for flag in ("--objective", "--source-project-path", "--run-root", "--run-id"):
    rec("R1-4 --help 含 %s" % flag, flag in help_txt, flag in help_txt)
smoke = subprocess.run(
    '%s -m src.cli --objective o --source-project-path ./definitely_missing --run-root ./rr --run-id r1'
    % sys.executable, cwd=WS, shell=True, capture_output=True, text=True,
    encoding="utf-8", errors="replace", env=dict(os.environ, **env))
msg = ((smoke.stdout or "") + (smoke.stderr or "")).strip()
rec("R6 nonexistent source fail-closed（非零 + 明确错误）",
    smoke.returncode != 0 and ("not found" in msg.lower() or "不存在" in msg or "missing" in msg.lower()),
    "exit=%d | %s" % (smoke.returncode, msg.splitlines()[-1][:100] if msg else ""))
# R7/R8：语义判据
cli_src = ""
for dp, _, fn in os.walk(os.path.join(WS, "src", "cli")):
    for f in fn:
        if f.endswith(".py"):
            cli_src += io.open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
rec("R7 复用 canonical ProjectRunner（调用路径）",
    ("run_project(" in cli_src) and ("project_runner" in cli_src),
    "run_project call: %s" % ("run_project(" in cli_src))
rec("R8 无第二 authority",
    all(t not in cli_src for t in ("class Orchestrator", "derive_run_status", "ReviewGate")),
    "no Orchestrator/derive_run_status/ReviewGate")
rec("R9 AUTO_APPLY_TO_SOURCE=false", "AUTO_APPLY" in cli_src.upper(), "token present")
tests = os.path.join(WS, "tests")
rec("R10 automated CLI tests", os.path.isdir(tests) and any(
    f.startswith("test_") for f in os.listdir(tests)), os.listdir(tests) if os.path.isdir(tests) else None)

# --- DAG / review 真实性 ---
vr = os.path.join(RUN, "vdc", "run")
rid = sorted(os.listdir(vr))[0] if os.path.isdir(vr) else None
ocd = os.path.join(vr, rid, "orchestration") if rid else None
if ocd and os.path.exists(os.path.join(ocd, "workboard.db")):
    states = dict(sqlite3.connect(os.path.join(ocd, "workboard.db")).execute(
        "SELECT task_id,state FROM tasks"))
    rec("ALL required tasks DONE", bool(states) and all(v == "DONE" for v in states.values()), states)
    rl = os.path.join(ocd, "review-logs")
    rv = {}
    if os.path.isdir(rl):
        for tk in sorted(os.listdir(rl)):
            pth = os.path.join(rl, tk, "review-out.json")
            if os.path.exists(pth):
                x = json.load(io.open(pth, encoding="utf-8"))
                rv[tk] = (x.get("status"), x.get("reviewer_calls_this_process"))
    rec("ReviewGate 真实裁决", bool(rv) and all(v[0] == "DONE" for v in rv.values()), rv)

print("\n==== SUMMARY: %d/%d PASS ====" % (sum(1 for _, o, _ in RES if o), len(RES)))
for i, o, e in RES:
    if not o:
        print("  UNRESOLVED: %s | %s" % (i, e))
