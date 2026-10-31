"""1-1 结构指标仪器（只读；零模型调用）。

裁定约束（2026-09-25，见 1-1-v2-design.md §11.0 / §13 / §14）：

1. **前缀不变量只能定义在 (role, content) 消息序列上**，不能定义在"拼接后的正文"上。
   ⇒ 所有前缀哈希都带 role；从"我们的装配"映射到 provider token 流那一步恒为 unknown。
   （旧字段 prefix_hashes 仅哈希 content，保留不动，只用于历史逐字节复现。）
2. **不产出任何"综合 cache 分数"。** 物理含义不同的量分开报：
   Stable prefix size / Dynamic suffix size / Append-only continuity / Reset frequency /
   Prefix promise correctness。
3. **第一次调用的 realized 一律 unknown**（不写 0，也不写满值）。
4. 估算 token 一律带 tokens_basis，不假装与 tokenizer 同精度。
5. 声明侧（declared）与事实侧（realized）**必须并列报告**：只报声明等于只报承诺。

用法（不写任何文件、不调任何模型）：

  python context_metrics.py calibrate --log-dir demo-runs/a1-log --pack legacy --task demo-runs/p1c_task.json
  python context_metrics.py baseline  --log-dir demo-runs/b1-log --pack layered --task demo-runs/p1c_task.json --json
"""

import argparse
import json
import os
import sys

import context_manager as cm
import context_pack as cp

UNKNOWN = "unknown"
TOKENS_BASIS = {"method": "estimated", "tokenizer": None}


# ---------------- A：历史抢救的**候选构造与搜索**（按 §10.4 预登记实现） ----------------

# 请求参数键：**从 worker_runtime._exec 的代码读出**，不是猜的——
#   list_dir/read_file 读 path；write_file 读 path + content；run_command 读 command。
# 动作事件 payload 里的其它键（items/chars/bytes/sha256/created/…）都是**执行结果**，不属于请求。
REQUEST_ARG_KEYS = {
    "list_dir": ("path",),
    "read_file": ("path",),
    "write_file": ("path", "content"),
    "run_command": ("command",),
}
ASSISTANT_LIMIT = 1500


def recovery_candidates(kind, action_payload, limit=ASSISTANT_LIMIT):
    """按**登记过的**候选空间生成候选 assistant 文本。

    自由度只有两个：**键序**、**是否按 1500 字符截断**。
    请求参数不全（例如 write_file 缺 content）⇒ 候选集为空，**不去补猜**。
    """
    import itertools
    keys = REQUEST_ARG_KEYS.get(str(kind))
    if not keys:
        return []
    args = {}
    for k in keys:
        if k not in (action_payload or {}):
            return []                      # 参数不齐 ⇒ 空候选集（登记语义）
        args[k] = action_payload[k]
    out = []
    for perm in itertools.permutations(("action",) + tuple(keys)):
        d = {}
        for k in perm:
            d[k] = str(kind) if k == "action" else args[k]
        s = json.dumps(d, ensure_ascii=False)
        out.append(s)
        if len(s) > limit:
            out.append(s[:limit])
    seen, uniq = set(), []
    for s in out:
        if s not in seen:
            seen.add(s)
            uniq.append(s)
    return uniq


def _iter_pairs_with_actions(log_dir):
    """按 seq 顺序把 (动作事件 payload, observation) 配成对。"""
    d = os.path.join(log_dir, "events")
    seq, last_action = [], {}
    if not os.path.isdir(d):
        return seq
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, name), "r", encoding="utf-8") as f:
                ev = json.load(f)
        except Exception:
            continue
        kind = str(ev.get("kind"))
        if kind == "observation":
            p = ev.get("payload") or {}
            seq.append({"kind": p.get("action"), "result": p.get("result") or {},
                        "action_payload": last_action})
        elif kind not in ("model_call", "task_started", "task_finished"):
            last_action = ev.get("payload") or {}
    return seq


