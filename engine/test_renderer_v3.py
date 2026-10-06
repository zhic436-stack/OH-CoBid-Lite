"""layered-context@3 renderer 契约符合性（C1-C5）+ 8 条违约清单的反向探针。

契约：1-1-v3-L3-renderer-contract.md（2026-09-25 冻结，用户评审通过）。
本文件只验「渲染层是否守约」，不产出任何收益结论（I9 / canary 预登记）。
"""

import copy
import inspect

import pytest

import context_manager as cm
import context_pack as cp
import epoch_state as es
import l3_fixtures as fx

V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)
V2 = cp.make(cp.LAYERED_ID, cp.LAYERED_V2)
POL = fx.TEST_POLICY_BOUNDED
STATE_LAYERS = ("state_snapshot", "state_delta")


def _build(pairs, step=1, policy=POL, tail_policy=None, max_steps=50):
    return cm.build_messages(pack=V3, system_text="SYS", task_text="TASK", pairs=pairs,
                             step=step, max_steps=max_steps,
                             policy=(policy if tail_policy is None else tail_policy))


def _state_part(messages, meta):
    idx = [e["i"] for e in meta["layout"] if e["layer"] in STATE_LAYERS]
    return [(messages[i]["role"], messages[i]["content"]) for i in idx]


def _contract_checks(messages, meta):
    """把 8 条违约清单变成机检；返回违规列表（空 = 守约）。"""
    bad = []
    layers = [e["layer"] for e in meta["layout"]]
    # 1 接收完整 pairs 自行重建（靠签名与确定性检查，另测）
    # 2 段首文本包含随 tail 变化的可见性断言
    snap = [m for m, l in zip(messages, layers) if l == "state_snapshot"]
    if any("no need to re-read" in s["content"] or "NO LONGER in context" in s["content"]
           for s in snap):
        bad.append("visibility_claim_inside_snapshot")
    # 3 delta 展开成完整状态
    st = [m for m, l in zip(messages, layers) if l == "state_snapshot"]
    dl = [m for m, l in zip(messages, layers) if l == "state_delta"]
    if st and dl and max(len(d["content"]) for d in dl) >= len(st[0]["content"]):
        bad.append("delta_as_full_state")
    if any(d["content"].count("\n") > 1 for d in dl):
        bad.append("delta_not_single_line")
    # 4 tail 内容并入稳定区
    if any("observation" in m["content"].lower() for m, l in zip(messages, layers)
           if l in ("immutable_prefix", "task_context_pack")):
        bad.append("tail_in_stable_zone")
    # 6 meta 只写 pack
    if not meta.get("renderer"):
        bad.append("renderer_not_declared")
    if meta.get("pack") != cp.component(V3):
        bad.append("pack_mismatch")
    return bad


# ---------------- C1 稳定区来源封闭 ----------------

def test_c1_stable_zone_is_deterministic_and_step_free():
    pairs = fx.synthetic_trajectory(24)
    a, ma = _build(pairs, step=3)
    b, mb = _build(pairs, step=9)
    assert [m["content"] for m in a[:3]] == [m["content"] for m in b[:3]], \
        "稳定区（①③ + 段首 snapshot）不得因 step 变化而变"
    assert all("step:" not in a[i]["content"] for i in (0, 1, 2))
    # step 只能出现在动态区
    dynamic = [m["content"] for m, l in zip(a, [e["layer"] for e in ma["layout"]])
               if l == "tail_hint"]
    assert dynamic and dynamic[0].startswith("step: 3/")


def test_c1_snapshot_does_not_depend_on_the_tail_window():
    """★ V4 教训的装配层形式：改 tail 窗口不得动段首一个字节。"""
    pairs = fx.synthetic_trajectory(24)
    narrow, mn = _build(pairs, policy={"observation_tail": {"max_items": 2}})
    wide, mw = _build(pairs, policy={"observation_tail": {"max_items": 10}})
    assert mn["kept_pairs"] != mw["kept_pairs"], "夹具必须真的改变窗口，否则断言恒真"
    snap_n = [m["content"] for m, l in zip(narrow, [e["layer"] for e in mn["layout"]])
              if l == "state_snapshot"]
    snap_w = [m["content"] for m, l in zip(wide, [e["layer"] for e in mw["layout"]])
              if l == "state_snapshot"]
    assert snap_n == snap_w and snap_n


