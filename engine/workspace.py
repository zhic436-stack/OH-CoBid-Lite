"""workspace：受控工作目录（P1-C）。

两重边界，缺一不可：
  1. **物理边界**：任何路径 realpath 之后必须落在 workspace 根目录之内（挡住 ../ 与符号链接逃逸）；
  2. **授权边界**：只能改【任务声明过的资源】（task.affected_resources），而且必须**持着 P1-B 的资源锁**
     —— 这就是和 resource_locks 的对接点。

声明一个"目录型资源"（以 / 结尾，或它本来就是个目录）等于授权它下面的所有文件。
只读不写不受锁约束；写一律要过两重边界。

零新增第三方依赖。
"""

import hashlib
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resource_locks as rl


class OutOfBounds(Exception):
    """路径逃出了 workspace 根目录。"""


class NotAuthorized(Exception):
    """没在任务声明范围内，或者没拿到对应的资源锁。"""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class Workspace:
    def __init__(self, root, task_id=None, declared_resources=None, locks=None, owner=None,
                 require_lock=True, locked_for_repair=False, repair_grant=None):
        self.root = os.path.realpath(root)
        os.makedirs(self.root, exist_ok=True)
        self.task_id = task_id
        self.owner = owner
        self.locks = locks
        self.require_lock = require_lock
        # 任务进入 REVIEW 之后默认不许再写：必须有程序签发的 Repair Ticket 才放行
        self.locked_for_repair = bool(locked_for_repair)
        self.repair_grant = repair_grant
        self.declared = self._normalize_declared(declared_resources or [])

    # ---------- 边界 ----------
    def _normalize_declared(self, declared):
        out = []
        for d in declared:
            s = str(d).strip()
            if not s:
                continue
            is_dir = s.endswith("/") or s.endswith("\\")
            rel = s.rstrip("/\\")
            out.append({"rel": rel, "is_dir": is_dir})
        return out

    def resolve(self, rel, must_exist=False):
        """把相对路径解析成 workspace 内的绝对路径；逃逸就抛 OutOfBounds。"""
        rel = str(rel or "").replace("\\", "/").strip()
        if rel.startswith("/") or (len(rel) > 1 and rel[1] == ":"):
            raise OutOfBounds("只接受 workspace 内的相对路径: " + rel)
        p = os.path.realpath(os.path.join(self.root, rel))
        if p != self.root and not p.startswith(self.root + os.sep):
            raise OutOfBounds("路径逃出 workspace: " + rel)
        if must_exist and not os.path.exists(p):
            raise FileNotFoundError(rel)
        return p

    def rel_of(self, abspath):
        return os.path.relpath(os.path.realpath(abspath), self.root).replace("\\", "/")

    def resource_key(self, rel):
        return rl.normalize_key(self.resolve(rel), root=self.root)

    # ---------- 授权 ----------
    def _declared_ok(self, rel):
        rel = str(rel).replace("\\", "/").lstrip("./")
        for d in self.declared:
            if d["is_dir"]:
                if rel == d["rel"] or rel.startswith(d["rel"].rstrip("/") + "/"):
                    return True
            elif rel == d["rel"]:
                return True
        return False

    def authorize_write(self, rel):
        """写之前的两道门：声明范围 + 资源锁。返回 (ok, reason)。"""
        try:
            self.resolve(rel)
        except OutOfBounds as e:
            return False, "OUT_OF_BOUNDS: " + str(e)
        if not self._declared_ok(rel):
            return False, ("NOT_DECLARED: " + str(rel)
                           + " 不在本任务声明可改的资源里（"
                           + ", ".join(d["rel"] + ("/" if d["is_dir"] else "")
                                       for d in self.declared) + "）")
        if self.locked_for_repair:
            if not isinstance(self.repair_grant, dict) or self.repair_grant.get("task_id") != self.task_id:
                return False, ("REVIEW_WRITE_NOT_AUTHORIZED: 任务已在 REVIEW，"
                               "没有程序签发的 Repair Ticket 不允许再写")
            allowed = [str(x).replace("\\", "/") for x in
                       (self.repair_grant.get("allowed_resources") or [])]
            norm = str(rel).replace("\\", "/")
            if not any(norm == a or norm.startswith(a.rstrip("/") + "/") for a in allowed):
                return False, ("REPAIR_SCOPE_EXCEEDED: " + norm + " 不在 Repair Ticket 的 "
                               "allowed_resources 里")
        if self.require_lock:
            if self.locks is None or self.owner is None:
                return False, "LOCK_NOT_HELD: 没有接入资源锁"
            # 候选锁：文件本身的锁，或者【包含它的目录型资源】的锁
            cands = [rel]
            norm = str(rel).replace("\\", "/")
            for d in self.declared:
                if d["is_dir"] and (norm == d["rel"] or norm.startswith(d["rel"].rstrip("/") + "/")):
                    cands.append(d["rel"])
            keys = [self.resource_key(c) for c in cands]
            held = {h["key"]: h["owner"] for h in self.locks.holders(cands)}
            if not any(held.get(k) == self.owner for k in keys):
                got = next((held.get(k) for k in keys if k in held), None)
                return False, ("LOCK_NOT_HELD: " + keys[0] + " 现在属于 " + str(got)
                               + "（也没持有它的目录型资源锁）")
        return True, ""

    # ---------- 读写 ----------
    def read_text(self, rel):
        p = self.resolve(rel, must_exist=True)
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    def write_text(self, rel, content):
        ok, why = self.authorize_write(rel)
        if not ok:
            raise NotAuthorized(why)
        p = self.resolve(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        existed = os.path.exists(p)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        return {"path": self.rel_of(p), "created": not existed,
                "bytes": len(content.encode("utf-8")), "sha256": sha256_file(p)}

    def list_dir(self, rel="."):
        p = self.resolve(rel, must_exist=True)
        if os.path.isfile(p):
            return [os.path.basename(p)]
        out = []
        for name in sorted(os.listdir(p)):
            full = os.path.join(p, name)
            out.append(name + ("/" if os.path.isdir(full) else ""))
        return out

    # ---------- 快照 / 溯源 ----------
    def snapshot(self):
        out = {}
        for base, _dirs, files in os.walk(self.root):
            for n in files:
                full = os.path.join(base, n)
                out[self.rel_of(full)] = sha256_file(full)
        return out

    def diff(self, before):
        after = self.snapshot()
        changed = sorted(k for k in after if before.get(k) != after[k])
        removed = sorted(k for k in before if k not in after)
        return {"created_or_modified": changed, "removed": removed}

    def seed(self, source_dir, into=None):
        """把初始工件拷进 workspace（只做一次，用于给 Worker 一个起点）。

        into：落点前缀，**必须和任务声明里的资源路径对齐**。否则声明写的是
        sandbox/port_util.py，文件却落在 workspace 根，Worker 就会写出两份，
        验收命令也找不到文件（这一版就踩了这个坑）。
        """
        n = 0
        src = os.path.realpath(source_dir)
        for base, _dirs, files in os.walk(src):
            for name in files:
                full = os.path.join(base, name)
                rel = os.path.relpath(full, src).replace("\\", "/")
                if into:
                    rel = str(into).strip("/\\") + "/" + rel
                dst = os.path.join(self.root, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(full, dst)
                n += 1
        return n