def attempt_historical_recovery(log_dir):
    """A：只读、零模型调用。判定顺序 = 预登记的顺序，不在现场加任何东西。"""
    calls = load_recorded_calls(log_dir)
    if not calls:
        return {"verdict": RECOVERY_NONE, "solutions": 0,
                "reason": "没有 model_call 事件", "pairs": []}
    hashes = calls[-1]["content_hashes"]
    seq = _iter_pairs_with_actions(log_dir)
    # ★ oracle 定位（**不是**候选空间的一部分，只是把"去哪儿读 oracle"按 pack 布局算对）：
    #   两个 pack 都把 ⑤ observation tail **追加在最后**；第 k 次调用含 pairs[:k]，
    #   所以 pair i 最早出现在第 (i+1) 次调用里，且在那里它是**最后一对** ⇒ 读该调用末尾两条。
    #   ⚠ 不能用"最后一次调用的末尾 2n 条"：layered 有滑窗，最后一次调用可能只留了后几对。
    #   （legacy 无窗口时二者等价。）
    rows, per_pair_counts, blockers = [], [], []
    for i, item in enumerate(seq):
        if i + 1 >= len(calls):
            ai = ui = None
        else:
            h = calls[i + 1]["content_hashes"]
            ai, ui = len(h) - 2, len(h) - 1
        row = {"pair": i, "kind": item["kind"],
               "action_payload_keys": sorted((item["action_payload"] or {}).keys())}
        if ai is None or ai < 0:
            row.update({"candidates": None, "solutions": None, "verdict": "layout_mismatch",
                        "note": "记录的消息哈希不足，无法定位该对"})
            rows.append(row)
            blockers.append("layout_mismatch@%d" % i)
            continue
        h = calls[i + 1]["content_hashes"]
        cands = recovery_candidates(item["kind"], item["action_payload"])
        hits = [c for c in cands if cm._sha(c) == h[ai]]
        # 诊断（**不参与判定**）：user 半边是否逐字节可复现
        user_text = "观察结果：" + json.dumps(item["result"], ensure_ascii=False)[:3000]
        row.update({"candidates": len(cands), "solutions": len(hits),
                    "user_side_bit_exact": (cm._sha(user_text) == h[ui]),
                    "candidate_sample": (cands[0][:80] if cands else None)})
        rows.append(row)
        per_pair_counts.append(len(hits))
    overall = classify_recovery([1] * sum(per_pair_counts) if per_pair_counts else [])
    if blockers or any(c == 0 for c in per_pair_counts) or not per_pair_counts:
        verdict, sols, note = RECOVERY_NONE, 0, "存在候选集为空的对 ⇒ 无解"
    elif any(c > 1 for c in per_pair_counts):
        verdict, sols = RECOVERY_AMBIGUOUS, max(per_pair_counts)
        note = "至少一对存在多个候选产生同一已记录哈希，不能挑一个当历史真相"
    else:
        verdict, sols = RECOVERY_UNIQUE, 1
        note = "所有对都唯一；仍属 historical_recovery，不得冒充 schema v2 精确 replay"
    return {"verdict": verdict, "solutions": sols, "note": note,
            "evidence_class": "historical_recovery",
            "pairs_total": len(seq), "per_pair_solutions": per_pair_counts,
            "user_side_bit_exact_all": (all(r.get("user_side_bit_exact") for r in rows)
                                        if rows else None),
            "blockers": blockers, "pairs": rows}

# ---------------- A 的**禁止扩张**清单（2026-09-25 用户裁定，跑之前登记） ----------------
# 若 A 跑出 unrecoverable / ambiguous，**不得**为了救 a1/b1 在现场扩大候选空间。
# 登记过的候选空间只有两个自由度：**键序** 与 **是否应用 1500 字符截断**。
FORBIDDEN_RECOVERY_EXPANSIONS = (
    "猜 content",
    "从 sha256 反推内容",
    "从最终文件状态倒推当时的 content",
    "用模型猜测原始 action 文本",
)
RECOVERY_FORBIDDEN_NOTE = (
    "越过这条线就不再是 historical_recovery，而是 historical reconstruction fiction —— "
    "没有证据就不制造精确结论（I9）。"
)
# A 失败后，v1 的 dry-run 一脉永久降级为：
RECOVERY_FAILURE_DOWNGRADE = "historical approximate analysis only"


# ---------------- A（历史抢救）的判定分类器：**跑搜索之前就登记好** ----------------
RECOVERY_UNIQUE = "recovered_unique"
RECOVERY_AMBIGUOUS = "ambiguous"
RECOVERY_NONE = "unrecoverable"


