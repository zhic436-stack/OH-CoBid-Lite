"""test_token_account.py —— 0-1A Token Accounting 的预登记验收测试

判据在写实现之前登记（用户 2026-09-24 发令），共 10 条：
  1. 每次真实模型调用都有唯一 accounting record
  2. P0 memo replay 明确记为 replay，不得重复计入 network token
  3. 能按 run / stage / agent / role / family / model 聚合
  4. provider 返回 cache tokens 时原样记；不返回时写 unknown，不能填 0
  5. memo hit 与 provider cache hit 分开
  6. prefix stability 明确标 estimated
  7. 输入/输出 token 与原 P0 ledger 可逐条对账
  8. accounting 本身 0 新增模型调用
  9. accounting 失败不影响 VDC 判定结果（计量层不取得裁决权）
 10. 旧 run 没有新字段时必须能兼容读取，不能破坏 P0 resume

全部离线、无网络、无第三方依赖。
"""

import json
import os
import shutil
import sys
import tempfile

import token_account as ta


def _w(path, obj):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


def make_journal(root, run_id="R1", calls=None, steps=None, result=None):
    """造一个 P0 风格 run 目录。calls 形如 [(step_id, agent_id, family, model, tin, tout), ...]"""
    rd = os.path.join(root, run_id)
    _w(os.path.join(rd, "manifest.json"),
       {"run_id": run_id, "status": "DONE", "schema_version": 1, "workflow_fingerprint": "fp"})
    for i, st in enumerate(steps or [], 1):
        _w(os.path.join(rd, "steps", "%04d-%s.json" % (i, st.get("step_id"))), st)
    for i, c in enumerate(calls or [], 1):
        step_id, agent_id, family, model, tin, tout = c[:6]
        extra = c[6] if len(c) > 6 else {}
        usage = {}
        if tin is not None:
            usage["prompt_tokens"] = tin
        if tout is not None:
            usage["completion_tokens"] = tout
        usage.update(extra)
        _w(os.path.join(rd, "calls", "k%02d.json" % i),
           {"schema_version": 1, "run_id": run_id, "key": "k%02d" % i, "step_id": step_id,
            "agent_id": agent_id, "model": model, "family": family, "request_id": "req-%d" % i,
            "usage": usage, "content": "x" * 10, "checksum": "c"})
    if result is not None:
        _w(os.path.join(rd, "result.json"), result)
    return rd


TEAM_STEP = {"step_id": "team_built", "extra": {"calls": 0, "replayed": 0},
             "state_after": {"team": {"level": 1, "planner": "gpt-5.5", "critics": ["deepseek-chat"],
                                      "critic_families": ["deepseek"], "verifiers": ["glm-4-flash"],
                                      "heterogeneity_degraded": False}}}


def build_report(root, **kw):
    return ta.build(ta.collect(**kw))


# ---------- 1. 唯一记录 ----------

def test_01_one_unique_record_per_call():
    with tempfile.TemporaryDirectory() as t:
        calls = [("planner_done", "gpt-5.5", "openai-gpt", "gpt-5.5", 100, 10),
                 ("critics_done", "deepseek-chat", "deepseek", "deepseek-chat", 200, 20),
                 ("critics_done", "deepseek-chat", "deepseek", "deepseek-chat", 200, 20)]
        rd = make_journal(t, calls=calls, steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[rd])
        assert rep["calls"] == 3
        ids = []
        for s in ta.records_from_journal(rd)["records"]:
            ids.append(s["call_id"])
        assert len(ids) == len(set(ids)), "call_id 必须唯一"
        assert not [w for w in rep["warnings"] if "重复" in w]


# ---------- 2. memo replay 不得重复计入 network token ----------

