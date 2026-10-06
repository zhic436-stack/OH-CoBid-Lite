"""V1-V5：L3 epoch-segment 的免费离线验证（0 API 调用）。

V1 有界性 / V2 reset 确定性 / V3 snapshot 保真（硬门）/ V4 段内 append-only / V5 事实保全。
★ 每一条都带**反向对照**：没有对照的"通过"可能是恒真断言。
"""

import copy
import json
import os

import epoch_state as es
import l3_fixtures as fx


# ---------------- V1 有界性 ----------------

def test_v1_bounded_segment_and_control_arm_grows():
    short = es.build_segments(fx.synthetic_trajectory(40), fx.TEST_POLICY_BOUNDED, tail_max_items=4)
    long_ = es.build_segments(fx.synthetic_trajectory(240), fx.TEST_POLICY_BOUNDED, tail_max_items=4)
    s_short, s_long = es.summarize(short), es.summarize(long_)

    budget = fx.TEST_POLICY_BOUNDED["state_segment"]["segment_token_budget"]
    assert s_long["max_segment_tokens"] <= budget, s_long["max_segment_tokens"]
    assert s_short["max_segment_tokens"] <= budget
    # 轨迹长 6 倍，段规模必须几乎不动（夹具下应当完全相等）
    assert abs(s_long["max_segment_tokens"] - s_short["max_segment_tokens"]) <= 0.2 * budget
    assert long_["prefix_resets"] > short["prefix_resets"] >= 1

    # 对照臂：阈值全缺省 => 无 reset => 段规模随步数线性增长（证明上面的"有界"不是自证）
    c_short = es.summarize(es.build_segments(fx.synthetic_trajectory(40), fx.TEST_POLICY_UNBOUNDED))
    c_long = es.summarize(es.build_segments(fx.synthetic_trajectory(240), fx.TEST_POLICY_UNBOUNDED))
    assert c_short["prefix_resets"] == 0 and c_long["prefix_resets"] == 0
    assert c_long["max_segment_tokens"] > 3 * c_short["max_segment_tokens"]


def test_v1_no_reset_storm():
    r = es.build_segments(fx.synthetic_trajectory(240), fx.TEST_POLICY_BOUNDED)
    assert r["reset_storm_steps"] <= 2, r["reset_storm_steps"]
    assert es.summarize(r)["_counters"]["epoch_resets"] <= 240 / 3


def test_v1_budget_too_small_is_visible_not_silent():
    """预算小于 snapshot 本身时，必须表现为"每步都在 reset"这种可见故障，而不是静默失效。"""
    pol = {"state_segment": {"segment_token_budget": 1, "max_deltas": 1}}
    r = es.build_segments(fx.synthetic_trajectory(40), pol)
    degenerate = es.summarize(r)
    # 退化必须表现为"几乎每一步都在 reset"这种可见故障
    assert degenerate["_counters"]["epoch_resets"] >= 0.9 * len(r["pairs"])
    assert r["reset_storm_steps"] >= 1
    normal = es.summarize(es.build_segments(fx.synthetic_trajectory(40), fx.TEST_POLICY_BOUNDED))
    assert normal["_counters"]["epoch_resets"] <= 0.35 * 40
    assert normal["_counters"]["epoch_resets"] < degenerate["_counters"]["epoch_resets"]


# ---------------- V2 reset 确定性 ----------------

def _stats(**kw):
    base = {"segment_tokens": 0, "delta_count": 0, "just_rejected": False,
            "just_failed": False, "stale_changed": False, "steps_remaining": 100}
    base.update(kw)
    return base


def test_v2_pure_function_no_ambient_dependence():
    pol = fx.TEST_POLICY_BOUNDED
    s = _stats(segment_tokens=400)
    first = es.should_reset(s, pol)
    os.environ["COBID_AMBIENT_PROBE"] = "1"
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    second = es.should_reset(copy.deepcopy(s), copy.deepcopy(pol))
    assert first == second
    assert es.should_reset(s, pol) == es.should_reset(s, pol)


def test_v2_each_trigger_fires_with_its_own_reason():
    pol = {"state_segment": {"segment_token_budget": 100, "max_deltas": 3,
                             "reset_on_reject": True, "reset_on_failure": True,
                             "reset_on_artifact_churn": True, "min_steps_remaining": 5}}
    fired, reason, detail = es.should_reset(_stats(segment_tokens=100), pol)
    assert fired and reason.startswith("T1")
    fired, reason, _ = es.should_reset(_stats(delta_count=3), pol)
    assert fired and reason.startswith("T2")
    fired, reason, _ = es.should_reset(_stats(just_rejected=True), pol)
    assert fired and reason.startswith("T3")
    fired, reason, _ = es.should_reset(_stats(stale_changed=True), pol)
    assert fired and reason.startswith("T4")
    fired, reason, _ = es.should_reset(_stats(steps_remaining=5), pol)
    assert fired and reason.startswith("T5")
    fired, reason, _ = es.should_reset(_stats(), pol)
    assert fired is False and reason is None
    assert all(d["state"] in es.TRIGGER_STATES for d in detail)


