"""修正测试签名并跑回归（代码补丁已生效）。"""

import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import worker_runtime as wr

cls, retry, maxr = wr._provider_retry_policy()
assert maxr == 2
assert cls(RuntimeError("RemoteDisconnected('x')"))[0] == "ambiguous"
assert cls(RuntimeError("BAD_SHAPE: x"))[0] == "permanent"

n = {"c": 0}


def _flaky(agent, messages, temperature=0.3, **kw):
    n["c"] += 1
    if n["c"] == 1:
        raise RuntimeError("UNKNOWN: RemoteDisconnected('closed')")
    return {"ok": True}


prov = os.path.join(BASE, "_tmp_worker_prov.json")
out = retry(_flaky, {"model": "m"}, [{"role": "user", "content": "x"}], prov, temperature=0.2)
assert out == {"ok": True} and n["c"] == 2
print("[check] worker boundary: transient recovered via shared policy, attempts =", n["c"])

nb = {"c": 0}


def _bad(agent, messages, temperature=0.3, **kw):
    nb["c"] += 1
    raise RuntimeError("BAD_SHAPE: bad")


try:
    retry(_bad, {"model": "m"}, [], prov)
except RuntimeError:
    pass
assert nb["c"] == 1, "permanent must not be retried"
print("[check] permanent not retried on worker boundary")
if os.path.exists(prov):
    os.remove(prov)

io.open(os.path.join(BASE, "test_phase4b_worker_provider_retry.py"), "w",
        encoding="utf-8", newline="\n").write('''"""Worker provider 边界复用统一 retry policy（R32 first false）。"""

import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


def test_single_shared_policy():
    cls, retry, maxr = wr._provider_retry_policy()
    assert maxr == 2
    assert cls(RuntimeError("Read timed out."))[0] == "transient"
    assert cls(RuntimeError("UNKNOWN: RemoteDisconnected('x')"))[0] == "ambiguous"
    assert cls(RuntimeError("BAD_SHAPE: x"))[0] == "permanent"
    assert cls(RuntimeError("unknown thing"))[0] == "permanent"


def test_worker_gateway_call_is_wrapped_by_shared_policy():
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "worker_runtime.py"), encoding="utf-8").read()
    assert "_provider_retry_policy()" in src
    assert "_retry(lambda _a, _m" in src


def test_transient_recovered_on_worker_boundary(tmp_path):
    cls, retry, maxr = wr._provider_retry_policy()
    n = {"c": 0}

    def _flaky(agent, messages, temperature=0.3, **kw):
        n["c"] += 1
        if n["c"] == 1:
            raise RuntimeError("UNKNOWN: RemoteDisconnected('closed')")
        return {"ok": True}

    out = retry(_flaky, {"model": "m"}, [], os.path.join(str(tmp_path), "p.json"))
    assert out == {"ok": True} and n["c"] == 2


def test_permanent_not_retried_on_worker_boundary(tmp_path):
    cls, retry, maxr = wr._provider_retry_policy()
    n = {"c": 0}

    def _bad(agent, messages, temperature=0.3, **kw):
        n["c"] += 1
        raise RuntimeError("BAD_SHAPE: bad")

    with pytest.raises(RuntimeError):
        retry(_bad, {"model": "m"}, [], os.path.join(str(tmp_path), "p.json"))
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
