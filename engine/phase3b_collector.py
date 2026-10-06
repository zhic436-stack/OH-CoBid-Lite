"""phase3b-collector@2 —— Phase 3B 专用两层 instrumentation（无 execution authority）。

Layer 1  gateway.call(entry, messages, **kw)      = logical provider call authority
Layer 2  gateway.request.urlopen(req, timeout=..) = transport attempt telemetry

real_provider_calls    = REAL mode 下通过预算 gate 后实际委托 original gateway.call 的 logical call 数
logical_provider_calls = 所有 logical calls（含 STUB）；transport_attempts = urlopen 调用次数

铁律：只 observe/wrap/count/hash/persist/enforce cap；不实现 retry（retry 属 canonical gateway.call）；
不吞异常、不改 canonical 返回值；install/uninstall 可逆且复原为同一 callable 对象；
request_digest 仅 provenance、secret-free。

Self-test: python phase3b_collector.py --self-test（7 项 deterministic，零网络）
"""

import argparse
import contextvars
import hashlib
import io
import json
import os
import sys
import time
from contextlib import contextmanager

CONTRACT = "phase3b-collector@2"
REAL_LOGICAL_CALL_CAP = 30
STUB, REAL = "STUB", "REAL"

_CTX = contextvars.ContextVar("phase3b_logical_ctx", default=None)


class LogicalCallBudgetExceeded(Exception):
    """REAL logical call 预算触顶 —— 必须在委托 original gateway.call 之前抛出。"""


def _digest(obj):
    if isinstance(obj, bytes):
        b = obj
    elif isinstance(obj, str):
        b = obj.encode("utf-8")
    else:
        b = json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(b).hexdigest()


