"""REPAIR_WITHOUT_REVIEW_FEEDBACK 修复（R52 first false）。

R52 机械事实：T1/T2 DONE，T3 经 **Reviewer 真实裁决** BLOCKED（pre_accept=True, reviewer=1），
repair 发生了 2 次但 Worker **盲修**（同一 payload 重跑）⇒ 两次都得到同一 BLOCKED。

修法（不改写任何 ReviewGate 裁决；append-only attempt feedback）：
  repair 复位前读取该任务的 canonical `review-out.json`，把
  `unresolved_blocking` / 失败的 `evidence_results` / `carried_notes` 抽成有界的
  `repair_feedback` 文本，写入该任务的 **board payload**（数据字段，不是状态机语义），
  使下一次 materialize 出的任务书包含"上次为何被拒"，Worker 才能针对性修复。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "project_pipeline.py")
s = io.open(P, encoding="utf-8").read()

HELPER = '''

# ---- repair attempt feedback：把 ReviewGate 的可行动反馈注入下一次执行 ----

def review_feedback_for(vdc_run_dir, task_id, limit=1200):
    """抽取 canonical review-out.json 的可行动反馈（只读，不改写裁决）。"""
    import io as _io
    p = os.path.join(str(vdc_run_dir), "orchestration", "review-logs",
                     str(task_id), "review-out.json")
    if not os.path.exists(p):
        return None
    try:
        with _io.open(p, encoding="utf-8") as f:
            j = json.load(f)
    except Exception:                                           # noqa: BLE001
        return None
    parts = []
    for b in (j.get("unresolved_blocking") or []):
        if isinstance(b, dict):
            parts.append("BLOCKING: %s | %s" % (b.get("kind"), b.get("detail")))
        else:
            parts.append("BLOCKING: %s" % b)
    for e in (j.get("evidence_results") or []):
        if isinstance(e, dict) and e.get("executed") and e.get("exit_code") not in (0, None):
            parts.append("EVIDENCE_FAILED(%s): %s" % (e.get("exit_code"),
                                                      str(e.get("evidence"))[:160]))
    for n in (j.get("carried_notes") or []):
        parts.append("NOTE: %s" % str(n)[:160])
    if not parts:
        return None
    return ("【上一次 ReviewGate 裁决为 BLOCKED，actionable feedback】\\n"
            + "\\n".join(parts))[:limit]


def inject_repair_feedback(vdc_run_dir, task_id):
    """把反馈写进该任务的 board payload（数据字段；状态机仍只经既有 API）。"""
    import sqlite3
    fb = review_feedback_for(vdc_run_dir, task_id)
    if not fb:
        return None
    db = os.path.join(str(vdc_run_dir), "orchestration", "workboard.db")
    if not os.path.exists(db):
        return None
    try:
        con = sqlite3.connect(db)
        row = con.execute("SELECT payload FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if not row:
            con.close()
            return None
        payload = json.loads(row[0] or "{}")
        n = int(payload.get("repair_attempt") or 0) + 1
        payload["repair_attempt"] = n
        hist = list(payload.get("repair_feedback_history") or [])
        hist.append({"attempt": n, "feedback": fb})
        payload["repair_feedback_history"] = hist
        payload["repair_feedback"] = fb
        con.execute("UPDATE tasks SET payload=? WHERE task_id=?",
                    (json.dumps(payload, ensure_ascii=False), task_id))
        con.commit()
        con.close()
        return {"attempt": n, "feedback_chars": len(fb)}
    except Exception as e:                                      # noqa: BLE001
        return {"error": str(e)[:120]}
'''

if "def inject_repair_feedback" not in s:
    s = s.rstrip("\n") + HELPER

old = """        _tid = row["task_id"]
        _rec = board.get(_tid) or {}"""
assert s.count(old) == 1, "repair head anchor"
new = """        _tid = row["task_id"]
        _fb = inject_repair_feedback(vdc_run_dir, _tid)   # 注入上一次裁决的可行动反馈
        _rec = board.get(_tid) or {}"""
s = s.replace(old, new, 1)

# 让 reset_blocked_tasks_for_repair 的签名接受 vdc_run_dir（已有）
assert "def reset_blocked_tasks_for_repair(vdc_run_dir):" in s, "signature"

# payload 里带上 feedback 供 provenance
old2 = """        reset.append({"task_id": _tid, "release": rel,"""
assert s.count(old2) == 1, "provenance anchor"
s = s.replace(old2, """        reset.append({"task_id": _tid, "feedback": _fb, "release": rel,""", 1)

ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] repair feedback injection; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))


def run(a):
    x = subprocess.run([sys.executable, "-m", "pytest"] + a, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    o = (x.stdout or "") + (x.stderr or "")
    ts = [l for l in o.strip().splitlines() if l.strip()]
    return x.returncode, (ts[-1] if ts else ""), o


rc, sm, o = run(["-q", "--tb=line"])
print("FULL REGRESSION rc=%d %s" % (rc, sm))
if rc:
    print("\n".join(l for l in o.splitlines() if l.startswith(("FAILED", "ERROR")))[:600])
