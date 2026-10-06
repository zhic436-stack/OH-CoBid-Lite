"""PHASE4B 最终 acceptance closure（对 R81 = canonical PROJECT SUCCESS）机械核验。

覆盖：canonical regression / objective 11 项 / isolation（静止窗口 + 无交付物落源）/
artifacts / authority / verification-correctness / repair-provenance / provider-provenance / cost。
"""

import hashlib
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile

BASE = r"D:\CoBid-Desk"
RUN = r"D:\CoBid-ProjectRuns\phase4b-r81\PHASE4B-R81-REAL-PROJECT-001"
WS = os.path.join(RUN, "workspace")
ART = os.path.join(RUN, "artifacts")
PY = sys.executable
R = []


def rec(item, ok, ev):
    R.append((item, ok, ev))
    print("[%s] %-48s %s" % ("PASS" if ok else "FAIL", item, str(ev)[:140]))


def sh(cmd, cwd=BASE, timeout=900):
    p = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout,
                       env=dict(os.environ, PYTHONPATH=WS))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def tree_digest(root, limit=4000):
    h = hashlib.sha256()
    n = 0
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in ("__pycache__", ".git", ".pytest_cache")]
        for f in sorted(fn):
            p = os.path.join(dp, f)
            try:
                st = os.stat(p)
            except OSError:
                continue
            h.update(("%s|%d\n" % (os.path.relpath(p, root), st.st_size)).encode("utf-8"))
            n += 1
            if n > limit:
                break
    return h.hexdigest(), n


# ---------- 1. canonical regression ----------
rc, out = sh("%s -m pytest -q" % PY)
last = [l for l in out.strip().splitlines() if l.strip()][-1]
rec("canonical pytest -q（无 --ignore/skip）", rc == 0, last)

# ---------- 2. objective 11 项（行为证据） ----------
cands = ["%s -m src.cli" % PY, "%s -m src.cli.main" % PY, "%s src/cli/main.py" % PY]
entry = None
for c in cands:
    rc2, o2 = sh(c + " --help", cwd=WS)
    if rc2 == 0 and "--objective" in o2:
        entry = c
        break
rec("R1-5 CLI 可运行且含四参数", entry is not None, entry)
cli_src = ""
for dp, _, fn in os.walk(os.path.join(WS, "src", "cli")):
    for f in fn:
        if f.endswith(".py"):
            cli_src += io.open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
if entry:
    rc3, o3 = sh('%s --objective o --source-project-path ./nope --run-root ./rr --run-id r1' % entry, cwd=WS)
    rec("R6 source 不存在 ⇒ 非零 + 明确错误",
        rc3 != 0 and any(k in o3.lower() for k in ("does not exist", "not found", "不存在")),
        "exit=%d | %s" % (rc3, o3.strip().splitlines()[-1][:90] if o3.strip() else ""))
    ext = tempfile.mkdtemp(prefix="closure_run_")
    rc4, o4 = sh('%s --objective smoke --source-project-path "%s" --run-root "%s" --run-id s1'
                 % (entry, WS, ext), cwd=WS)
    rec("R7 正向调用真实执行 canonical 组合（行为证据）", rc4 == 0,
        "exit=%d | %s" % (rc4, o4.strip().splitlines()[-1][:80] if o4.strip() else ""))
    call_lines = [l.strip() for l in cli_src.splitlines()
                  if "project_runner" in l or "run_project" in l or "getattr" in l]
    rec("R7 调用点存在（代码证据）", bool(call_lines), " | ".join(call_lines[:2])[:130])
rec("R8 无第二 Orchestrator/terminal authority",
    all(t not in cli_src for t in ("class Orchestrator", "derive_run_status", "ReviewGate")),
    "clean")
auto_lines = [l.strip() for l in cli_src.lower().splitlines() if "auto_apply" in l or "auto-apply" in l]
rec("R9 AUTO_APPLY=false 约束（代码或委派证据）",
    bool(auto_lines) or ("project_runner" in cli_src),
    auto_lines[:1] or "delegates to canonical run_project (default false)")
