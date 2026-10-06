"""通用 fire 脚本：python _fire_run.py <N>

用法：`python _fire_run.py 179` ⇒ ROOT=D:\\CoBid-ProjectRuns\\phase4b-r179,
RID=PHASE4B-R179-REAL-PROJECT-001（与 _chain_run.ps1 -N 179 / _closure final 的声明一致）。

它只做一件事：以**声明的预算**调用 canonical 组合根 `project_pipeline.run_autonomous_project`
（四参数 + steps=40），然后把状态迁移证据（workboard / journal / worker events / diff）写成
`<ROOT>\\evidence\\phase4b-r<N>-run-summary.json`。
I/O 固定为 UTF-8：r177 曾因为继承 GBK stdout、而一条计划期 issue detail 含 `⇒`（U+21D2）被
UnicodeEncodeError 打死（pipeline-finalization.json = EXCEPTION_PATH）。产品侧已加
`errors="replace"` 守卫，这里再显式固定编码。
"""

import io
import json
import os
import sqlite3
import sys
import time
import traceback

N = sys.argv[1] if len(sys.argv) > 1 else "179"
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

ROOT = r"D:\CoBid-ProjectRuns\phase4b-r%s" % N
RID = "PHASE4B-R%s-REAL-PROJECT-001" % N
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

res = {"run_id": RID, "elapsed_s": round(time.time() - t0, 1), "error_tail": err,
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
    for tk in (res.get("review_logs") or []):
        rp = os.path.join(rl, tk, "review-out.json")
        if os.path.exists(rp):
            x = json.load(io.open(rp, encoding="utf-8"))
            res.setdefault("reviews", {})[tk] = {
                "status": x.get("status"), "pre_accept_ok": x.get("pre_accept_ok"),
                "evidence": [(e.get("passed"), e.get("exit_code")) for e in (x.get("evidence_results") or [])]}
res["governor_progress"] = gov_progress
res["denials"] = denials
res["seq"] = seq
pr = (out or {}).get("project_result") or {}
res["diff"] = (pr.get("diff") or {}).get("counts")
res["created"] = (pr.get("diff") or {}).get("created_files")
res["modified"] = (pr.get("diff") or {}).get("modified_files")
io.open(os.path.join(EV, "phase4b-r%s-run-summary.json" % N), "w", encoding="utf-8",
        newline="\n").write(json.dumps(res, ensure_ascii=False, indent=2, default=str) + "\n")

print("TERMINAL:", res["terminal"], "| elapsed", res["elapsed_s"], "| diff", res["diff"])
print("tasks:", res.get("tasks"), "| reviews:", json.dumps(res.get("reviews"), ensure_ascii=False))
print("GOVERNOR_PROGRESS:", json.dumps(gov_progress, ensure_ascii=False)[:600])
print("DENIALS(%d):" % len(denials), denials[:6])
for it in seq:
    print("  ", json.dumps(it, ensure_ascii=False)[:230])
