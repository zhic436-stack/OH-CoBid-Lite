"""Phase 3B 专用 evidence collector（非侵入）。

只允许：observe / wrap / count / hash / persist / classify / enforce call cap。
**不得**改变任何 production authority 语义（claim、task state、ReviewGate decision、
terminal derivation、Planner/Worker/provider 输出、capability validation）。

设计要点：
  - 通过**包装** `gateway.request.urlopen` 观察真实 provider attempt，其余全部委托原实现；
  - 每个 attempt 都留证（成功与失败**都**记），保留 `attempt_failures[]`；
  - `review_gate_invocations` 与 `reviewer_provider_calls` **独立计数**并可归属到 task；
  - call cap 在**真实 transport 之前**检查，触顶即抛 `CallBudgetExhausted`；
  - `first_detected_nonconformity`（observation）与 `failure_origin`（claim）**永不自动等同**。

零新增第三方依赖。
"""

import hashlib
import io
import json
import os
import time

COLLECTOR_VERSION = "phase3b-collector@1"
ABSOLUTE_REAL_PROVIDER_CALL_CAP = 30


class CallBudgetExhausted(Exception):
    """真实 provider 调用预算触顶 —— 必须在 transport 之前抛出。"""


def _digest(obj):
    if isinstance(obj, bytes):
        b = obj
    elif isinstance(obj, str):
        b = obj.encode("utf-8")
    else:
        b = json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(b).hexdigest()