def test_02_memo_replay_not_counted_as_network_tokens():
    """steps 里的 calls/replayed 是进程内累计计数器：求和得 3 是错的，必须用 result.recovery。"""
    with tempfile.TemporaryDirectory() as t:
        calls = [("bootstrap", "gpt-5.5", "openai-gpt", "gpt-5.5", 1000, 100),
                 ("planner_done", "deepseek-chat", "deepseek", "deepseek-chat", 500, 50)]
        steps = [TEAM_STEP,
                 {"step_id": "planner_done", "extra": {"calls": 1, "replayed": 0}},
                 {"step_id": "critics_done", "extra": {"calls": 1, "replayed": 1}},
                 {"step_id": "evidence_done", "extra": {"calls": 5, "replayed": 1}},
                 {"step_id": "lock", "extra": {"calls": 5, "replayed": 1}}]
        result = {"state": "LOCK_RESOLVED", "execution_allowed": True, "ledger": [],
                  "recovery": {"calls_replayed_from_journal": 1, "calls_this_process": 5}}
        rd = make_journal(t, calls=calls, steps=steps, result=result)
        rep = build_report(t, run_dirs=[rd])
        assert rep["memo_replays"] == 1, "必须以 result.recovery.calls_replayed_from_journal 为准"
        assert rep["network_calls"] == 2
        assert rep["input_tokens"] == 1500, "network token 只算真正出网的调用"


# ---------- 3. 聚合维度 ----------

def test_03_aggregate_by_run_stage_agent_role_family_model():
    with tempfile.TemporaryDirectory() as t:
        calls = [("bootstrap", "gpt-5.5", "openai-gpt", "gpt-5.5", 100, 10),
                 ("planner_done", "deepseek-chat", "deepseek", "deepseek-chat", 200, 20),
                 ("critics_done", "glm-4-flash", "zhipu-glm", "glm-4-flash", 300, 30)]
        rd = make_journal(t, calls=calls, steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[rd])
        assert set(rep["by_role"]) == {"planner", "critic", "verifier"}
        assert rep["by_role"]["planner"]["input_tokens"] == 100
        assert rep["by_role"]["verifier"]["input_tokens"] == 300
        assert rep["by_stage"]["planning"]["calls"] == 1
        assert rep["by_stage"]["critique"]["calls"] == 1
        assert rep["by_stage"]["verification"]["calls"] == 1
        assert rep["by_agent"]["glm-4-flash"]["calls"] == 1
        assert rep["by_family"]["deepseek"]["input_tokens"] == 200
        assert rep["by_model"]["gpt-5.5"]["output_tokens"] == 10
        assert rep["by_step"]["bootstrap"]["calls"] == 1


def test_03b_stage_follows_role_not_step_id():
    """已证事实：planner 的调用落在 step_id='bootstrap'、verifier 的落在 'critics_done'。
    stage 必须由 role 决定，否则会把 verifier 误报成 critique。"""
    with tempfile.TemporaryDirectory() as t:
        calls = [("critics_done", "glm-4-flash", "zhipu-glm", "glm-4-flash", 300, 30)]
        rd = make_journal(t, calls=calls, steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[rd])
        assert rep["by_role"]["verifier"]["calls"] == 1
        assert rep["by_stage"]["verification"]["calls"] == 1
        assert "critique" not in rep["by_stage"]


# ---------- 4. provider cache：不知道就是 unknown ----------

def test_04_provider_cache_unknown_never_zero():
    with tempfile.TemporaryDirectory() as t:
        calls = [("bootstrap", "gpt-5.5", "openai-gpt", "gpt-5.5", 100, 10)]
        rd = make_journal(t, calls=calls, steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[rd])
        assert rep["provider_cache_read_tokens"] == ta.UNKNOWN
        assert rep["provider_cache_read_rate"] == ta.UNKNOWN
        assert "0/1" in rep["provider_cache_read_coverage"]

        calls2 = [("bootstrap", "gpt-5.5", "openai-gpt", "gpt-5.5", 100, 10,
                   {"prompt_tokens_details": {"cached_tokens": 64}})]
        rd2 = make_journal(t, run_id="R2", calls=calls2, steps=[TEAM_STEP])
        rep2 = build_report(t, run_dirs=[rd2])
        assert rep2["provider_cache_read_tokens"] == 64
        assert rep2["provider_cache_read_rate"] == 0.64