class Phase3BCollector:
    def __init__(self, *, mode=STUB, cap=REAL_LOGICAL_CALL_CAP):
        assert mode in (STUB, REAL), mode
        self.mode = mode
        self.cap = int(cap)
        self.logical_provider_calls = []
        self.transport_attempts = []
        self.attempt_failures = []
        self.real_provider_calls = 0
        self.logical_calls_started = 0
        self.logical_calls_completed = 0
        self.logical_calls_failed = 0
        self._n = 0
        self._attempt_ix = {}
        self._task = {"role": None, "task_id": None, "task_marker": None}
        self._installed = False
        self._gw = None
        self._orig_call = None
        self._orig_urlopen = None

    def set_task_context(self, *, role=None, task_id=None, task_marker=None):
        self._task = {"role": role, "task_id": task_id, "task_marker": task_marker}

    def clear_task_context(self):
        self._task = {"role": None, "task_id": None, "task_marker": None}

    @contextmanager
    def task_context(self, *, role=None, task_id=None, task_marker=None):
        prev = dict(self._task)
        self.set_task_context(role=role, task_id=task_id, task_marker=task_marker)
        try:
            yield
        finally:
            self._task = prev

    def install(self, gateway_module):
        assert not self._installed, "already installed"
        self._gw = gateway_module
        self._orig_call = gateway_module.call
        self._orig_urlopen = gateway_module.request.urlopen

        def _logical(*a, **kw):
            if self.mode == REAL:
                if self.real_provider_calls >= self.cap:
                    raise LogicalCallBudgetExceeded(
                        "REAL logical call cap %d reached; original gateway.call NOT invoked"
                        % self.cap)
                self.real_provider_calls += 1
            self._n += 1
            lcid = "lc-%04d" % self._n
            entry = (a[0] if a else kw.get("entry")) or {}
            messages = a[1] if len(a) > 1 else kw.get("messages")
            rec = {"logical_call_id": lcid, "transport_mode": self.mode,
                   "role": self._task["role"], "task_id": self._task["task_id"],
                   "task_marker": self._task["task_marker"],
                   "provider": entry.get("provider", entry.get("agent_id")),
                   "model": entry.get("model"), "family": entry.get("family"),
                   "agent_id_or_model_id": entry.get("model_id") or entry.get("agent_id"),
                   "request_digest": _digest(messages) if messages is not None else None,
                   "started_at": time.time(), "ended_at": None, "ok": None,
                   "content_digest": None, "usage": None, "usage_detail": None,
                   "latency_ms": None, "error": None}
            self.logical_calls_started += 1
            self.logical_provider_calls.append(rec)
            self._attempt_ix[lcid] = 0
            tok = _CTX.set(rec)
            try:
                res = self._orig_call(*a, **kw)
            except BaseException as e:
                rec.update({"ok": False, "ended_at": time.time(),
                            "latency_ms": int((((rec["ended_at"] or time.time()) - rec["started_at"])) * 1000),
                            "error": {"type": type(e).__name__, "message": str(e)[:300]}})
                self.logical_calls_failed += 1
                raise
            finally:
                _CTX.reset(tok)
            rec.update({"ok": bool((res or {}).get("ok")), "ended_at": time.time(),
                        "latency_ms": int((((rec["ended_at"] or time.time()) - rec["started_at"])) * 1000),
                        "content_digest": _digest((res or {}).get("content") or ""),
                        "usage": (res or {}).get("usage"),
                        "usage_detail": (res or {}).get("usage_detail")})
            if rec["ok"]:
                self.logical_calls_completed += 1
            else:
                self.logical_calls_failed += 1
            return res

        def _attempt(req, timeout=None, **kw):
            ctx = _CTX.get()
            pid = ctx["logical_call_id"] if ctx else None
            self._attempt_ix[pid] = self._attempt_ix.get(pid, 0) + 1
            rec = {"transport_attempt_id": "ta-%04d" % (len(self.transport_attempts) + 1),
                   "parent_logical_call_id": pid,
                   "attempt_index": self._attempt_ix[pid],
                   "started_at": time.time(), "ended_at": None,
                   "status": "OK", "http_status": None, "error": None}
            self.transport_attempts.append(rec)
            try:
                out = (self._orig_urlopen(req, timeout=timeout) if timeout is not None
                       else self._orig_urlopen(req))
            except BaseException as e:
                rec.update({"status": "FAILED", "ended_at": time.time(),
                            "http_status": getattr(e, "code", None),
                            "error": {"type": type(e).__name__, "message": str(e)[:200]}})
                self.attempt_failures.append(dict(rec))
                raise
            rec["ended_at"] = time.time()
            return out

        gateway_module.call = _logical
        gateway_module.request.urlopen = _attempt
        self._installed = True
        return self

    def uninstall(self):
        if self._installed and self._gw is not None:
            self._gw.call = self._orig_call
            self._gw.request.urlopen = self._orig_urlopen
            self._installed = False
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.uninstall()
        return False

    def counts(self):
        return {"contract": CONTRACT, "transport_mode": self.mode,
                "logical_calls_started": self.logical_calls_started,
                "logical_calls_completed": self.logical_calls_completed,
                "logical_calls_failed": self.logical_calls_failed,
                "logical_provider_calls": len(self.logical_provider_calls),
                "transport_attempt_count": len(self.transport_attempts),
                "transport_failure_count": len(self.attempt_failures),
                "real_provider_calls": self.real_provider_calls, "cap": self.cap}


class _Resp:
    def __init__(self, body):
        self._b = body

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _ok_body(content="hello"):
    return json.dumps({"choices": [{"message": {"content": content}}],
                       "usage": {"prompt_tokens": 5, "completion_tokens": 2,
                                 "total_tokens": 7}}).encode("utf-8")


def _entry():
    return {"base_url": "http://stub.invalid/v1", "api_key": "STUB-KEY-NOT-REAL",
            "provider": "stubprov", "model": "stub-model", "family": "stub-fam",
            "model_id": "stub-model"}


