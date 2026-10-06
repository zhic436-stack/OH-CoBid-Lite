"""repair 生命周期从"跨进程 board 改写"迁入 **orchestrator 内部 attempt**（R56 真因）。

R56 canonical traceback：repair 在 pipeline 层把 BLOCKED→READY 后，下一次 `pr_fn` 调用
在 `orchestrator._admit` 触发 `BoardDispatchDrift`（board 与 dispatch 不一致）⇒ run 中止。
根因：**repair 不能跨进程私自改写 board**（drift 检查是 Phase 3A 冻结语义，必须保持 fail-closed）。

正确设计：repair 作为 **同一 orchestrator 进程内的 attempt 循环**：
  review 判 BLOCKED ⇒ 记录 attempt + 注入 ReviewGate 可行动反馈（board payload 数据字段）
  ⇒ 用既有 release API 释放 lease（BLOCKED→READY，实测合法）⇒ 同一 pass 循环继续 ⇒ 重新执行 → 重新裁决。
不重新 admission ⇒ 永不触发 drift；`BoardDispatchDrift` 对**未记录**的不一致仍然 fail-closed。

同时把 pipeline 层的跨进程 repair 循环默认关闭（budget=0），避免两条 repair 路径并存。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))

# ---------- 1) orchestrator：内置 attempt 循环 ----------
G = os.path.join(BASE, "orchestrator.py")
s = io.open(G, encoding="utf-8").read()

METHODS = '''
    # ---------------- Phase 4B：orchestrator 内置 repair attempt ----------------

    def _review_feedback(self, sid, limit=1200):
        """读取 canonical review-out / review_result，产出可行动反馈（只读，不改写裁决）。"""
        try:
            p = self.paths.review_out(sid)
        except Exception:                                       # noqa: BLE001
            return None
        if not os.path.exists(p):
            return None
        try:
            with io.open(p, encoding="utf-8") as f:
                j = json.load(f)
        except Exception:                                       # noqa: BLE001
            return None
        parts = []
        ids = [str(x.get("id") if isinstance(x, dict) else x)
               for x in (j.get("unresolved_blocking") or [])]
        try:
            with io.open(os.path.join(os.path.dirname(p), "review_result.json"),
                         encoding="utf-8") as f2:
                rr = json.load(f2)
        except Exception:                                       # noqa: BLE001
            rr = {}
        txt = []
        for src in ("ledger", "repair_tickets"):
            for it in (rr.get(src) or []):
                t = json.dumps(it, ensure_ascii=False)
                if (not ids) or any(i and i in t for i in ids):
                    txt.append(t[:220])
        if txt:
            parts.append("OBJECTIONS: " + " || ".join(txt[:4]))
        for b in (j.get("unresolved_blocking") or []):
            parts.append("BLOCKING: %s" % (b if not isinstance(b, dict) else b.get("detail")))
        for e in (j.get("evidence_results") or []):
            if isinstance(e, dict) and e.get("executed") and e.get("exit_code") not in (0, None):
                parts.append("EVIDENCE_FAILED(%s): %s" % (e.get("exit_code"),
                                                          str(e.get("evidence"))[:160]))
        return ("【上一次 ReviewGate 裁决为 BLOCKED，actionable feedback】\\n"
                + "\\n".join(parts))[:limit] if parts else None

    def _repair_after_blocked(self, sid):
        """review 判 BLOCKED 后、预算内 ⇒ 记录 attempt + 注入反馈 + 复位（同进程，不 re-admit）。"""
        budget = int(os.environ.get("DSH_REPAIR_BUDGET", "2"))
        used = getattr(self, "_repair_used", None)
        if used is None:
            used = self._repair_used = {}
        n = int(used.get(sid, 0))
        if n >= budget:
            return False
        row = self.board.get(sid) or {}
        payload = json.loads(row.get("payload") or "{}")
        fb = self._review_feedback(sid)
        payload["repair_attempt"] = n + 1
        hist = list(payload.get("repair_feedback_history") or [])
        hist.append({"attempt": n + 1, "feedback": fb})
        payload["repair_feedback_history"] = hist
        payload["repair_feedback"] = fb
        wrote = None
        try:
            import sqlite3
            con = sqlite3.connect(self.paths.db)
            con.execute("UPDATE tasks SET payload=? WHERE task_id=?",
                        (json.dumps(payload, ensure_ascii=False), sid))
            con.commit()
            con.close()
            wrote = True
        except Exception as e:                                  # noqa: BLE001
            wrote = "ERROR: %s" % str(e)[:100]
        rel = None
        owner = row.get("owner")
        if owner:
            try:
                rel = self.board.release(sid, owner, reason="PHASE4B_REPAIR")
            except Exception as e:                              # noqa: BLE001
                rel = "ERROR: %s" % str(e)[:100]
        used[sid] = n + 1
        state_after = (self.board.get(sid) or {}).get("state")
        self._j("repair_attempt-" + sid, {},
                {"attempt": n + 1, "payload_written": wrote, "release": rel,
                 "feedback_chars": len(fb or ""), "state_after": state_after})
        return state_after == wb_mod.READY
'''

if "_repair_after_blocked" not in s:
    i = s.find("    def _release_after_blocked(self, task_id, payload):")
    assert i > 0, "anchor _release_after_blocked"
    s = s[:i] + METHODS.lstrip("\n") + "\n" + s[i:]

old = """                _after_review = self.board.get(sid) or {}
                if _after_review.get("state") == wb_mod.BLOCKED:
                    self._release_after_blocked(sid, payload)
"""
assert s.count(old) == 1, "post-review anchor"
new = """                _after_review = self.board.get(sid) or {}
                if _after_review.get("state") == wb_mod.BLOCKED:
                    self._release_after_blocked(sid, payload)
                    # 同进程 repair attempt：记录 + 注入反馈 + 复位（不重新 admission ⇒ 不触发 drift）
                    self._repair_after_blocked(sid)
"""
s = s.replace(old, new, 1)

if "\nimport io\n" not in s.split("def ")[0]:
    i = s.index("import json")
    j = s.index("\n", i) + 1
    s = s[:j] + "import io\n" + s[j:]

ast.parse(s)
io.open(G, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", G], capture_output=True, text=True)
print("[patch] orchestrator in-process repair attempt; rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

# ---------- 2) pipeline：默认关闭跨进程 repair（避免 drift 与双路径） ----------
P = os.path.join(BASE, "project_pipeline.py")
sp = io.open(P, encoding="utf-8").read()
old_b = '_budget = int(os.environ.get("DSH_REPAIR_BUDGET", str(PHASE4B_REPAIR_BUDGET)))'
assert sp.count(old_b) == 1, "pipeline budget anchor"
sp = sp.replace(old_b, '_budget = int(os.environ.get("DSH_PIPELINE_REPAIR_BUDGET", "0"))', 1)
ast.parse(sp)
io.open(P, "w", encoding="utf-8", newline="\n").write(sp)
print("[patch] pipeline cross-process repair disabled (budget=0)")


def run(a):
    x = subprocess.run([sys.executable, "-m", "pytest"] + a, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    o = (x.stdout or "") + (x.stderr or "")
    ts = [l for l in o.strip().splitlines() if l.strip()]
    return x.returncode, (ts[-1] if ts else ""), o


rc, sm, o = run(["-q", "--tb=line"])
print("FULL REGRESSION rc=%d %s" % (rc, sm))
if rc:
    print("\n".join(l for l in o.splitlines() if l.startswith(("FAILED", "ERROR")))[:700])
