"""context_metrics 仪器的守卫测试（2026-09-25）。

锁的是判决性性质，不是实现细节：
  - 未登记的 pack 不声明边界（不猜）；
  - 第一次调用的 realized 一律 unknown（不得写 0、也不得写满值）；
  - prefix_promise_kept 可被**证伪**：任何易变字节泄进声明稳定区就必须为 False；
  - append_only 区分"整体追加"与"就地重写"；
  - 报告里**没有综合 cache 分数**，五个量分开。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import context_manager as cm
import context_metrics as mx
import context_pack as cp


PAIRS = [{"assistant": "a1", "user": "u1", "kind": "list_dir", "ok": True, "path": "."},
         {"assistant": "a2", "user": "u2", "kind": "write_file", "ok": True,
          "path": "sandbox/port_util.py", "sha256": "deadbeef"}]


def _call(pack, pairs, **kw):
    msgs, meta = cm.build_messages(pack=pack, system_text="SYS", task_text=kw.pop("task_text", "TASK"),
                                   pairs=pairs, step=kw.pop("step", 1), max_steps=3)
    return mx.measure(msgs, meta)


def test_unknown_pack_declares_no_boundary():
    msgs, meta = cm.build_messages(pack=cp.legacy(), system_text="SYS", task_text="TASK",
                                   pairs=[], step=1, max_steps=3)
    meta["pack"] = "some-unknown-pack@9"
    rec = mx.measure(msgs, meta)
    assert rec["declared_stable_prefix_messages"] == mx.UNKNOWN
    assert rec["stable_prefix_ratio"] == mx.UNKNOWN
    assert "未登记" in rec["boundary_basis"]


def test_declared_stable_zone_is_two_messages_for_both_packs():
    lg = _call(cp.legacy(), [])
    ly = _call({"id": "layered-context", "version": 2}, [])
    # 两个 pack 的最长稳定前缀都是 ①+③（② 从未渲染）
    assert lg["declared_stable_prefix_messages"] == 2
    assert ly["declared_stable_prefix_messages"] == 2
    assert lg["declared_first_dynamic_message_index"] == 3
    assert ly["declared_first_dynamic_message_index"] == 3
    assert lg["stable_prefix_ratio"] > 0
    assert lg["tokens_basis"]["method"] == "estimated"


def test_first_call_realized_is_unknown_not_zero():
    ser = mx.series([_call(cp.legacy(), [])])
    r = ser[0]
    for k in ("realized_lcp_messages", "realized_stable_prefix_tokens",
              "realized_first_dynamic_message_index", "prefix_promise_kept", "append_only"):
        assert r[k] == mx.UNKNOWN, k
    assert r["realized_lcp_messages"] != 0 and r["realized_lcp_messages"] != r["messages"]


def test_prefix_promise_kept_when_task_text_stable():
    a = _call(cp.legacy(), [])
    b = _call(cp.legacy(), PAIRS[:1])
    ser = mx.series([a, b])
    assert ser[1]["prefix_promise_kept"] is True
    assert ser[1]["realized_lcp_messages"] >= 2


def test_prefix_promise_is_falsifiable_when_stable_zone_leaks():
    """把易变内容塞进 ③（声明稳定区）⇒ 承诺必须被判 False。"""
    a = _call(cp.legacy(), [])
    b = _call(cp.legacy(), PAIRS[:1], task_text="TASK-CHANGED")
    ser = mx.series([a, b])
    assert ser[1]["prefix_promise_kept"] is False


def test_append_only_separates_append_from_rewrite():
    """★ 这条测试就是 Claim C 的机检版本。

    让两臂的 step 递增（真实运行就是这样）：legacy 只在尾部追加，整体仍是前缀；
    layered 的 ④ Working State 第 3 条消息里带 step，**每步就地重写** ⇒ 整体前缀被破坏。
    """
    LAYERED = {"id": "layered-context", "version": 2}
    lg = mx.series([_call(cp.legacy(), [], step=1), _call(cp.legacy(), PAIRS[:1], step=2)])
    assert lg[1]["append_only"] is True           # legacy = 整体追加
    ly = mx.series([_call(LAYERED, [], step=1), _call(LAYERED, PAIRS[:1], step=2)])
    assert ly[1]["append_only"] is False          # layered 的 ④ 每步就地重写
    # 但两臂的**声明稳定区**都没被破坏：承诺仍然守住
    assert lg[1]["prefix_promise_kept"] is True
    assert ly[1]["prefix_promise_kept"] is True


def test_summary_reports_five_separate_quantities_and_no_combined_score():
    ser = mx.series([_call(cp.legacy(), []), _call(cp.legacy(), PAIRS[:1]),
                     _call(cp.legacy(), PAIRS)])
    s = mx.summarize(ser)
    for k in ("1_stable_prefix_size", "2_dynamic_suffix_size", "3_append_only_continuity",
              "4_reset_frequency", "5_prefix_promise_correctness"):
        assert k in s
    assert s["3_append_only_continuity"]["append_only_pairs"] == 2
    assert s["4_reset_frequency"]["resets"] == 0
    assert s["5_prefix_promise_correctness"]["all_kept"] is True
    assert s["growth_slope_tokens_per_call"] > 0
    flat = " ".join(sorted(s.keys())).lower()
    assert "score" not in flat and "cache_score" not in flat
