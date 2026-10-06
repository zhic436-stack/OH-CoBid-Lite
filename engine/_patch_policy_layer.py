"""把统一 provider retry policy 下沉到中立低层模块，消除 worker_runtime 的向上依赖。

R32 修复引入了分层违规：worker_runtime（低层）import project_pipeline（组合层）。
按 `test_p1c.py::test_p1c_modules_use_only_stdlib_and_local` 的既有分层约束，
policy 应位于低层共享模块，由 VDC/Planner/Worker 三方**同向**引用（单一权威、无漂移）。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))

POLICY = '''"""provider_policy：provider failure taxonomy + bounded retry（单一权威，低层共享）。

分层：本模块只依赖 stdlib，供 project_pipeline（VDC/Planner）与 worker_runtime（Worker）同向引用，
避免任何低层模块向上导入组合层。

语义（与 R30 修复一致，未放宽）：
  * transient / ambiguous（RemoteDisconnected、IncompleteRead）⇒ 有界重试
  * permanent（BAD_SHAPE、4xx、鉴权、模型不存在、**任何未知错误**）⇒ 不重试（fail-closed）
  * 只声称 bounded at-least-once attempts；不声称 exactly-once，也不声称无重复 provider 推理/计费
"""

import io
import json
import os
import time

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


def record_attempt(provenance_path, rec):
    try:
        hist = []
        if provenance_path and os.path.exists(provenance_path):
            hist = json.load(io.open(provenance_path, encoding="utf-8")) or []
        hist.append(rec)
        if provenance_path:
            with io.open(provenance_path, "w", encoding="utf-8", newline="\\n") as f:
                json.dump(hist, f, ensure_ascii=False, indent=2, default=str)
    except Exception:
        pass


def call_with_bounded_retry(chatfn, agent, messages, provenance_path, temperature=0.3):
    """有界重试：transient/ambiguous 最多 MAX_TRANSIENT_RETRIES 次重试；permanent 立即上抛。"""
    last = None
    for attempt in range(MAX_TRANSIENT_RETRIES + 1):
        try:
            out = chatfn(agent, messages, temperature=temperature)
            if attempt:
                record_attempt(provenance_path, {
                    "event": "recovered", "attempt": attempt + 1,
                    "model": (agent or {}).get("model"), "provider": (agent or {}).get("provider")})
            return out
        except BaseException as e:                                  # noqa: BLE001
            cls, msg = classify_provider_failure(e)
            last = e
            record_attempt(provenance_path, {
                "event": "provider_failure", "classification": cls, "attempt": attempt + 1,
                "max_attempts": MAX_TRANSIENT_RETRIES + 1,
                "model": (agent or {}).get("model"), "provider": (agent or {}).get("provider"),
                "error": msg})
            if cls == "permanent" or attempt >= MAX_TRANSIENT_RETRIES:
                raise
            time.sleep(RETRY_BACKOFF_S * (attempt + 1))
    raise last
'''

io.open(os.path.join(BASE, "provider_policy.py"), "w", encoding="utf-8",
        newline="\n").write(POLICY)

# --- project_pipeline：改为转发到 provider_policy（保留原有名字，避免调用点变更） ---
P = os.path.join(BASE, "project_pipeline.py")
s = io.open(P, encoding="utf-8").read()
if "import provider_policy as _pp_policy" not in s:
    i = s.index("import json")
    j = s.index("\n", i) + 1
    s = s[:j] + "import provider_policy as _pp_policy\n" + s[j:]
OLD_IMPL_START = "\n# ---------------- bounded provider-failure resilience ----------------"
if OLD_IMPL_START in s:
    s = s[:s.index(OLD_IMPL_START)].rstrip("\n") + '''

# ---------------- bounded provider-failure resilience（转发到单一权威 provider_policy） ----------------

MAX_TRANSIENT_RETRIES = _pp_policy.MAX_TRANSIENT_RETRIES
TRANSIENT_MARKERS = _pp_policy.TRANSIENT_MARKERS
PERMANENT_MARKERS = _pp_policy.PERMANENT_MARKERS


def classify_provider_failure(exc):
    return _pp_policy.classify_provider_failure(exc)


def call_with_bounded_retry(chatfn, agent, messages, run_dir, temperature=0.3):
    path = os.path.join(str(run_dir), "provider-retry-provenance.json")
    return _pp_policy.call_with_bounded_retry(chatfn, agent, messages, path, temperature)
'''
ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)

# --- worker_runtime：改为引用 provider_policy（不再向上依赖） ---
W = os.path.join(BASE, "worker_runtime.py")
w = io.open(W, encoding="utf-8").read()
OLD_POLICY = """def _provider_retry_policy():
    \"\"\"从唯一实现处取回 taxonomy + bounded retry（避免 VDC/Planner/Worker 三套 policy 漂移）。\"\"\"
    import project_pipeline as _pp
    return _pp.classify_provider_failure, _pp.call_with_bounded_retry, _pp.MAX_TRANSIENT_RETRIES"""
NEW_POLICY = """def _provider_retry_policy():
    \"\"\"从**低层共享模块**取回 taxonomy + bounded retry（单一权威；不向上依赖组合层）。\"\"\"
    import provider_policy as _pol
    return _pol.classify_provider_failure, _pol.call_with_bounded_retry, _pol.MAX_TRANSIENT_RETRIES"""
assert w.count(OLD_POLICY) == 1, "worker policy anchor"
w = w.replace(OLD_POLICY, NEW_POLICY, 1)
ast.parse(w)
io.open(W, "w", encoding="utf-8", newline="\n").write(w)

for f in ("provider_policy.py", "project_pipeline.py", "worker_runtime.py"):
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
