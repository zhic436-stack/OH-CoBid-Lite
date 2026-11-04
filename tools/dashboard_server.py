"""HarmonyOS 端侧协同控制台（H5 原型 MVP）。

定位（先读这段，避免误解）：
    这是 **演示端**，不是运行节点。它只读 Phase 2-A 已落盘的 artifact 并回放一次完整 G3 协商，
    不启动实验进程、不导入 ohcobid 包、不改任何实验代码、不碰通信底座。

数据来源（只读）：
    results/<artifact>/<artifact>_tasks/<task_id>_<method>_seed0.json

四项口径（页面上同样显示）：
    1. 本控制台不参与协商计算，仅做可视化回放；
    2. 回放数据为 transport=loopback 的 Phase 2-A artifact，**不主张跨设备**；
    3. 运行环境是 openEuler Embedded 兼容栈 + QEMU，**不是 OpenHarmony 真机**；
    4. 「访问终端」一栏取自浏览器真实 User-Agent，不是硬编码。

用法::

    python tools/dashboard_server.py                 # 默认 http://127.0.0.1:8000
    python tools/dashboard_server.py --port 8080
    python tools/dashboard_server.py --host 0.0.0.0  # 需要同网段直连时才用
"""

from __future__ import annotations

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_NAME = "phase2A_baseline_v1"
DEFAULT_TASKS_DIR = REPO_ROOT / "results" / ARTIFACT_NAME / (ARTIFACT_NAME + "_tasks")

BID_RE = re.compile(r"^Bid (\S+) = ([0-9.]+)$")
SCORE_RE = re.compile(r"^Score (\S+) = ([0-9.]+)$")
ALLOC_RE = re.compile(r"^Allocation -> (\S+)$")
XCHK_RE = re.compile(r"^Cross-check (\S+) -> (\S+)$")
LOCK_RE = re.compile(r"^Lock -> (\S+)$")

COST_KEYS = ("llm_calls", "actual_llm_calls", "input_tokens", "output_tokens",
             "total_tokens", "messages_sent", "messages_received", "bytes_sent", "bytes_received")

#: 最近若干次请求（内存态）。用途：**取证真实访问终端**——平板连上来之后，
#: 它的 User-Agent 会留在这里，可直接作为「鸿蒙设备确实接进来了」的证据。
ACCESS_LOG: list[dict[str, Any]] = []
ACCESS_LOG_LIMIT = 200


