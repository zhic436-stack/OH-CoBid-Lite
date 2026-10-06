"""bounded provider-failure resilience：分类 + 有界重试 + provenance。"""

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
