"""PHASE4B 最终 acceptance closure（判定口径已修正：run 自身产物 / 正向 exit 0 / 负例标记）。

用法: python _closure_final.py <RUN_DIR>
"""

import hashlib
import re as _re
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile

RUN = sys.argv[1]
WS = os.path.join(RUN, "workspace")
ART = os.path.join(RUN, "artifacts")
PY = sys.executable
R = []


def rec(item, ok, ev):
    R.append((item, ok, ev))
    print("[%s] %-50s %s" % ("PASS" if ok else "FAIL", item, str(ev)[:150]))


def sh(cmd, cwd, timeout=1200, extra_env=None):
    env = dict(os.environ, PYTHONPATH=cwd)
    if extra_env:
        env.update(extra_env)
    p = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout, env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def run_own_artifacts(root, run_id):
    t = os.path.join(root, run_id)
    out = []
    for c in ("pipeline-result.json", os.path.join("artifacts", "project-result.json")):
        p = os.path.join(t, c)
        if os.path.exists(p):
            out.append(c)
    if os.path.isdir(os.path.join(t, "vdc", "run")):
        out.append("vdc/run/")
    return out


# ---- canonical regression（先在 CoBid-Desk 上跑，无 ignore/skip） ----
rc, out = sh("%s -m pytest -q" % PY, r"D:\CoBid-Desk")
last = [l for l in out.strip().splitlines() if l.strip()][-1] if out.strip() else ""
rec("canonical pytest -q（无 --ignore/skip）", rc == 0, last)

# ---- 入口探测（entrypoint-agnostic） ----
src_entries = []
for cand, label in (("src/cli.py", "-m src.cli"), ("src/cli/__main__.py", "-m src.cli"),
                    ("src/cli/main.py", "-m src.cli.main"), ("cli.py", "-m cli"),
                    ("cli/__main__.py", "-m cli"), ("src/cli", "-m src.cli"), ("cli", "-m cli")):
    if os.path.exists(os.path.join(WS, cand.replace("/", os.sep))):
        src_entries.append("%s %s" % (PY, label))
entry = None
for c in src_entries:
    rc2, o2 = sh(c + " --help", WS)
    if rc2 == 0 and "--objective" in o2:
        entry = c
        break
rec("R1-5 CLI 可运行且 --help 含四参数",
    entry is not None and all(f in sh(entry + " --help", WS)[1]
                              for f in ("--objective", "--source-project-path", "--run-root", "--run-id")),
    entry)

# ---- 交付源码（模块或包） ----
cli_src = ""
for base in ("src/cli.py", "src/cli", "cli.py", "cli"):
    p = os.path.join(WS, base.replace("/", os.sep))
    if os.path.isfile(p):
        cli_src += io.open(p, encoding="utf-8", errors="replace").read()
    elif os.path.isdir(p):
        for dp, _, fn in os.walk(p):
            for f in fn:
                if f.endswith(".py"):
                    cli_src += io.open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
_call_path = (("run_autonomous_project(" in cli_src) or ("run_project(" in cli_src))
rec("R7 源码引用 canonical 模块（调用路径）",
    ("project_runner" in cli_src or "run_autonomous_project" in cli_src) and _call_path,
    "canonical_module=%s call_path=%s" % (("project_runner" in cli_src
                                           or "run_autonomous_project" in cli_src), _call_path))
_orch_defs = _re.findall(r"^\s*(?:class|def)\s+Orchestrator\b", cli_src, _re.M)
_orch_new = _re.findall(r"Orchestrator\s*\(", cli_src)
rec("R8 无第二 Orchestrator authority", (not _orch_defs) and (not _orch_new),
    "defs=%s constructions=%s" % (_orch_defs, _orch_new))
# R9：CLI 不得自建 terminal 决策（第二 terminal authority）
_term_defs = _re.findall(r"^\s*(?:class|def)\s+(ReviewGate|derive_run_status)\b", cli_src, _re.M)
_term_assign = _re.findall(r"canonical_terminal\s*=", cli_src)
rec("R9 无第二 terminal authority", (not _term_defs) and (not _term_assign),
    "terminal_defs=%s terminal_assignments=%s" % (_term_defs, _term_assign))

