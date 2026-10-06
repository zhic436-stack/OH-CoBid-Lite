"""entrypoint-agnostic acceptance audit（R1–R11 + artifacts + DAG/Review 真实性）。

不假设入口模块路径：依次探测交付物中**真实可运行**的 CLI 入口，取第一个
`--help` exit 0 且含 `--objective` 的入口作为被测对象。
"""

import io
import json
import os
import sqlite3
import subprocess
import sys

RUN = sys.argv[1]
WS = os.path.join(RUN, "workspace")
ART = os.path.join(RUN, "artifacts")
RES = []
PY = sys.executable


def rec(item, ok, ev):
    RES.append((item, ok, ev))
    print("[%s] %-46s %s" % ("PASS" if ok else "FAIL", item, str(ev)[:150]))


def sh(cmd, timeout=300):
    p = subprocess.run(cmd, cwd=WS, shell=True, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout,
                       env=dict(os.environ, PYTHONPATH=WS))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


# ---- 入口探测（entrypoint-agnostic） ----
cands = []
if os.path.exists(os.path.join(WS, "src", "cli", "__main__.py")):
    cands.append("%s -m src.cli" % PY)
if os.path.exists(os.path.join(WS, "src", "cli", "main.py")):
    cands += ["%s -m src.cli.main" % PY, "%s src/cli/main.py" % PY]
cands += ["%s -m src.cli" % PY, "%s -m src.cli.__main__" % PY]
pp = os.path.join(WS, "pyproject.toml")
if os.path.exists(pp):
    txt = io.open(pp, encoding="utf-8", errors="replace").read()
    if "console_scripts" in txt or "scripts" in txt:
        cands.append("%s -m src.cli" % PY)
entry = None
for c in cands:
    rc, out = sh(c + " --help")
    if rc == 0 and "--objective" in out:
        entry = c
        break
rec("CLI 入口可运行（探测得到）", entry is not None, entry or ("tried: %s" % cands[:3]))
cli_src = ""
for dp, _, fn in os.walk(os.path.join(WS, "src", "cli")):
    for f in fn:
        if f.endswith(".py"):
            cli_src += io.open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
rec("R7 复用 canonical ProjectRunner（调用路径）",
    ("run_project(" in cli_src) and ("project_runner" in cli_src),
    "run_project call=%s" % ("run_project(" in cli_src))
rec("R8 无第二 authority",
    all(t not in cli_src for t in ("class Orchestrator", "derive_run_status", "ReviewGate")),
    "no Orchestrator/derive_run_status/ReviewGate")
rec("R9 AUTO_APPLY_TO_SOURCE=false", "auto_apply" in cli_src.lower(), "token present")
if entry:
    rc, out = sh(entry + " --help")
    rec("R5 --help exit 0", rc == 0, "exit=%d" % rc)
    for flag in ("--objective", "--source-project-path", "--run-root", "--run-id"):
        rec("R1-4 --help 含 %s" % flag, flag in out, flag in out)
    rc, out = sh('%s --objective o --source-project-path ./definitely_missing --run-root ./rr --run-id r1'
                 % entry)
    last = out.strip().splitlines()[-1][:110] if out.strip() else ""
    rec("R6 nonexistent source fail-closed（非零 + 明确错误）",
        rc != 0 and any(k in out.lower() for k in
                        ("not exist", "not found", "missing", "不存在", "no such")),
        "exit=%d | %s" % (rc, last))
    import tempfile as _tf
    _ext = _tf.mkdtemp(prefix="phase4b_audit_run_")      # run_root 必须在 source **之外**
    rc, out = sh('%s --objective smoke --source-project-path "%s" --run-root "%s" --run-id s1'
                 % (entry, WS, _ext), timeout=900)
    rec("R7b 正向调用（真实执行 canonical 组合）", rc == 0,
        "exit=%d | %s" % (rc, out.strip().splitlines()[-1][:110] if out.strip() else ""))
tests = os.path.join(WS, "tests")
rec("R10 automated CLI tests", os.path.isdir(tests) and any(
    f.startswith("test_") for f in os.listdir(tests)),
    [f for f in os.listdir(tests) if f.startswith("test_")] if os.path.isdir(tests) else None)

# ---- artifacts ----
for n in ("project-diff.json", "project-diff.patch", "project-result.json"):
    p = os.path.join(ART, n)
    rec("%s present" % n, os.path.exists(p), "%s bytes" % (os.path.getsize(p) if os.path.exists(p) else 0))
rp = os.path.join(ART, "project-result.json")
if os.path.exists(rp):
    j = json.load(io.open(rp, encoding="utf-8"))
    rec("canonical PROJECT SUCCESS", j.get("canonical_terminal") == "SUCCESS",
        "terminal=%s" % j.get("canonical_terminal"))
    rec("AUTO_APPLY_TO_SOURCE=false（记录）", j.get("auto_apply_to_source") is False,
        "auto_apply=%s" % j.get("auto_apply_to_source"))

# ---- DAG / Review 真实性 ----
vr = os.path.join(RUN, "vdc", "run")
rid = sorted(os.listdir(vr))[0] if os.path.isdir(vr) else None
ocd = os.path.join(vr, rid, "orchestration") if rid else None
if ocd and os.path.exists(os.path.join(ocd, "workboard.db")):
    states = dict(sqlite3.connect(os.path.join(ocd, "workboard.db")).execute(
        "SELECT task_id,state FROM tasks"))
    rec("ALL required tasks DONE", bool(states) and all(v == "DONE" for v in states.values()), states)
    rv = {}
    rl = os.path.join(ocd, "review-logs")
    if os.path.isdir(rl):
        for tk in sorted(os.listdir(rl)):
            p = os.path.join(rl, tk, "review-out.json")
            if os.path.exists(p):
                x = json.load(io.open(p, encoding="utf-8"))
                rv[tk] = (x.get("status"), x.get("reviewer_calls_this_process"))
    rec("ReviewGate 真实裁决（全 DONE 且 reviewer>=1）",
        bool(rv) and all(v[0] == "DONE" and (v[1] or 0) >= 1 for v in rv.values()), rv)

print("\n==== SUMMARY: %d/%d PASS ====" % (sum(1 for _, o, _ in RES if o), len(RES)))
for i, o, e in RES:
    if not o:
        print("  UNRESOLVED: %s | %s" % (i, e))
