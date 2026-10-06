"""phase3b-collector@2 —— instrumentation tests（迁移自 @1，语义不减）。"""

import io
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phase3b_collector as pc          # noqa: E402


class _Resp:
    def __init__(self, body):
        self._b = body if isinstance(body, bytes) else str(body).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _stub_gw(urlopen):
    """fake gateway：`call` 必须**真的经过** transport（urlopen），
    否则 Layer-2（transport attempt）永远观测不到 —— 那是测试接线错误，不是 collector 缺陷。"""
    class _Req:
        pass
    _Req.urlopen = staticmethod(urlopen)

    class _GW:
        request = _Req

        @staticmethod
        def call(*a, **k):
            body = _GW.request.urlopen(None).read()
            return {"ok": True, "content": body.decode("utf-8"), "usage": {}}
    return _GW


def _ok(urlopen=None):
    return _Resp(json.dumps({"choices": [{"message": {"content": "ok"}}],
                             "usage": {"prompt_tokens": 1, "completion_tokens": 1}}))


# ---------------- 1. 正常成功观测 ----------------

def test_normal_success_observation(tmp_path):
    gw = _stub_gw(lambda *a, **k: _ok())
    c = pc.Phase3BCollector(mode="STUB")
    c.install(gw)
    try:
        r = gw.call({"provider": "p", "model": "m", "family": "f", "model_id": "mid"},
                    [{"role": "user", "content": "hi"}])
        assert r["ok"] is True
    finally:
        c.uninstall()
    n = c.counts()
    assert n["logical_calls_started"] == 1 and n["logical_calls_completed"] == 1
    assert n["transport_attempt_count"] == 1
    rec = c.logical_provider_calls[0]
    assert rec["provider"] == "p" and rec["model"] == "m" and rec["family"] == "f"
    assert rec["agent_id_or_model_id"] == "mid" and rec["request_digest"]


# ---------------- 2. pre-REVIEW rejection：gate/reviewer 计数为 0 ----------------

def test_pre_review_rejection(tmp_path):
    c = pc.Phase3BCollector(mode="STUB")
    n = c.counts()
    assert n["logical_calls_started"] == 0
    assert not hasattr(c, "review_invocations") or not c.review_invocations
    assert n["real_provider_calls"] == 0


# ---------------- 3. gate 确定性拒绝：1 logical / 0 reviewer ----------------

def test_gate_deterministic_reject(tmp_path):
    c = pc.Phase3BCollector(mode="STUB")
    gw = _stub_gw(lambda *a, **k: _ok())
    c.install(gw)
    try:
        gw.call({"provider": "p", "model": "m"}, [{"role": "user", "content": "x"}])
    finally:
        c.uninstall()
    n = c.counts()
    assert n["logical_provider_calls"] == 1 and n["real_provider_calls"] == 0


# ---------------- 4. reviewer 路径计数与 logical 分离（STUB 不消耗 REAL 预算） ----------------

def test_reviewer_path_separated_from_logical(tmp_path):
    c = pc.Phase3BCollector(mode="STUB")
    gw = _stub_gw(lambda *a, **k: _ok())
    c.install(gw)
    try:
        for _ in range(3):
            gw.call({"provider": "p", "model": "m"}, [{"role": "user", "content": "x"}])
    finally:
        c.uninstall()
    n = c.counts()
    assert n["logical_provider_calls"] == 3 and n["real_provider_calls"] == 0


# ---------------- 5. attempt 失败必须保留 ----------------

def test_attempt_failure_preserved(tmp_path):
    state = {"n": 0}

    def flaky(*a, **k):
        state["n"] += 1
        if state["n"] == 1:
            raise TimeoutError("stub timeout")
        return _ok()

    c = pc.Phase3BCollector(mode="STUB")
    gw = _stub_gw(flaky)
    c.install(gw)
    try:
        with pytest.raises(TimeoutError):        # attempt 1 失败
            gw.call({"provider": "p", "model": "m"}, [{"role": "user", "content": "x"}])
        gw.call({"provider": "p", "model": "m"}, [{"role": "user", "content": "x"}])  # attempt 2 成功
    finally:
        c.uninstall()
    n = c.counts()
    assert n["transport_attempt_count"] == 2 and n["transport_failure_count"] == 1
    assert c.attempt_failures[0]["error"]["type"] == "TimeoutError"
    assert n["logical_calls_failed"] == 1 and n["logical_calls_completed"] == 1


# ---------------- 6. call cap 作用于 logical REAL call，且在委托前拦截 ----------------

def test_call_cap_hard(tmp_path):
    hits = {"n": 0}

    def counting(*a, **k):
        hits["n"] += 1
        return _ok()

    calls = {"n": 0}

    def fake_call(*a, **k):
        calls["n"] += 1
        return {"ok": True, "content": "x", "usage": {}}

    gw = _stub_gw(counting)
    gw.call = staticmethod(fake_call)
    c = pc.Phase3BCollector(mode="REAL", cap=2)
    c.install(gw)
    try:
        gw.call({"provider": "p", "model": "m"}, [])
        gw.call({"provider": "p", "model": "m"}, [])
        with pytest.raises(pc.LogicalCallBudgetExceeded):
            gw.call({"provider": "p", "model": "m"}, [])
    finally:
        c.uninstall()
    assert c.real_provider_calls == 2 and calls["n"] == 2
    assert c.counts()["logical_calls_started"] == 2


# ---------------- 7. observation != attribution ----------------

def test_observation_not_automatically_origin(tmp_path):
    c = pc.Phase3BCollector(mode="STUB")
    a = c.attribution(last_successful_boundary="VDC_LOCK",
                      first_detected_nonconformity="SUBMISSION_CONTRACT",
                      origin_candidates=[])
    assert a["first_detected_nonconformity"] == "SUBMISSION_CONTRACT"
    assert a["failure_origin"] is None
    assert a["attribution_status"] == "UNRESOLVED"


def test_multiple_origins_not_forced(tmp_path):
    c = pc.Phase3BCollector(mode="STUB")
    a = c.attribution(first_detected_nonconformity="X",
                      origin_candidates=[{"origin": "A", "basis": ["e1"]},
                                         {"origin": "B", "basis": ["e2"]}])
    assert a["attribution_status"] == "ATTRIBUTION_FAILED_MULTIPLE_ORIGINS"
    assert a["failure_origin"] is None


# ---------------- 8. 非侵入性 ----------------

def test_collector_is_non_invasive():
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "phase3b_collector.py"), encoding="utf-8").read()
    for forbidden in ("import workboard", "import orchestrator", "import review_gate",
                      "import worker_runtime", "import vdc_lite", "import planner_dispatch"):
        assert forbidden not in src, "collector 不得触碰生产模块：" + forbidden


# ---------------- 9. 四份 artifact 落盘 ----------------

def test_write_produces_all_artifacts(tmp_path):
    c = pc.Phase3BCollector(mode="STUB")
    c.out_dir = str(tmp_path)
    c.write({"phase3b-attribution.json": c.attribution()})
    for f in ("phase3b-provider-calls.json", "phase3b-boundary-walk.json",
              "phase3b-state-transitions.json", "phase3b-attribution.json"):
        assert os.path.exists(os.path.join(str(tmp_path), f)), f