def classify_recovery(hits):
    """把"命中过历史哈希的候选"分成唯一解 / 多解 / 无解。

    ★ 纪律（2026-09-25 预先登记）：
      1. 能构造候选；2. 匹配历史哈希；3. 数解的个数；
      4. **只有唯一解**才叫 recovered_unique；
      5. 多解必须叫 ambiguous —— 存在多个产生同一已记录哈希的候选输入，
         **不能挑一个当历史真相**；
      6. 无解叫 unrecoverable，不得声称恢复成功；
      7. 即使唯一，也**仍属 historical_recovery**，绝不允许冒充 schema v2 的精确 replay。
    """
    n = len(hits or [])
    if n == 0:
        return {"verdict": RECOVERY_NONE, "solutions": 0,
                "evidence_class": "historical_recovery",
                "note": "无解：不得声称恢复成功"}
    if n == 1:
        return {"verdict": RECOVERY_UNIQUE, "solutions": 1,
                "evidence_class": "historical_recovery",
                "note": "唯一解；仍属 historical_recovery，不得冒充 schema v2 精确 replay"}
    return {"verdict": RECOVERY_AMBIGUOUS, "solutions": n,
            "evidence_class": "historical_recovery",
            "note": "多解：多个候选产生同一已记录哈希，不能挑一个当历史真相"}


# pack 声明的稳定层（按消息序）。未登记的 pack 一律返回 None —— **不猜**。
# ★ 2026-09-28：登记 layered-context@3。依据不是猜，而是**装配器自己声明的层**：
#   render_epoch_segment 的 layout 前两条固定是 immutable_prefix / task_context_pack
#   （C1：稳定区只来自 immutable prefix + task context），role_family_prefix 存在时同属稳定区。
#   现在这份声明还随每次调用落进 context_boundary provenance，可逐字节核对。
STABLE_LAYERS = {
    "legacy-full-history@1": ("immutable_prefix", "task_context_pack"),
    "layered-context@2": ("immutable_prefix", "role_family_prefix", "task_context_pack"),
    "layered-context@3": ("immutable_prefix", "role_family_prefix", "task_context_pack"),
}


def stable_layers(pack_component):
    return STABLE_LAYERS.get(str(pack_component))


def _int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def measure(messages, meta):
    """声明侧：只看本次装配。返回的 per_message_tokens / *_hashes 供相邻比较用。"""
    toks = [cm.estimate_tokens(m.get("content")) for m in messages]
    total = int(meta.get("estimated_prompt_tokens") or 0)
    rec = {
        "pack": meta.get("pack"),
        "messages": len(messages),
        "prompt_tokens": total,
        "per_message_tokens": toks,
        "content_hashes": list(meta.get("prefix_hashes") or []),
        "canonical_digest": meta.get("canonical_digest"),
        "role_aware_hashes": list(meta.get("prefix_hashes_role_aware") or []),
        "tokens_basis": dict(TOKENS_BASIS),
        "declared_stable_prefix_messages": UNKNOWN,
        "declared_stable_prefix_tokens": UNKNOWN,
        "declared_first_dynamic_message_index": UNKNOWN,
        "dynamic_suffix_tokens": UNKNOWN,
        "stable_prefix_ratio": UNKNOWN,
        "stable_prefix_ratio_basis": "token 口径（取代旧 msgcount pstab；两者不可比）",
    }
    st = stable_layers(rec["pack"])
    lay = meta.get("layout")
    bd = meta.get("context_boundary")
    # ★ 1-2：优先用**装配时产生的 provenance**（而不是按 pack 名查表）来判边界。
    #   表只作为旧日志（无 provenance）的 fallback。
    if bd is not None:
        import context_boundary as cb
        rec["context_boundary_schema"] = bd.get("schema")
        rec["boundary_source"] = "assembler_declared_provenance@%s" % bd.get("schema")
        rec["attribution"] = cb.attribute(messages, bd, estimate_tokens=cm.estimate_tokens)
        lay = [{"i": m["i"], "layer": (m.get("component_kinds") or [None])[0]}
               for m in (bd.get("messages") or [])]
    else:
        rec["boundary_source"] = "pack_registry_table（旧日志无 provenance）"
    if st is None or not lay:
        rec["boundary_basis"] = ("pack 未登记稳定层 ⇒ 不声明边界" if st is None
                                 else "缺少 layout ⇒ 不声明边界")
        return rec
    n = 0
    for e in lay:
        if e.get("layer") in st:
            n += 1
        else:
            break
    stable_tokens = sum(toks[e["i"]] for e in lay[:n])
    rec["declared_stable_prefix_messages"] = n
    rec["declared_stable_prefix_tokens"] = stable_tokens
    rec["declared_first_dynamic_message_index"] = n + 1
    rec["dynamic_suffix_tokens"] = total - stable_tokens
    rec["stable_prefix_ratio"] = (round(stable_tokens / float(total), 4) if total else UNKNOWN)
    rec["boundary_basis"] = "声明：layout 前 %d 条属于稳定层 %s（来源：%s）" % (
        n, "|".join(st), rec.get("boundary_source"))
    return rec


