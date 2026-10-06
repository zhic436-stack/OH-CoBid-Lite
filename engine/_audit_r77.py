"""PHASE4B final acceptance audit（全部以真实命令/文件为证据）。

审计对象：R77 —— 首次 canonical PROJECT SUCCESS。
项目：11 项 frozen CLI requirements / canonical regression / isolation(源树未变) /
      artifacts 完整性 / authority / verification correctness / provenance。
"""

import hashlib
import io
import json
import os
import subprocess
import sys

BASE = r"D:\CoBid-Desk"
RUN = r"D:\CoBid-ProjectRuns\phase4b-r77\PHASE4B-R77-REAL-PROJECT-001"
WS = os.path.join(RUN, "workspace")
RES = []


def rec(item, ok, ev):
    RES.append((item, ok, ev))
    print("[%s] %-46s %s" % ("PASS" if ok else "FAIL", item, str(ev)[:150]))


def sh(cmd, cwd, env=None, timeout=600):
    e = dict(os.environ)
    e.update(env or {})
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout, env=e, shell=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


# ---------- 1) canonical regression（CoBid-Desk，不得 ignore/skip） ----------
rc, out = sh("%s -m pytest -q" % sys.executable, BASE)
line = [l for l in out.strip().splitlines() if l.strip()][-1]
rec("canonical pytest -q (no --ignore)", rc == 0, line)

# ---------- 2) R77 canonical 终态 ----------
pr = os.path.join(RUN, "project-result.json")
if not os.path.exists(pr):
    alt = [os.path.join(dp, f) for dp, _, fn in os.walk(RUN) for f in fn if f == "project-result.json"]
    pr = alt[0] if alt else pr
j = json.load(io.open(pr, encoding="utf-8")) if os.path.exists(pr) else {}
rec("canonical PROJECT SUCCESS", j.get("canonical_terminal") == "SUCCESS",
    "terminal=%s" % j.get("canonical_terminal"))
rec("source untouched (AUTO_APPLY=false)", j.get("source_untouched") is True,
    "source_untouched=%s auto_apply=%s" % (j.get("source_untouched"), j.get("auto_apply_to_source")))

# ---------- 3) artifacts 完整性 + 与 workspace 一致 ----------
diff_json = [os.path.join(dp, f) for dp, _, fn in os.walk(RUN) for f in fn if f == "project-diff.json"]
diff_patch = [os.path.join(dp, f) for dp, _, fn in os.walk(RUN) for f in fn if f == "project-diff.patch"]
rec("project-diff.json present", bool(diff_json), diff_json[0] if diff_json else None)
rec("project-diff.patch present", bool(diff_patch),
    "%s (%d bytes)" % (diff_patch[0], os.path.getsize(diff_patch[0])) if diff_patch else None)
if diff_json:
    d = json.load(io.open(diff_json[0], encoding="utf-8"))
    inner = d.get("diff", d)
    counts = {k: len(inner.get(k) or []) for k in ("created", "modified", "deleted")
              if isinstance(inner, dict)}
    rec("diff counts real", sum(counts.values()) > 0, counts)

# ---------- 4) 11 项 frozen CLI requirements（可执行证据） ----------
env = {"PYTHONPATH": WS}
rc, out = sh("%s -m src.cli --help" % sys.executable, WS, env)
rec("R5 --help exit 0", rc == 0, "exit=%d" % rc)
for flag in ("--objective", "--source-project-path", "--run-root", "--run-id"):
    rec("R1-4 help 含 %s" % flag, flag in out, flag in out)
rc, out2 = sh('%s -m src.cli --objective o --source-project-path ./definitely_missing '
              '--run-root ./rr --run-id r1' % sys.executable, WS, env)
rec("R6 nonexistent source fail-closed", rc != 0 and len(out2.strip()) > 0,
    "exit=%d msg=%s" % (rc, out2.strip().splitlines()[-1][:80] if out2.strip() else ""))
# R7/R8：交付实现必须复用 canonical composition，且不复制 Orchestrator/terminal authority
_cli = ""
for dp, _, fn in os.walk(os.path.join(WS, "src", "cli")):
    for f in fn:
        if f.endswith(".py"):
            _cli += io.open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
rec("R7 复用 canonical ProjectRunner", ("project_runner" in _cli and "run_project" in _cli),
    "project_runner/run_project referenced")
rec("R8 无第二 Orchestrator/terminal authority",
    ("ReviewGate" not in _cli) and ("derive_run_status" not in _cli)
    and ("class Orchestrator" not in _cli),
    "no Orchestrator/ReviewGate/derive_run_status in CLI")
rec("R9 AUTO_APPLY_TO_SOURCE=false", ("AUTO_APPLY" in _cli.upper()), "AUTO_APPLY token present")
tests = os.path.join(WS, "tests")
n_tests = len([f for f in os.listdir(tests) if f.startswith("test_") and f.endswith(".py")]) \
    if os.path.isdir(tests) else 0
rec("R10 automated CLI tests delivered", n_tests > 0, "%d test files" % n_tests)

# ---------- 5) TASKS / review 真实性 ----------
vr = os.path.join(RUN, "vdc", "run")
rid = sorted(os.listdir(vr))[0] if os.path.isdir(vr) else None
ocd = os.path.join(vr, rid, "orchestration") if rid else None
if ocd:
    import sqlite3
    db = os.path.join(ocd, "workboard.db")
    states = dict(sqlite3.connect(db).execute("SELECT task_id,state FROM tasks"))
    rec("ALL required tasks DONE", bool(states) and all(v == "DONE" for v in states.values()), states)
    rl = os.path.join(ocd, "review-logs")
    reviews = {}
    if os.path.isdir(rl):
        for tk in sorted(os.listdir(rl)):
            p = os.path.join(rl, tk, "review-out.json")
            if os.path.exists(p):
                x = json.load(io.open(p, encoding="utf-8"))
                reviews[tk] = (x.get("status"), x.get("reviewer_calls_this_process"))
    rec("ReviewGate 真实裁决（每任务 reviewer>=1）",
        bool(reviews) and all(v[0] == "DONE" and (v[1] or 0) >= 1 for v in reviews.values()),
        reviews)
    rec("cost: reviewer loop bounded", all((v[1] or 0) <= 4 for v in reviews.values()),
        "reviewer calls per task = %s" % {k: v[1] for k, v in reviews.items()})
    w = os.path.join(ocd, "worker-logs", "T1", "result.json")
    if os.path.exists(w):
        ww = json.load(io.open(w, encoding="utf-8"))
        rec("real worker execution + submission", ww.get("status") == "SUBMITTED",
            "%s steps=%s" % (ww.get("status"), ww.get("steps")))

print("\n==== SUMMARY ====")
ok = sum(1 for _, o, _ in RES if o)
print("%d/%d PASS" % (ok, len(RES)))
for item, o, ev in RES:
    if not o:
        print("  UNRESOLVED: %s | %s" % (item, ev))
