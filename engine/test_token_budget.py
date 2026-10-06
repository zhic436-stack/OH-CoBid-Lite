"""test_token_budget.py —— 0-1B Token Budget Policy（SHADOW）验收测试

判据（用户 2026-09-24 发令）：
  1. 三层预算都存在：reply / task / run
  2. 第一阶段 enforcement 恒为 shadow：**任何情况下都不中止**
  3. 限额未知时 would_warn / would_abort 必须是 unknown，不能是 false
  4. 不内置魔数：限额只能来自策略文件；没有就是 unknown
  5. 策略写 enforce 也要降级为 shadow 并留痕
  6. 进展统计的权威来源是 observation 事件（动作事件没有 ok，照它统计会全判失败）
  7. progress / recon 分类正确：read 类不算进展
  8. 干跑指标（最长无进展连续调用数 / 该段 token / 全程无进展 token）数值正确
  9. 基线累积只做分布，**不自动生成阈值**；样本不足要显式说明
 10. 坏输入不抛异常；本模块 0 次模型调用、无出网能力

全部离线、无网络、无第三方依赖。
"""

import json
import os
import tempfile

import token_budget as tb


def _w(path, obj):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


def _src(records):
    return [{"source": "test", "path": "", "run_id": records[0]["run_id"] if records else "",
             "records": records, "replays": 0, "step_network_calls": 0, "warnings": [],
             "meta": {}, "counts": {}}]


def rec(run_id, call_id, tin, tout, agent="a", task_id=None):
    r = {"schema_version": 1, "call_id": call_id, "source": "test", "run_id": run_id,
         "step_id": "worker", "seq": 1, "stage": "worker", "role": "worker", "agent_id": agent,
         "family": "f", "model": "m", "request_id": None, "input_tokens": tin,
         "output_tokens": tout, "provider_cache_read_tokens": None, "memo_hit": False,
         "prompt_chars": None, "prompt_messages": None, "content_chars": None,
         "prompt_prefix_hashes": None, "prompt_fingerprint": None, "scope_id": run_id + "|" + run_id}
    if task_id:
        r["task_id"] = task_id
    return r


def policy_with(soft=None, hard=None, mode="shadow", per_scope=None):
    return {"mode": mode, "limits": {"reply": {"soft": None, "hard": None, "per_scope": {}},
                                     "task": {"soft": soft, "hard": hard,
                                              "per_scope": per_scope or {}},
                                     "run": {"soft": None, "hard": None, "per_scope": {}}},
            "warnings": [], "source": "<inline>"}


# ---------- 1. 三层都在 ----------

def test_layers_present():
    rep = tb.evaluate(_src([rec("R1", "c1", 100, 10)]), policy_with())
    for layer in tb.LAYERS:
        assert layer in rep and rep[layer]
    assert rep["task"][0]["used_tokens"] == 110
    assert rep["run"][0]["used_tokens"] == 110
    assert rep["reply"][0]["used_tokens"] == 110


def test_task_and_run_are_cumulative():
    recs = [rec("R1", "c1", 100, 10), rec("R1", "c2", 200, 20), rec("R2", "c3", 7, 1)]
    rep = tb.evaluate(_src(recs), policy_with())
    by = {b["scope_id"]: b for b in rep["run"]}
    assert by["R1"]["used_tokens"] == 330 and by["R1"]["calls"] == 2
    assert by["R2"]["used_tokens"] == 8
    t = {b["scope_id"]: b for b in rep["task"]}
    assert t["R1/R1"]["used_tokens"] == 330


# ---------- 2 / 3. shadow 永不中止；未知限额不得写 false ----------

def test_shadow_never_aborts_even_far_over_hard_limit():
    rep = tb.evaluate(_src([rec("R1", "c1", 999999, 1)]),
                      policy_with(soft=100, hard=200))
    b = [x for x in rep["task"]][0]
    assert b["would_warn"] is True and b["would_abort"] is True
    assert b["enforced"] is False
    assert b["action"] == "observe", "shadow 阶段绝不能出现 abort"
    assert rep["enforcement"] == "shadow"


def test_unknown_limits_yield_unknown_not_false():
    rep = tb.evaluate(_src([rec("R1", "c1", 100, 10)]), policy_with())
    b = rep["task"][0]
    assert b["soft_limit_candidate"] == tb.ta.UNKNOWN
    assert b["hard_limit_candidate"] == tb.ta.UNKNOWN
    assert b["would_warn"] == tb.ta.UNKNOWN
    assert b["would_abort"] == tb.ta.UNKNOWN
    assert b["limit_source"] == "none"


def test_no_action_abort_anywhere():
    rep = tb.evaluate(_src([rec("R1", "c1", 10 ** 7, 10 ** 6)]), policy_with(soft=1, hard=2))
    for layer in tb.LAYERS:
        for b in rep[layer]:
            assert b["action"] == "observe"
            assert b["enforced"] is False