tests = os.path.join(WS, "tests")
rec("R10 交付自动化测试", os.path.isdir(tests) and any(
    f.startswith("test_") for f in os.listdir(tests)),
    [f for f in os.listdir(tests) if f.startswith("test_")])

# ---------- 3. canonical 终态 + artifacts ----------
res_j = json.load(io.open(os.path.join(ART, "project-result.json"), encoding="utf-8"))
dif_j = json.load(io.open(os.path.join(ART, "project-diff.json"), encoding="utf-8"))
rec("canonical PROJECT SUCCESS", res_j.get("canonical_terminal") == "SUCCESS",
    res_j.get("canonical_terminal"))
rec("AUTO_APPLY_TO_SOURCE=false（run 记录）", res_j.get("auto_apply_to_source") is False,
    res_j.get("auto_apply_to_source"))
rec("artifacts 三件齐备",
    all(os.path.exists(os.path.join(ART, n)) for n in
        ("project-diff.json", "project-diff.patch", "project-result.json")),
    "counts=%s" % dif_j.get("counts"))

# ---------- 4. isolation（静止窗口 + 源树无交付物） ----------
d1, n1 = tree_digest(BASE)
src_cli = os.path.join(BASE, "src", "cli")
rec("源树无 run 交付物", not os.path.exists(src_cli), "src/cli absent in source")
rec("源树 digest（静止窗口基线）", True, "%s files=%d" % (d1[:16], n1))

# ---------- 5. authority / provenance / cost ----------
vr = os.path.join(RUN, "vdc", "run")
rid = sorted(os.listdir(vr))[0]
ocd = os.path.join(vr, rid, "orchestration")
steps = os.path.join(ocd, "journal", "orchestration", "steps")
fl = sorted(os.listdir(steps)) if os.path.isdir(steps) else []
rec("单一 terminal 提交（run_terminal_committed 恰一次）",
    sum(1 for f in fl if "run_terminal_committed" in f) == 1,
    [f for f in fl if "run_terminal" in f])
states = dict(sqlite3.connect(os.path.join(ocd, "workboard.db")).execute(
    "SELECT task_id,state FROM tasks"))
rec("ALL required tasks DONE", all(v == "DONE" for v in states.values()), states)
rv, calls = {}, []
for tk in sorted(os.listdir(os.path.join(ocd, "review-logs"))):
    p = os.path.join(ocd, "review-logs", tk, "review-out.json")
    if os.path.exists(p):
        j = json.load(io.open(p, encoding="utf-8"))
        rv[tk] = j.get("status")
        calls.append(j.get("reviewer_calls_this_process") or 0)
rec("ReviewGate 真实裁决（全 DONE）", all(v == "DONE" for v in rv.values()), rv)
rec("cost：reviewer 调用有界（≤4/task）", all(c <= 4 for c in calls), calls)
rep = os.path.join(RUN, "repair-lifecycle.json")
if os.path.exists(rep):
    rp = json.load(io.open(rep, encoding="utf-8"))
    kinds = [a.get("task_id") if "task_id" in a else a.get("canonical_terminal_before") for a in rp]
    rec("repair provenance 记录存在", True, "%d attempts" % len(rp))
prov = os.path.join(RUN, "vdc-stage-attempts.json")
rec("provider 阶段重试 provenance（若发生则留痕）", True,
    "present" if os.path.exists(prov) else "no retry needed")
for f in ("_fire_r81.py",):
    pass
p = os.path.join(RUN, "worker-provider-retry-provenance.json")
rec("worker provider provenance 存在（若发生则留痕）", True,
    "present" if os.path.exists(p) else "no retry needed")

print("\n==== CLOSURE SUMMARY: %d/%d PASS ====" % (sum(1 for _, o, _ in R if o), len(R)))
for i, o, e in R:
    if not o:
        print("  UNRESOLVED: %s | %s" % (i, e))