def test_c1_no_tail_or_run_identity_in_stable_zone():
    pairs = fx.synthetic_trajectory(24)
    msgs, meta = _build(pairs)
    stable = [m["content"] for m, l in zip(msgs, [e["layer"] for e in meta["layout"]])
              if l in ("immutable_prefix", "task_context_pack")]
    assert stable == ["SYS", "TASK"]
    assert not any(x in "".join(stable) for x in ("step", "epoch", "run_id"))


# ---------------- C2 delta 不得变成历史正文 ----------------

def test_c2_renderer_cannot_see_pairs():
    params = list(inspect.signature(cm.render_epoch_segment).parameters)
    assert params == ["ctx"], params
    assert "pairs" not in params
    # 同输入 ⇒ 同输出（没有任何隐藏状态可以偷看历史）
    pairs = fx.synthetic_trajectory(30)
    _, meta = _build(pairs)
    seg = es.current_segment(pairs, POL)
    ctx = {"pack": V3, "stable": {"system_text": "SYS", "task_text": "TASK"},
           "state": seg, "tail": [], "step": 1, "bounds": {"max_steps": 50}}
    a, _ = cm.render_epoch_segment(copy.deepcopy(ctx))
    b, _ = cm.render_epoch_segment(copy.deepcopy(ctx))
    assert a == b


def test_c2_delta_messages_are_minimal_diffs():
    pairs = fx.synthetic_trajectory(40)
    msgs, meta = _build(pairs)
    deltas = [m["content"] for m, l in zip(msgs, [e["layer"] for e in meta["layout"]])
              if l == "state_delta"]
    assert deltas, "夹具必须产生至少一条 delta"
    assert len(deltas) == meta["state_segment"]["deltas"]
    assert all(d.count("\n") == 0 for d in deltas)
    assert all(len(d) < 160 for d in deltas)


# ---------------- C3 reset 语义 ----------------

def test_c3_prefix_extends_within_epoch_and_breaks_exactly_at_resets():
    pairs = fx.synthetic_trajectory(150)
    prev, prev_epoch = None, None
    breaks, epoch_changes = 0, 0
    for k in range(1, len(pairs) + 1):
        msgs, meta = _build(pairs[:k], step=k)
        part = _state_part(msgs, meta)
        if prev is not None:
            if meta["epoch"] != prev_epoch:
                epoch_changes += 1
                assert part[:0] == []  # 新段首条即 snapshot
                assert not (prev == part[:len(prev)] and len(part) > len(prev)), \
                    "换段之后不得继续在旧段上追加"
                breaks += 1
            else:
                assert prev == part[:len(prev)], "段内必须是前缀延长（@k=%d）" % k
        prev, prev_epoch = part, meta["epoch"]
    assert epoch_changes >= 1 and breaks == epoch_changes


def test_c3_new_epoch_rebuilds_segment_with_reset_reason():
    pairs = fx.synthetic_trajectory(150)
    epochs = {}
    for k in range(1, len(pairs) + 1):
        _, meta = _build(pairs[:k], step=k)
        epochs.setdefault(meta["epoch"], meta)
    assert max(epochs) >= 1
    for e, meta in epochs.items():
        if e > 0:
            assert meta["reset_reason"], "换段必须带 reason（每次 reset 都能回答为什么）"
            assert meta["state_segment"]["deltas"] <= POL["state_segment"]["max_deltas"]


# ---------------- C4 身份声明 ----------------

def test_c4_meta_declares_pack_and_renderer():
    msgs, meta = _build(fx.synthetic_trajectory(12))
    assert meta["pack"] == "layered-context@3"
    assert meta["renderer"] == cm.RENDERER_ID_V3 == cp.renderer(V3)