# ---------- 4 / 5. 不内置魔数；enforce 降级 ----------

def test_policy_file_absent_means_all_unknown():
    with tempfile.TemporaryDirectory() as t:
        pol = tb.load_policy(os.path.join(t, "nope.json"))
        assert pol["mode"] == tb.MODE_SHADOW
        assert all(pol["limits"][l]["soft"] is None for l in tb.LAYERS)
        assert any("没有策略文件" in w for w in pol["warnings"])


def test_shipped_policy_file_has_no_magic_numbers():
    here = os.path.dirname(os.path.abspath(tb.__file__))
    p = os.path.join(here, "budget_policy.json")
    assert os.path.exists(p), "必须随仓库提供默认策略文件"
    doc = json.load(open(p, encoding="utf-8"))
    assert doc["mode"] == "shadow"
    for layer in tb.LAYERS:
        assert doc["limits"][layer]["soft"] is None
        assert doc["limits"][layer]["hard"] is None
    assert "禁止拍脑袋" in doc["_note"] or "禁止" in doc["_note"]


def test_enforce_request_is_downgraded_with_trace():
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "pol.json")
        _w(p, {"mode": "enforce", "limits": {"task": {"soft": 10, "hard": 20}}})
        pol = tb.load_policy(p)
        assert pol["mode"] == tb.MODE_SHADOW
        assert pol["mode_requested"] == tb.MODE_ENFORCE
        assert any("降级" in w for w in pol["warnings"])


def test_per_scope_override_beats_layer_default():
    pol = policy_with(soft=1000, hard=2000, per_scope={"R1/T1": {"soft": 50, "hard": 60}})
    recs = [rec("R1", "c1", 70, 0)]
    src = _src(recs)
    src[0]["records"][0]["task_id"] = "T1"
    rep = tb.evaluate(src, pol)
    b = [x for x in rep["task"] if x["scope_id"] == "R1/T1"][0]
    assert b["soft_limit_candidate"] == 50 and b["hard_limit_candidate"] == 60
    assert b["limit_source"] == "per_scope"
    assert b["would_abort"] is True


# ---------- 6 / 7 / 8. 进展统计 ----------

def make_worker(t, calls, actions_per_call, log_dir_name="log", extra_events=()):
    """actions_per_call: [[(kind, ok), ...], ...]，与 calls 一一对应。"""
    log = os.path.join(t, log_dir_name)
    seq = 0
    for i, (tin, tout) in enumerate(calls, 1):
        seq += 1
        _w(os.path.join(log, "events", "%04d-model_call.json" % seq),
           {"event_id": "%04d-model_call" % seq, "kind": "model_call",
            "payload": {"step": i, "chars": 10,
                        "usage": {"prompt_tokens": tin, "completion_tokens": tout}}})
        for (kind, ok) in actions_per_call[i - 1]:
            seq += 1
            _w(os.path.join(log, "events", "%04d-observation.json" % seq),
               {"event_id": "%04d-observation" % seq, "kind": "observation",
                "payload": {"action": kind,
                            "result": {"kind": kind, "ok": ok}}})
    for ev in extra_events:
        seq += 1
        _w(os.path.join(log, "events", "%04d-%s.json" % (seq, ev.get("kind"))), ev)
    res = os.path.join(t, "result.json")
    _w(res, {"task_id": "T1", "agent": "deepseek-chat", "status": "SUBMITTED",
             "calls": len(calls), "steps": len(calls), "log_dir": log,
             "tokens_in": sum(c[0] for c in calls), "tokens_out": sum(c[1] for c in calls)})
    return res


def test_action_events_alone_are_not_progress_regression():
    """动作事件（list_dir / write_file ...）没有 ok；若照它统计会把每次动作都误判成失败。"""
    with tempfile.TemporaryDirectory() as t:
        log = os.path.join(t, "log")
        _w(os.path.join(log, "events", "0001-model_call.json"),
           {"event_id": "0001-model_call", "kind": "model_call",
            "payload": {"step": 1, "usage": {"prompt_tokens": 100, "completion_tokens": 5}}})
        _w(os.path.join(log, "events", "0002-write_file.json"),
           {"event_id": "0002-write_file", "kind": "write_file",
            "payload": {"path": "a.py", "bytes": 10}})
        res = os.path.join(t, "result.json")
        _w(res, {"task_id": "T1", "agent": "a", "status": "SUBMITTED", "log_dir": log})
        prog = tb.worker_progress(res)
        assert prog["failed_events"] == 0, "动作事件不能被当成失败"
        assert prog["progress_events"] == 0, "动作事件本身不是权威结果"