# ---------- 5. memo 与 provider cache 必须分开 ----------

def test_05_memo_and_provider_cache_are_separate_fields():
    with tempfile.TemporaryDirectory() as t:
        calls = [("bootstrap", "gpt-5.5", "openai-gpt", "gpt-5.5", 100, 10)]
        rd = make_journal(t, calls=calls, steps=[TEAM_STEP],
                          result={"recovery": {"calls_replayed_from_journal": 2}})
        rep = build_report(t, run_dirs=[rd])
        assert rep["memo_hit_rate"] == round(2 / 3.0, 4)
        assert rep["memo_hit_rate"] != rep["provider_cache_read_rate"]
        assert "cache_hit_rate" not in rep, "禁止出现合并口径的单一缓存命中率"
        assert "combined_cache_hit_rate" not in rep


# ---------- 6. prefix stability 必须是 estimated ----------

def test_06_prefix_stability_is_estimated_and_unknown_without_prompt():
    with tempfile.TemporaryDirectory() as t:
        calls = [("bootstrap", "gpt-5.5", "openai-gpt", "gpt-5.5", 100, 10)]
        rd = make_journal(t, calls=calls, steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[rd])
        assert "estimated_prefix_stability" in rep
        assert rep["estimated_prefix_stability"] == ta.UNKNOWN
        assert rep["prefix_stability_append_only"] == ta.UNKNOWN
        assert "没有 prompt_prefix_hashes" in rep["prefix_stability_basis"]


def test_06b_prefix_stability_computed_when_hashes_present():
    recs = [ta._new_record(agent_id="a", input_tokens=10, prompt_prefix_hashes=["s1", "m1"]),
            ta._new_record(agent_id="a", input_tokens=20, prompt_prefix_hashes=["s1", "m1", "m2"]),
            ta._new_record(agent_id="a", input_tokens=30, prompt_prefix_hashes=["s1", "m1", "m2", "m3"])]
    out = ta.estimate_prefix_stability(recs)
    assert out["prefix_stability_pairs"] == 2
    # 口径：最长公共前缀消息数 ÷ 本次消息数，逐对取均值
    # 对1 = 2/3，对2 = 3/4 → 均值 0.7083
    assert out["estimated_prefix_stability"] == round((2 / 3.0 + 3 / 4.0) / 2, 4)
    # 纪律体检：两次都是「上一次是本次完整前缀」→ 1.0
    assert out["prefix_stability_append_only"] == 1.0


# ---------- 7. 与 P0 ledger 逐条对账 ----------

def test_07_reconciles_with_ledger_line_by_line():
    with tempfile.TemporaryDirectory() as t:
        calls = [("bootstrap", "gpt-5.5", "openai-gpt", "gpt-5.5", 100, 11),
                 ("planner_done", "deepseek-chat", "deepseek", "deepseek-chat", 200, 22)]
        rd = make_journal(t, calls=calls, steps=[TEAM_STEP])
        src = ta.records_from_journal(rd)
        ledger_in = 0
        ledger_out = 0
        for name in sorted(os.listdir(os.path.join(rd, "calls"))):
            c = json.load(open(os.path.join(rd, "calls", name), encoding="utf-8"))
            ledger_in += c["usage"]["prompt_tokens"]
            ledger_out += c["usage"]["completion_tokens"]
        assert sum(r["input_tokens"] for r in src["records"]) == ledger_in == 300
        assert sum(r["output_tokens"] for r in src["records"]) == ledger_out == 33
        assert len(src["records"]) == len(os.listdir(os.path.join(rd, "calls")))


# ---------- 8. 计量层本身 0 次模型调用 ----------