def test_v2_boundary_is_inclusive_and_order_is_fixed():
    pol = {"state_segment": {"segment_token_budget": 100, "max_deltas": 3}}
    assert es.should_reset(_stats(segment_tokens=99), pol)[0] is False
    assert es.should_reset(_stats(segment_tokens=100), pol)[0] is True
    both = {"state_segment": {"segment_token_budget": 100, "max_deltas": 3, "reset_on_reject": True}}
    _, reason, _ = es.should_reset(_stats(segment_tokens=100, just_rejected=True), both)
    assert reason.startswith("T1"), "T1-T5 的优先级必须固定可预测"


def test_v2_unknown_threshold_is_not_false():
    """沿用 0-1B：阈值未知必须报 threshold_unknown，不能表现成"查过了没问题"。"""
    fired, reason, detail = es.should_reset(_stats(segment_tokens=99999), {"state_segment": {}})
    assert fired is False and reason is None
    states = {d["trigger"]: d["state"] for d in detail}
    assert states["T1"] == "threshold_unknown"
    assert states["T2"] == "threshold_unknown"
    assert states["T3"] == "disabled"
    assert states["T4"] == "disabled"
    assert states["T5"] == "threshold_unknown"


def test_v2_stats_not_supplied_is_unknown_not_zero():
    _, _, detail = es.should_reset({}, {"state_segment": {"segment_token_budget": 100}})
    t1 = [d for d in detail if d["trigger"] == "T1"][0]
    assert t1["state"] == "threshold_unknown" and t1["observed"] is None


# ---------------- V3 snapshot 保真（硬门） ----------------

def test_v3_rederive_matches_full_recompute_at_every_step():
    pairs = fx.synthetic_trajectory(120)
    r = es.build_segments(pairs, fx.TEST_POLICY_BOUNDED)
    bad = [x for x in r["reconciliations"] if not x["match"]]
    assert bad == [], bad[:2]
    assert es.summarize(r)["snapshot_rederive_match"] is True


def test_v3_snapshot_is_deterministic_across_independent_recomputes():
    pairs = fx.synthetic_trajectory(60)
    a = es.snapshot_of(pairs, epoch=3)
    b = es.snapshot_of(list(pairs), epoch=3)
    assert es.canonical_digest(a) == es.canonical_digest(b)
    # 同一份 snapshot 的键序被扰动后，规范 digest 必须不变
    shuffled = dict(reversed(list(a.items())))
    assert es.canonical_digest(shuffled) == es.canonical_digest(a)


def test_v3_digest_survives_json_roundtrip_but_naive_digest_does_not():
    """★ 钉住 2026-09-25 的 sort_keys 陷阱：digest 必须定义在规范形式上。"""
    snap = es.snapshot_of(fx.synthetic_trajectory(30), epoch=1)
    reloaded = json.loads(json.dumps(snap, ensure_ascii=False, sort_keys=True))
    assert es.canonical_digest(reloaded) == es.canonical_digest(snap)
    assert reloaded == snap
    # 反面对照：朴素 digest（插入序）在键序被规范化后必然变
    reordered = dict()
    for k in sorted(snap.keys()):
        reordered[k] = snap[k]
    assert es.naive_digest(reordered) != es.naive_digest(snap) or list(snap.keys()) == sorted(snap.keys())


def test_v3_prose_injection_is_rejected():
    snap = es.snapshot_of(fx.synthetic_trajectory(30), epoch=1)
    assert es.prose_violations(snap) == []
    poisoned = dict(snap)
    poisoned["unresolved"] = ["模型总结：整体进展良好，建议下一步继续优化端口检查逻辑。" * 12]
    assert es.prose_violations(poisoned) == ["unresolved"]


def test_v3_required_facts_present_and_typed():
    snap = es.snapshot_of(fx.synthetic_trajectory(30), epoch=1)
    assert es.missing_required_facts(snap) == []
    broken = dict(snap)
    broken.pop("last_failure")
    assert es.missing_required_facts(broken) == ["last_failure:missing"]
    wrong = dict(snap)
    wrong["commands"] = "many"
    assert es.missing_required_facts(wrong) == ["commands:bad_type"]


