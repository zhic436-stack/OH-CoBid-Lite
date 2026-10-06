"""test_context_manager.py —— 1-1 Context Manager 验收测试（全离线，0 次模型调用）

判据：
  1. legacy 装配**逐字节复刻** 0-2 之前的行为（单变量纪律由构造保证）
  2. layered 的层结构、顺序、② 留空
  3. ④ 状态只声明"内容真的在上下文里"的文件（不许对已滑出窗口的文件说 no need to re-read）
  4. artifact 版本失效：文件被写之后，"看过"立即作废
  5. ⑤ 的 mandatory：最后一条 + 最后一次失败，超预算也保留
  6. N / W 只约束可选条目；W 是 estimated，不是精确 tokenizer
  7. prompt 曲线有界：legacy 随步数增长，layered 近似常数
  8. 确定性：同样输入 => 同样 messages 与 digest
  9. 不同 pack => 不同 digest（scheme 2 的前提）
 10. 不减少探索权限：build 不修改 pairs，也不存在 read 数量上限
 11. ⑦ 黑名单自检
 12. 未注册的 pack 直接抛（禁止 fallback 已由 0-2 保证）
"""

import json
import os
import tempfile

import context_manager as cm
import context_pack as cp


def _pair(kind="read_file", ok=True, path="a.py", content="X" * 400, sha="s1",
          assistant=None, user=None):
    return {"assistant": assistant if assistant is not None else json.dumps({"action": kind}),
            "user": user if user is not None else ("观察结果：" + json.dumps({"ok": ok, "path": path})),
            "kind": kind, "ok": ok, "path": path, "sha256": sha, "command": None,
            "exit_code": None, "content_sha256": (cm._sha(content) if content else None)}


def _build(pack, pairs, **kw):
    return cm.build_messages(pack=pack, system_text="SYS", task_text="TASK", pairs=pairs,
                             step=kw.get("step", 3), max_steps=kw.get("max_steps", 8),
                             policy=kw.get("policy", {"observation_tail":
                                                       {"max_items": 2,
                                                        "estimated_token_budget": 600}}))


LEGACY = cp.legacy()
LAYERED = {"id": "layered-context", "version": 2}


def test_01_legacy_is_byte_exact():
    pairs = [_pair(), _pair(kind="write_file", content=None)]
    msgs, meta = _build(LEGACY, pairs)
    manual = [{"role": "system", "content": "SYS"}, {"role": "user", "content": "TASK"}]
    for p in pairs:
        manual.append({"role": "assistant", "content": p["assistant"]})
        manual.append({"role": "user", "content": p["user"]})
    assert msgs == manual
    assert meta["dropped_pairs"] == []


def test_02_layered_layer_structure():
    msgs, meta = _build(LAYERED, [_pair()])
    assert msgs[0] == {"role": "system", "content": "SYS"}          # ①
    assert msgs[1] == {"role": "user", "content": "TASK"}           # ③（② 留空故不出现）
    assert msgs[2]["content"].startswith("[Working State]")         # ④
    assert meta["role_family_prefix_present"] is False
    assert "role_family_prefix" not in meta["layers"]


def test_02b_role_family_prefix_slot_exists_but_empty():
    msgs, meta = _build(LAYERED, [])
    assert len([m for m in msgs if m["role"] == "system"]) == 1
    msgs2, meta2 = cm.build_messages(pack=LAYERED, system_text="SYS", task_text="T", pairs=[],
                                     role_prefix="ROLE", policy={"observation_tail": {}})
    assert len([m for m in msgs2 if m["role"] == "system"]) == 2
    assert meta2["role_family_prefix_present"] is True


def test_03_state_only_claims_what_is_really_in_context():
    pairs = [_pair(path="old.py"), _pair(path="new.py")]
    msgs, meta = _build(LAYERED, pairs, policy={"observation_tail": {"max_items": 1}})
    state = [m for m in msgs if m["content"].startswith("[Working State]")][0]["content"]
    assert "new.py" in state
    assert "old.py" not in state, "滑出窗口的文件不许声明 no need to re-read"
    art = [m for m in msgs if m["content"].startswith("[Artifact References]")]
    assert art and "old.py" in art[0]["content"]
    assert "NO LONGER in context" in art[0]["content"]


def test_04_artifact_version_invalidation():
    # 先读 v1，再写出 v2 —— 此时"模型看过 v1"必须立即作废
    pairs = [_pair(kind="read_file", path="p.py", content="V1", sha=None),
             _pair(kind="write_file", path="p.py", content=None, sha="sha-v2")]
    st = cm.derive_state(pairs)
    assert "p.py" not in st["seen"], "写过之后旧版本立即作废"
    assert "p.py" in st["stale"]
    art = cm.render_artifacts(st)
    assert art and "STALE" in art
    # 反向对照：只读不写 => 仍然算 seen，且不算 stale
    st2 = cm.derive_state([_pair(kind="read_file", path="p.py", content="V1", sha=None)])
    assert st2["seen"].get("p.py") and not st2["stale"]