def _self_test():
    import urllib.error
    import gateway

    res = {}
    orig_uo = gateway.request.urlopen

    c = Phase3BCollector(mode=STUB)
    try:
        gateway.request.urlopen = lambda req, timeout=None: _Resp(_ok_body())
        c.install(gateway)
        r = gateway.call(_entry(), [{"role": "user", "content": "hi"}])
        n = c.counts()
        res["T1_basic_success"] = (bool(r.get("ok")) and n["logical_calls_started"] == 1
                                   and n["transport_attempt_count"] == 1)
    finally:
        c.uninstall()
        gateway.request.urlopen = orig_uo
    res["T1_detail"] = c.counts()

    res["T2_retry_visibility"] = False
    res["T3_parent_association"] = False
    for mk in ("urlerror", "http503"):
        c2 = Phase3BCollector(mode=STUB)
        orig_uo2 = gateway.request.urlopen
        orig_sleep = time.sleep
        state = {"n": 0}

        def flaky(req, timeout=None, mk=mk, state=state):
            state["n"] += 1
            if state["n"] == 1:
                if mk == "urlerror":
                    raise urllib.error.URLError("stub timeout")
                raise urllib.error.HTTPError("http://stub.invalid", 503, "busy", {},
                                            io.BytesIO(b"stub 503"))
            return _Resp(_ok_body())

        try:
            gateway.request.urlopen = flaky
            c2.install(gateway)
            time.sleep = lambda *_a, **_k: None
            r2 = gateway.call(_entry(), [{"role": "user", "content": "hi"}])
        finally:
            time.sleep = orig_sleep
            c2.uninstall()
            gateway.request.urlopen = orig_uo2
        n2 = c2.counts()
        if (bool(r2.get("ok")) and n2["logical_calls_started"] == 1
                and n2["transport_attempt_count"] == 2
                and n2["transport_failure_count"] == 1):
            res["T2_retry_visibility"] = True
            res["T2_detail"] = {"injector": mk, **n2}
            pids = {a["parent_logical_call_id"] for a in c2.transport_attempts}
            res["T3_parent_association"] = (len(pids) == 1 and None not in pids
                                            and pids == {c2.logical_provider_calls[0]
                                                         ["logical_call_id"]})
            break
    res.setdefault("T2_detail", "no retryable injector produced 2 attempts")

    c4 = Phase3BCollector(mode=STUB)
    try:
        gateway.request.urlopen = lambda req, timeout=None: _Resp(_ok_body())
        c4.install(gateway)
        for _ in range(5):
            gateway.call(_entry(), [{"role": "user", "content": "hi"}])
    finally:
        c4.uninstall()
        gateway.request.urlopen = orig_uo
    res["T4_stub_budget_isolation"] = (c4.counts()["real_provider_calls"] == 0
                                      and c4.counts()["logical_calls_started"] == 5)

    class _FakeGW:
        class request:
            urlopen = staticmethod(lambda *a, **k: _Resp(b"{}"))
        call = staticmethod(lambda *a, **k: {"ok": True, "content": "x", "usage": {}})

    fg = _FakeGW()
    c5 = Phase3BCollector(mode=REAL, cap=30)
    blocked = False
    try:
        c5.install(fg)
        for _ in range(30):
            fg.call(_entry(), [])
        try:
            fg.call(_entry(), [])
        except LogicalCallBudgetExceeded:
            blocked = True
    finally:
        c5.uninstall()
    res["T5_real_cap"] = (blocked and c5.real_provider_calls == 30
                          and c5.counts()["logical_calls_started"] == 30)

    class _BoomGW:
        class request:
            urlopen = staticmethod(lambda *a, **k: _Resp(b"{}"))
        call = staticmethod(lambda *a, **k: (_ for _ in ()).throw(ValueError("boom")))

    bg = _BoomGW()
    c6 = Phase3BCollector(mode=STUB)
    escaped = None
    try:
        c6.install(bg)
        try:
            bg.call(_entry(), [])
        except BaseException as e:
            escaped = e
    finally:
        c6.uninstall()
    res["T6_exception_preservation"] = (isinstance(escaped, ValueError)
                                        and c6.counts()["logical_calls_failed"] == 1
                                        and c6.logical_provider_calls[0]["error"]["type"]
                                        == "ValueError")

    c7 = Phase3BCollector(mode=STUB)
    before_call, before_uo = gateway.call, gateway.request.urlopen
    c7.install(gateway)
    c7.uninstall()
    res["T7_uninstall_restoration"] = (gateway.call is before_call
                                       and gateway.request.urlopen is before_uo)

    names = ["T1_basic_success", "T2_retry_visibility", "T3_parent_association",
             "T4_stub_budget_isolation", "T5_real_cap", "T6_exception_preservation",
             "T7_uninstall_restoration"]
    res["contract"] = CONTRACT
    res["self_test"] = "%d/7 PASS" % sum(1 for n in names if res.get(n) is True)
    res["all_pass"] = all(res.get(n) is True for n in names)
    res["real_provider_calls"] = 0
    res["network_real_calls"] = 0
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        out = _self_test()
        out["file"] = os.path.abspath(__file__)
        out["sha256"] = hashlib.sha256(io.open(__file__, "rb").read()).hexdigest()
        print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
        sys.exit(0 if out["all_pass"] else 1)
    ap.error("use --self-test")
    # ---------- observation != attribution（纯证据整形；本模块无执行 authority） ----------
    def attribution(self, *, last_successful_boundary=None,
                    first_detected_nonconformity=None, origin_candidates=None,
                    basis=None):
        """`first_detected_nonconformity` 是 observation；`failure_origin` 是 claim。
        证据不足时**不产生 origin** —— 观测绝不自动升格为因果。"""
        cands = origin_candidates or []
        enough = [c for c in cands if c.get("basis")]
        status, origin, stage, code = "UNRESOLVED", None, None, None
        if len(enough) == 1:
            origin, status = enough[0]["origin"], "PROVEN"
            stage, code = enough[0].get("stage"), enough[0].get("code")
        elif len(enough) > 1:
            status = "ATTRIBUTION_FAILED_MULTIPLE_ORIGINS"
        return {"last_successful_boundary": last_successful_boundary,
                "first_detected_nonconformity": first_detected_nonconformity,
                "failure_origin": origin, "failure_stage": stage, "failure_code": code,
                "attribution_status": status, "basis": basis or [],
                "downstream_effects": [c for c in cands if not c.get("basis")]}


