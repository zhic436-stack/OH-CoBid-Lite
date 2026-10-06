"""R32 first false 修复：Worker 真实 gateway.call 边界复用**同一套** provider retry policy。

不新建 authority、不造第二套 policy：直接复用 `project_pipeline.classify_provider_failure` /
`call_with_bounded_retry`（单一实现），仅把它的执行点补到 Worker 子进程的 provider 边界。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()

# 1) 单一 policy 的复用入口 + provenance 位置（worker 侧）
HELPER = '''

# ---- Worker provider 边界复用统一 retry policy（R32） ----

WORKER_PROVIDER_PROVENANCE = os.path.join(os.getcwd(), "worker-provider-retry-provenance.json")


def _provider_retry_policy():
    """从唯一实现处取回 taxonomy + bounded retry（避免 VDC/Planner/Worker 三套 policy 漂移）。"""
    import project_pipeline as _pp
    return _pp.classify_provider_failure, _pp.call_with_bounded_retry, _pp.MAX_TRANSIENT_RETRIES
'''

if "def _provider_retry_policy" not in s:
    s = s.rstrip("\n") + HELPER

# 2) 覆盖 Worker provider 调用
OLD = "        res = gateway.call(agent, messages, temperature=temperature, max_tokens=3000, retries=1)\n"
if s.count(OLD) != 1:
    import re
    m = re.search(r"\n(\s*)res = gateway\.call\(agent, messages[^\n]*\n", s)
    assert m, "gateway.call site not found"
    OLD = m.group(0)[1:]
    indent = m.group(1)
else:
    indent = "        "
NEW = (indent + "_cls, _retry, _maxr = _provider_retry_policy()\n"
       + indent + "res = _retry(lambda _a, _m, temperature=0.2: gateway.call(\n"
       + indent + "    _a, _m, temperature=temperature, max_tokens=3000, retries=1),\n"
       + indent + "    agent, messages, WORKER_PROVIDER_PROVENANCE, temperature=temperature)\n")
s = s.replace(OLD, NEW, 1)

ast.parse(s)
io.open(W, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] worker provider boundary uses shared retry policy; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-300:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

cls, retry, maxr = wr._provider_retry_policy()
assert maxr == 2 and cls(RuntimeError("RemoteDisconnected('x')"))[0] == "ambiguous"
n = {"c": 0}


def _flaky(agent, messages, temperature=0.3, **kw):
    n["c"] += 1
    if n["c"] == 1:
        raise RuntimeError("UNKNOWN: RemoteDisconnected('closed')")
    return {"ok": True, "content": "x", "usage": {"input": 1, "output": 1}}


out = retry(_flaky, {"model": "m"}, os.path.join(BASE, "_tmp_worker_prov.json"), temperature=0.2)
assert out["ok"] is True and n["c"] == 2
print("[check] worker-side transient recovered via the SAME policy:", n["c"], "attempts")

io.open(os.path.join(BASE, "test_phase4b_worker_provider_retry.py"), "w",
        encoding="utf-8", newline="\n").write('''"""Worker provider 边界复用统一 retry policy（R32 first false）。"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


def test_worker_uses_shared_policy_not_a_second_one():
    cls, retry, maxr = wr._provider_retry_policy()
    assert maxr == wr.ExecutionProgressGovernor.__module__ and False or maxr == 2
    assert cls(RuntimeError("Read timed out."))[0] == "transient"
    assert cls(RuntimeError("BAD_SHAPE: x"))[0] == "permanent"


def test_worker_gateway_call_is_wrapped(tmp_path):
    import io as _io
    src = _io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "worker_runtime.py"), encoding="utf-8").read()
    assert "_provider_retry_policy()" in src
    assert "_retry(lambda _a, _m" in src


def test_transient_recovered_on_worker_boundary():
    cls, retry, maxr = wr._provider_retry_policy()
    n = {"c": 0}

    def _flaky(agent, messages, temperature=0.3, **kw):
        n["c"] += 1
        if n["c"] == 1:
            raise RuntimeError("UNKNOWN: RemoteDisconnected('closed')")
        return {"ok": True}

    out = retry(_flaky, {"model": "m"}, os.path.join(str(tmp_path), "p.json"), temperature=0.2)
    assert out == {"ok": True} and n["c"] == 2


def test_permanent_not_retried_on_worker_boundary(tmp_path):
    cls, retry, maxr = wr._provider_retry_policy()
    n = {"c": 0}

    def _bad(agent, messages, temperature=0.3, **kw):
        n["c"] += 1
        raise RuntimeError("BAD_SHAPE: bad")

    import pytest
    with pytest.raises(RuntimeError):
        retry(_bad, {"model": "m"}, os.path.join(str(tmp_path), "p.json"))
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