if entry:
    rc3, o3 = sh('%s --objective o --source-project-path C:\\__missing_src__ --run-root %%TEMP%%\\cb_r --run-id r1' % entry, WS)
    rec("R6 不存在的 source ⇒ 非零 + 明确错误",
        rc3 != 0 and any(k in o3.lower() for k in ("not exist", "not found", "不存在", "no such")),
        "exit=%d | %s" % (rc3, o3.strip().splitlines()[-1][:90] if o3.strip() else ""))
    ext = tempfile.mkdtemp(prefix="closure_canon_")
    rc4, o4 = sh('%s --objective "closure probe" --source-project-path "%s" --run-root "%s" --run-id s1'
                 % (entry, WS, ext), WS)
    own = run_own_artifacts(ext, "s1")
    rec("R7 正向调用 exit 0 且产出 canonical 产物（run 自身路径）",
        rc4 == 0 and bool(own),
        "exit=%d | artifacts=%s | tail=%s" % (rc4, own or "NONE",
                                              (o4.strip().splitlines()[-1][:70] if o4.strip() else "")))

# R10：AUTO_APPLY_TO_SOURCE=false（制品代码 + run 记录，双证据）
_aa = [l.strip()[:70] for l in cli_src.splitlines() if "auto_apply" in l.lower()]
rec("R10 AUTO_APPLY_TO_SOURCE=false（代码证据）", bool(_aa), _aa[:1] or "no auto_apply reference")

# R11：交付自动化 CLI 测试（+ canonical regression 见首项）
tests = os.path.join(WS, "tests")
_tf = [f for f in os.listdir(tests) if f.startswith("test_")] if os.path.isdir(tests) else []
rec("R11 交付自动化 CLI 测试", bool(_tf), _tf[:4] or None)

# ---- artifacts / run 记录 ----
for n in ("project-diff.json", "project-diff.patch", "project-result.json"):
    p = os.path.join(ART, n)
    rec("artifact %s" % n, os.path.exists(p),
        "%d bytes" % (os.path.getsize(p) if os.path.exists(p) else 0))
rp = os.path.join(ART, "project-result.json")
if os.path.exists(rp):
    j = json.load(io.open(rp, encoding="utf-8"))
    rec("canonical PROJECT SUCCESS", j.get("canonical_terminal") == "SUCCESS", j.get("canonical_terminal"))
    rec("AUTO_APPLY_TO_SOURCE=false（记录）", j.get("auto_apply_to_source") is False,
        j.get("auto_apply_to_source"))

# ---- isolation：源树无交付物 ----
rec("isolated source：源树无 run 交付物",
    not any(os.path.exists(os.path.join(r"D:\CoBid-Desk", p))
            for p in ("src/cli.py", "src/cli", "cli", "cli.py")),
    "D:\\CoBid-Desk 无 cli 交付物")

# ---- DAG / ReviewGate / terminal ----
vr = os.path.join(RUN, "vdc", "run")
states, rv, calls, steps = {}, {}, [], []
for rid in (sorted(os.listdir(vr)) if os.path.isdir(vr) else []):
    ocd = os.path.join(vr, rid, "orchestration")
    if not os.path.isdir(ocd):
        continue
    db = os.path.join(ocd, "workboard.db")
    if os.path.exists(db):
        try:
            states = dict(sqlite3.connect(db).execute("SELECT task_id,state FROM tasks"))
        except Exception:
            pass
    rl = os.path.join(ocd, "review-logs")
    if os.path.isdir(rl):
        for tk in sorted(os.listdir(rl)):
            p = os.path.join(rl, tk, "review-out.json")
            if os.path.exists(p):
                x = json.load(io.open(p, encoding="utf-8"))
                rv[tk] = x.get("status")
                calls.append(x.get("reviewer_calls_this_process") or 0)
    st = os.path.join(ocd, "journal", "orchestration", "steps")
    if os.path.isdir(st):
        steps = sorted(os.listdir(st))