def test_progress_vs_recon_classification():
    with tempfile.TemporaryDirectory() as t:
        res = make_worker(
            t,
            calls=[(792, 10), (837, 14), (901, 19), (1010, 19), (1344, 20), (2294, 131),
                   (2505, 25), (2605, 79)],
            actions_per_call=[[("list_dir", True)], [("list_dir", True)], [("read_file", True)],
                              [("read_file", True)], [("read_file", True)], [("write_file", True)],
                              [("run_command", True)], []],
            extra_events=[{"kind": "task_finished",
                           "payload": {"agent": "deepseek-chat", "changed_resources": ["x"],
                                       "evidence_results": [{"evidence": "pytest", "passed": True}]}}])
        prog = tb.worker_progress(res)
        assert prog["recon_events"] == 5, "read/list_dir 只能算侦察"
        assert prog["progress_events"] == 3, "write_file + run_command + submit 才算进展"
        assert prog["failed_events"] == 0
        assert prog["evidence_passed"] == 1
        ds = tb.dry_streak(prog["calls"])
        assert ds["max_calls_without_progress"] == 5
        # 前 5 次调用的 (in+out) 之和
        assert ds["tokens_in_longest_dry_streak"] == (792 + 10) + (837 + 14) + (901 + 19) + (1010 + 19) + (1344 + 20)
        assert ds["tokens_spent_without_progress"] == ds["tokens_in_longest_dry_streak"]
        assert ds["progress_calls"] == 3


def test_failed_actions_counted_as_failed_not_progress():
    with tempfile.TemporaryDirectory() as t:
        res = make_worker(t, calls=[(100, 5), (200, 6)],
                          actions_per_call=[[("read_file", False)], [("write_file", False)]])
        prog = tb.worker_progress(res)
        assert prog["failed_events"] == 2
        assert prog["progress_events"] == 0 and prog["recon_events"] == 0
        ds = tb.dry_streak(prog["calls"])
        assert ds["max_calls_without_progress"] == 2


# ---------- 9. 基线只做分布，不自动定线 ----------

def test_baseline_distribution_never_invents_limits():
    rows = [{"layer": "task", "scope_id": "R%d" % i, "used_tokens": i * 100, "calls": 1}
            for i in range(1, 26)]
    d = tb.observed_distribution(rows, "task")
    assert d["n"] == 25 and d["min"] == 100 and d["max"] == 2500
    assert d["samples_sufficient"] is True
    assert "soft" not in d and "hard" not in d, "分布不得自动变成阈值"


def test_baseline_insufficient_samples_flagged():
    d = tb.observed_distribution([{"layer": "run", "scope_id": "R1", "used_tokens": 5, "calls": 1}], "run")
    assert d["n"] == 1 and d["samples_sufficient"] is False
    assert d["min_samples_required"] == tb.MIN_BASELINE_SAMPLES


def test_baseline_roundtrip():
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "nested", "token_baseline.jsonl")
        rep = tb.evaluate(_src([rec("R1", "c1", 100, 10)]), policy_with())
        n = tb.record_baseline(p, tb.baseline_rows(rep))
        assert n == 3  # reply + task + run
        with open(p, "a", encoding="utf-8") as f:
            f.write("broken\n")
        rows = tb.read_baseline(p)
        assert len(rows) == 3
        assert tb.observed_distribution(rows, "task")["max"] == 110


# ---------- 10. 坏输入不抛；无出网能力 ----------

def test_broken_inputs_never_raise():
    with tempfile.TemporaryDirectory() as t:
        assert tb.worker_progress(os.path.join(t, "missing.json"))["calls"] == []
        res = os.path.join(t, "r.json")
        _w(res, {"task_id": "T1", "log_dir": os.path.join(t, "no-events")})
        prog = tb.worker_progress(res)
        assert prog["calls"] == []
        assert any("没有事件日志目录" in w for w in prog["warnings"])
        with open(os.path.join(t, "bad.json"), "w", encoding="utf-8") as f:
            f.write("{oops")
        assert tb.worker_progress(os.path.join(t, "bad.json"))["calls"] == []
        rep = tb.evaluate(_src([]), policy_with())
        assert tb.render(rep)


def test_no_network_capability_and_zero_model_calls():
    here = os.path.dirname(os.path.abspath(tb.__file__))
    src = open(os.path.join(here, "token_budget.py"), encoding="utf-8").read()
    for forbidden in ("import socket", "import urllib", "import http.client",
                      "import requests", "subprocess"):
        assert forbidden not in src
    rep = tb.evaluate(_src([rec("R1", "c1", 1, 1)]), policy_with())
    assert "accounting_calls" not in rep  # 预算层不冒充计量层的字段
    assert rep["enforcement"] == "shadow"
