"""Worker provider 边界复用统一 retry policy（R32 first false）。"""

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