def test_08_accounting_makes_zero_model_calls():
    with tempfile.TemporaryDirectory() as t:
        rd = make_journal(t, calls=[("bootstrap", "gpt-5.5", "openai-gpt", "gpt-5.5", 1, 1)],
                          steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[rd])
        assert rep["accounting_calls"] == 0
    here = os.path.dirname(os.path.abspath(ta.__file__))
    src = open(os.path.join(here, "token_account.py"), encoding="utf-8").read()
    for forbidden in ("import socket", "import urllib", "import http.client",
                      "import requests", "import gateway", "subprocess"):
        assert forbidden not in src, "计量层不得具备出网/起进程能力：" + forbidden


# ---------- 9. 失败不影响判定 ----------

def test_09_broken_inputs_never_raise():
    with tempfile.TemporaryDirectory() as t:
        rep = build_report(t, run_dirs=[os.path.join(t, "does-not-exist")])
        assert rep["calls"] == 0
        assert any("目录不存在" in w for w in rep["warnings"])

        rd = make_journal(t, run_id="BAD", calls=[("bootstrap", "a", "f", "m", 1, 1)],
                          steps=[TEAM_STEP])
        with open(os.path.join(rd, "calls", "k01.json"), "w", encoding="utf-8") as f:
            f.write("{ this is not json")
        os.makedirs(os.path.join(rd, "calls"), exist_ok=True)
        _w(os.path.join(rd, "calls", "k99.json"), ["not", "a", "dict"])
        rep2 = build_report(t, run_dirs=[rd])
        assert rep2["calls"] == 0
        assert len(rep2["warnings"]) >= 2


def test_09a_wrong_directory_level_is_warned_not_silently_zero():
    with tempfile.TemporaryDirectory() as t:
        make_journal(t, run_id="R1", calls=[("bootstrap", "a", "f", "m", 1, 1)], steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[t])  # 传了父目录，不是 run 目录本身
        assert rep["calls"] == 0
        assert any("看起来不是 run 目录" in w for w in rep["warnings"]), "静默 0 记录是不可接受的"


def test_09b_render_never_raises_on_empty_report():
    rep = ta.build(ta.collect())
    text = ta.render(rep)
    assert "RUN TOKEN ACCOUNT" in text
    assert "unknown" in text


# ---------- 10. 旧 run 没有新字段也能读 ----------

def test_10_legacy_records_without_new_fields():
    with tempfile.TemporaryDirectory() as t:
        rd = make_journal(t, calls=[("bootstrap", "gpt-5.5", "openai-gpt", "gpt-5.5", 100, 10)],
                          steps=[TEAM_STEP])
        # 把一个 call 削成「旧格式」：没有 request_id / family，也没有任何新字段
        p = os.path.join(rd, "calls", "k01.json")
        old = {"schema_version": 1, "run_id": "R1", "key": "k01", "step_id": "bootstrap",
               "agent_id": "gpt-5.5", "model": "gpt-5.5", "usage": {"prompt_tokens": 100,
                                                                   "completion_tokens": 10}}
        _w(p, old)
        src = ta.records_from_journal(rd)
        assert len(src["records"]) == 1
        r = src["records"][0]
        assert r["input_tokens"] == 100
        assert r["family"] is None and r["request_id"] is None
        assert r["provider_cache_read_tokens"] is None, "缺失字段是 unknown/None，不是 0"


def test_10b_jsonl_roundtrip_ignores_unknown_fields():
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "records.jsonl")
        rec = ta._new_record(call_id="c1", run_id="R1", input_tokens=5)
        rec["future_field"] = "whatever"
        ta.write_records_jsonl(p, [rec])
        with open(p, "a", encoding="utf-8") as f:
            f.write("not-json\n")
        out = ta.read_records_jsonl(p)
        assert len(out["records"]) == 1
        assert out["records"][0]["input_tokens"] == 5
        assert "future_field" not in out["records"][0]
        assert any("不可解析" in w for w in out["warnings"])


# ---------- 附加：估算的适用范围必须被限定 ----------