def compare(prev, cur):
    """事实侧：与上一次调用比。prev=None ⇒ 全部 unknown（不得写 0 或满值）。"""
    if prev is None or not prev.get("role_aware_hashes"):
        return {
            "realized_lcp_messages": UNKNOWN,
            "realized_stable_prefix_tokens": UNKNOWN,
            "realized_first_dynamic_message_index": UNKNOWN,
            "prefix_promise_kept": UNKNOWN,
            "append_only": UNKNOWN,
            "realized_basis": "第一次调用没有可比对象 ⇒ unknown（不得写 0、也不得写满值）",
        }
    ph = prev["role_aware_hashes"]
    ch = cur["role_aware_hashes"]
    lcp = 0
    while lcp < len(ph) and lcp < len(ch) and ph[lcp] == ch[lcp]:
        lcp += 1
    n_decl = cur.get("declared_stable_prefix_messages")
    return {
        "realized_lcp_messages": lcp,
        "realized_stable_prefix_tokens": sum(cur["per_message_tokens"][:lcp]),
        "realized_first_dynamic_message_index": lcp + 1,
        # 承诺是否守住的**唯一**机检判据：事实前缀必须至少覆盖声明稳定区
        "prefix_promise_kept": (lcp >= n_decl) if _int(n_decl) else UNKNOWN,
        # append-only：上一次的**整条** prompt 是本次的前缀
        "append_only": (len(ph) <= len(ch) and ch[:len(ph)] == ph),
        "messages_prev": len(ph),
        "messages_cur": len(ch),
        "realized_basis": "上一次 prompt 与本次的最长公共前缀（role+content 哈希）",
    }


def series(records):
    out = []
    for i, r in enumerate(records):
        m = dict(r)
        m.update(compare(records[i - 1] if i else None, r))
        out.append(m)
    return out


