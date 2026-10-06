"""L3 @3 structural metrics（13 项，**分开报，不给综合分**）。

契约（用户评审 2026-09-25）：
  · 每一项都只是**归因工具**，不是「越高越好」的评分；
  · **禁止综合分**（NO_COMBINED_SCORE）；
  · 不许产生「事实越多越好」的倾向 —— **事实完整 ≠ 决策充分**：
    文本里出现了 written/last_failure，不代表模型下一步不需要重新读文件；
  · 真实收益指标（recon_rate / progress / calls / evidence）**离线不可得**，一律 unknown，**不写 0**。

evidence_class：
  offline_fixture  = 合成轨迹上算出来的（只说明机制/装配的性质）
  unknown          = 必须有真实运行才有意义
"""

import context_manager as cm
import context_pack as cp
import epoch_state as es

V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)

NO_COMBINED_SCORE = True
NO_COMBINED_SCORE_NOTE = (
    "本模块不提供任何加权总分/综合分。指标只能**分开看、一起读**："
    "renderer_state_fact_ratio 高但 recon_rate 也高 = 压缩过度；"
    "state_reconstruction_cost 大不等于收益大。")

METRIC_NAMES = (
    "prefix_resets", "actions_per_prefix_reset", "progress_events_per_prefix_reset",
    "tokens_per_prefix_reset", "max_segment_tokens", "dynamic_suffix_tokens",
    "prefix_promise_kept", "segment_append_only_ratio", "snapshot_rederive_match",
    "dropped_facts_after_reset", "state_grounding_errors",
    "renderer_state_fact_ratio", "state_reconstruction_cost",
)

STATE_LAYERS = ("state_snapshot", "state_delta")
TAIL_LAYERS = ("tail_hint", "observation_tail")
STABLE_LAYERS = ("immutable_prefix", "role_family_prefix", "task_context_pack")

# 真实运行才有意义的「归因四联」——离线一律 unknown
REAL_RUN_ONLY = ("recon_rate", "progress_events", "calls", "evidence")


def _tok(text):
    return cm.estimate_tokens(text or "")


def _is_state_relevant(pair):
    """该 observation 是否为「当前状态」提供过事实（决定 legacy 重建成本的分母）。"""
    if pair.get("ok") is False:
        return True
    return pair.get("kind") in ("read_file", "write_file", "run_command", "submit_rejected")