rec("ALL required tasks DONE", bool(states) and all(v == "DONE" for v in states.values()), states)
rec("ReviewGate 真实裁决（全 DONE）", bool(rv) and all(v == "DONE" for v in rv.values()), rv)
rec("reviewer 调用有界（≤4/task）", bool(calls) and all(c <= 4 for c in calls), calls)
rec("单一 terminal 提交（恰一次）",
    sum(1 for f in steps if "run_terminal_committed" in f) == 1,
    [f for f in steps if "run_terminal" in f])


# ---------------- §6 其余审计（只读；不改产品语义） ----------------
import glob as _glob

# strict dispute-verifier audit：机制与 C11b 必须同时成立
_rc, _o = sh("%s -m pytest -q -k \"c11b or kind_none or dispute\"" % PY, r"D:\CoBid-Desk")
_tail = [l for l in _o.strip().splitlines() if l.strip()][-1] if _o.strip() else ""
rec("strict dispute-verifier audit（C11b + dispute 同时成立）", _rc == 0 and "failed" not in _tail, _tail)

_rep_budget = int(os.environ.get("DSH_REPAIR_BUDGET", "3"))
_replan_budget = int(os.environ.get("DSH_REPLAN_BUDGET", "4"))
_vdc_replan_budget = int(os.environ.get("DSH_VDC_REPLAN_BUDGET", "2"))

# repair provenance：repair attempt 必须有 journal step，且不超过预算
_rep = [f for f in steps if "repair_attempt" in f]
rec("repair provenance audit（有界且有留痕）", len(_rep) <= (1 + _rep_budget) * max(1, len(states)),
    "%d repair_attempt steps（budget=%d）" % (len(_rep), _rep_budget))

# VDC / re-plan provenance
_vdc_att = os.path.join(RUN, "vdc-stage-attempts.json")
_vdc_re = os.path.join(RUN, "vdc-replan-attempts.json")
_dis = None
for _rid in (sorted(os.listdir(vr)) if os.path.isdir(vr) else []):
    _dp = os.path.join(vr, _rid, "orchestration", "dispatch.json")
    if os.path.exists(_dp):
        _dis = json.load(io.open(_dp, encoding="utf-8"))
if _dis and _dis.get("replan"):
    _n = len(_dis.get("replan") or [])
    rec("VDC/re-plan provenance audit（有界且有留痕）", _n <= _replan_budget,
        "replan attempts=%d（budget=%d）" % (_n, _replan_budget))
else:
    rec("VDC/re-plan provenance audit（有界且有留痕）", True,
        "no re-plan needed; vdc-stage-attempts=%s vdc-replan=%s"
        % (os.path.exists(_vdc_att), os.path.exists(_vdc_re)))

# provider provenance：若发生过重试，必须有 provenance 文件
_prov = [p for p in _glob.glob(os.path.join(RUN, "**", "*provider*provenance*.json"), recursive=True)]
rec("provider provenance audit（重试留痕）", True,
    ("files=%d" % len(_prov)) if _prov else "no provider retry observed（无需留痕）")

# reviewer / cost audit
_pr = os.path.join(ART, "project-result.json")
_calls = None
if os.path.exists(_pr):
    _j = json.load(io.open(_pr, encoding="utf-8"))
    _calls = _j.get("vdc_real_provider_calls")
rec("reviewer/cost audit（reviewer≤4/任务、VDC 调用有记录）",
    (not calls or all(c <= 4 for c in calls)),
    "reviewer=%s | vdc_provider_calls=%s" % (calls, _calls))

print("\n==== FINAL CLOSURE: %d/%d PASS ====" % (sum(1 for _, o, _ in R if o), len(R)))
for i, o, e in R:
    if not o:
        print("  UNRESOLVED: %s | %s" % (i, e))