def summarize(ser):
    """五个物理含义不同的量分开报，**不给综合分**。"""
    calls = len(ser)
    toks = [r["prompt_tokens"] for r in ser]
    apt = [r for r in ser if isinstance(r.get("append_only"), bool)]
    resets = [r for r in apt if r["append_only"] is False]
    kept = [r for r in ser if isinstance(r.get("prefix_promise_kept"), bool)]
    kept_ok = [r for r in kept if r["prefix_promise_kept"]]
    stable_msgs = [r["declared_stable_prefix_messages"] for r in ser]
    stable_toks = [r["declared_stable_prefix_tokens"] for r in ser
                   if _int(r["declared_stable_prefix_tokens"])]
    dyn_toks = [r["dynamic_suffix_tokens"] for r in ser if _int(r["dynamic_suffix_tokens"])]
    idx = [r["declared_first_dynamic_message_index"] for r in ser]
    real_idx = [r["realized_first_dynamic_message_index"] for r in ser
                if _int(r["realized_first_dynamic_message_index"])]
    return {
        "calls": calls,
        "tokens_basis": dict(TOKENS_BASIS),
        "1_stable_prefix_size": {
            "messages_per_call": stable_msgs,
            "messages_constant": (len(set(stable_msgs)) == 1 if stable_msgs else UNKNOWN),
            "tokens_min": (min(stable_toks) if stable_toks else UNKNOWN),
            "tokens_last": (stable_toks[-1] if stable_toks else UNKNOWN),
        },
        "2_dynamic_suffix_size": {
            "tokens_series": dyn_toks,
            "tokens_min": (min(dyn_toks) if dyn_toks else UNKNOWN),
            "tokens_max": (max(dyn_toks) if dyn_toks else UNKNOWN),
            "tokens_last": (dyn_toks[-1] if dyn_toks else UNKNOWN),
        },
        "3_append_only_continuity": {
            "pairs_observed": len(apt),
            "append_only_pairs": len(apt) - len(resets),
            "ratio": (round((len(apt) - len(resets)) / float(len(apt)), 4) if apt else UNKNOWN),
        },
        "4_reset_frequency": {
            "resets": len(resets),
            "per_call": (round(len(resets) / float(len(apt)), 4) if apt else UNKNOWN),
            "reset_at_call": [i + 1 for i, r in enumerate(ser) if r.get("append_only") is False],
        },
        "5_prefix_promise_correctness": {
            "declared_first_dynamic_message_index_per_call": idx,
            "declared_index_constant": (len(set(idx)) == 1 if idx else UNKNOWN),
            "realized_first_dynamic_message_index_per_call": real_idx,
            "pairs_checked": len(kept),
            "pairs_kept": len(kept_ok),
            "all_kept": (len(kept_ok) == len(kept) if kept else UNKNOWN),
        },
        "prompt_tokens_series": toks,
        "prompt_tokens_total": sum(toks),
        "prompt_tokens_first": (toks[0] if toks else UNKNOWN),
        "prompt_tokens_last": (toks[-1] if toks else UNKNOWN),
        "growth_slope_tokens_per_call": (round((toks[-1] - toks[0]) / float(calls - 1), 2)
                                        if calls > 1 else UNKNOWN),
    }


# ---------------- 与真实日志对照（A-G1） ----------------

def load_recorded_calls(log_dir):
    d = os.path.join(log_dir, "events")
    out = []
    if not os.path.isdir(d):
        return out
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, name), "r", encoding="utf-8") as f:
                ev = json.load(f)
        except Exception:
            continue
        if str(ev.get("kind")) != "model_call":
            continue
        p = ev.get("payload") or {}
        out.append({
            "event": name,
            "step": p.get("step"),
            "pack": p.get("pack"),
            "content_hashes": list(p.get("prompt_prefix_hashes") or []),
            "canonical_digest": p.get("canonical_digest"),
            "estimated_prompt_tokens": p.get("estimated_prompt_tokens"),
            "immutable_prefix_hash": p.get("immutable_prefix_hash"),
            "prompt_tokens_actual": (p.get("usage") or {}).get("prompt_tokens"),
        })
    out.sort(key=lambda r: (r["step"] if _int(r["step"]) else 0))
    return out


def load_task_started(log_dir):
    d = os.path.join(log_dir, "events")
    if not os.path.isdir(d):
        return {}
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, name), "r", encoding="utf-8") as f:
                ev = json.load(f)
        except Exception:
            continue
        if str(ev.get("kind")) == "task_started":
            return ev.get("payload") or {}
    return {}


def replay(log_dir, pack_decl, system_text, task_text, max_steps, policy=None,
           mode="canonical"):
    """mode=canonical（event schema>=2，逐字节读回原文）或 recovery（schema v1，标 inferred）。"""
    if mode == "recovery":
        pairs, _warn = cm.historical_recovery_pairs(log_dir)
    else:
        pairs, _warn = cm.read_recorded_pairs(log_dir)
    recs = []
    for k in range(len(pairs) + 1):
        msgs, meta = cm.build_messages(pack=pack_decl, system_text=system_text,
                                       task_text=task_text, pairs=pairs[:k], step=k + 1,
                                       max_steps=max_steps, policy=policy)
        recs.append(measure(msgs, meta))
    tag = "inferred" if mode == "recovery" else "recorded"
    for r in recs:
        r["reconstruction"] = tag
    return recs, pairs


