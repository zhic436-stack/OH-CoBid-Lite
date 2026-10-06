#!/usr/bin/env python3
"""OH-CoBid 展示层 v2（只读控制台）。

定位与边界（写死，别越界）
--------------------------
* 这是**展示层**：只读 `results/phase2A_baseline_v1/` 里已有的 artifact 与 JSON。
* **不碰实验链、不碰通信底座、不改任何实验口径。**
* 所有数值一律来自 artifact；本文件只做聚合与呈现，不计算实验结论、不引入新承诺。
* 数据访问**复用** `tools/dashboard_server.py`（v1）的只读函数，保证 v1/v2 口径完全一致。

路由
----
    /                        v2 页面（薄壳，实际内容在 dashboard_v2/ 下）
    /assets/<file>           静态资源
    /api/overview            系统总览（终端 / Agent 数 / Transport / 任务 / Consensus）
    /api/tasks               复用 v1 list_tasks
    /api/replay?task=<id>    复用 v1 build_replay（协商过程、Agent 拓扑、成本对比都用它）
    /api/cost                复用 v1 summary.json（每方法均值）
    /api/access-log          访问取证（真实 User-Agent）
    /api/whoami              当前访问终端判定
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
ASSETS_DIR = TOOLS_DIR / "dashboard_v2"

sys.path.insert(0, str(TOOLS_DIR))
import dashboard_server as v1  # noqa: E402  只读复用，保证口径一致

ACCESS_LOG: list[dict[str, Any]] = []
ACCESS_LOG_LIMIT = 200


def _non_loopback_log() -> list[dict[str, Any]]:
    return [e for e in ACCESS_LOG if not str(e.get("remote", "")).startswith("127.")]


# ---- 受控运行端点（默认关闭；只跑固定命令；每次调用写服务端审计）---------------
ALLOW_RUN = "--allow-run" in sys.argv      # 需显式开关；默认关闭
RUN_COMMAND = ["python", "tools/demo_g3.py"]   # 固定命令：离线协商演示，零 provider 调用
RUN_AUDIT = Path(__file__).resolve().parent.parent / "logs" / "run-once-audit.jsonl"


def run_once(remote: str, user_agent: str) -> dict[str, Any]:
    """执行固定命令并落服务端审计。不接受任何外部参数，杜绝命令注入。"""
    started = datetime.datetime.now().isoformat(timespec="seconds")
    proc = subprocess.run(RUN_COMMAND, cwd=str(Path(__file__).resolve().parent.parent),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    rec = {
        "started_at": started,
        "remote": remote,
        "user_agent": user_agent,
        "path": "/api/run-once",
        "command": " ".join(RUN_COMMAND),
        "exit_code": proc.returncode,
        "output_tail": ((proc.stdout or "") + (proc.stderr or ""))[-800:],
    }
    RUN_AUDIT.parent.mkdir(parents=True, exist_ok=True)
    with RUN_AUDIT.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def overview() -> dict[str, Any]:
    tasks = v1.list_tasks(v1.DEFAULT_TASKS_DIR)
    first = tasks[0] if tasks else None
    replay = v1.build_replay(v1.DEFAULT_TASKS_DIR, first["task_id"]) if first else {}
    meta = (replay.get("meta") or {}).get("experiment_meta") or {}
    g3 = replay.get("g3") or {}
    steps = g3.get("steps") or {}
    checks = steps.get("cross_checks") or []
    terminal = (_non_loopback_log() or [{}])[-1]
    return {
        "artifact": v1.ARTIFACT_NAME,
        "task_count": len(tasks),
        "terminal": {
            "kind": terminal.get("client_kind", "未识别"),
            "remote": terminal.get("remote", ""),
            "user_agent": terminal.get("user_agent", ""),
            "access_count": len(_non_loopback_log()),
        },
        "agents": sorted({b["agent"] for b in (steps.get("bids") or [])}),
        "transport": meta.get("transport", "loopback"),
        "bridge": {
            "tag": meta.get("bridge_tag", ""),
            "build_id": meta.get("bridge_build_id", ""),
            "git_commit": meta.get("git_commit", ""),
        },
        "task": {
            "task_id": (first or {}).get("task_id", ""),
            "category": (first or {}).get("category", ""),
            "correct": (first or {}).get("correct"),
        },
        "consensus": {
            "decision": g3.get("decision", ""),
            "selected_agent": g3.get("selected_agent", ""),
            "passed": sum(1 for c in checks if c.get("result") == "pass"),
            "total": len(checks),
        },
    }


def cost() -> dict[str, Any]:
    """每方法均值：直接读 v1 的 summary.json（不重算）。"""
    summary = v1.DEFAULT_TASKS_DIR.parent / "summary.json"
    if not summary.is_file():
        return {"methods": {}}
    data = json.loads(summary.read_text(encoding="utf-8"))
    if "methods" in data and isinstance(data["methods"], dict):
        return data
    return {"methods": data}


class Handler(BaseHTTPRequestHandler):
    server_version = "ohcobid-dashboard-v2"

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: D102
        pass

    def _json(self, payload: Any, code: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path, mime: str) -> None:
        if not path.is_file():
            self.send_error(404, "not found")
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _record(self, path: str) -> None:
        entry = {
            "path": path,
            "remote": self.client_address[0],
            "user_agent": self.headers.get("User-Agent", ""),
            "client_kind": v1.client_kind(self.headers.get("User-Agent", "")),
        }
        ACCESS_LOG.append(entry)
        if len(ACCESS_LOG) > ACCESS_LOG_LIMIT:
            del ACCESS_LOG[: len(ACCESS_LOG) - ACCESS_LOG_LIMIT]
        print("[access] {0} {1}  {2}".format(entry["remote"], entry["path"], entry["client_kind"]), flush=True)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        self._record(route)

        if route in ("/", "/index.html"):
            return self._file(ASSETS_DIR / "index.html", "text/html")
        if route == "/assets/style.css":
            return self._file(ASSETS_DIR / "style.css", "text/css")
        if route == "/assets/app.js":
            return self._file(ASSETS_DIR / "app.js", "application/javascript")
        if route == "/api/overview":
            return self._json(overview())
        if route == "/api/tasks":
            return self._json({"tasks": v1.list_tasks(v1.DEFAULT_TASKS_DIR)})
        if route == "/api/replay":
            task_id = (query.get("task") or [""])[0]
            if not task_id:
                tasks = v1.list_tasks(v1.DEFAULT_TASKS_DIR)
                task_id = tasks[0]["task_id"] if tasks else ""
            return self._json(v1.build_replay(v1.DEFAULT_TASKS_DIR, task_id))
        if route == "/api/cost":
            return self._json(cost())
        if route == "/api/access-log":
            return self._json({"entries": list(ACCESS_LOG), "count": len(ACCESS_LOG)})
        if route == "/api/whoami":
            ua = self.headers.get("User-Agent", "")
            return self._json({"client_kind": v1.client_kind(ua), "client_hint": ua})
        if route == "/api/run-once":
            if not ALLOW_RUN:
                return self._json({"error": "run endpoint disabled",
                                   "hint": "restart with --allow-run"}, 403)
            if (query.get("confirm") or [""])[0] != "yes":
                return self._json({"error": "missing confirm=yes"}, 400)
            rec = run_once(self.client_address[0], self.headers.get("User-Agent", ""))
            return self._json({"ok": rec["exit_code"] == 0, "audit": rec})
        return self.send_error(404, "not found")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OH-CoBid 展示层 v2（只读控制台）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--allow-run", action="store_true",
                        help="允许 /api/run-once（默认关闭；只跑固定命令并留审计）")
    args = parser.parse_args(argv)

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print("OH-CoBid 展示层 v2 已启动（监听 {0}:{1}）".format(args.host, args.port))
    print("  本机访问：http://127.0.0.1:{0}".format(args.port))
    for ip in v1.local_ipv4():
        print("  局域网访问：http://{0}:{1}".format(ip, args.port))
    print("  数据（只读）：{0}".format(v1.DEFAULT_TASKS_DIR))
    print("  边界：本页只读 artifact，不改实验逻辑与口径", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
