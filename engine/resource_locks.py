"""resource_locks：资源占用权的**唯一权威**（P1-B）。

与 workboard 的关系：**两个概念，一个权威**。
  - workboard.claim(task)  == "这个任务归谁负责"
  - resource_locks.acquire(res) == "谁现在有改这些资源的权利"
共用同一个 sqlite 文件，但语义完全分开：可以"claim 成功、但拿不到资源"。

规则（用户 2026-09-23 拍死）：
  1. 同一个资源同一时刻只能一个 owner；
  2. 多资源先**规范化 + 排序**，再在**一个事务里全取或全失败**；
  3. 禁止"拿到 A、拿不到 B、但 A 还占着"的半成功；
  4. lease 过期可被接管；
  5. **owner 只能释放自己的锁**。

第 2 条的排序同时消灭了死锁：所有竞争者按同一顺序取锁，且没有"拿着 A 等 B"的中间态。

零新增第三方依赖。
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import workboard as wb_mod

SCHEMA = wb_mod.SCHEMA


def normalize_key(key, root=None):
    """把资源 key 规范化。看起来像路径的按路径处理，否则当成不透明的逻辑资源。"""
    k = str(key).strip()
    if not k:
        raise ValueError("空的资源 key")
    # 给了 root 就一律按路径规范化 —— 否则 "port_util.py" 会被当成不透明逻辑 key，
    # 而 workspace 侧把它规范化成绝对路径，两边永远匹配不上（拿着锁却判 LOCK_NOT_HELD）。
    looks_like_path = bool(root) or ("/" in k) or ("\\" in k) or (":" in k) or k.startswith(".")
    if looks_like_path:
        p = os.path.normpath(k if os.path.isabs(k) else os.path.join(root or os.getcwd(), k))
        p = os.path.normcase(p).replace("\\", "/")
        return p
    return k


def normalize_keys(keys, root=None):
    """去重 + 排序。排序是防死锁的关键：所有竞争者用同一个顺序。"""
    return sorted({normalize_key(k, root=root) for k in keys})


class ResourceLocks:
    def __init__(self, db_path, lease_seconds=300.0, timeout=15.0, root=None, clock=time.time):
        self.db_path = db_path
        self.lease_seconds = float(lease_seconds)
        self.timeout = timeout
        self.root = root
        self.clock = clock
        self.con = wb_mod.connect(db_path, timeout=timeout)

    def acquire(self, owner, keys, lease_seconds=None):
        now = self.clock()
        lease = now + (self.lease_seconds if lease_seconds is None else float(lease_seconds))
        norm = normalize_keys(keys, root=self.root)
        if not norm:
            # ★ 2-1A D2：空资源集合 = 没有需要互斥的资源 ⇒ 资源门**成功通过**。
            #   `empty resource set != lock acquisition failure`：不创建任何 lock row，
            #   也**不制造** __dummy_resource__ / global_lock 之类假资源。
            return {"ok": True, "reason": "NO_RESOURCES_REQUIRED", "owner": owner,
                    "keys": [], "lease_expires_at": None}
        cur = self.con.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            # 预检：任何一把被别人【未过期】持有 -> 整个事务放弃（all-or-nothing）
            marks = ",".join("?" * len(norm))
            rows = cur.execute("SELECT key, owner, lease_expires_at FROM locks WHERE key IN ("
                               + marks + ")", tuple(norm)).fetchall()
            blocked = [dict(r) for r in rows
                       if r["owner"] != owner and float(r["lease_expires_at"]) >= now]
            if blocked:
                cur.execute("ROLLBACK")
                return {"ok": False, "reason": "RESOURCE_BUSY", "blocked_by": blocked,
                        "keys": norm}
            taken = []
            for k in norm:
                upd = cur.execute(
                    "INSERT INTO locks(key,owner,lease_expires_at,acquired_at) VALUES(?,?,?,?)"
                    " ON CONFLICT(key) DO UPDATE SET owner=excluded.owner,"
                    " lease_expires_at=excluded.lease_expires_at, acquired_at=excluded.acquired_at"
                    " WHERE locks.owner=excluded.owner OR locks.lease_expires_at < ?",
                    (k, owner, lease, now, now))
                if upd.rowcount != 1:
                    cur.execute("ROLLBACK")
                    return {"ok": False, "reason": "LOST_RACE", "key": k}
                taken.append(k)
            cur.execute("COMMIT")
            return {"ok": True, "reason": "ACQUIRED", "owner": owner, "keys": taken,
                    "lease_expires_at": lease}
        except Exception:
            try:
                cur.execute("ROLLBACK")
            except Exception:
                pass
            raise

    def release(self, owner, keys):
        norm = normalize_keys(keys, root=self.root)
        if not norm:
            # ★ 2-1A D2：与 acquire([]) 对称的 coherent no-op（不得出现
            #   "acquire 成功 → release([]) 反报错" 的半修状态）。
            return {"ok": True, "reason": "NO_RESOURCES_REQUIRED", "released": [],
                    "skipped": []}
        cur = self.con.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            released, not_mine = [], []
            for k in norm:
                row = cur.execute("SELECT owner FROM locks WHERE key=?", (k,)).fetchone()
                if row is None:
                    not_mine.append({"key": k, "reason": "NOT_HELD"})
                    continue
                if row["owner"] != owner:
                    # ★ 绝不释放别人的锁
                    not_mine.append({"key": k, "reason": "NOT_OWNER", "owner": row["owner"]})
                    continue
                cur.execute("DELETE FROM locks WHERE key=? AND owner=?", (k, owner))
                released.append(k)
            cur.execute("COMMIT")
            return {"ok": bool(released), "reason": "RELEASED" if released else "NOTHING_RELEASED",
                    "released": released, "skipped": not_mine}
        except Exception:
            try:
                cur.execute("ROLLBACK")
            except Exception:
                pass
            raise

    def renew(self, owner, keys, lease_seconds=None):
        now = self.clock()
        lease = now + (self.lease_seconds if lease_seconds is None else float(lease_seconds))
        norm = normalize_keys(keys, root=self.root)
        if not norm:
            # ★ 2-1A D2：与 acquire/release 一致的空集合语义（没有可续的租约，但不算失败）。
            return {"ok": True, "reason": "NO_RESOURCES_REQUIRED", "renewed": 0, "expected": 0}
        n = 0
        for k in norm:
            n += self.con.execute("UPDATE locks SET lease_expires_at=? WHERE key=? AND owner=?",
                                  (lease, k, owner)).rowcount
        return {"ok": n == len(norm), "renewed": n, "expected": len(norm)}

    def holders(self, keys=None):
        if keys is None:
            rows = self.con.execute("SELECT * FROM locks ORDER BY key").fetchall()
        else:
            norm = normalize_keys(keys, root=self.root)
            marks = ",".join("?" * len(norm))
            rows = self.con.execute("SELECT * FROM locks WHERE key IN (" + marks + ")",
                                    tuple(norm)).fetchall()
        return [dict(r) for r in rows]

    def expired(self):
        now = self.clock()
        rows = self.con.execute("SELECT * FROM locks WHERE lease_expires_at < ? ORDER BY key",
                                (now,)).fetchall()
        return [dict(r) for r in rows]

    def reap_expired(self):
        now = self.clock()
        cur = self.con.execute("DELETE FROM locks WHERE lease_expires_at < ?", (now,))
        return cur.rowcount


def _main(argv=None):
    ap = argparse.ArgumentParser(description="resource_locks：资源占用权（P1-B）")
    ap.add_argument("cmd", choices=["acquire", "release", "holders", "expired", "reap"])
    ap.add_argument("--db", required=True)
    ap.add_argument("--owner", default="")
    ap.add_argument("--keys", default="")
    ap.add_argument("--lease", type=float, default=300.0)
    ap.add_argument("--root", default="")
    ap.add_argument("--barrier", default="")
    args = ap.parse_args(argv)

    if args.barrier:
        end = time.time() + 30
        while not os.path.exists(args.barrier) and time.time() < end:
            time.sleep(0.005)

    rl = ResourceLocks(args.db, lease_seconds=args.lease, root=args.root or None)
    keys = [k for k in args.keys.split(",") if k.strip()]
    if args.cmd == "acquire":
        r = rl.acquire(args.owner, keys)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r["ok"] else 1
    if args.cmd == "release":
        r = rl.release(args.owner, keys)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r["ok"] else 1
    if args.cmd == "holders":
        print(json.dumps(rl.holders(keys or None), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "expired":
        print(json.dumps(rl.expired(), ensure_ascii=False))
        return 0
    if args.cmd == "reap":
        print("reaped " + str(rl.reap_expired()))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(_main())
