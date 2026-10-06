"""把 provider retry policy 归位到真正的 provider 边界 `gateway.py`（已在分层白名单内）。

- gateway.py：新增 taxonomy + bounded retry（stdlib-only；单一权威）
- provider_policy.py：改为**转发 shim**（保持既有 import 兼容）
- worker_runtime：从 gateway 取 policy（不再需要任何新白名单项，也不向上依赖）
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
G = os.path.join(BASE, "gateway.py")
g = open(G, encoding="utf-8").read()

POLICY = '''

# ---------------- provider failure taxonomy + bounded retry（单一权威，位于 provider 边界） ----------------

TRANSIENT_MARKERS = ("RemoteDisconnected", "ConnectionResetError", "ConnectionAbortedError",
                     "IncompleteRead", "TimeoutError", "timed out", "timeout",
                     "Temporary failure", "URLError", "502", "503", "504")
PERMANENT_MARKERS = ("BAD_SHAPE", "invalid_api_key", "model_not_found",
                     "HTTP 400", "HTTP 401", "HTTP 403", "HTTP 404")

MAX_TRANSIENT_RETRIES = 2          # 每个 logical call 最多 3 次尝试（有界）
RETRY_BACKOFF_S = 1.5


def classify_provider_failure(exc):
    """transient / ambiguous（消息可能已到 provider 但无响应）/ permanent。"""
    msg = "%s: %s" % (type(exc).__name__, str(exc)[:300])
    for m in PERMANENT_MARKERS:
        if m in msg:
            return "permanent", msg
    for m in TRANSIENT_MARKERS:
        if m in msg:
            kind = ("ambiguous" if ("RemoteDisconnected" in msg or "IncompleteRead" in msg)
                    else "transient")
            return kind, msg
    return "permanent", msg        # 未知 ⇒ 不重试（fail-closed，避免 token 浪费）


def record_provider_attempt(provenance_path, rec):
    try:
        hist = []
        if provenance_path and os.path.exists(provenance_path):
            with open(provenance_path, encoding="utf-8") as f:
                hist = json.load(f) or []
        hist.append(rec)
        if provenance_path:
            with open(provenance_path, "w", encoding="utf-8", newline="\\n") as f:
                json.dump(hist, f, ensure_ascii=False, indent=2, default=str)
    except Exception:
        pass


def call_with_bounded_retry(chatfn, agent, messages, provenance_path, temperature=0.3):
    """bounded at-least-once：transient/ambiguous 最多 2 次重试；permanent 立即上抛。

    不声称 exactly-once；失败尝试无本地/workspace 副作用；每次尝试留 provenance。
    """
    last = None
    for attempt in range(MAX_TRANSIENT_RETRIES + 1):
        try:
            out = chatfn(agent, messages, temperature=temperature)
            if attempt:
                record_provider_attempt(provenance_path, {
                    "event": "recovered", "attempt": attempt + 1,
                    "model": (agent or {}).get("model"), "provider": (agent or {}).get("provider")})
            return out
        except BaseException as e:                                  # noqa: BLE001
            cls, msg = classify_provider_failure(e)
            last = e
            record_provider_attempt(provenance_path, {
                "event": "provider_failure", "classification": cls, "attempt": attempt + 1,
                "max_attempts": MAX_TRANSIENT_RETRIES + 1,
                "model": (agent or {}).get("model"), "provider": (agent or {}).get("provider"),
                "error": msg})
            if cls == "permanent" or attempt >= MAX_TRANSIENT_RETRIES:
                raise
            time.sleep(RETRY_BACKOFF_S * (attempt + 1))
    raise last
'''

if "def call_with_bounded_retry" not in g:
    g = g.rstrip("\n") + POLICY
ast.parse(g)
open(G, "w", encoding="utf-8", newline="\n").write(g)

# provider_policy 变为转发 shim
open(os.path.join(BASE, "provider_policy.py"), "w", encoding="utf-8", newline="\n").write(
    '"""provider_policy：转发 shim（权威实现位于 provider 边界 `gateway.py`，避免分层违规）。"""\n\n'
    'from gateway import (TRANSIENT_MARKERS, PERMANENT_MARKERS, MAX_TRANSIENT_RETRIES,  # noqa: F401\n'
    '                     RETRY_BACKOFF_S, classify_provider_failure,\n'
    '                     record_provider_attempt, call_with_bounded_retry)\n')

# worker_runtime 从 gateway 取 policy（gateway 在白名单内）
W = os.path.join(BASE, "worker_runtime.py")
w = open(W, encoding="utf-8").read()
OLD = '''def _provider_retry_policy():
    """从**低层共享模块**取回 taxonomy + bounded retry（单一权威；不向上依赖组合层）。"""
    import provider_policy as _pol
    return _pol.classify_provider_failure, _pol.call_with_bounded_retry, _pol.MAX_TRANSIENT_RETRIES'''
NEW = '''def _provider_retry_policy():
    """从 **provider 边界 gateway.py** 取回 taxonomy + bounded retry（单一权威，已在分层白名单内）。"""
    return (gateway.classify_provider_failure, gateway.call_with_bounded_retry,
            gateway.MAX_TRANSIENT_RETRIES)'''
assert w.count(OLD) == 1, "worker policy anchor"
w = w.replace(OLD, NEW, 1)
ast.parse(w)
open(W, "w", encoding="utf-8", newline="\n").write(w)

for f in ("gateway.py", "provider_policy.py", "worker_runtime.py", "project_pipeline.py"):
    r = subprocess.run([sys.executable, "-m", "py_compile", os.path.join(BASE, f)],
                       capture_output=True, text=True)
    print("py_compile %-20s rc=%d %s" % (f, r.returncode, r.stderr[-160:] if r.returncode else ""))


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