def test_05_mandatory_pairs_survive_over_budget():
    pairs = [_pair(ok=False), _pair(), _pair(), _pair()]
    keep, dropped, mandatory = cm.select_tail(
        pairs, {"observation_tail": {"max_items": 1, "estimated_token_budget": 1}})
    assert keep[-1] == 3, "最后一条必须保留"
    assert 0 in keep, "最后一次失败必须保留"
    assert 0 in mandatory and 3 in mandatory


def test_06_budget_bounds_optional_items_only():
    big = "Z" * 4000
    pairs = [_pair(content=big, user=big) for _ in range(4)]
    keep, dropped, mandatory = cm.select_tail(
        pairs, {"observation_tail": {"max_items": 4, "estimated_token_budget": 900}})
    assert mandatory <= set(keep)
    assert dropped, "预算必须真的丢掉一些可选条目"
    assert cm.tail_tokens(pairs, keep) >= cm.tail_tokens(pairs, list(mandatory))


def test_06b_estimate_is_labelled_estimated():
    assert cm.estimate_tokens("hello world") == 3
    assert cm.estimate_tokens("中文") == 2
    _msgs, meta = _build(LAYERED, [_pair()])
    assert "estimated_prompt_tokens" in meta
    assert not any(k.startswith("exact_") for k in meta)


def test_07_curve_is_bounded_for_layered():
    pairs = [_pair(content="K" * 3000, user="观察结果：" + "K" * 3000) for _ in range(12)]
    pol = {"observation_tail": {"max_items": 2, "estimated_token_budget": 800}}
    curves = {}
    for name, pack in (("legacy", LEGACY), ("layered", LAYERED)):
        c = []
        for k in range(1, len(pairs) + 1):
            _m, meta = _build(pack, pairs[:k], policy=pol, step=k, max_steps=12)
            c.append(meta["estimated_prompt_tokens"])
        curves[name] = c
    assert curves["legacy"][-1] > curves["legacy"][0] * 3, "legacy 应当显著增长"
    assert curves["layered"][-1] < curves["legacy"][-1], "layered 末次必须更小"
    assert curves["layered"][-1] <= curves["layered"][1] * 1.5, "layered 应当近似有界"


def test_08_deterministic():
    pairs = [_pair(), _pair(kind="write_file", content=None)]
    a = _build(LAYERED, pairs)
    b = _build(LAYERED, pairs)
    assert a[0] == b[0]
    assert a[1]["canonical_digest"] == b[1]["canonical_digest"]


def test_09_digest_differs_across_packs():
    pairs = [_pair()]
    _m1, m1 = _build(LEGACY, pairs)
    _m2, m2 = _build(LAYERED, pairs)
    assert m1["canonical_digest"] != m2["canonical_digest"]


def test_10_exploration_is_not_restricted():
    pairs = [_pair(path="f%d.py" % i) for i in range(10)]
    before = json.dumps(pairs, sort_keys=True)
    _msgs, meta = _build(LAYERED, pairs)
    assert json.dumps(pairs, sort_keys=True) == before, "build 不得修改 pairs"
    assert len(pairs) == 10, "没有任何 read 数量上限"
    src = open(cm.__file__, encoding="utf-8").read()
    for forbidden in ("max_reads", "max_actions", "block_read"):
        assert forbidden not in src


def test_11_never_repeat_check():
    _msgs, meta = _build(LAYERED, [_pair()])
    assert cm.forbidden_check(_msgs) == []
    bad = [{"role": "user", "content": json.dumps({"event_id": "0001", "prev": None})}]
    assert "完整 event log" in cm.forbidden_check(bad)


def test_12_unknown_pack_raises():
    try:
        _build({"id": "ghost", "version": 9}, [])
        assert False
    except cp.PackVersionUnavailable:
        pass


def test_13_replay_pairs_from_log():
    """★ 2026-09-25 B 修复 + I9：v1 日志**不再允许**精确 replay。

    demo-runs/p1c-log 是 event schema v1（没有 pair_pushed），所以：
      - replay_pairs 必须显式拒绝（不许静默走错路径）；
      - 历史抢救只能走 historical_recovery_pairs，且结果必须标 inferred。
    """
    if not os.path.isdir("demo-runs/p1c-log"):
        return
    assert cm.event_schema_versions("demo-runs/p1c-log") == [1]
    try:
        cm.replay_pairs("demo-runs/p1c-log")
        assert False, "v1 日志必须拒绝精确 replay"
    except cm.ReplayFidelityError:
        pass
    pairs, warn = cm.historical_recovery_pairs("demo-runs/p1c-log")
    assert len(pairs) == 7 and not warn
    assert pairs[0]["kind"] == "list_dir"
    assert pairs[-1]["kind"] == "run_command"
    assert all(p["reconstruction"] == "inferred" for p in pairs)
