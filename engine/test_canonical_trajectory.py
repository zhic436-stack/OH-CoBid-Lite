"""canonical_trajectory 的回归锁（1-3）。

**为什么必须有这个文件**：本轮 fixture 的两个装置 bug（只留 4 个字段、`recorded_payload` 没摊平）
不会让任何东西报错——它们只会让 `@3` 的状态派生**静默少看字段**，
从而产出一份**看起来正常、实际是伪造的 @3 prompt 测量**。
下面第 2 条测试专门钉死这个 bug 类；第 3/4 条用**真实 recorded 数据**做端到端保真门。

★ 全部离线只读，0 次模型调用。
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import canonical_trajectory as ct          # noqa: E402
import run_fixed_trajectory_probe as probe  # noqa: E402

LOG_A = os.path.join(HERE, "demo-runs", "formal-canary-20260928", "log-A")
LOG_B = os.path.join(HERE, "demo-runs", "formal-canary-20260928", "log-B")
HAVE = os.path.isdir(LOG_A) and os.path.isdir(LOG_B)
needs_recorded = pytest.mark.skipif(not HAVE, reason="正式 canary 记录不在本机")


def _hashes(log_dir):
    return [e["payload"]["prompt_prefix_hashes"] for e in probe._model_calls(log_dir)]


# ---------------- 1. fixture 可机械重建且逐字节一致 ----------------


@needs_recorded
def test_fixture_rebuild_is_byte_identical_and_digest_stable():
    fx = ct.build(LOG_A)
    chk = ct.verify_rebuild(fx, LOG_A)
    assert all(chk.values()), chk
    assert chk["contains_verbatim_wallclock"] is True, "墙钟文本必须原样保留（不得 normalize）"
    # 墙钟原文必须真的在 fixture 里，且是 A 那一份（0.03s）
    us = [p["user_raw"] for p in fx["pairs"] if p["kind"] == "run_command"]
    assert any("passed in 0.03s" in (u or "") for u in us), us


# ---------------- 2. ★ 钉死「嵌套 payload 未摊平」这个 bug 类 ----------------


@needs_recorded
def test_assembler_pairs_flattens_recorded_payload_into_consumable_fields():
    """`epoch_state.delta_of` 读的是**顶层** ok/path/command/content_sha256/sha256。

    fixture 的行把原始 payload 嵌在 `recorded_payload` 里；若 `assembler_pairs`
    不摊平，状态层就会静默少看字段 —— 实测表现是 `@3` 从第一条 state_delta 起
    就与真实记录不符。这条测试直接钉住摊平行为。
    """
    fx = ct.build(LOG_A)
    pairs = ct.assembler_pairs(fx["pairs"], 3)
    assert len(pairs) == 3
    for p in pairs:
        for k in ("kind", "ok", "path", "assistant", "user"):
            assert k in p, ("缺字段 " + k, sorted(p))
    assert pairs[2]["kind"] == "read_file"
    assert pairs[2].get("content_sha256"), "read_file 的 content_sha256 必须可见"
    assert pairs[2]["assistant"] == fx["pairs"][2]["assistant_raw"]
    assert pairs[2]["user"] == fx["pairs"][2]["user_raw"]
    # 直接喂给状态层，必须真能产出 delta（而不是因为看不到字段而返回 None）
    import epoch_state as es
    assert es.delta_of(pairs[2]) is not None
    assert es.delta_of(pairs[2])["op"] == "read"


# ---------------- 3. A 臂：冻结 prompt 必须 == 正式 canary 真正发出的 prompt ----------------


@needs_recorded
def test_arm_a_frozen_prompts_reproduce_recorded_hashes_exactly():
    fx = ct.build(LOG_A)
    prompts = probe.build_prompts(fx)
    rec = _hashes(LOG_A)
    got = [r["prefix_hashes"] == rec[i] for i, r in enumerate(prompts["legacy"])]
    assert got == [True] * 7, got


# ---------------- 4. B 臂：1..6 复现，step 7 的差异只能由 canonical source 解释 ----------------


@needs_recorded
def test_arm_b_reproduces_recorded_except_the_canonicalized_step():
    fx = ct.build(LOG_A)
    prompts = probe.build_prompts(fx)
    rec = _hashes(LOG_B)
    got = [r["prefix_hashes"] == rec[i] for i, r in enumerate(prompts["layered-context@3"])]
    assert got[:6] == [True] * 6, got
    assert got[6] is False, "step 7 用的是 canonical 的 0.03s，B 当时是 0.02s ⇒ 预期不同"
    # 差异必须能被「用 B 自己的 pairs 重建」完全解释，否则就说明装置另有偏差
    own = probe.build_prompts(fx, rows_by_arm={"layered-context@3": ct.recorded_pairs(LOG_B)})
    own_got = [r["prefix_hashes"] == rec[i]
               for i, r in enumerate(own["layered-context@3"])]
    assert own_got == [True] * 7, own_got


# ---------------- 5. 选择规则不得按结果挑源 ----------------


@needs_recorded
def test_canonical_source_is_the_pre_executed_first_arm():
    fx = ct.build(LOG_A)
    assert "第一臂" in fx["source_arm"]
    assert os.path.abspath(LOG_A) == fx["source_run_dir"]
    assert "未做任何 normalize" in fx["verbatim_note"]
    assert fx["pair_count"] == 6