def recover_inputs(log_dir, task_obj, scheme_candidates, steps_candidates, pack_decl, policy=None):
    """用具录下来的 call-1 哈希当 oracle，反推当时实际使用的 (scheme, steps)。

    ⚠ 这本身是在暴露一个**装置缺口**：run 日志只记了 prompt 的哈希，没记构造 prompt 的输入
    （deliverables / scheme / max_steps 都不在 task_started 里）。
    """
    import worker_runtime as wr
    recorded = load_recorded_calls(log_dir)
    if not recorded:
        return [], "日志里没有 model_call 事件"
    r1 = recorded[0]
    ts = load_task_started(log_dir)
    declared = [{"rel": d, "is_dir": False} for d in (ts.get("declared") or [])]
    hits = []
    for scheme_text in scheme_candidates:
        for steps in steps_candidates:
            task_text = wr.build_brief(task_obj, declared, scheme_text, steps)
            _msgs, meta = cm.build_messages(pack=pack_decl, system_text=wr.SYS_WORKER,
                                            task_text=task_text, pairs=[], step=1,
                                            max_steps=steps, policy=policy)
            if (meta.get("prefix_hashes") == r1["content_hashes"]
                    and meta.get("estimated_prompt_tokens") == r1["estimated_prompt_tokens"]
                    and meta.get("canonical_digest") == r1["canonical_digest"]):
                hits.append({"scheme": scheme_text, "steps": steps})
    return hits, None


def verify_against_recorded(replayed, recorded):
    """逐调用逐字段比对。任一字段不等即 FAIL —— 这是 A-G1 的判据。"""
    rows = []
    ok = True
    for i, rec in enumerate(replayed):
        r = recorded[i] if i < len(recorded) else None
        if r is None:
            rows.append({"call": i + 1, "recorded": False})
            ok = False
            continue
        row = {
            "call": i + 1,
            "messages_recorded": len(r["content_hashes"]),
            "messages_replayed": len(rec["content_hashes"]),
            "content_hashes_match": (rec["content_hashes"] == r["content_hashes"]),
            "estimated_prompt_tokens_match": (rec["prompt_tokens"] == r["estimated_prompt_tokens"]),
            "canonical_digest_match": (rec.get("canonical_digest") is None or
                                       rec["canonical_digest"] == r["canonical_digest"]),
            "prompt_tokens_actual": r["prompt_tokens_actual"],
        }
        rows.append(row)
        if not (row["content_hashes_match"] and row["estimated_prompt_tokens_match"]):
            ok = False
    if len(replayed) != len(recorded):
        ok = False
    return {"AG1_verdict": ("PASS" if ok else "FAIL"),
            "calls_replayed": len(replayed), "calls_recorded": len(recorded),
            "rows": rows}


# ---------------- CLI ----------------

def _pack_decl(name):
    return cp.legacy() if str(name) == "legacy" else {"id": "layered-context", "version": 2}


def _rebuild(args):
    with open(args.task, "r", encoding="utf-8") as f:
        task_obj = json.load(f)
    schemes = []
    if args.scheme_file and os.path.exists(args.scheme_file):
        with open(args.scheme_file, "r", encoding="utf-8") as f:
            schemes.append(f.read().strip())
    else:
        for cand in ("demo-runs/scheme.txt", "_vdc_scheme.txt"):
            if os.path.exists(cand):
                with open(cand, "r", encoding="utf-8") as f:
                    schemes.append(f.read().strip())
    schemes.append(None)
    steps = [args.steps] if args.steps else list(range(1, 25))
    pack_decl = _pack_decl(args.pack)
    hits, err = recover_inputs(args.log_dir, task_obj, schemes, steps, pack_decl)
    return task_obj, hits, err, pack_decl


