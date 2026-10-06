"""event_log：Worker 执行轨迹（append-only，一事件一文件）。

借 OpenHands EventLog 的形状：一事件一文件 + 链式指针 + 校验和重同步。
落盘原语直接复用已冻结的 run_store（atomic_write_json / read_checked_json / canonical），
因此**不需要改动 P0 的任何文件**。

★ 一条硬规矩：**event log 不是裁决权威。**
  它只负责"留下了什么证据"。任务算不算完成，由 workboard 的状态 + 程序的验收契约决定。
  有一个测试专门钉死这一点：往日志里写一条"我成功了"不会让任务变成 DONE。

零新增第三方依赖。
"""

import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_store

# 事件 schema 版本。语义（2026-09-25 裁定，B 规范修复）：
#   v1 = 没有 pair_pushed 事件 ⇒ replay 只能走 historical recovery，**禁止精确 replay**
#   v2 = pair_pushed 完整记录「当时进入 _push 的 assistant/user 原文」⇒ 允许精确 replay
# 规则：版本语义靠这个字段判定，**不许靠"有没有 request 字段"长期猜**。
SCHEMA_VERSION = 2


def _digest(obj):
    return hashlib.sha256(run_store.canonical(obj).encode("utf-8")).hexdigest()


class EventLog:
    def __init__(self, root_dir, stream_id="stream"):
        self.root = os.path.abspath(root_dir)
        self.stream_id = stream_id
        self.events_dir = os.path.join(self.root, "events")
        os.makedirs(self.events_dir, exist_ok=True)
        self.head_path = os.path.join(self.root, "head.json")
        self._seq = 0
        self._head = None
        self._load_head()

    def _load_head(self):
        if os.path.exists(self.head_path):
            try:
                h = run_store.read_checked_json(self.head_path)
            except Exception:
                # 历史头文件没有 checksum：只读 seq，绝不因为读不动就把 seq 归零（会覆盖事件 0001）
                try:
                    with open(self.head_path, "r", encoding="utf-8") as f:
                        h = json.load(f)
                except Exception:
                    self._seq, self._head = 0, None
                    return
            self._seq = int(h.get("seq") or 0)
            self._head = h.get("event_id")

    def _write_head(self, event_id):
        body = {
            "schema_version": SCHEMA_VERSION, "stream_id": self.stream_id,
            "seq": self._seq, "event_id": event_id, "updated_at": time.time(),
        }
        # ★ 头文件必须自带 checksum：否则 read_checked_json 读不回来，_load_head 静默归零，
        #   第二个 EventLog 实例会从 seq=1 重新开始并**覆盖已存在的第一个事件**（canary 审计链断）。
        body["checksum"] = _digest(body)
        run_store.atomic_write_json(self.head_path, body)

    def append(self, kind, payload=None, parent=None):
        self._seq += 1
        prev = self._head
        event_id = "%04d-%s" % (self._seq, kind)
        body = {
            "schema_version": SCHEMA_VERSION,
            "stream_id": self.stream_id,
            "event_id": event_id,
            "seq": self._seq,
            "kind": kind,
            "ts": time.time(),
            "prev": prev,          # 链式指针：每个事件的父亲就是上一个事件
            "parent": parent,      # 可选的因果指针（例如 observation 指向触发它的 action）
            "payload": payload or {},
        }
        body["checksum"] = _digest(body)
        run_store.atomic_write_json(os.path.join(self.events_dir,
                                                 "%04d-%s.json" % (self._seq, kind)), body)
        self._head = event_id
        self._write_head(event_id)
        return body

    def events(self):
        out, corrupt = [], []
        for name in sorted(os.listdir(self.events_dir)):
            if not name.endswith(".json"):
                continue
            try:
                out.append(run_store.read_checked_json(os.path.join(self.events_dir, name)))
            except Exception as e:
                corrupt.append({"file": name, "reason": repr(e)})
        out.sort(key=lambda e: e["seq"])
        return out, corrupt

    def derive(self, kinds=None):
        """按事件类型把事实**从日志里推出来** —— 这是完成契约的事实来源。"""
        evs, _ = self.events()
        return [e for e in evs if (kinds is None or e["kind"] in kinds)]

    def derived_changed_resources(self):
        return sorted({e["payload"].get("path") for e in self.derive(["write_file"])
                       if e["payload"].get("path")})

    def derived_commands(self):
        return [{"command": e["payload"].get("command"),
                 "exit_code": (e["payload"].get("observation") or {}).get("exit_code")}
                for e in self.derive(["run_command"])]

    def verify(self):
        evs, corrupt = self.events()
        broken_chain = []
        prev = None
        for e in evs:
            if e.get("prev") != prev:
                broken_chain.append(e["event_id"])
            prev = e["event_id"]
        return {"ok": not corrupt and not broken_chain, "events": len(evs),
                "corrupt": corrupt, "broken_chain": broken_chain,
                "head": self._head}

    def summary(self):
        evs, corrupt = self.events()
        counts = {}
        for e in evs:
            counts[e["kind"]] = counts.get(e["kind"], 0) + 1
        return {"events": len(evs), "kinds": counts, "corrupt": len(corrupt),
                "head": self._head}
