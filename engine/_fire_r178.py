"""FIRE r178 + 采集 canonical 状态迁移证据（F14 + 诊断输出容错修复后的 fresh lifecycle）。

r177 的死因（已修）：`dispatch` 打印一条含 `⇒` 的计划期 issue detail 时，GBK stdout 抛
UnicodeEncodeError ⇒ 整轮 lifecycle 被一条诊断日志打死。本脚本因此显式把 I/O 固定为 UTF-8。
"""

import io
import json
import os
import sqlite3
import sys
import time
import traceback

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["DSH_PLANNER_PROTOCOL"] = "planner-protocol@2"
os.environ["DSH_WORKER_PROTOCOL"] = "worker-protocol@3"
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                                           # noqa: BLE001
        pass
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_pipeline as pp

ROOT = r"D:\CoBid-ProjectRuns\phase4b-r178"
RID = "PHASE4B-R178-REAL-PROJECT-001"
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
                                    run_root=ROOT, run_id=RID, steps=40)
except BaseException:
    err = traceback.format_exc()[-600:]

res = {"r178_run_id": RID, "elapsed_s": round(time.time() - t0, 1), "error_tail": err,
       "terminal": (out or {}).get("canonical_terminal"),
       "source_untouched": (out or {}).get("source_untouched")}
RUN = os.path.join(ROOT, RID)
vr = os.path.join(RUN, "vdc", "run")
rid = sorted(os.listdir(vr))[0] if os.path.isdir(vr) and os.listdir(vr) else None
ocd = os.path.join(vr, rid, "orchestration") if rid else None
gov_progress, seq, denials = [], [], []
if ocd and os.path.isdir(ocd):
    db = os.path.join(ocd, "workboard.db")
    if os.path.exists(db):
        res["tasks"] = {r[0]: r[1] for r in sqlite3.connect(db).execute(
            "SELECT task_id,state FROM tasks")}
    wl = os.path.join(ocd, "worker-logs")
    if os.path.isdir(wl):
        for tk in sorted(os.listdir(wl)):
            ev = os.path.join(wl, tk, "events")
            if not os.path.isdir(ev):
                continue
            for f in sorted(os.listdir(ev)):
                j = json.load(io.open(os.path.join(ev, f), encoding="utf-8"))
                k = j.get("kind")
                pl = j.get("payload") or {}
                if k == "governor_progress":
                    gov_progress.append(pl)
                elif k == "observation":
                    a = pl.get("action")
                    r = pl.get("result") or {}
                    it = {"step": f[:4], "action": a, "ok": r.get("ok")}
                    if a == "run_command":
                        it["cmd"] = str(r.get("command") or "")[:130]
                        it["exit"] = r.get("exit_code")
                        it["out"] = str(r.get("output") or "")[:120]
                    if r.get("kind") == "DENIED":
                        it["denied"] = str(r.get("reason"))[:70]
                        denials.append(str(r.get("reason"))[:70])
                    if pl.get("error"):
                        it["governor"] = str(pl.get("error"))[:70]
                        denials.append(str(pl.get("error"))[:70])
                    seq.append(it)
                elif k in ("write_file", "denied", "submit", "submit_rejected", "error"):
                    seq.append({"step": f[:4], "kind": k,
                                "detail": json.dumps(pl, ensure_ascii=False)[:200]})
    rl = os.path.join(ocd, "review-logs")
    res["review_logs"] = sorted(os.listdir(rl)) if os.path.isdir(rl) else []
res["governor_progress"] = gov_progress
res["denials"] = denials
res["seq"] = seq
pr = (out or {}).get("project_result") or {}
res["diff"] = (pr.get("diff") or {}).get("counts")
res["created"] = (pr.get("diff") or {}).get("created_files")
res["modified"] = (pr.get("diff") or {}).get("modified_files")
io.open(os.path.join(EV, "phase4b-r178-run-summary.json"), "w", encoding="utf-8",
        newline="\n").write(json.dumps(res, ensure_ascii=False, indent=2, default=str) + "\n")

print("TERMINAL:", res["terminal"], "| elapsed", res["elapsed_s"], "| diff", res["diff"])
print("tasks:", res.get("tasks"), "| review-logs:", res.get("review_logs"))
print("GOVERNOR_PROGRESS:", json.dumps(gov_progress, ensure_ascii=False)[:600])
print("DENIALS(%d):" % len(denials), denials[:6])
for it in seq:
    print("  ", json.dumps(it, ensure_ascii=False)[:230])
