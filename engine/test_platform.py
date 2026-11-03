"""Gateway / Registry / Team Builder 离线单测（零真实网络调用）。"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gateway
import registry
import team_builder
import vdc_lite


def entry(**kw):
    e = {"model_id": "m1", "model": "m", "provider": "p", "family": "f1",
         "base_url": "http://x", "api_key": "k"}
    e.update(kw)
    return e


# ---------- Gateway ----------

def test_classify_http():
    assert gateway.classify_http(404) == gateway.KIND_404_MODEL
    assert gateway.classify_http(429) == gateway.KIND_429_RATE
    assert gateway.classify_http(401) == gateway.KIND_AUTH
    assert gateway.classify_http(502) == gateway.KIND_5XX_UPSTREAM
    assert gateway.classify_http(418) == gateway.KIND_UNKNOWN


def test_classify_order_semantic_wins_over_http():
    # 503 + model_not_found：永久失败（不能当可重试的 5XX）
    assert gateway.classify(503, "model_not_found No available channel") == gateway.KIND_404_MODEL
    # 429 + 配额耗尽：配额是永久性的，不能被当成可重试的限流
    assert gateway.classify(429, "insufficient_quota") == gateway.KIND_QUOTA
    # 401 + invalid_api_key：认证
    assert gateway.classify(401, "invalid_api_key") == gateway.KIND_AUTH
    # 429 + rate limit：真正的限流，可重试
    assert gateway.classify(429, "rate limit exceeded") == gateway.KIND_429_RATE
    # body 无信息时退回 HTTP 码
    assert gateway.classify(503, "") == gateway.KIND_5XX_UPSTREAM
    # QUOTA 不进可重试集合
    assert gateway.GatewayError(gateway.KIND_QUOTA, "x").retryable() is False


def test_model_not_found_body_is_permanent_even_on_503():
    raw = (chr(123) + chr(34) + "error" + chr(34) + ":{" + chr(34) + "code" + chr(34)
           + ":" + chr(34) + "model_not_found" + chr(34) + "," + chr(34) + "message" + chr(34)
           + ":" + chr(34) + "No available channel for model gpt-5.2" + chr(34) + "}}")
    k = gateway.classify(503, raw)
    assert k == gateway.KIND_404_MODEL
    assert gateway.GatewayError(k, "x").retryable() is False
    assert gateway.classify_http(503) == gateway.KIND_5XX_UPSTREAM


def test_retryable_set():
    assert gateway.GatewayError(gateway.KIND_429_RATE, "x").retryable() is True
    assert gateway.GatewayError(gateway.KIND_404_MODEL, "x").retryable() is False


def test_normalize_ok_envelope():
    payload = {"choices": [{"message": {"content": "hi"}}],
               "usage": {"prompt_tokens": 10, "completion_tokens": 3,
                         "prompt_tokens_details": {"cached_tokens": 8}}}
    env = gateway.normalize(payload, entry(), 123)
    assert env["ok"] is True and env["content"] == "hi"
    assert env["usage"] == {"input": 10, "output": 3, "cached": 8}
    assert env["latency_ms"] == 123 and env["family"] == "f1"


def test_normalize_bad_shape_keeps_raw():
    payload = {"error": {"code": "1210", "message": "model not exist"}}
    try:
        gateway.normalize(payload, entry(), 1)
        assert False, "应当抛 BAD_SHAPE"
    except gateway.GatewayError as e:
        assert e.kind == gateway.KIND_BAD_SHAPE
        assert "choices" in str(e)
        assert "model not exist" in str(e)
        assert "model not exist" in e.raw


def test_normalize_empty_choices():
    try:
        gateway.normalize({"choices": []}, entry(), 1)
        assert False
    except gateway.GatewayError as e:
        assert e.kind == gateway.KIND_EMPTY


def test_call_without_key_returns_auth_envelope():
    env = gateway.call(entry(api_key=""), [{"role": "user", "content": "x"}])
    assert env["ok"] is False
    assert env["error"]["kind"] == gateway.KIND_AUTH


# ---------- Registry ----------

def test_registry_verify_marks_available():
    e = {"model_id": "m1", "model": "m", "family": "f1",
         "base_url_ref": "B", "key_ref": "K", "status": "UNVERIFIED"}
    ok_adapter = lambda ent, timeout=60: {"ok": True, "latency_ms": 42}
    registry.verify(e, {"B": "http://x", "K": "k"}, adapter=ok_adapter)
    assert e["availability"] == "AVAILABLE" and e["last_error"] is None

    bad_adapter = lambda ent, timeout=60: {"ok": False, "error": {"kind": "HTTP_404_MODEL",
                                            "message": "404", "raw": "{\"e\":1}"}}
    registry.verify(e, {"B": "http://x", "K": "k"}, adapter=bad_adapter)
    assert e["availability"] == "UNAVAILABLE"
    assert e["last_error"]["kind"] == "HTTP_404_MODEL"
    assert e["raw_error"] == "{\"e\":1}"


def test_registry_available_and_families():
    doc = {"models": [{"model_id": "a", "family": "f1", "status": "AVAILABLE"},
                      {"model_id": "b", "family": "f2", "status": "UNAVAILABLE"},
                      {"model_id": "c", "family": "f2", "status": "AVAILABLE"}]}
    assert [m["model_id"] for m in registry.available(doc)] == ["a", "c"]
    assert registry.families_available(doc) == ["f1", "f2"]
    assert registry.available(doc, capability="coding") == []


def test_registry_cooldown_on_429():
    doc = {"models": [{"model_id": "a", "status": "AVAILABLE"}]}
    m = registry.mark_runtime_result(doc, "a", False, error_kind=gateway.KIND_429_RATE)
    assert m["status"] == registry.COOLDOWN and m["cooldown_until"] > 0


def test_verify_all_respects_budget():
    doc = {"models": [{"model_id": "a", "base_url_ref": "B", "key_ref": "K", "status": "UNVERIFIED"},
                      {"model_id": "b", "base_url_ref": "B", "key_ref": "K", "status": "UNVERIFIED"},
                      {"model_id": "c", "base_url_ref": "B", "key_ref": "K", "status": "UNVERIFIED"}]}
    calls = []

    def ad(ent, timeout=60):
        calls.append(ent["model_id"])
        return {"ok": True}

    registry.verify_all(doc, {"B": "http://x", "K": "k"}, adapter=ad,
                        should_stop=lambda done: len(done) >= 2)
    assert calls == ["a", "b"]


# ---------- Team Builder ----------

def test_intake_levels():
    assert team_builder.intake("帮我写个 python 函数并加测试")["level"] == 1
    assert team_builder.intake("这个方案要部署到生产环境")["level"] == 3
    assert team_builder.intake("帮我设计一下整体架构")["task_type"] == "architecture"
    assert team_builder.intake("帮我设计一下整体架构")["level"] == 2


def _doc(pairs, roles=None):
    roles = roles or {"planner": True, "critic": True, "verifier": True, "worker": False}
    return {"models": [{"model_id": mid, "family": fam, "availability": st, "cost_tier": 2,
                        "role_eligibility": dict(roles)} for mid, fam, st in pairs]}


CHEAP = {"planner": False, "critic": "LOW_COST_ONLY", "verifier": "LOW_COST_ONLY", "worker": False}
FULL = {"planner": True, "critic": True, "verifier": True, "worker": False}


def _m(mid, fam, cost, roles):
    return {"model_id": mid, "family": fam, "availability": "AVAILABLE",
            "cost_tier": cost, "role_eligibility": dict(roles)}


def test_low_cost_role_eligibility_is_level_scoped():
    cheap = _m("cheap", "f2", 1, CHEAP)
    assert registry.role_eligible(cheap, "critic", 1) is True
    assert registry.role_eligible(cheap, "critic", 2) is False
    assert registry.role_eligible(cheap, "verifier", 1) is True
    assert registry.role_eligible(cheap, "verifier", 2) is False
    assert registry.role_eligible(cheap, "planner", 1) is False
    assert registry.role_eligible(cheap, "worker", 1) is False


def test_low_cost_takes_critic_slot_only_at_level1():
    doc = {"models": [_m("strong", "f1", 2, FULL), _m("cheap", "f2", 1, CHEAP)]}
    r1 = team_builder.build(doc, "写个 python 函数", forced_level=1)
    assert r1["ok"] is True and r1["critics"] == ["cheap"]
    r2 = team_builder.build(doc, "普通方案讨论", forced_level=2)
    assert r2["ok"] is False, "L2 下唯一候选家族被资格挡掉，应当拒绝而不是硬凑"


def test_heterogeneity_degraded_flag():
    doc = _doc([("p", "f1", "AVAILABLE"), ("c1", "f2", "AVAILABLE"), ("c2", "f3", "AVAILABLE")])
    r2 = team_builder.build(doc, "普通方案讨论", forced_level=2)
    assert r2["ok"] is True and r2["heterogeneity_degraded"] is False
    r3 = team_builder.build(doc, "普通方案讨论", forced_level=3)
    assert r3["heterogeneity_degraded"] is True


def test_build_refuses_single_family():
    doc = _doc([("a", "f1", "AVAILABLE"), ("b", "f1", "AVAILABLE"), ("c", "f1", "AVAILABLE")])
    r = team_builder.build(doc, "写代码")
    assert r["ok"] is False
    assert "拒绝假装有异构" in r["reason"]


def test_build_picks_distinct_families():
    doc = _doc([("a", "f1", "AVAILABLE"), ("b", "f2", "AVAILABLE"),
                ("c", "f3", "AVAILABLE"), ("d", "f4", "AVAILABLE")])
    r = team_builder.build(doc, "普通方案讨论", forced_level=2)
    assert r["ok"] is True
    assert len(r["critics"]) == 3
    assert len(set(r["critic_families"])) == 3
    assert r["planner"] not in r["critics"]


def test_level1_runs_with_exactly_two_families():
    # 真实人才库的现状就是 2 个 family、2 个可用模型。
    # Level 1（1 planner + 1 critic）必须能组起来，否则整套东西无法开跑。
    doc = _doc([("p", "f1", "AVAILABLE"), ("c", "f2", "AVAILABLE")])
    r = team_builder.build(doc, "写个 python 函数并加测试")
    assert r["ok"] is True
    assert len(r["critics"]) == 1
    assert r["planner"] != r["critics"][0]
    fams = {m["model_id"]: m["family"] for m in doc["models"]}
    assert fams[r["planner"]] != fams[r["critics"][0]]


def test_build_degrades_when_families_fewer_than_level():
    # 3 个 family：planner 占 f1，留给 Critic 的只有 f2、f3；
    # 但 Level 3 想要 4 个 Critic -> 应当降级组队并显式标注，而不是假装够。
    doc = _doc([("p", "f1", "AVAILABLE"), ("c1", "f2", "AVAILABLE"),
                ("c2", "f3", "AVAILABLE")])
    r = team_builder.build(doc, "普通方案讨论", forced_level=3)
    assert r["ok"] is True and r["degraded"] is True
    assert len(r["critics"]) == 2
    assert len(set(r["critic_families"])) == 2


def test_build_verifier_avoids_critic_families():
    # verifiers 返回的是一个候选池（blocking 异议要 2 个判定者），
    # 不变量是：Planner 与已上场的 Critic 都不得进入判定池。
    doc = _doc([("p", "f1", "AVAILABLE"), ("c1", "f2", "AVAILABLE"),
                ("c2", "f3", "AVAILABLE"), ("v", "f4", "AVAILABLE")])
    r = team_builder.build(doc, "x", forced_level=1)
    assert "p" not in r["verifiers"]
    assert "c1" not in r["verifiers"]
    assert set(r["verifiers"]) == {"c2", "v"}


def test_build_needs_available_models():
    doc = _doc([("a", "f1", "UNVERIFIED"), ("b", "f2", "UNVERIFIED")])
    r = team_builder.build(doc, "x")
    assert r["ok"] is False and "AVAILABLE" in r["reason"]


# ---------- 反信息级联：盲审不变量 ----------

def test_blind_review_critics_cannot_see_each_other():
    seen = []

    def fake(agent, messages, temperature=0.3, **kw):
        user = messages[-1]["content"]
        seen.append({"agent": agent["agent_id"], "user": user})
        claim = "甲的问题" if agent["agent_id"] == "c1" else "乙的问题"
        return json.dumps([{"claim": claim, "severity": "major",
                            "evidence": {"kind": "none"}}], ensure_ascii=False), {}

    critics = [{"agent_id": "c1", "model": "m", "family": "f1"},
               {"agent_id": "c2", "model": "m", "family": "f2"}]
    objs, _ = vdc_lite.critique_round(critics, "任务", "方案", fake, vdc_lite.new_counter())
    assert len(objs) == 2
    for s in seen:
        other = "乙的问题" if s["agent"] == "c1" else "甲的问题"
        assert other not in s["user"], "Critic 看到了别人的异议 -> 信息级联"
        assert "任务" in s["user"] and "方案" in s["user"]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    ok = 0
    for fn in fns:
        try:
            fn()
            print("PASS  " + fn.__name__)
            ok += 1
        except Exception as e:
            import traceback
            print("FAIL  " + fn.__name__ + " :: " + repr(e))
            traceback.print_exc()
    print(str(ok) + "/" + str(len(fns)) + " passed")
    sys.exit(0 if ok == len(fns) else 1)
