"""微补丁：@3 分帧内容逐字节保留（不剥尾部换行）+ 自检 + 全回归 + FIRE R18。"""

import io
import json
import os
import sqlite3
import subprocess
import sys
import time
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()

old = """    if body.endswith(chr(13) + chr(10)):
        body = body[:-2]
    elif body.endswith(chr(10)):
        body = body[:-1]
"""
if old in s:
    s = s.replace(old, "", 1)
    import ast
    ast.parse(s)
    io.open(W, "w", encoding="utf-8", newline="\n").write(s)
    print("[patch] frame content is now byte-exact (no trailing strip)")
else:
    print("[patch] already byte-exact")

r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("py_compile rc=%d %s" % (r.returncode, r.stderr[-200:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

NL = chr(10)
body = "import sys" + NL + NL + "def main():" + NL + '    """doc"""' + NL + "    print(1)" + NL
raw = (wr.FRAME_ACTION + NL + '{"action":"write_file","path":"cli.py"}' + NL
       + wr.FRAME_CONTENT + NL + body + wr.FRAME_END)
got = wr.parse_worker_action(raw)
assert isinstance(got, dict) and got.get("content") == body, repr(got)
print("[check] framed write_file byte-exact (%d chars)" % len(body))
assert wr.parse_worker_action(raw + raw) is None
assert wr.parse_worker_action(
    wr.FRAME_ACTION + NL + '{"action":"write_file","path":"a","content":"x"}' + NL
    + wr.FRAME_CONTENT + NL + "y" + wr.FRAME_END) is None
assert wr.parse_worker_action('{"action":"list_dir","path":"."}') == {"action": "list_dir", "path": "."}
assert wr.parse_worker_action("我认为应该先读 project_runner.py") is None
assert wr.sys_worker(wr.WORKER_PROTOCOL_V1) == wr.SYS_WORKER_V1
assert wr.sys_worker(wr.WORKER_PROTOCOL_V2) == wr.SYS_WORKER_V2
assert wr.FRAME_ACTION in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
print("[check] ambiguity fail-closed; v1/v2 unchanged; v3 advertises framing")


def run(a):
    x = subprocess.run([sys.executable, "-m", "pytest"] + a, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    o = (x.stdout or "") + (x.stderr or "")
    ts = [l for l in o.strip().splitlines() if l.strip()]
    return x.returncode, (ts[-1] if ts else ""), o


rc, sm, o = run(["-q", "--tb=line"])
print("FULL REGRESSION rc=%d %s" % (rc, sm))
if rc:
    print("\n".join(l for l in o.splitlines() if l.startswith(("FAILED", "ERROR")))[:500])
    sys.exit(1)

os.environ["DSH_PLANNER_PROTOCOL"] = "planner-protocol@2"
os.environ["DSH_WORKER_PROTOCOL"] = "worker-protocol@3"
import project_pipeline as pp

ROOT = r"D:\CoBid-ProjectRuns\phase4b-r18"
RID = "PHASE4B-R18-REAL-PROJECT-001"
EV = os.path.join(ROOT, "evidence")
os.makedirs(EV, exist_ok=True)
OBJ = ("在隔离的 CoBid-Desk workspace 中，为 Project Runner 实现正式 CLI："
       "支持 --objective / --source-project-path / --run-root / --run-id；--help 返回 0；"
       "source 不存在时非零退出并给出明确错误；复用已有 ProjectRunner 与 canonical composition；"
       "AUTO_APPLY_TO_SOURCE=false；增加自动化测试；不得复制 Orchestrator/ReviewGate/terminal "
       "authority；不得破坏现有 regression。")
t0 = time.time()
out = None
err = None
try:
    out = pp.run_autonomous_project(objective=OBJ, source_project_path=r"D:\CoBid-Desk",
                                    run_root=ROOT, run_id=RID, steps=12)
except BaseException:
    err = traceback.format_exc()[-900:]

res = {"r18_run_id": RID, "elapsed_s": round(time.time() - t0, 1), "error_tail": err,
       "worker_protocol_requested": "worker-protocol@3",
       "terminal": (out or {}).get("canonical_terminal"),
       "source_untouched": (out or {}).get("source_untouched")}
RUN = os.path.join(ROOT, RID)
vr = os.path.join(RUN, "vdc", "run")
rid = sorted(os.listdir(vr))[0] if os.path.isdir(vr) and os.listdir(vr) else None
ocd = os.path.join(vr, rid, "orchestration") if rid else None
if ocd and os.path.isdir(ocd):
    db = os.path.join(ocd, "workboard.db")
    if os.path.exists(db):
        res["tasks"] = {r0[0]: r0[1] for r0 in sqlite3.connect(db).execute(
            "SELECT task_id,state FROM tasks")}
    wl = os.path.join(ocd, "worker-logs")
    if os.path.isdir(wl):
        for tk in sorted(os.listdir(wl)):
            ev = os.path.join(wl, tk, "events")
            if os.path.isdir(ev):
                acts = []
                for f in sorted(os.listdir(ev)):
                    j = json.load(io.open(os.path.join(ev, f), encoding="utf-8"))
                    k = j.get("kind")
                    pl = j.get("payload") or {}
                    if k == "worker_protocol":
                        res["governor"] = pl
                    if k == "observation":
                        acts.append(pl.get("action") or str(pl.get("error"))[:44])
                    else:
                        acts.append(k)
                        if k == "error":
                            res.setdefault("errors", []).append(pl.get("detail"))
                res.setdefault("worker", {})[tk] = acts
    rl = os.path.join(ocd, "review-logs")
    res["review_logs"] = sorted(os.listdir(rl)) if os.path.isdir(rl) else []
pr = (out or {}).get("project_result") or {}
res["diff"] = (pr.get("diff") or {}).get("counts")
res["created"] = (pr.get("diff") or {}).get("created_files")
res["modified"] = (pr.get("diff") or {}).get("modified_files")
io.open(os.path.join(EV, "phase4b-r18-run-summary.json"), "w", encoding="utf-8",
        newline="\n").write(json.dumps(res, ensure_ascii=False, indent=2, default=str) + "\n")
print("R18:", json.dumps(res, ensure_ascii=False, default=str)[:2600])