# ---------- observation != attribution / 落盘（@2 契约补全；非执行 authority） ----------

def _attribution(self, *, last_successful_boundary=None,
                 first_detected_nonconformity=None, origin_candidates=None, basis=None):
    """first_detected_nonconformity 是 observation；failure_origin 是 claim。"""
    cands = origin_candidates or []
    enough = [c for c in cands if c.get("basis")]
    status, origin, stage, code = "UNRESOLVED", None, None, None
    if len(enough) == 1:
        origin, status = enough[0]["origin"], "PROVEN"
        stage, code = enough[0].get("stage"), enough[0].get("code")
    elif len(enough) > 1:
        status = "ATTRIBUTION_FAILED_MULTIPLE_ORIGINS"
    return {"last_successful_boundary": last_successful_boundary,
            "first_detected_nonconformity": first_detected_nonconformity,
            "failure_origin": origin, "failure_stage": stage, "failure_code": code,
            "attribution_status": status, "basis": basis or [],
            "downstream_effects": [c for c in cands if not c.get("basis")]}


def _write(self, extra=None):
    out = getattr(self, "out_dir", None) or os.path.join(os.getcwd(), "results", "phase3b-r1")
    os.makedirs(out, exist_ok=True)

    def _w(name, obj):
        p = os.path.join(out, name)
        with io.open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2, default=str)
        return p

    head = {"contract": CONTRACT, "transport_mode": self.mode}
    _w("phase3b-provider-calls.json",
       dict(head, logical_provider_calls=self.logical_provider_calls,
            transport_attempts=self.transport_attempts,
            attempt_failures=self.attempt_failures, counts=self.counts()))
    _w("phase3b-boundary-walk.json", dict(head, boundary_walk=[]))
    _w("phase3b-state-transitions.json", dict(head, transitions=[]))
    for n, o in (extra or {}).items():
        _w(n, dict(head, **o) if isinstance(o, dict) else o)
    return self.counts()


Phase3BCollector.attribution = _attribution
Phase3BCollector.write = _write