def test_v3_state_grounding_checker_catches_v1_style_claims():
    """反向对照：v1 的默认行为（把 seen 全当可见）必须被 state_grounding_errors 抓住。"""
    pairs = fx.synthetic_trajectory(30)
    r = es.build_segments(pairs, fx.TEST_POLICY_BOUNDED, tail_max_items=4)
    assert r["state_grounding_errors"] == 0

    state = es.snapshot_of(pairs[:20])
    tail4 = set(es.visible_from_tail(pairs[16:20]))
    _, claims4 = es.render_tail_hint(state["seen"], tail4)
    assert claims4, "诚实渲染也必须真的声称了至少一条，否则断言恒真"
    assert es.grounding_errors(claims4, tail4) == []
    # 窗口缩到 1 条：诚实的提示必须不再声称任何路径
    tail1 = set(es.visible_from_tail(pairs[19:20]))
    _, claims1 = es.render_tail_hint(state["seen"], tail1)
    assert claims1 == [] and es.grounding_errors(claims1, tail1) == []
    # 反向对照：v1 的默认行为（把 seen 全当可见）必须被抓住
    _, bad_claims = es.render_tail_hint(state["seen"], set(state["seen"]))
    assert es.grounding_errors(bad_claims, tail1) != []


# ---------------- V4 段内 append-only ----------------

def test_v4_append_only_within_epoch_and_resets_are_the_only_breaks():
    r = es.build_segments(fx.synthetic_trajectory(180), fx.TEST_POLICY_BOUNDED)
    flags = [c for c in r["calls"] if c["append_only"] is not None]
    assert flags, "夹具必须产生至少一次可比较的连续调用"
    broken = [c for c in flags if not c["append_only"]]
    # 两个独立计数器必须一致：断点 = 换段
    assert len(broken) == sum(1 for c in flags if c["epoch_changed"])
    assert r["boundary_resets"] == r["prefix_resets"] == len(broken)
    # 段内必须 100% append-only
    for i in range(1, len(flags)):
        if not flags[i]["epoch_changed"]:
            assert flags[i]["append_only"] is True, flags[i]["call"]
    s = es.summarize(r)
    assert s["prefix_resets"] >= 1
    assert 0 < s["segment_append_only_ratio"] < 1


def test_v4_no_reset_means_append_only_forever():
    r = es.build_segments(fx.synthetic_trajectory(60), fx.TEST_POLICY_UNBOUNDED)
    assert r["prefix_resets"] == 0
    assert es.summarize(r)["segment_append_only_ratio"] == 1.0
    # 没有分母的指标必须是 unknown 而不是 0
    assert es.summarize(r)["tokens_per_prefix_reset"] == es.UNKNOWN


# ---------------- V5 事实保全 ----------------

def test_v5_no_facts_dropped_across_resets():
    pairs = fx.synthetic_trajectory(180)
    r = es.build_segments(pairs, fx.TEST_POLICY_BOUNDED)
    assert [s for s in r["segments"] if s.get("reset_reason")], "夹具必须真的发生 reset"
    assert r["dropped_facts_after_reset"] == 0
    assert r["dropped_facts_detail"] == []


def test_v5_last_failure_survives_a_later_reset():
    pairs = fx.synthetic_trajectory(180)
    r = es.build_segments(pairs, fx.TEST_POLICY_BOUNDED)
    fail_at = fx.FAIL_AT
    assert fx.last_failure_before(pairs, len(pairs)) is not None
    after = [s for s in r["segments"] if s["start"] > fail_at]
    assert after, "失败之后必须还有新的段，否则这条测试没有检验力"
    for seg in after:
        snap = es.snapshot_of(pairs[:seg["start"]], epoch=seg["epoch"])
        assert snap["last_failure"] is not None
        assert "8000" in json.dumps(snap["last_failure"], ensure_ascii=False)
    # 且它确实落进过 state segment 的渲染文本
    text = es.render_snapshot(r["final_state"])
    assert "last failure" in text


def test_v5_dropped_fact_checker_catches_window_based_snapshot():
    """反向对照：若有人把 snapshot 改成"只从最近窗口重算"，V5 的机检必须报出来。"""
    pairs = fx.synthetic_trajectory(180)
    full = es.snapshot_of(pairs, epoch=9)
    windowed = es.snapshot_of(pairs[-6:], epoch=9)
    dropped = [f for f in es.REQUIRED_FACTS
               if es._nonempty(full.get(f)) and not es._nonempty(windowed.get(f))]
    assert dropped, "窗口式 snapshot 必须至少丢掉一项必含事实"
