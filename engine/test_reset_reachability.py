"""1-5 Reset Reachability Repair 的验收（用户 2026-09-28 裁定 E/F）。

修的是**接线**，不是开关、不是阈值、不是优化：

    RESET_COVERAGE_INSUFFICIENT 时的根因是 `PRODUCTION_RESET_REACHABILITY_BROKEN`
    —— 实现存在，但 `policy file → loader → effective policy → should_reset`
    这条 production configuration path 没有 state_segment 通路。

修完要求：默认仍然是 **明确关闭**（不是"缺字段碰巧不触发"），而显式配置能机械触发多个 epoch。

★ 0 次真实模型调用。★ test-only policy 的阈值**没有优化含义**（见 fixture 里的声明）。
"""

import copy
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import context_manager as cm           # noqa: E402
import context_pack as cp              # noqa: E402
import epoch_state as es              # noqa: E402
import run_store                       # noqa: E402
import synthetic_long_horizon as slh   # noqa: E402

V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)
PROD_POLICY = os.path.join(HERE, "context_policy.json")
TEST_POLICY = os.path.join(HERE, "test-fixtures", "test_only_reset_policy.json")
FIXTURE_STEPS = 12
HEAVY = {"segment_tokens": 10 ** 6, "delta_count": 10 ** 6, "just_rejected": True,
         "just_failed": True, "stale_changed": True, "steps_remaining": 0}


def _task_text():
    import worker_runtime as wr
    task = json.load(open(os.path.join(HERE, "demo-runs", "p1c_task.json"), encoding="utf-8"))
    declared = [{"rel": d, "is_dir": False} for d in (task.get("affected_resources") or [])]
    return wr.build_brief(task, declared, "", FIXTURE_STEPS)


# ---------------- RCH-1 默认：明确 disabled，且 0 reset ----------------


def test_RCH1_default_production_policy_is_explicitly_disabled_not_unknown():
    eff = cm.load_policy(PROD_POLICY)
    reach = es.reset_reachability(eff)
    assert reach["reset_enabled"] is False
    assert reach["basis"] == es.BASIS_EXPLICIT_DISABLED
    assert reach["state_segment_present_in_policy"] is True
    fired, reason, detail = es.should_reset(HEAVY, eff)
    assert fired is False and reason is None
    states = {d["trigger"]: d["state"] for d in detail}
    assert set(states.values()) == {"disabled"}, states
    assert "threshold_unknown" not in states.values()
    # 且这不可能是"loader 把配置丢了"：块确实带进来了
    assert "enabled" in reach["state_segment_keys"]


def test_RCH1_disabled_is_machine_distinguishable_from_unreachable():
    """`disabled`（配置决定）与 `legacy_missing_state_segment`（根本表达不了）必须能区分。"""
    legacy = cm.load_policy(os.path.join(HERE, "test-fixtures", "no_such_policy.json"))
    legacy.pop("state_segment", None)                    # 模拟历史：连块都没有
    reach = es.reset_reachability(legacy)
    assert reach["basis"] == es.BASIS_LEGACY_MISSING
    assert reach["reset_enabled"] is None
    fired, _r, detail = es.should_reset(HEAVY, legacy)
    assert fired is False
    states = {d["trigger"]: d["state"] for d in detail}
    assert states["T1"] == "threshold_unknown", "缺省仍走 0-1B 的 threshold_unknown 不变式"
    # 两者 basis 不同 ⇒ 机械可区分
    disabled = es.reset_reachability(cm.load_policy(PROD_POLICY))
    assert disabled["basis"] != reach["basis"]


# ---------------- RCH-2 显式 policy 必须**经过真 loader** 到达 should_reset ----------------


def test_RCH2_explicit_policy_reaches_should_reset_through_real_loader():
    eff = cm.load_policy(TEST_POLICY)                     # ← 真 loader，不手搓 dict
    assert eff["state_segment"]["enabled"] is True
    assert eff["state_segment"]["max_deltas"] == 2
    assert eff["_source"] == os.path.abspath(TEST_POLICY)
    reach = es.reset_reachability(eff)
    assert reach["basis"] == es.BASIS_EXPLICIT_ENABLED and reach["active"] is True
    fired, reason, detail = es.should_reset({"delta_count": 2}, eff)
    assert fired is True and "T2" in reason, (fired, reason)
    assert {d["trigger"]: d["state"] for d in detail}["T2"] == "fired"


