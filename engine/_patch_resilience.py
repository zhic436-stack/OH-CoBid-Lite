"""bounded provider-failure resilience（R30 first false：EXTERNAL_PROVIDER_TRANSIENT_DISCONNECT）。"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "project_pipeline.py")
s = io.open(P, encoding="utf-8").read()

HELPER = '''

# ---------------- bounded provider-failure resilience ----------------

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


def _record_provider_attempt(run_dir, rec):
    try:
        path = os.path.join(str(run_dir), "provider-retry-provenance.json")
        hist = []
        if os.path.exists(path):
            hist = json.load(io.open(path, encoding="utf-8")) or []
        hist.append(rec)
        _write(path, hist)
    except Exception:
        pass


def call_with_bounded_retry(chatfn, agent, messages, run_dir, temperature=0.3):
    """有界重试：transient/ambiguous ⇒ 最多 MAX_TRANSIENT_RETRIES 次重试；permanent ⇒ 立即上抛。

    重试不产生重复 side effect（失败调用没有响应）；每次尝试都留 provenance。
    """
    last = None
    for attempt in range(MAX_TRANSIENT_RETRIES + 1):
        try:
            out = chatfn(agent, messages, temperature=temperature)
            if attempt:
                _record_provider_attempt(run_dir, {
                    "event": "recovered", "attempt": attempt + 1,
                    "model": agent.get("model"), "provider": agent.get("provider")})
            return out
        except BaseException as e:                                  # noqa: BLE001
            cls, msg = classify_provider_failure(e)
            last = e
            _record_provider_attempt(run_dir, {
                "event": "provider_failure", "classification": cls, "attempt": attempt + 1,
                "max_attempts": MAX_TRANSIENT_RETRIES + 1,
                "model": agent.get("model"), "provider": agent.get("provider"), "error": msg})
            if cls == "permanent" or attempt >= MAX_TRANSIENT_RETRIES:
                raise
            time.sleep(RETRY_BACKOFF_S * (attempt + 1))
    raise last
'''

if "def call_with_bounded_retry" not in s:
    s = s.rstrip("\n") + HELPER

OLD = "        return vdc_run.make_chat()(agent, messages, temperature=temperature)"
assert s.count(OLD) == 1, "chat call site"
NEW = ("        return call_with_bounded_retry(vdc_run.make_chat(), agent, messages, run_dir,\n"
       "                                      temperature=temperature)")
s = s.replace(OLD, NEW, 1)

if "\nimport time\n" not in s.split("def ")[0]:
    i = s.index("import json")
    j = s.index("\n", i) + 1
    s = s[:j] + "import time\n" + s[j:]

ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] bounded provider resilience; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-300:] if r.returncode else ""))

sys.path.insert(0, BASE)
import project_pipeline as pp

cases = [("UNKNOWN: RemoteDisconnected('Remote end closed connection without response')", "ambiguous"),
         ("ConnectionResetError(10054)", "transient"),
         ("Read timed out.", "transient"),
         ("HTTP 503 Service Unavailable", "transient"),
         ("BAD_SHAPE: 响应体不含 choices", "permanent"),
         ("HTTP 401 invalid_api_key", "permanent"),
         ("totally unknown thing", "permanent")]
for msg, want in cases:
    got, _ = pp.classify_provider_failure(RuntimeError(msg))
    assert got == want, (msg, got, want)
print("[check] classification OK")

import tempfile
tmp = tempfile.mkdtemp(prefix="prov_")
n = {"c": 0}


def _always_transient(agent, messages, temperature=0.3):
    n["c"] += 1
    raise RuntimeError("UNKNOWN: RemoteDisconnected('closed')")


try:
    pp.call_with_bounded_retry(_always_transient, {"model": "m"}, [{"role": "user"}], tmp)
except RuntimeError:
    pass
assert n["c"] == pp.MAX_TRANSIENT_RETRIES + 1, n
print("[check] bounded attempts =", n["c"])

n2 = {"c": 0}


def _flaky(agent, messages, temperature=0.3):
    n2["c"] += 1
    if n2["c"] == 1:
        raise RuntimeError("Read timed out.")
    return ({"action": "list_dir"}, {"prompt_tokens": 1})


out = pp.call_with_bounded_retry(_flaky, {"model": "m"}, [{"role": "user"}], tmp)
assert out[0]["action"] == "list_dir" and n2["c"] == 2
print("[check] transient recovered on retry; provenance recorded")

n3 = {"c": 0}


def _permanent(agent, messages, temperature=0.3):
    n3["c"] += 1
    raise RuntimeError("BAD_SHAPE: 响应体不含 choices")


try:
    pp.call_with_bounded_retry(_permanent, {"model": "m"}, [{"role": "user"}], tmp)
except RuntimeError:
    pass
assert n3["c"] == 1, "permanent must not be retried"
print("[check] permanent failure not retried")

io.open(os.path.join(BASE, "test_phase4b_provider_resilience.py"), "w",
        encoding="utf-8", newline="\n").write('''"""bounded provider-failure resilience：分类 + 有界重试 + provenance。"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_pipeline as pp


def test_classification_transient_ambiguous_permanent():
    f = pp.classify_provider_failure
    assert f(RuntimeError("UNKNOWN: RemoteDisconnected('closed')"))[0] == "ambiguous"
    assert f(RuntimeError("ConnectionResetError(10054)"))[0] == "transient"
    assert f(RuntimeError("Read timed out."))[0] == "transient"
    assert f(RuntimeError("HTTP 503 Service Unavailable"))[0] == "transient"
    assert f(RuntimeError("BAD_SHAPE: bad"))[0] == "permanent"
    assert f(RuntimeError("HTTP 401 invalid_api_key"))[0] == "permanent"
    assert f(RuntimeError("unknown"))[0] == "permanent"


def test_retry_is_bounded_and_provenance_recorded(tmp_path):
    n = {"c": 0}

    def _boom(agent, messages, temperature=0.3):
        n["c"] += 1
        raise RuntimeError("UNKNOWN: RemoteDisconnected('closed')")

    with pytest.raises(RuntimeError):
        pp.call_with_bounded_retry(_boom, {"model": "m"}, [], str(tmp_path))
    assert n["c"] == pp.MAX_TRANSIENT_RETRIES + 1
    rec = json.load(open(os.path.join(str(tmp_path), "provider-retry-provenance.json"),
                         encoding="utf-8"))
    assert len(rec) == pp.MAX_TRANSIENT_RETRIES + 1
    assert rec[0]["classification"] == "ambiguous"


def test_transient_recovered_and_marked(tmp_path):
    n = {"c": 0}

    def _flaky(agent, messages, temperature=0.3):
        n["c"] += 1
        if n["c"] == 1:
            raise RuntimeError("Read timed out.")
        return ({"ok": True}, {})

    out = pp.call_with_bounded_retry(_flaky, {"model": "m"}, [], str(tmp_path))
    assert out[0] == {"ok": True} and n["c"] == 2
    rec = json.load(open(os.path.join(str(tmp_path), "provider-retry-provenance.json"),
                         encoding="utf-8"))
    assert rec[-1]["event"] == "recovered"


def test_permanent_failure_not_retried(tmp_path):
    n = {"c": 0}

    def _bad(agent, messages, temperature=0.3):
        n["c"] += 1
        raise RuntimeError("BAD_SHAPE: bad")

    with pytest.raises(RuntimeError):
        pp.call_with_bounded_retry(_bad, {"model": "m"}, [], str(tmp_path))
    assert n["c"] == 1
''')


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
