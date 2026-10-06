"""workboard：任务认领的**唯一权威状态源**（P1-B）。

只做：Task 状态机 + 原子认领 + lease + 过期接管 + 依赖门禁。
不做：不调用模型、不启动 Worker、不碰 P1-A 的分解逻辑、不做历史评分。

设计（借设计自实现）：
  - Cumora：认领 = **一条带 WHERE 守卫的原子 UPDATE，rowCount 是唯一裁判**；
    状态只前进；认领行本身持久化了"谁在负责"。
  - claim 会把 READY 推进到 CLAIMED（用户给的状态机就是 READY -> CLAIMED -> RUNNING ->
    REVIEW -> DONE）；**接管过期租约时停在原状态**，这样"状态只前进"不会被恢复动作破坏。
  - 存储用标准库 sqlite3（Windows 上最省事），写事务一律 BEGIN IMMEDIATE，
    于是"读-判断-写"在同一个排他事务里，配合条件 UPDATE + rowCount 双重保证。
  - **Task Claim 与 Resource Lock 是两个概念，必须分开**：
      claim(task)  == "这个任务归谁负责"
      lock(res)    == "谁现在有改这些资源的权利"
    一个 Agent 可以 claim 了任务却因为资源被别人占着而进不了 RUNNING。

零新增第三方依赖。
"""

import argparse
import json
import os
import sqlite3
import sys
import time

READY = "READY"
BLOCKED = "BLOCKED"
CLAIMED = "CLAIMED"
RUNNING = "RUNNING"
REVIEW = "REVIEW"
DONE = "DONE"

STATES = (READY, BLOCKED, CLAIMED, RUNNING, REVIEW, DONE)

# 状态只允许前进；唯一允许"倒退"的边是 owner 主动 release 回 READY
FORWARD = {
    READY: {CLAIMED, BLOCKED},
    CLAIMED: {RUNNING, BLOCKED},
    RUNNING: {REVIEW, BLOCKED},
    REVIEW: {DONE, BLOCKED},
    BLOCKED: {READY},
    DONE: set(),
}