def local_ipv4() -> list[str]:
    """本机可用于局域网访问的 IPv4（排除回环与 APIPA 169.254）。"""
    import socket as _socket

    found: list[str] = []

    def add(ip: str) -> None:
        if ip and not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in found:
            found.append(ip)

    probe = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
    try:
        probe.connect(("8.8.8.8", 80))   # 不实际发包，只为拿到默认出口地址
        add(probe.getsockname()[0])
    except OSError:
        pass
    finally:
        probe.close()
    try:
        for info in _socket.getaddrinfo(_socket.gethostname(), None, _socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass
    return found


def load_record(tasks_dir: Path, task_id: str, method: str) -> dict[str, Any] | None:
    path = tasks_dir / (task_id + "_" + method + "_seed0.json")
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def parse_trace(trace: list[str]) -> dict[str, Any]:
    """把 result.trace 的文本行解析成结构化步骤（同时保留原文）。"""
    bids, scores, checks = [], [], []
    allocation = None
    lock = None
    for line in trace:
        m = BID_RE.match(line)
        if m:
            bids.append({"agent": m.group(1), "value": float(m.group(2))})
            continue
        m = SCORE_RE.match(line)
        if m:
            scores.append({"agent": m.group(1), "value": float(m.group(2))})
            continue
        m = ALLOC_RE.match(line)
        if m:
            allocation = m.group(1)
            continue
        m = XCHK_RE.match(line)
        if m:
            checks.append({"agent": m.group(1), "result": m.group(2)})
            continue
        m = LOCK_RE.match(line)
        if m:
            lock = m.group(1)
    return {"bids": bids, "scores": scores, "allocation": allocation,
            "cross_checks": checks, "lock": lock}


def cost_of(metrics: dict[str, Any] | None) -> dict[str, Any]:
    if not metrics:
        return {}
    return {key: metrics.get(key) for key in COST_KEYS}


def build_replay(tasks_dir: Path, task_id: str) -> dict[str, Any]:
    g3 = load_record(tasks_dir, task_id, "G3_ohcobid_full")
    if g3 is None:
        raise KeyError(task_id)
    debate = load_record(tasks_dir, task_id, "G2_debate")
    return {
        "task": {"task_id": g3.get("task_id"), "input": g3.get("input"),
                 "expected": g3.get("expected"), "seed": g3.get("seed")},
        "g3": {
            "method": g3.get("method"),
            "trace_raw": list((g3.get("result") or {}).get("trace") or []),
            "steps": parse_trace(list((g3.get("result") or {}).get("trace") or [])),
            "answer": (g3.get("result") or {}).get("answer_text"),
            "decision": (g3.get("result") or {}).get("decision"),
            "selected_agent": (g3.get("result") or {}).get("selected_agent"),
            "correct": (g3.get("metrics") or {}).get("correct"),
            "error_kind": (g3.get("metrics") or {}).get("error_kind"),
            "cost": cost_of(g3.get("metrics")),
        },
        "debate": ({
            "method": debate.get("method"),
            "answer": (debate.get("result") or {}).get("answer_text"),
            "correct": (debate.get("metrics") or {}).get("correct"),
            "trace_raw": list((debate.get("result") or {}).get("trace") or []),
            "cost": cost_of(debate.get("metrics")),
        } if debate else None),
        "meta": {
            "experiment_meta": g3.get("experiment_meta"),
            "build_id": g3.get("build_id"),
        },
    }


def list_tasks(tasks_dir: Path) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for path in sorted(tasks_dir.glob("*_G3_ohcobid_full_seed0.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        metrics = record.get("metrics") or {}
        task_id = record.get("task_id")
        seen[task_id] = {
            "task_id": task_id,
            "category": metrics.get("category"),
            "correct": metrics.get("correct"),
            "llm_calls": metrics.get("llm_calls"),
            "total_tokens": metrics.get("total_tokens"),
        }
    return [seen[key] for key in sorted(seen)]


def client_kind(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if "harmonyos" in ua or "huaweibrowser" in ua or "arkweb" in ua:
        return "HarmonyOS 终端"
    if "android" in ua:
        return "Android 终端"
    if "windows" in ua:
        return "Windows 桌面浏览器"
    if "mac os" in ua or "macintosh" in ua:
        return "macOS 桌面浏览器"
    return "未知终端"


PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OH-CoBid-Lite · HarmonyOS 端侧协同控制台</title>
<style>
  :root { --bg:#0b1020; --panel:#131a2e; --line:#243154; --fg:#e8edf7; --dim:#93a1c0;
          --acc:#4d8dff; --ok:#31c48d; --warn:#f0a13a; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--fg);
         font-family:"Segoe UI","PingFang SC","HarmonyOS Sans",sans-serif; }
  header { padding:22px 26px; border-bottom:1px solid var(--line); }
  h1 { margin:0 0 4px; font-size:24px; letter-spacing:.5px; }
  .sub { color:var(--dim); font-size:13px; }
  main { padding:18px 26px 40px; display:grid; gap:16px;
         grid-template-columns:repeat(auto-fit,minmax(330px,1fr)); }
  section { background:var(--panel); border:1px solid var(--line);
            border-radius:12px; padding:16px 18px; }
  section.wide { grid-column:1/-1; }
  h2 { margin:0 0 12px; font-size:15px; color:var(--acc);
       text-transform:uppercase; letter-spacing:1px; }
  .hero { border:1px solid var(--line); border-radius:10px; padding:14px 16px;
          background:#0e1730; margin-bottom:14px; }
  .hero-title { font-size:20px; font-weight:700; letter-spacing:.4px; }
  .hero-sub { color:var(--dim); font-size:12px; margin-top:3px; }
  .hero-client { margin-top:10px; font-size:15px; }
  .hero-client b { color:var(--ok); font-weight:600; }
  .kv { display:grid; grid-template-columns:auto 1fr; gap:6px 14px; font-size:14px; }
  .kv b { color:var(--dim); font-weight:500; }
  .topo { font-family:ui-monospace,Consolas,monospace; font-size:13px; line-height:1.75;
          white-space:pre; overflow-x:auto; color:var(--fg); }
  .topo .hl { color:var(--ok); }
  .topo .a { color:var(--acc); }
  .topo .d { color:var(--dim); }
  select,button { font:inherit; padding:9px 12px; border-radius:8px;
                  border:1px solid var(--line); background:#0e1730; color:var(--fg); }
  button { cursor:pointer; background:var(--acc); border-color:var(--acc); font-weight:600; }
  button:disabled { opacity:.5; cursor:default; }
  .row { display:flex; gap:10px; flex-wrap:wrap; align-items:center; }
  ol.steps { list-style:none; margin:14px 0 0; padding:0; }
  ol.steps li { padding:9px 12px; margin-bottom:7px; border-radius:8px;
                background:#0e1730; border-left:3px solid var(--acc);
                font-family:ui-monospace,Consolas,monospace; font-size:13px;
                opacity:.25; transition:opacity .3s, border-color .3s; }
  ol.steps li.on { opacity:1; }
  ol.steps li.ok { border-left-color:var(--ok); }
  ol.steps li.bad { border-left-color:var(--warn); }
  table { width:100%; border-collapse:collapse; font-size:14px; }
  th,td { text-align:right; padding:8px 6px; border-bottom:1px solid var(--line); }
  th:first-child,td:first-child { text-align:left; color:var(--dim); }
  th { color:var(--dim); font-weight:500; }
  .note { margin-top:12px; padding:11px 13px; border-radius:8px; font-size:13px;
          background:#0e1730; border:1px solid var(--line); color:var(--dim); line-height:1.7; }
  .punch { color:var(--fg); font-weight:600; }
  .tag { display:inline-block; padding:2px 8px; border-radius:99px; font-size:12px;
         background:#0e1730; border:1px solid var(--line); color:var(--dim); margin-left:6px; }
</style>
</head>
<body>
<header>
  <h1>OH-CoBid-Lite</h1>
  <div class="sub">OpenHarmony Distributed Multi-Agent Negotiation System ·
       HarmonyOS 端侧协同控制台（H5 Prototype）</div>
</header>

<main>
  <section id="sec-ident">
    <h2>① 终端身份</h2>
    <div class="hero">
      <div class="hero-title">OH-CoBid-Lite</div>
      <div class="hero-sub">OpenHarmony Distributed Multi-Agent Negotiation System</div>
      <div class="hero-client">访问终端：<b id="client-kind">检测中…</b>
        <span class="tag" id="client-tag">—</span></div>
    </div>
    <div class="kv">
      <b>Reference Device</b><span>Huawei MatePad 11（DBY-W09）· HarmonyOS</span>
      <b>Role</b><span>User Interaction Terminal（用户交互终端）</span>
      <b>Backend</b><span>OpenHarmony-compatible DSoftBus Environment</span>
      <b>Experiment</b><span>Phase2-A Artifact Replay</span>
      <b>Connection</b><span>Dashboard Access（仅指本页访问；不代表 DSoftBus 已连接该设备）</span>
    </div>
    <div class="note" id="scope-note"></div>
  </section>

  <section id="sec-cost">
    <h2>④ 成本对比（同一任务）</h2>
    <table id="cost"><thead><tr><th>指标</th><th>G3 · OH-CoBid</th><th>G2 · Debate</th></tr></thead>
      <tbody></tbody></table>
    <div class="note">
      <span class="punch">优化目标是减少昂贵的大模型调用，而非减少协作消息。</span><br>
      消息条数不是本项目的优化对象——结构化 Bid 与轻量验证会多出少量消息，换的是 LLM 调用与 token 的下降。
    </div>
  </section>

  <section class="wide" id="sec-topo">
    <h2>② 设备拓扑与系统分层</h2>
    <div class="topo" id="topo"></div>
    <div class="note">
      架构示意：MatePad 是<b>用户交互终端</b>，<b>不运行</b> Agent 与协商逻辑；
      Agent A/B/C 绑定设备执行协商，传输经 DSoftBus 兼容层。
      本次回放的数据来自 Phase 2-A artifact，其 <b>transport = loopback</b>，
      跨设备投递由独立验收的通信底座主张（见 tag bridge-channel-v1.0-verified）。
    </div>
  </section>

  <section class="wide" id="sec-run">
    <h2>③ 一次协商过程（读取 artifact 回放）</h2>
    <div class="row">
      <select id="task"></select>
      <button id="go">开始协商</button>
      <span class="sub" id="hint">选择任务后点击「开始协商」</span>
    </div>
    <ol class="steps" id="steps"></ol>
    <div class="note" id="verdict"></div>
  </section>
</main>

<script>
function el(id) { return document.getElementById(id); }

function send(url, cb) {
  fetch(url).then(function (r) { return r.json(); }).then(cb)
    .catch(function (e) { el("hint").textContent = "请求失败：" + e; });
}

function esc(v) {
  if (v === null || v === undefined) { return "—"; }
  return String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function loadWhoami() {
  send("/api/whoami", function (d) {
    el("client-kind").textContent = d.client_kind;
    el("client-tag").textContent = (d.client_hint || "").slice(0, 46);
    el("scope-note").innerHTML =
      "口径边界：本控制台<b>不参与协商计算</b>，仅可视化回放已落盘的实验产物；" +
      "运行环境为 openEuler Embedded + DSoftBus 兼容栈 + QEMU，<b>不是 OpenHarmony 真机</b>。";
  });
}

function loadTasks() {
  send("/api/tasks", function (d) {
    var sel = el("task");
    sel.innerHTML = "";
    d.tasks.forEach(function (t) {
      var o = document.createElement("option");
      o.value = t.task_id;
      o.textContent = t.task_id + " · " + (t.category || "") +
                      " · G3 " + t.llm_calls + " call / " + t.total_tokens + " tok";
      sel.appendChild(o);
    });
    el("hint").textContent = "共 " + d.tasks.length + " 个任务可选（数据目录：" + d.source + "）";
    if (d.tasks.length) { run(); }
  });
}

function renderTopo(meta) {
  var m = meta.experiment_meta || {};
  el("topo").innerHTML =
    "<span class='d'>【展示链 · Presentation】</span>\n" +
    "   ┌──────────────────────────────┐\n" +
    "   │  MatePad 11 · HarmonyOS      │  <span class='hl'>用户交互终端</span>\n" +
    "   │  Human Interaction Terminal  │\n" +
    "   └──────────────┬───────────────┘\n" +
    "                  │  HTTP（浏览器访问本页）\n" +
    "                  ▼\n" +
    "   ┌──────────────────────────────┐\n" +
    "   │  端侧协同控制台（本服务）      │  <span class='d'>只读，不参与计算</span>\n" +
    "   └──────────────┬───────────────┘\n" +
    "                  │  读\n" +
    "                  ▼\n" +
    "   <span class='d'>results/phase2A_baseline_v1/*.json（已落盘 artifact）</span>\n" +
    "\n" +
    "<span class='d'>【计算链 · Computation】</span>\n" +
    "   ┌──────────────────────────────────────────────┐\n" +
    "   │            多 Agent 协商系统（G3）             │\n" +
    "   │   <span class='a'>Agent A</span>        <span class='a'>Agent B</span>        <span class='a'>Agent C</span>   │\n" +
    "   │   Node A         Node B         Node C        │\n" +
    "   └───────────────────────┬──────────────────────┘\n" +
    "                           │  Transport 抽象\n" +
    "                           ▼\n" +
    "   ┌──────────────────────────────────────────────┐\n" +
    "   │   DSoftBus 兼容层（已独立验收）                │\n" +
    "   └──────────────────────────────────────────────┘\n" +
    "   <span class='d'>tag " + esc(m.bridge_tag) + " ｜ build " + esc(m.bridge_build_id) +
    " ｜ 本页 artifact transport = " + esc(m.transport) + "</span>";
}

function renderCost(g3, debate) {
  var body = el("cost").querySelector("tbody");
  body.innerHTML = "";
  var rows = [["LLM 调用", "llm_calls"], ["tokens", "total_tokens"],
              ["协作消息", "messages_sent"], ["字节", "bytes_sent"]];
  rows.forEach(function (r) {
    var a = (g3.cost || {})[r[1]], b = debate ? (debate.cost || {})[r[1]] : null;
    var hi = "";
    if (r[1] === "llm_calls" || r[1] === "total_tokens") { hi = " style='color:#31c48d;font-weight:600'"; }
    body.innerHTML += "<tr><td>" + r[0] + "</td><td" + hi + ">" + esc(a) +
                      "</td><td>" + esc(b) + "</td></tr>";
  });
  var g = (g3.cost || {}).llm_calls, dd = debate ? (debate.cost || {}).llm_calls : null;
  var save = (g && dd && dd > 0) ? Math.round((1 - g / dd) * 100) : null;
  if (save !== null) {
    body.innerHTML += "<tr><td>LLM 调用降幅</td><td colspan='2' " +
      "style='color:#31c48d;font-weight:600;text-align:right'>↓ " + save + "%（" + g + " vs " + dd + "）</td></tr>";
  }
}

function run() {
  var id = el("task").value;
  if (!id) { return; }
  el("go").disabled = true;
  el("hint").textContent = "读取 artifact…";
  send("/api/replay?task=" + encodeURIComponent(id), function (d) {
    renderTopo(d.meta);
    renderCost(d.g3, d.debate);
    var s = d.g3.steps, list = [];
    s.bids.forEach(function (b) { list.push(["Bid  " + b.agent + " = " + b.value.toFixed(4), ""]); });
    s.scores.forEach(function (v) { list.push(["Score " + v.agent + " = " + v.value.toFixed(4), ""]); });
    if (s.allocation) { list.push(["Allocation -> " + s.allocation, "on"]); }
    s.cross_checks.forEach(function (c) {
      list.push(["Cross-check " + c.agent + " -> " + c.result, c.result === "pass" ? "ok" : "bad"]);
    });
    if (s.lock) { list.push(["Lock -> " + s.lock, "on"]); }
    list.push(["答案 = " + d.g3.answer + "  判定 = " + (d.g3.correct ? "正确" : "错误"), "on"]);

    var ol = el("steps");
    ol.innerHTML = "";
    list.forEach(function (it) {
      var li = document.createElement("li");
      li.textContent = it[0];
      li.className = it[1];
      ol.appendChild(li);
    });
    var nodes = ol.querySelectorAll("li");
    var i = 0;
    el("hint").textContent = "回放中…（" + esc(d.task.task_id) + "）";
    var timer = setInterval(function () {
      if (i >= nodes.length) {
        clearInterval(timer);
        el("go").disabled = false;
        el("hint").textContent = "回放完成：" + esc(d.task.task_id);
        el("verdict").innerHTML =
          "任务 <b>" + esc(d.task.task_id) + "</b> ｜ 输入：" + esc(d.task.input && d.task.input.prompt) +
          "<br>本次 G3 消耗 <b>" + esc(d.g3.cost.llm_calls) + "</b> 次 LLM 调用 / <b>" +
          esc(d.g3.cost.total_tokens) + "</b> tokens；Debate 为 <b>" +
          esc(d.debate ? d.debate.cost.llm_calls : "—") + "</b> 次 / <b>" +
          esc(d.debate ? d.debate.cost.total_tokens : "—") + "</b> tokens。" +
          "<br><span class='punch'>单次回放数字不得当作实验结论</span>；" +
          "实验结论见 docs/results/PHASE2A-REPORT.md 与 results/statistics_report.json。";
        return;
      }
      nodes[i].classList.add("on");
      i += 1;
    }, 260);
  });
}

loadWhoami();
loadTasks();
el("go").addEventListener("click", run);
el("task").addEventListener("change", run);
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    tasks_dir: Path = DEFAULT_TASKS_DIR

    def log_message(self, fmt, *args):  # 安静一点
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: Any, code: int = 200) -> None:
        self._send(code, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        ua = self.headers.get("User-Agent", "")
        entry = {
            "path": path,
            "remote": self.client_address[0] if self.client_address else "",
            "user_agent": ua,
            "client_kind": client_kind(ua),
        }
        ACCESS_LOG.append(entry)
        if len(ACCESS_LOG) > ACCESS_LOG_LIMIT:
            del ACCESS_LOG[: len(ACCESS_LOG) - ACCESS_LOG_LIMIT]
        print("[access] " + entry["remote"] + " " + path + "  " + entry["client_kind"], flush=True)

        if path == "/api/access-log":
            self._json({"entries": list(ACCESS_LOG), "count": len(ACCESS_LOG)})
            return

        if path in ("/", "/index.html"):
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            return

        if path == "/api/whoami":
            ua = self.headers.get("User-Agent", "")
            self._json({"client_kind": client_kind(ua), "client_hint": ua[:90] or "未知"})
            return

        if path == "/api/tasks":
            tasks = list_tasks(self.tasks_dir)
            self._json({"tasks": tasks, "source": str(self.tasks_dir.relative_to(REPO_ROOT))
                        if self.tasks_dir.is_relative_to(REPO_ROOT) else str(self.tasks_dir)})
            return

        if path == "/api/replay":
            task_id = (query.get("task") or [""])[0]
            try:
                payload = build_replay(self.tasks_dir, task_id)
            except KeyError:
                self._json({"error": "artifact 中找不到任务 " + task_id}, 404)
                return
            self._json(payload)
            return

        self._json({"error": "not found"}, 404)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HarmonyOS 端侧协同控制台（H5 原型，只读回放）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--tasks-dir", default=str(DEFAULT_TASKS_DIR))
    args = parser.parse_args(argv)

    tasks_dir = Path(args.tasks_dir)
    if not tasks_dir.is_dir():
        print("找不到 artifact 目录：" + str(tasks_dir))
        return 2

    Handler.tasks_dir = tasks_dir
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print("HarmonyOS 端侧协同控制台已启动（监听 " + args.host + ":" + str(args.port) + "）")
    print("  本机访问：http://127.0.0.1:" + str(args.port))
    for ip in local_ipv4():
        print("  局域网访问：http://" + ip + ":" + str(args.port) + "   （平板需与本机同网段）")
    if args.host == "127.0.0.1":
        print("  提示：当前仅监听回环，平板无法直接访问；需要局域网访问请加 --host 0.0.0.0")
    print("数据目录（只读）：" + str(tasks_dir))
    print("取证：/api/access-log 可查最近 " + str(ACCESS_LOG_LIMIT) + " 次访问的真实 User-Agent")
    print("Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("已停止。")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