class Phase3BCollector:
    def __init__(self, *, run_id, parent_preflight_freeze_digest, out_dir,
                 cap=ABSOLUTE_REAL_PROVIDER_CALL_CAP, delegate=None):
        self.run_id = run_id
        self.parent = parent_preflight_freeze_digest
        self.out_dir = out_dir
        self.cap = int(cap)
        self.delegate = delegate                     # 真实 transport（None ⇒ 未装）
        self.attempts = []
        self.attempt_failures = []
        self.boundaries = []
        self.review_invocations = []                 # (task_id)
        self.reviewer_calls = []                     # (task_id)
        self.terminal_observations = []              # 只观察，不决定
        self.budget_exhausted = False
        self.opaque_retry = False
        self._logical = 0
        self._task_ctx = None      # harness 用 set_task_context 绑定真实 board task_id
        self.started_at = time.strftime("%Y-%m-%d %H:%M:%S")

    # ---------- provider attempt 观测（唯一侵入点：包装，不改变行为）----------
    def wrap(self, orig):
        """返回一个 urlopen 兼容包装：先查预算，再委托原实现，无论成败都留证。"""
        def _wrapped(req, timeout=None):
            if len(self.attempts) >= self.cap:
                self.budget_exhausted = True
                raise CallBudgetExhausted(
                    "CALL_BUDGET_EXHAUSTED: cap=%d reached before transport" % self.cap)
            self._logical += 1
            cid = "call-%04d" % self._logical
            aid = cid + "-a1"
            meta = self._peek(req)
            t0 = time.time()
            rec = {"logical_call_id": cid, "attempt_id": aid, "role": meta.get("role"),
                   "task_id": self._task_ctx,
                   "task_marker": meta.get("task_marker"),
                   "task_id_source": ("BOARD_CONTEXT" if self._task_ctx
                                      else "PROMPT_MARKER"),
                   "provider": meta.get("provider"),
                   "model": meta.get("model"), "start": t0, "status": None,
                   "error_type": None, "error_message_digest": None,
                   "response_present": False, "raw_response_digest": None,
                   "provider_reported_usage": None}
            try:
                resp = orig(req, timeout=timeout) if timeout is not None else orig(req)
            except BaseException as e:                                  # noqa: BLE001
                rec.update({"status": "FAILED", "error_type": type(e).__name__,
                            "error_message_digest": _digest(str(e)[:400]),
                            "end": time.time()})
                self.attempts.append(rec)
                self.attempt_failures.append(dict(rec))
                raise
            body = None
            try:
                body = resp.read()
            except Exception:                                          # noqa: BLE001
                pass
            rec.update({"status": "OK", "response_present": body is not None,
                        "raw_response_digest": _digest(body) if body is not None else None,
                        "end": time.time()})
            self.attempts.append(rec)
            # usage 只取 provider 实际报告值（不按文本长度伪造）
            if body is not None:
                try:
                    j = json.loads(body.decode("utf-8"))
                    u = j.get("usage")
                    if isinstance(u, dict):
                        rec["provider_reported_usage"] = {
                            "input_tokens": u.get("prompt_tokens"),
                            "output_tokens": u.get("completion_tokens"),
                            "total_tokens": u.get("total_tokens")}
                    elif u is None:
                        rec["provider_reported_usage"] = "UNKNOWN"
                except Exception:                                      # noqa: BLE001
                    rec["provider_reported_usage"] = "UNKNOWN"
            return resp
        return _wrapped

    @staticmethod
    def _peek(req):
        """从请求体读 role/model/provider 线索；读不到就 UNKNOWN，不猜。"""
        out = {"role": "WORKER", "model": None, "provider": None, "task_marker": None}
        try:
            body = json.loads(getattr(req, "data", b"{}").decode("utf-8"))
            msgs = body.get("messages") or []
            sysmsg = str((msgs[0] or {}).get("content") or "")
            if "REVIEWER" in sysmsg.upper() or "P1-D" in sysmsg:
                out["role"] = "REVIEWER"
            elif "PLANNER" in sysmsg.upper() or "P1-A" in sysmsg:
                out["role"] = "PLANNER"
            elif "PROPOSER" in sysmsg.upper() or "CRITIC" in sysmsg.upper():
                out["role"] = "VDC"
            out["model"] = body.get("model")
            out["provider"] = (getattr(req, "host", None) or "").split(":")[0] or None
            for m in msgs:
                c = str((m or {}).get("content") or "")
                if "TASK-" in c:
                    out["task_marker"] = next((tok.strip("：: ,") for tok in c.split()
                                               if tok.startswith("TASK-")), None)
                    break
        except Exception:                                              # noqa: BLE001
            pass
        return out

    def set_task_context(self, task_id):
        """由 harness 在调用前后绑定真实 board task_id；不猜。"""
        self._task_ctx = task_id

    # ---------- boundary walk ----------
    def boundary(self, boundary_id, *, task_id=None, authority=None, predicate=None,
                 result=None, input_refs=None, output_refs=None, causal_parents=None):
        rec = {"boundary_id": boundary_id, "task_id": task_id, "authority": authority,
               "predicate": predicate, "predicate_result": result,
               "input_refs": input_refs or [], "output_refs": output_refs or [],
               "causal_parents": causal_parents or [], "timestamp": time.time()}
        self.boundaries.append(rec)
        return rec

    def note_terminal(self, status):
        """只观察生产终态，绝不决定它。"""
        self.terminal_observations.append({"status": status, "at": time.time()})

    # ---------- review 两个计数（严格分开）----------
    def note_review_gate(self, task_id):
        self.review_invocations.append(task_id)

    def note_reviewer_provider_call(self, task_id):
        self.reviewer_calls.append(task_id)

    # ---------- observation ≠ attribution ----------
    def attribution(self, *, last_successful_boundary=None,
                    first_detected_nonconformity=None, origin_candidates=None,
                    basis=None):
        """origin_candidates: [{origin, source_class, basis:[...], explains:[...]}]。

        没有足够 basis 时**不产生 origin** —— 观测不能被自动当作因果。
        """
        cands = origin_candidates or []
        enough = [c for c in cands if c.get("basis")]
        status, origin = "UNRESOLVED", None
        if len(enough) == 1:
            origin, status = enough[0]["origin"], "PROVEN"
        elif len(enough) > 1:
            # 互不解释才叫 multiple origins；互相解释的由调用方先行归并
            status = "ATTRIBUTION_FAILED_MULTIPLE_ORIGINS"
        return {"phase3b_run_id": self.run_id,
                "parent_preflight_freeze_digest": self.parent,
                "last_successful_boundary": last_successful_boundary,
                "first_detected_nonconformity": first_detected_nonconformity,
                "failure_origin": origin,
                "failure_stage": (enough[0].get("stage") if len(enough) == 1 else None),
                "failure_code": (enough[0].get("code") if len(enough) == 1 else None),
                "attribution_status": status,
                "basis": basis or [],
                "downstream_effects": [c for c in cands if not c.get("basis")],
                "review_gate_invoked": bool(self.review_invocations),
                "reviewer_provider_called": bool(self.reviewer_calls),
                "attribution_limitation": ("OPAQUE_PROVIDER_RETRY" if self.opaque_retry
                                           else None)}

    # ---------- 落盘 ----------
    def counts(self):
        return {"provider_attempts": len(self.attempts),
                "attempt_failures": len(self.attempt_failures),
                "review_gate_invocations": len(self.review_invocations),
                "reviewer_provider_calls": len(self.reviewer_calls),
                "by_role": {r: len([a for a in self.attempts if a.get("role") == r])
                            for r in sorted({a.get("role") for a in self.attempts})}}

    def write(self, extra=None):
        os.makedirs(self.out_dir, exist_ok=True)

        def _w(name, obj):
            p = os.path.join(self.out_dir, name)
            with io.open(p, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=2, default=str)
            return p

        head = {"phase3b_run_id": self.run_id,
                "parent_preflight_freeze_digest": self.parent,
                "collector_version": COLLECTOR_VERSION,
                "started_at": self.started_at}
        _w("phase3b-provider-calls.json",
           dict(head, attempts=self.attempts, attempt_failures=self.attempt_failures,
                counts=self.counts(), cap=self.cap,
                budget_exhausted=self.budget_exhausted))
        _w("phase3b-boundary-walk.json", dict(head, boundary_walk=self.boundaries))
        _w("phase3b-state-transitions.json",
           dict(head, review_gate_invocations=self.review_invocations,
                reviewer_provider_calls=self.reviewer_calls,
                terminal_observations=self.terminal_observations))
        if extra:
            for n, o in extra.items():
                _w(n, dict(head, **o) if isinstance(o, dict) else o)
        return self.counts()