def test_RCH2_loader_carries_state_segment_with_validation(tmp_path):
    p = tmp_path / "pol.json"
    p.write_text(json.dumps({
        "state_segment": {"enabled": True, "max_deltas": "not-an-int",
                          "segment_token_budget": 0, "reset_on_reject": "yes",
                          "_comment": "注释键应被静默接受", "bogus_key": 1}}), encoding="utf-8")
    eff = cm.load_policy(str(p))
    assert eff["state_segment"]["enabled"] is True
    assert "max_deltas" not in eff["state_segment"], "非法值必须被忽略，不得静默应用"
    assert "segment_token_budget" not in eff["state_segment"]
    assert "reset_on_reject" not in eff["state_segment"]
    assert "bogus_key" not in eff["state_segment"]
    w = " ".join(eff["_warnings"])
    assert "max_deltas" in w and "bogus_key" in w


# ---------------- RCH-3 多 epoch 可达（>=3 次 reset） ----------------


def _segments(policy_path=TEST_POLICY, steps=FIXTURE_STEPS):
    eff = cm.load_policy(policy_path)
    fx = slh.fixture(steps)
    rep = es.build_segments(fx["pairs"], eff)
    return eff, fx, rep


def test_RCH3_explicit_policy_yields_at_least_three_resets():
    eff, fx, rep = _segments()
    resets = [s for s in rep["segments"] if s.get("reset_reason")]
    assert len(resets) >= 3, [s.get("reset_reason") for s in rep["segments"]]
    for s in resets:
        assert "T2" in s["reset_reason"], s["reset_reason"]
        assert s["detail"], "每次 reset 必须带触发明细"
    epochs = sorted({c["epoch"] for c in rep["calls"]})
    assert max(epochs) >= 3 and epochs[0] == 0
    # 段切换正确：epoch 递增且区间不重叠
    prev_end = -1
    for s in rep["segments"]:
        assert s["start"] > prev_end or s["start"] == 0
        prev_end = max(prev_end, s["end"])
    # 前段冻结：每段都有独立 deltas 计数与 token 计数
    assert all("deltas" in s and "tokens" in s for s in rep["segments"])
    # 新 snapshot 正确建立：逐步重算对账全过
    assert all(r["match"] for r in rep["reconciliations"]), "V3 增量/全量对账必须全过"


def test_RCH3_default_policy_yields_zero_resets_on_the_same_fixture():
    eff, fx, rep = _segments(PROD_POLICY)
    assert [s for s in rep["segments"] if s.get("reset_reason")] == []
    assert {c["epoch"] for c in rep["calls"]} == {0}


# ---------------- RCH-5 显式 reset 必须真的改变装配（data path） ----------------


def test_RCH5_reset_changes_segment_assembly_not_just_a_counter():
    eff_t, fx, rep = _segments()
    eff_d = cm.load_policy(PROD_POLICY)
    text = _task_text()
    reset_calls = [c["call"] for c in rep["calls"] if c["reset_after"]]
    assert reset_calls, "至少要有一次 reset"
    k = reset_calls[0]                                   # reset 在接纳第 k 对之前判定
    got = {}
    for name, pol in (("test", eff_t), ("default", eff_d)):
        msgs, meta = cm.build_messages(pack=V3, system_text="SYS", task_text=text,
                                       pairs=fx["pairs"][:k + 1], step=k + 1,
                                       max_steps=FIXTURE_STEPS, policy=pol)
        got[name] = (meta["canonical_digest"], meta.get("epoch"),
                     meta["state_segment"]["deltas"])
    assert got["test"][0] != got["default"][0], "reset 必须真的改变 messages"
    assert got["test"][1] > 0, "显式 policy 下 epoch 必须 > 0"
    assert got["default"][1] == 0
    # meta["state_segment"]["deltas"] 是**计数**（int），不是列表
    assert got["test"][2] <= eff_t["state_segment"]["max_deltas"], "reset 后段内 delta 必须被截断"


# ---------------- RCH-6 确定性 ----------------


def test_RCH6_same_inputs_give_identical_reset_sequence_and_digests():
    out = []
    for _ in range(2):
        eff = cm.load_policy(TEST_POLICY)
        fx = slh.fixture(FIXTURE_STEPS)
        rep = es.build_segments(fx["pairs"], copy.deepcopy(eff))
        text = _task_text()
        digests = []
        for k in range(1, len(fx["pairs"]) + 1):
            _m, meta = cm.build_messages(pack=V3, system_text="SYS", task_text=text,
                                         pairs=fx["pairs"][:k - 1], step=k,
                                         max_steps=FIXTURE_STEPS, policy=eff)
            digests.append(meta["canonical_digest"])
        out.append(([s["reset_reason"] for s in rep["segments"]],
                    [c["epoch"] for c in rep["calls"]],
                    [c["snapshot_digest"] for c in rep["calls"]],
                    digests, fx["fixture_digest"]))
    assert out[0] == out[1], "相同 fixture + 相同 policy 必须逐项一致"