CLAIMABLE_FROM = (READY, CLAIMED, RUNNING)   # CLAIMED/RUNNING 只有 lease 过期才可接管

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
  task_id          TEXT PRIMARY KEY,
  state            TEXT NOT NULL,
  owner            TEXT,
  lease_expires_at REAL,
  seq              INTEGER NOT NULL DEFAULT 0,
  deps             TEXT NOT NULL DEFAULT '[]',
  payload          TEXT NOT NULL DEFAULT '{}',
  blocked_reason   TEXT,
  takeover_from    TEXT,
  history          TEXT NOT NULL DEFAULT '[]',
  updated_at       REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS locks (
  key              TEXT PRIMARY KEY,
  owner            TEXT NOT NULL,
  lease_expires_at REAL NOT NULL,
  acquired_at      REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_locks_owner ON locks(owner);
"""


class NotDispatchable(Exception):
    """DISPATCH_INVALID / ABORTED 的任务根本不允许进入 workboard。"""


def connect(db_path, timeout=15.0):
    d = os.path.dirname(os.path.abspath(db_path))
    if d:
        os.makedirs(d, exist_ok=True)
    con = sqlite3.connect(db_path, timeout=timeout, isolation_level=None)
    con.row_factory = sqlite3.Row
    # busy_timeout 必须最先设，否则并发建连时 PRAGMA/建表会直接撞 "database is locked"
    con.execute("PRAGMA busy_timeout=" + str(int(timeout * 1000)))
    con.execute("PRAGMA journal_mode=WAL")
    for attempt in range(6):
        try:
            con.executescript(SCHEMA)
            break
        except sqlite3.OperationalError as e:
            if "locked" not in str(e).lower() or attempt == 5:
                raise
            time.sleep(0.15 * (attempt + 1))
    return con


def can_transition(frm, to):
    return to in FORWARD.get(frm, set())


class Workboard:
    def __init__(self, db_path, lease_seconds=300.0, timeout=15.0, clock=time.time):
        self.db_path = db_path
        self.lease_seconds = float(lease_seconds)
        self.timeout = timeout
        self.clock = clock
        self.con = connect(db_path, timeout=timeout)

    # ---------- 装载 ----------
    def load_dispatch(self, dispatch_result):
        """只接受 DISPATCH_READY 的裁决；其余一律拒绝装载。"""
        status = (dispatch_result or {}).get("status")
        if status != "DISPATCH_READY":
            raise NotDispatchable("裁决是 " + str(status) + "，DISPATCH_INVALID 的任务不允许进入 workboard")
        order = dispatch_result.get("topo_order") or []
        seq_of = {tid: i for i, tid in enumerate(order)}
        n = 0
        for t in dispatch_result.get("tasks") or []:
            tid = str(t.get("task_id"))
            self.con.execute("BEGIN IMMEDIATE")
            try:
                self.con.execute(
                    "INSERT OR IGNORE INTO tasks(task_id,state,owner,lease_expires_at,seq,deps,"
                    "payload,history,updated_at) VALUES(?,?,NULL,NULL,?,?,?,'[]',?)",
                    (tid, READY, seq_of.get(tid, 0),
                     json.dumps([str(d) for d in (t.get("dependencies") or [])]),
                     json.dumps(t, ensure_ascii=False), self.clock()))
                self.con.execute("COMMIT")
                n += 1
            except Exception:
                self.con.execute("ROLLBACK")
                raise
        return n

    # ---------- 认领 ----------
    def claim(self, task_id, agent_id, lease_seconds=None):
        now = self.clock()
        lease = now + (self.lease_seconds if lease_seconds is None else float(lease_seconds))
        cur = self.con.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            row = cur.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            if row is None:
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "NOT_FOUND", "task_id": task_id}

            deps = json.loads(row["deps"] or "[]")
            if deps:
                marks = ",".join("?" * len(deps))
                got = cur.execute("SELECT COUNT(*) AS c FROM tasks WHERE task_id IN ("
                                  + marks + ") AND state=?", tuple(deps) + (DONE,)).fetchone()["c"]
                if got != len(deps):
                    cur.execute("ROLLBACK")
                    return {"ok": False, "reason": "DEPS_NOT_DONE", "task_id": task_id,
                            "dependencies": deps}

            expired = (row["lease_expires_at"] is not None
                       and float(row["lease_expires_at"]) < now)
            live_owner = (row["owner"] is not None
                          and row["lease_expires_at"] is not None and not expired)
            # 先判「有人持着未过期租约」——这一条与状态无关，理由必须清楚
            if live_owner:
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "LEASE_HELD", "task_id": task_id,
                        "owner": row["owner"], "state": row["state"],
                        "lease_expires_at": row["lease_expires_at"]}
            if row["state"] not in CLAIMABLE_FROM:
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "NOT_CLAIMABLE", "task_id": task_id,
                        "state": row["state"]}

            # READY -> CLAIMED；接管时【停在原状态】，保证状态只前进
            new_state = CLAIMED if row["state"] == READY else row["state"]
            hist = json.loads(row["history"] or "[]")
            takeover = row["owner"] if (expired and row["owner"]) else None
            hist.append({"at": now, "state": row["state"], "owner": agent_id,
                         "event": "TAKEOVER" if takeover else "CLAIM"})
            # 条件更新：rowCount 是唯一裁判
            upd = cur.execute(
                "UPDATE tasks SET state=?, owner=?, lease_expires_at=?, takeover_from=?,"
                " history=?, updated_at=? WHERE task_id=? AND state IN (?,?,?)"
                " AND (owner IS NULL OR lease_expires_at IS NULL OR lease_expires_at < ?)",
                (new_state, agent_id, lease, takeover, json.dumps(hist, ensure_ascii=False),
                 now, task_id, READY, CLAIMED, RUNNING, now))
            judged = upd.rowcount          # ★ 必须立刻取：COMMIT 复用同一个 cursor 会把它复位成 -1
            if judged != 1:
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "LOST_RACE", "task_id": task_id,
                        "rowcount": judged}
            cur.execute("COMMIT")
            return {"ok": True, "reason": "TAKEOVER" if takeover else "CLAIMED",
                    "task_id": task_id, "agent_id": agent_id, "state": new_state,
                    "lease_expires_at": lease, "takeover_from": takeover,
                    "rowcount": judged}
        except Exception:
            try:
                cur.execute("ROLLBACK")
            except Exception:
                pass
            raise

    # ---------- 状态推进 ----------
    def transition(self, task_id, to_state, agent_id=None, reason=None):
        if to_state not in STATES:
            return {"ok": False, "reason": "UNKNOWN_STATE", "detail": to_state}
        cur = self.con.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            row = cur.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            if row is None:
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "NOT_FOUND", "task_id": task_id}
            # 先判归属：非 owner 得到的是 NOT_OWNER，而不是被"合法性"掩盖
            if agent_id is not None and row["owner"] not in (None, agent_id):
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "NOT_OWNER", "task_id": task_id,
                        "owner": row["owner"]}
            if not can_transition(row["state"], to_state):
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "ILLEGAL_TRANSITION", "task_id": task_id,
                        "from": row["state"], "to": to_state}
            hist = json.loads(row["history"] or "[]")
            hist.append({"at": self.clock(), "state": to_state, "owner": row["owner"],
                         "event": "TRANSITION", "reason": reason or ""})
            cur.execute(
                "UPDATE tasks SET state=?, blocked_reason=?, history=?, updated_at=?"
                " WHERE task_id=? AND state=?",
                (to_state, (reason if to_state == BLOCKED else None),
                 json.dumps(hist, ensure_ascii=False), self.clock(), task_id, row["state"]))
            cur.execute("COMMIT")
            return {"ok": True, "task_id": task_id, "from": row["state"], "to": to_state}
        except Exception:
            try:
                cur.execute("ROLLBACK")
            except Exception:
                pass
            raise

    def release(self, task_id, agent_id, reason=None):
        """owner 主动放弃。这是唯一允许"倒退"到 READY 的显式边。"""
        cur = self.con.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            row = cur.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            if row is None:
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "NOT_FOUND", "task_id": task_id}
            if row["owner"] != agent_id:
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "NOT_OWNER", "task_id": task_id,
                        "owner": row["owner"]}
            if row["state"] not in (CLAIMED, RUNNING, REVIEW, BLOCKED):
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "NOT_RELEASABLE", "state": row["state"]}
            hist = json.loads(row["history"] or "[]")
            hist.append({"at": self.clock(), "state": READY, "owner": None,
                         "event": "RELEASE", "reason": reason or ""})
            upd = cur.execute(
                "UPDATE tasks SET state=?, owner=NULL, lease_expires_at=NULL, takeover_from=NULL,"
                " history=?, updated_at=? WHERE task_id=? AND owner=?",
                (READY, json.dumps(hist, ensure_ascii=False), self.clock(), task_id, agent_id))
            judged = upd.rowcount
            if judged != 1:
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "LOST_RACE", "task_id": task_id,
                        "rowcount": judged}
            cur.execute("COMMIT")
            return {"ok": True, "task_id": task_id, "from": row["state"], "to": READY,
                    "rowcount": judged}
        except Exception:
            try:
                cur.execute("ROLLBACK")
            except Exception:
                pass
            raise

    def renew(self, task_id, agent_id, lease_seconds=None):
        now = self.clock()
        lease = now + (self.lease_seconds if lease_seconds is None else float(lease_seconds))
        cur = self.con.execute(
            "UPDATE tasks SET lease_expires_at=?, updated_at=? WHERE task_id=? AND owner=?",
            (lease, now, task_id, agent_id))
        ok = cur.rowcount == 1
        return {"ok": ok, "reason": "RENEWED" if ok else "NOT_OWNER",
                "lease_expires_at": lease if ok else None}

    # ---------- 查询 ----------
    def get(self, task_id):
        row = self.con.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def all_tasks(self):
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM tasks ORDER BY seq, task_id").fetchall()]

    def expired(self):
        now = self.clock()
        rows = self.con.execute(
            "SELECT task_id, owner, state, lease_expires_at FROM tasks"
            " WHERE owner IS NOT NULL AND lease_expires_at IS NOT NULL AND lease_expires_at < ?"
            " ORDER BY task_id", (now,)).fetchall()
        return [dict(r) for r in rows]

    def summary(self):
        rows = self.con.execute("SELECT state, COUNT(*) AS c FROM tasks GROUP BY state").fetchall()
        return {r["state"]: r["c"] for r in rows}


# ---------- CLI ----------
def _main(argv=None):
    ap = argparse.ArgumentParser(description="workboard：任务认领的唯一权威状态源（P1-B）")
    ap.add_argument("cmd", choices=["init", "load", "claim", "state", "release", "expired",
                                    "move"])
    ap.add_argument("--db", required=True)
    ap.add_argument("--task", default="")
    ap.add_argument("--agent", default="")
    ap.add_argument("--to", default="")
    ap.add_argument("--lease", type=float, default=300.0)
    ap.add_argument("--dispatch", default="", help="P1-A 的 dispatch JSON（load 用）")
    ap.add_argument("--barrier", default="", help="等这个文件出现后再动手（制造真并发）")
    args = ap.parse_args(argv)

    if args.barrier:
        end = time.time() + 30
        while not os.path.exists(args.barrier) and time.time() < end:
            time.sleep(0.005)

    wb = Workboard(args.db, lease_seconds=args.lease)
    if args.cmd == "init":
        print("ok " + args.db)
        return 0
    if args.cmd == "load":
        with open(args.dispatch, "r", encoding="utf-8") as f:
            d = json.load(f)
        try:
            n = wb.load_dispatch(d)
        except NotDispatchable as e:
            print("REJECTED " + str(e))
            return 3
        print("loaded " + str(n))
        return 0
    if args.cmd == "claim":
        r = wb.claim(args.task, args.agent)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r["ok"] else 1
    if args.cmd == "release":
        r = wb.release(args.task, args.agent)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r["ok"] else 1
    if args.cmd == "move":
        r = wb.transition(args.task, args.to, agent_id=args.agent or None)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r["ok"] else 1
    if args.cmd == "expired":
        print(json.dumps(wb.expired(), ensure_ascii=False))
        return 0
    if args.cmd == "state":
        print(json.dumps(wb.all_tasks(), ensure_ascii=False, indent=2))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(_main())