def main(argv=None):
    ap = argparse.ArgumentParser(description="1-1 结构指标仪器（只读，零模型调用）")
    ap.add_argument("cmd", choices=["calibrate", "baseline", "recover"])
    ap.add_argument("--log-dir", required=True)
    ap.add_argument("--pack", default="legacy", choices=["legacy", "layered"])
    ap.add_argument("--task", default="", help="任务 JSON（补 deliverables；日志里没记）")
    ap.add_argument("--scheme-file", default="")
    ap.add_argument("--steps", type=int, default=0, help="不给就在 1..24 里用哈希 oracle 反推")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "recover":
        res = attempt_historical_recovery(args.log_dir)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        print("A / historical_recovery  " + args.log_dir + "   （只读，零模型调用）")
        print("=" * 62)
        print("OVERALL VERDICT = " + str(res["verdict"]) + "   solutions=" + str(res["solutions"]))
        print("note: " + str(res.get("note", "")))
        print("pairs=%s  user_side_bit_exact_all=%s  blockers=%s"
              % (res.get("pairs_total"), res.get("user_side_bit_exact_all"), res.get("blockers")))
        for r in res.get("pairs", []):
            print("  pair %s  kind=%-11s cand=%-4s sol=%-4s user_bit_exact=%s  args=%s"
                  % (r.get("pair"), r.get("kind"), r.get("candidates"), r.get("solutions"),
                     r.get("user_side_bit_exact"), r.get("action_payload_keys")))
        return 0

    if not args.task:
        print("calibrate/baseline 需要 --task")
        return 2
    task_obj, hits, err, pack_decl = _rebuild(args)
    if err:
        print("[A-G1] 无法标定：" + err)
        return 1
    if not hits:
        print("[A-G1] FAIL：用录下来的 call-1 哈希反推不出当时的 (scheme, steps)。")
        print("        这说明我们连'当时到底给模型发了什么'都重建不准 —— 按裁定立即停。")
        return 1
    hit = hits[0]
    task_text = None
    import worker_runtime as wr
    ts = load_task_started(args.log_dir)
    declared = [{"rel": d, "is_dir": False} for d in (ts.get("declared") or [])]
    task_text = wr.build_brief(task_obj, declared, hit["scheme"], hit["steps"])

    replayed, pairs = replay(args.log_dir, pack_decl, wr.SYS_WORKER, task_text,
                             hit["steps"], policy=cm.load_policy())
    recorded = load_recorded_calls(args.log_dir)
    verdict = verify_against_recorded(replayed, recorded)
    ser = series(replayed)
    summary = summarize(ser)

    if args.cmd == "calibrate":
        out = {"log_dir": args.log_dir, "pack": args.pack, "recovered_inputs":
               {"steps": hit["steps"], "scheme_chars": len(hit["scheme"] or ""),
                "scheme_sha256": cm._sha(hit["scheme"] or ""), "hits": len(hits)},
               "instrument_check_AG1": verdict}
        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if verdict["AG1_verdict"] == "PASS" else 1
        print("A-G1 装置标定  " + args.log_dir + "  pack=" + args.pack)
        print("=" * 60)
        print("反推输入：steps=%s  scheme=%d 字符  sha256=%s  命中组合=%d"
              % (hit["steps"], len(hit["scheme"] or ""), cm._sha(hit["scheme"] or "")[:12], len(hits)))
        print("调用数：replayed=%d  recorded=%d" % (verdict["calls_replayed"], verdict["calls_recorded"]))
        for row in verdict["rows"]:
            print("  call %d: hashes=%s  est_tokens=%s  digest=%s  (%s msgs)"
                  % (row["call"], row["content_hashes_match"], row["estimated_prompt_tokens_match"],
                     row.get("canonical_digest_match"), row["messages_replayed"]))
        print("")
        print("A-G1 VERDICT = " + verdict["AG1_verdict"])
        return 0 if verdict["AG1_verdict"] == "PASS" else 1

    out = {"log_dir": args.log_dir, "pack": args.pack, "instrument_check_AG1": verdict,
           "structural_cache_readiness": summary}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if verdict["AG1_verdict"] == "PASS" else 1
    print("STRUCTURAL CACHE READINESS  " + args.log_dir + "  pack=" + args.pack)
    print("=" * 66)
    print("A-G1 = " + verdict["AG1_verdict"] + "   tokens_basis = estimated (tokenizer: null)")
    print("")
    for key in ("1_stable_prefix_size", "2_dynamic_suffix_size", "3_append_only_continuity",
                "4_reset_frequency", "5_prefix_promise_correctness"):
        print(key + ":")
        for k, v in sorted(summary[key].items()):
            print("    %-46s %s" % (k, v))
    print("prompt_tokens_series      " + str(summary["prompt_tokens_series"]))
    print("prompt_tokens_total       %s" % summary["prompt_tokens_total"])
    print("growth_slope_tokens/call  %s" % summary["growth_slope_tokens_per_call"])
    return 0 if verdict["AG1_verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