# ---------------- RCH-4 默认 prompt 必须逐字节不变（用真实记录做金标） ----------------


def test_RCH4_default_prompts_are_byte_identical_via_recorded_replay():
    import audit_run_evidence as audit
    for arm, pack in (("log-A", cp.legacy()), ("log-B", V3)):
        d = os.path.join(HERE, "demo-runs", "formal-canary-20260928", arm)
        if not os.path.isdir(d):
            pytest.skip("正式 canary 记录不在本机")
        task = json.load(open(os.path.join(HERE, "demo-runs", "p1c_task.json"), encoding="utf-8"))
        rep = audit.audit(d, pack=pack, task=task, scheme_text="", max_steps=12, policy=None)
        assert rep["replay_fidelity"] == "PASS", (arm, rep)


def test_RCH4_frozen_prompt_set_digest_from_1_3_is_unchanged():
    """1-3 冻结的 prompt 集摘要必须一字不变（接线不得改变默认装配）。"""
    import canonical_trajectory as ct
    import run_fixed_trajectory_probe as probe
    log_a = os.path.join(HERE, "demo-runs", "formal-canary-20260928", "log-A")
    if not os.path.isdir(log_a):
        pytest.skip("正式 canary 记录不在本机")
    fx = ct.build(log_a)
    prompts = probe.build_prompts(fx)
    pf = probe.preflight(fx, prompts)
    assert pf["frozen_prompt_set_digest"] == \
        "782dcadf8101ae02b1a0ef6dcf40a4884a14d2da967fb1ffc1308323812573df", pf
    assert pf["all_pass"] is True


# ---------------- F. memo / call identity 的跨 policy 碰撞对照 ----------------


def test_F_memo_policy_isolation_no_collision():
    """同 model/task/history/pack/renderer，只改 effective reset policy。

    要求：第一次产生不同 prompt 的那次调用上，memo identity **必须不同**。
    """
    fx = slh.fixture(FIXTURE_STEPS)
    text = _task_text()
    eff_t = cm.load_policy(TEST_POLICY)
    eff_d = cm.load_policy(PROD_POLICY)
    sf, rid = run_store.RunStore.call_identity(V3, "deepseek-chat", "deepseek")
    first_div = None
    for k in range(1, len(fx["pairs"]) + 1):
        pairs = fx["pairs"][:k - 1]
        mt, meta_t = cm.build_messages(pack=V3, system_text="SYS", task_text=text, pairs=pairs,
                                       step=k, max_steps=FIXTURE_STEPS, policy=eff_t)
        md, meta_d = cm.build_messages(pack=V3, system_text="SYS", task_text=text, pairs=pairs,
                                       step=k, max_steps=FIXTURE_STEPS, policy=eff_d)
        if meta_t["canonical_digest"] != meta_d["canonical_digest"]:
            first_div = k
            kt = run_store.RunStore.call_key("s%d" % k, "W", "deepseek-chat", "deepseek", mt,
                                             context_pack=V3, semantics_fingerprint=sf)
            kd = run_store.RunStore.call_key("s%d" % k, "W", "deepseek-chat", "deepseek", md,
                                             context_pack=V3, semantics_fingerprint=sf)
            assert kt != kd, "不同 messages 命中了同一 memo identity —— MEMO_POLICY_COLLISION_RISK"
            # 隔离来自 key body 里含 messages（而不是来自 sf）：把这一点也钉住
            sf_t, _ = run_store.RunStore.call_identity(V3, "deepseek-chat", "deepseek")
            assert sf_t == sf, "policy 不参与 semantics fingerprint（隔离靠 messages）"
            break
    assert first_div is not None, "本对照需要两 policy 至少在某一步产生不同 prompt"


# ---------------- 已登记但不修：T5 的 observed 值从未计算 ----------------


def test_T5_observed_value_is_never_computed_registered_not_fixed():
    """`_stats()` 把 `steps_remaining` 恒置 None ⇒ 即使配了 `min_steps_remaining`，
    T5 也永远停在 `threshold_unknown`。这是**第二个、独立的**接线缺口，
    本轮只登记、不修（修它需要 max_steps 的取值决策，属范围外）。"""
    assert es._stats({}, [], [], {}, "")["steps_remaining"] is None
    pol = {"state_segment": {"enabled": True, "min_steps_remaining": 5}}
    fired, _r, detail = es.should_reset({"steps_remaining": None}, pol)
    assert fired is False
    assert {d["trigger"]: d["state"] for d in detail}["T5"] == "threshold_unknown"