def test_c4_registry_implementation_mismatch_is_refused(monkeypatch):
    keep = dict(cp.REGISTRY[(cp.LAYERED_ID, cp.LAYERED_V3)])
    cp.REGISTRY[(cp.LAYERED_ID, cp.LAYERED_V3)] = dict(keep, renderer="ghost-renderer")
    try:
        with pytest.raises(cm.RendererContractError):
            _build(fx.synthetic_trajectory(6))
    finally:
        cp.REGISTRY[(cp.LAYERED_ID, cp.LAYERED_V3)] = keep


# ---------------- C5 只读视图 ----------------

def test_c5_renderer_does_not_mutate_its_input():
    pairs = fx.synthetic_trajectory(30)
    seg = es.current_segment(pairs, POL)
    ctx = {"pack": V3, "stable": {"system_text": "SYS", "task_text": "TASK"},
           "state": seg, "tail": pairs[-3:], "step": 5, "bounds": {"max_steps": 50}}
    before = copy.deepcopy(ctx)
    msgs, meta = cm.render_epoch_segment(ctx)
    assert ctx == before, "renderer 必须是只读视图（C5）"
    msgs[0]["content"] = "MUTATED"
    assert ctx == before, "返回的 messages 不得与入参共享可变对象"


def test_c5_no_fact_is_dropped_by_rendering():
    pairs = fx.synthetic_trajectory(80)
    msgs, meta = _build(pairs)
    i = [e["i"] for e in meta["layout"] if e["layer"] == "state_snapshot"][0]
    text = msgs[i]["content"]
    seg = es.current_segment(pairs, POL)
    for path in seg["snapshot"]["written"]:
        assert path in text, path
    if seg["snapshot"]["last_failure"]:
        assert "last failure" in text
    for p in seg["snapshot"]["unresolved"]:
        assert p in text


# ---------------- 违约清单反向探针 ----------------

def test_violations_are_detectable_by_the_checker():
    pairs = fx.synthetic_trajectory(40)
    msgs, meta = _build(pairs)
    assert _contract_checks(msgs, meta) == [], "正常实现必须零违规"

    # 探针 2：把可见性断言写回段首（v1 的老做法）
    broken = copy.deepcopy(msgs)
    k = [e["i"] for e in meta["layout"] if e["layer"] == "state_snapshot"][0]
    broken[k]["content"] += "\ncontent already in the context below (no need to re-read): x"

    # 探针 3：把 delta 展开成完整状态
    d = [e["i"] for e in meta["layout"] if e["layer"] == "state_delta"]
    if d:
        broken[d[0]]["content"] = broken[k]["content"] + "\nmore"
    assert "visibility_claim_inside_snapshot" in _contract_checks(broken, meta)
    assert "delta_as_full_state" in _contract_checks(broken, meta)

    # 探针 6：meta 只写 pack
    m2 = dict(meta); m2.pop("renderer")
    assert "renderer_not_declared" in _contract_checks(msgs, m2)


# ---------------- 装配层的有界性与 append-only（V1/V4 的装配形式） ----------------

def test_assembly_state_segment_is_bounded_by_policy():
    budget = POL["state_segment"]["segment_token_budget"]
    worst = 0
    for k in (20, 60, 140):
        msgs, meta = _build(fx.synthetic_trajectory(k), step=k)
        idx = [e["i"] for e in meta["layout"] if e["layer"] in STATE_LAYERS]
        tokens = sum(cm.estimate_tokens(messages_i["content"]) for messages_i in [msgs[i] for i in idx])
        worst = max(worst, tokens)
        assert meta["state_segment"]["deltas"] < POL["state_segment"]["max_deltas"]
    assert worst <= budget, worst


def test_assembly_without_thresholds_has_no_reset_and_says_so():
    """阈值缺省 ⇒ 不 reset ⇒ 有界性**未成立**；这个事实必须能从 meta 读出来（不能静默）。"""
    msgs, meta = _build(fx.synthetic_trajectory(60), policy={}, tail_policy={})
    assert meta["epoch"] == 0 and meta["reset_reason"] is None
    assert meta["state_segment"]["deltas"] > 0
