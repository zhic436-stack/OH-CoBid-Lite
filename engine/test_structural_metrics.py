"""structural metrics 的守护测试（防「单指标优化」与「综合分」回归）。"""

import copy

import l3_fixtures as fx
import structural_metrics as sm

PAIRS = fx.synthetic_trajectory(120)
POL = fx.TEST_POLICY_BOUNDED


def _rep(policy=None):
    return sm.measure(PAIRS, policy or POL)


def test_all_thirteen_metrics_present():
    m = _rep()["metrics"]
    assert set(m) == set(sm.METRIC_NAMES), set(sm.METRIC_NAMES) - set(m)
    assert len(sm.METRIC_NAMES) == 13


def test_no_combined_score_anywhere():
    rep = _rep()
    assert sm.NO_COMBINED_SCORE is True
    assert rep["attribution"]["no_combined_score"] is True
    # 顶层与指标层都不许出现任何 score 类字段（no_combined_score 是**声明**，不是分数）
    assert not [k for k in rep if "score" in k], [k for k in rep if "score" in k]
    assert not [k for k in rep["metrics"] if "score" in k]
    assert not [n for n in sm.METRIC_NAMES if "score" in n]
    assert "综合分" in sm.NO_COMBINED_SCORE_NOTE


def test_real_run_only_metrics_are_unknown_not_zero():
    a = _rep()["attribution"]
    assert set(a["read_together"]) == set(sm.REAL_RUN_ONLY)
    for name, v in a["real_run_only"].items():
        assert v == "unknown", (name, v)
    assert "不写 0" in a["real_run_only_reason"]


def test_ratio_is_a_token_share_with_explicit_components():
    m = _rep()["metrics"]["renderer_state_fact_ratio"]
    c = m["components"]
    assert m["unit"] == "token share"
    assert c["epoch_state_tokens"] + c["tail_tokens"] == c["state_plus_tail_tokens"]
    assert abs(m["value"] - c["epoch_state_tokens"] / c["state_plus_tail_tokens"]) < 1e-4
    assert "高不等于好" in m["note"]


def test_reconstruction_cost_reports_both_components_and_is_not_a_benefit():
    m = _rep()["metrics"]["state_reconstruction_cost"]
    c = m["components"]
    assert m["value"] == c["legacy_state_rebuild_tokens"] - c["epoch_state_tokens"]
    assert "不是收益" in m["note"]


def test_the_same_ratio_moves_with_tail_policy_so_it_must_be_read_together():
    """反向对照：同一个 ratio 会随尾部策略大幅变化 ⇒ 它不能单独读。"""
    bare = _rep(POL)
    wide = _rep(dict(copy.deepcopy(POL),
                     observation_tail={"max_items": 8, "estimated_token_budget": 2000}))
    r1 = bare["metrics"]["renderer_state_fact_ratio"]["value"]
    r2 = wide["metrics"]["renderer_state_fact_ratio"]["value"]
    assert r1 > r2, (r1, r2)
    t1 = bare["attribution"]["tail_burden"]["tail_pairs_kept_ratio"]
    t2 = wide["attribution"]["tail_burden"]["tail_pairs_kept_ratio"]
    assert t2 > t1, "宽尾窗的 tail 负担必须更大，否则两臂没有区分度"
    assert bare["attribution"]["tail_burden"]["note"]


def test_capability_warning_is_present():
    a = _rep()["attribution"]
    assert "事实完整 ≠ 决策充分" in a["capability_warning"]
    assert "越多越好" in a["capability_warning"]