def measure(pairs, policy, step=None, background_available=True):
    """在装配层上逐 k 装配并统计 13 项指标。返回 {metric: {...}} + 归因块。"""
    pairs = list(pairs or [])
    n = len(pairs)
    rows = []
    stable_first = None
    for k in range(1, n + 1):
        msgs, meta = cm.build_messages(pack=V3, system_text="SYS", task_text="TASK",
                                       pairs=pairs[:k], step=(step or k), max_steps=200,
                                       policy=policy)
        lay = {}
        for e in meta["layout"]:
            lay.setdefault(e["layer"], []).append(msgs[e["i"]]["content"])
        stable = [x for name in STABLE_LAYERS for x in lay.get(name, [])]
        state = [x for name in STATE_LAYERS for x in lay.get(name, [])]
        tail = [x for name in TAIL_LAYERS for x in lay.get(name, [])]
        if stable_first is None:
            stable_first = list(stable)
        rows.append({"k": k, "epoch": meta["epoch"], "reset_reason": meta["reset_reason"],
                     "stable": stable, "state": state, "tail": tail,
                     "stable_tokens": sum(_tok(x) for x in stable),
                     "state_tokens": sum(_tok(x) for x in state),
                     "tail_tokens": sum(_tok(x) for x in tail),
                     "kept": len(meta["kept_pairs"])})

    last = rows[-1]
    resets = 0
    for i in range(1, len(rows)):
        prev, cur = rows[i - 1], rows[i]
        if cur["epoch"] != prev["epoch"] or prev["state"] != cur["state"][:len(prev["state"])]:
            resets += 1
    progress = sum(1 for p in pairs if es.is_progress(p))
    state_total = sum(r["state_tokens"] for r in rows)

    def per(total):
        return "unknown" if resets == 0 else round(float(total) / resets, 3)

    # ---- 12: 状态事实来自 epoch_state 的比例（**token 占比**，不是事实条数）----
    num, den = last["state_tokens"], last["state_tokens"] + last["tail_tokens"]
    ratio = "unknown" if den == 0 else round(float(num) / den, 4)

    # ---- 13: 状态重建成本 ----
    legacy_rebuild = sum(_tok(p.get("assistant")) + _tok(p.get("user"))
                         for p in pairs if _is_state_relevant(p))
    epoch_state_tokens = last["state_tokens"]

    # ---- 机制层对账（V3/V5 的同类事实，装配层直接复用）----
    seg_rep = es.build_segments(pairs, policy)
    rederive_ok = all(r["match"] for r in seg_rep["reconciliations"])

    total_tokens = last["stable_tokens"] + last["state_tokens"] + last["tail_tokens"]
    m = {
        "prefix_resets": {"value": resets, "unit": "count", "evidence_class": "offline_fixture",
                          "components": {"epoch_changes": sum(1 for r in rows if r["epoch"] != rows[0]["epoch"])},
                          "note": "段内前缀延长被破坏的次数（装配层）"},
        "actions_per_prefix_reset": {"value": per(n), "unit": "actions/reset",
                                     "evidence_class": "offline_fixture",
                                     "components": {"actions": n, "resets": resets}},
        "progress_events_per_prefix_reset": {"value": per(progress), "unit": "events/reset",
                                            "evidence_class": "offline_fixture",
                                            "components": {"progress_events": progress, "resets": resets}},
        "tokens_per_prefix_reset": {"value": per(state_total), "unit": "tokens/reset",
                                    "evidence_class": "offline_fixture",
                                    "components": {"state_tokens_total": state_total, "resets": resets}},
        "max_segment_tokens": {"value": max(r["state_tokens"] for r in rows), "unit": "tokens",
                               "evidence_class": "offline_fixture",
                               "components": {"budget": (policy.get("state_segment") or {}).get("segment_token_budget")}},
        "dynamic_suffix_tokens": {"value": last["state_tokens"] + last["tail_tokens"], "unit": "tokens",
                                  "evidence_class": "offline_fixture",
                                  "components": {"last": last["state_tokens"] + last["tail_tokens"],
                                                 "max": max(r["state_tokens"] + r["tail_tokens"] for r in rows),
                                                 "state_last": last["state_tokens"],
                                                 "tail_last": last["tail_tokens"]}},
        "prefix_promise_kept": {"value": all(r["stable"] == stable_first for r in rows), "unit": "bool",
                                "evidence_class": "offline_fixture",
                                "components": {"stable_messages": len(stable_first)},
                                "note": "稳定区 ①②③ 在整条轨迹上逐字节不变"},
        "segment_append_only_ratio": {"value": "unknown" if not rows[1:] else
                                      round(1.0 - float(resets) / len(rows[1:]), 4),
                                      "unit": "ratio", "evidence_class": "offline_fixture",
                                      "components": {"comparisons": len(rows[1:]), "breaks": resets}},
        "snapshot_rederive_match": {"value": rederive_ok, "unit": "bool",
                                    "evidence_class": "offline_fixture",
                                    "components": {"steps_checked": len(seg_rep["reconciliations"])},
                                    "note": "增量链 == 全量重算（机制层硬门）"},
        "dropped_facts_after_reset": {"value": seg_rep["dropped_facts_after_reset"], "unit": "facts",
                                      "evidence_class": "offline_fixture",
                                      "components": {"detail": seg_rep["dropped_facts_detail"]}},
        "state_grounding_errors": {"value": seg_rep["state_grounding_errors"], "unit": "count",
                                   "evidence_class": "offline_fixture",
                                   "note": "声称「内容就在下面」但不在窗口里的次数"},
        "renderer_state_fact_ratio": {"value": ratio, "unit": "token share",
                                      "evidence_class": "offline_fixture",
                                      "components": {"epoch_state_tokens": num, "state_plus_tail_tokens": den,
                                                     "tail_tokens": last["tail_tokens"]},
                                      "note": "**token 占比**，不是事实条数；只是归因工具，高不等于好"},
        "state_reconstruction_cost": {"value": legacy_rebuild - epoch_state_tokens, "unit": "tokens",
                                      "evidence_class": "offline_fixture",
                                      "components": {"legacy_state_rebuild_tokens": legacy_rebuild,
                                                     "epoch_state_tokens": epoch_state_tokens},
                                      "note": "**不是收益**：只回答「L3 替代了多少历史负担」；"
                                              "若 tail 仍背着大部分历史，说明结构没变"},
    }
    attribution = {
        "no_combined_score": NO_COMBINED_SCORE,
        "note": NO_COMBINED_SCORE_NOTE,
        "read_together": list(REAL_RUN_ONLY),
        "real_run_only": {name: "unknown" for name in REAL_RUN_ONLY},
        "real_run_only_reason": "合成轨迹上没有真实 Agent 行为，recon/progress/calls/evidence 一律 unknown（**不写 0**）",
        "tail_burden": {
            "tail_tokens_share_of_total": "unknown" if total_tokens == 0 else round(
                float(last["tail_tokens"]) / total_tokens, 4),
            "tail_pairs_kept_ratio": "unknown" if not last["k"] else round(
                float(last["kept"]) / last["k"], 4),
            "history_pairs": last["k"],
            "note": "用来回答「snapshot 变小了，但 tail 是不是还背着 90% 历史」",
        },
        "capability_warning": "事实完整 ≠ 决策充分：文本里出现 written/last_failure，"
                              "不代表模型下一步不需要重新读文件。不要据此推断「事实越多越好」。",
    }
    return {"metrics": m, "attribution": attribution,
            "evidence_class": "offline_fixture", "steps": n,
            "pack": "layered-context@3", "renderer": cm.RENDERER_ID_V3}