def test_extra_redundancy_only_for_cumulative_groups():
    with tempfile.TemporaryDirectory() as t:
        # worker 式累积追加：792,837,901 -> 严格递增 -> 可估算
        calls = [("worker", "deepseek-chat", "deepseek", "deepseek-chat", 792, 10),
                 ("worker", "deepseek-chat", "deepseek", "deepseek-chat", 837, 14),
                 ("worker", "deepseek-chat", "deepseek", "deepseek-chat", 901, 19)]
        rd = make_journal(t, calls=calls, steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[rd])
        assert rep["estimated_redundant_input_tokens"] == 792 + 837
        assert rep["estimated_redundancy_ratio"] == round(1629 / 2530.0, 4)

    with tempfile.TemporaryDirectory() as t:
        # verifier 式一次性独立调用：不递增 -> 不得估算（否则把独立调用误判成浪费）
        calls = [("critics_done", "glm-4-flash", "zhipu-glm", "glm-4-flash", 918, 33),
                 ("critics_done", "glm-4-flash", "zhipu-glm", "glm-4-flash", 911, 61),
                 ("critics_done", "glm-4-flash", "zhipu-glm", "glm-4-flash", 923, 52),
                 ("critics_done", "glm-4-flash", "zhipu-glm", "glm-4-flash", 927, 33)]
        rd = make_journal(t, run_id="R3", calls=calls, steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[rd])
        assert rep["estimated_redundant_input_tokens"] == ta.UNKNOWN
        assert rep["estimate_scope"] == []


def test_extra_redundancy_not_pooled_across_runs():
    """不同 run 里的同名 agent 不能混组，否则递增序列被打断、估算静默失效。"""
    with tempfile.TemporaryDirectory() as t:
        d1 = make_journal(os.path.join(t, "outer1"), run_id="A", calls=[
            ("worker", "deepseek-chat", "deepseek", "deepseek-chat", 100, 1),
            ("worker", "deepseek-chat", "deepseek", "deepseek-chat", 200, 1),
            ("worker", "deepseek-chat", "deepseek", "deepseek-chat", 300, 1)], steps=[TEAM_STEP])
        d2 = make_journal(os.path.join(t, "outer2"), run_id="B", calls=[
            ("critics_done", "deepseek-chat", "deepseek", "deepseek-chat", 50, 1)], steps=[TEAM_STEP])
        rep = build_report(t, run_dirs=[d1, d2])
        assert rep["estimated_redundant_input_tokens"] == 300
        assert rep["estimate_scope"] == ["A/deepseek-chat"]


def test_extra_worker_log_source():
    with tempfile.TemporaryDirectory() as t:
        log = os.path.join(t, "log")
        for i, (tin, tout, ok) in enumerate([(100, 5, True), (200, 6, True), (300, 7, False)], 1):
            _w(os.path.join(log, "events", "%04d-model_call.json" % i),
               {"event_id": "%04d-model_call" % i, "kind": "model_call",
                "payload": {"step": i, "chars": 10, "usage": {"prompt_tokens": tin,
                                                              "completion_tokens": tout}}})
        _w(os.path.join(log, "events", "0004-write_file.json"),
           {"event_id": "0004-write_file", "kind": "write_file",
            "payload": {"result": {"ok": True, "kind": "write_file"}}})
        res = os.path.join(t, "p1c_result.json")
        _w(res, {"task_id": "T1", "agent": "deepseek-chat", "status": "SUBMITTED",
                 "calls": 3, "steps": 3, "tokens_in": 600, "tokens_out": 18, "log_dir": log})
        src = ta.records_from_worker_run(res)
        assert len(src["records"]) == 3
        assert src["counts"]["successful_tool_action"] == 1
        assert src["counts"]["completed_task"] == 1
        rep = ta.build([src])
        assert rep["input_tokens"] == 600
        assert rep["by_role"]["worker"]["calls"] == 3
        assert rep["useful_token_efficiency"]["units"]["successful_tool_action"]["input_tokens_per_unit"] == 600
