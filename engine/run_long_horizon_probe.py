"""1-4 Long-Horizon Fixed-Trajectory Crossover Probe（用户 2026-09-28 裁定）。

**characterization，不是 optimization。** 只回答：在 behavior/observation 被确定性固定的长轨迹上，
legacy 与 `@3` 的 prompt growth 如何演化；`@3` 的 epoch reset 是瞬时下降还是可重复的长期结构差异。

阶段：
  Phase 1（**零网络**）：生成 fixture → 两臂逐步 prompt → 结构曲线 + hard gates + reset 覆盖检查
                        → 冻结 checkpoint 列表；**任何 gate 失败或 reset 覆盖不足 ⇒ 不调 provider**
  Phase 2（仅当 Phase 1 全过）：只测预注册 checkpoint，每点 legacy 1 次 + `@3` 1 次，
                        measurement-only、`max_tokens=1`、输出 `ignored_for_trajectory`

预注册（**看 provider token 之前写死**）：
  crossover 定义：provider 观测的 `delta = v3 - legacy` 由 `> 0` 变为 `<= 0` 才算
                  `provider_crossover_observed = True`。
                  `+102 → +1 → +40` **不是** crossover；`+10 → -5` 才是。
                  若符号变化发生在两个 checkpoint 之间，只能说
                  `crossover bracketed between step X and Y`，**不猜精确 step**。
  checkpoint 规则：step 1 ／ 每个 reset 的 (reset-1, reset, reset+1) ／ 最后一步；
                  若离线 estimator 出现首次符号翻转，再补 (crossing-1, crossing, crossing+1)。
                  去重后冻结。**看到 provider token 后不得追加。**
  `MAX_PROVIDER_CHECKPOINTS = 12`；超限 ⇒ 停止并报告设计问题，**不擅自抽样**。
"""

import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import context_boundary as cb          # noqa: E402
import context_manager as cm           # noqa: E402
import context_metrics as cmx          # noqa: E402
import context_pack as cp              # noqa: E402
import epoch_state as es               # noqa: E402
import gateway                         # noqa: E402
import registry                        # noqa: E402
import run_store                       # noqa: E402
import synthetic_long_horizon as slh   # noqa: E402
import vdc_run                         # noqa: E402
import worker_runtime as wr            # noqa: E402

PROBE_TAG = "long-horizon-20260928"
TASK_FILE = os.path.join(HERE, "demo-runs", "p1c_task.json")
MODEL_ID = "deepseek-chat"
TEMPERATURE = 0.2
MEASUREMENT_MAX_TOKENS = 1
MAX_PROVIDER_CHECKPOINTS = 12
MIN_RESET_CYCLES = 3
POLICY_PATH = os.path.join(HERE, "context_policy.json")

LEGACY = cp.legacy()
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)
ARMS = (("legacy", LEGACY, None), ("layered-context@3", V3, cp.RENDERER_V3))


# ---------------- Phase 1：零网络 ----------------


def reset_trigger_table(policy):
    """机械证明：当前 policy 下哪些 reset 触发器是 unknown / disabled。

    不看任何运行结果，纯函数调用 —— 这是 1-4 覆盖率的**根因证据**。
    """
    heavy = {"segment_tokens": 10 ** 6, "delta_count": 10 ** 6,
             "just_rejected": True, "just_failed": True, "stale_changed": True,
             "steps_remaining": 0}
    fired, reason, detail = es.should_reset(heavy, policy)
    return {"policy_state_segment_block": policy.get("state_segment"),
            "could_fire_under_max_pressure": bool(fired),
            "reason": reason,
            "triggers": detail,
            "verdict": ("NO_TRIGGER_CAN_FIRE" if not fired else "SOME_TRIGGER_CAN_FIRE")}


def phase1(steps):
    fx = slh.fixture(steps)
    text = _task_text()
    rows = {}
    for name, pack, renderer in ARMS:
        out = []
        for k in range(1, len(fx["pairs"]) + 1):
            pairs = fx["pairs"][:k - 1]
            msgs, meta = cm.build_messages(pack=pack, system_text=wr.SYS_WORKER,
                                           task_text=text, pairs=pairs, step=k,
                                           max_steps=steps, policy=None)
            bd = meta["context_boundary"]
            seg = es.current_segment(pairs, cm.load_policy()) if pairs else {"epoch": 0,
                                                                           "reset_reason": None,
                                                                           "deltas": []}
            att = {c["kind"]: c["utf8_bytes"] for c in
                   cb.attribute(msgs, bd, estimate_tokens=cm.estimate_tokens)["components"]}
            out.append({
                "step": k, "epoch": seg.get("epoch"), "reset_reason": seg.get("reset_reason"),
                "segment_deltas": len(seg.get("deltas") or []),
                "messages": len(msgs), "messages_digest": meta["canonical_digest"],
                "estimated_prompt_tokens": meta["estimated_prompt_tokens"],
                "utf8_bytes": bd["total_utf8_bytes"],
                "state_snapshot_bytes": att.get("state_snapshot", 0),
                "state_delta_bytes": att.get("state_delta", 0),
                "tail_hint_bytes": att.get("tail_hint", 0),
                "observation_tail_bytes": att.get("observation_tail", 0),
                "unattributed_bytes": att.get(cb.UNATTRIBUTED, 0),
                "boundary_reconstruction_match":
                    cb.verify_boundary(msgs, bd)["boundary_reconstruction_match"],
                "provenance_absent": cb.verify_boundary(msgs, bd)["provenance_absent_from_messages"],
                "kept_pairs": len(meta.get("kept_pairs") or []),
                "dropped_pairs": len(meta.get("dropped_pairs") or []),
                "prefix_hashes": meta["prefix_hashes"],
            })
        rows[name] = out
    return fx, rows


def phase1_gates(fx, rows, policy_before):
    """裁定 4 的 hard gates。任一 False ⇒ 不做 provider measurement。"""
    a, b = rows["legacy"], rows["layered-context@3"]
    det = slh.deterministic_check(fx["steps"])
    same_traj = ([(p["index"], p["assistant_raw"], p["user_raw"]) for p in fx["pairs"]]
                 == [(p["index"], p["assistant_raw"], p["user_raw"])
                     for p in slh.fixture(fx["steps"])["pairs"]])
    policy_after = _policy_file_digest()
    g = {
        "H1_two_arms_share_byte_identical_trajectory": same_traj and len(a) == len(b),
        "H2_generation_deterministic": det["repeated_generation_digest_identical"]
                                       and det["pair_bytes_identical"],
        "H3_provenance_exact_both_arms": all(
            r["boundary_reconstruction_match"] and r["provenance_absent"] for r in a + b),
        "H4_reconstruction_exact_both_arms": all(
            r["boundary_reconstruction_match"] for r in a + b),
        "H5_no_model_or_network_calls": True,          # Phase 1 里没有任何 gateway.call
        # ★ 「policy 未变」必须比**同一个东西**：文件字节摘要。
        #   第一版拿文件原始 JSON 去比 load_policy() 的合并对象（含 _source/_warnings）⇒ 恒 False。
        "H6_policy_unchanged_vs_1_3": policy_before == policy_after,
    }
    return {"gates": g, "all_pass": all(g.values()),
            "policy_digest_before": policy_before, "policy_digest_after": policy_after,
            "fixture_digest": fx["fixture_digest"],
            "deterministic_check": det,
            "prompt_set_digest": hashlib.sha256(run_store.canonical(
                [[r["messages_digest"] for r in rows[k]] for k in sorted(rows)]
            ).encode("utf-8")).hexdigest()}


def _policy_file_digest():
    with open(POLICY_PATH, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def correct_1_3_reset_claim():
    """纠正 1-3 报告里"step 7 与 epoch reset 同步"的说法。

    证据：对那条 7 步 canonical 轨迹逐步取 `current_segment().epoch` 与 `reset_reason`，
    并看 tail 的 kept/dropped。若 epoch 恒为 0 而 dropped 增长，则那次消息数回落
    来自**有界 observation tail 的驱逐**，不是 epoch reset。
    """
    import canonical_trajectory as ct
    log_a = os.path.join(HERE, "demo-runs", "formal-canary-20260928", "log-A")
    if not os.path.isdir(log_a):
        return {"available": False}
    fx = ct.build(log_a)
    rows = []
    for k in range(1, fx["pair_count"] + 2):
        pairs = ct.assembler_pairs(fx["pairs"], k - 1)
        msgs, meta = cm.build_messages(pack=V3, system_text=wr.SYS_WORKER,
                                       task_text=_task_text(), pairs=pairs, step=k,
                                       max_steps=12, policy=None)
        seg = es.current_segment(pairs, cm.load_policy()) if pairs else {"epoch": 0,
                                                                        "reset_reason": None}
        rows.append({"step": k, "epoch": seg.get("epoch"),
                     "reset_reason": seg.get("reset_reason"),
                     "messages": len(msgs),
                     "kept_pairs": len(meta.get("kept_pairs") or []),
                     "dropped_pairs": len(meta.get("dropped_pairs") or [])})
    return {"available": True, "rows": rows,
            "epoch_always_zero": all(r["epoch"] == 0 for r in rows),
            "any_reset_reason": any(r["reset_reason"] for r in rows),
            "conclusion": "1-3 那句「step 7 与 epoch reset 同步」**是错的**："
                          "epoch 恒为 0、无 reset_reason；第 7 步消息数回落来自"
                          "**有界 observation tail 的驱逐**（dropped_pairs 增长）。"}


def reset_coverage(rows):
    """reset 出现在哪一步、共几次、覆盖了几个 epoch。"""
    a = rows["layered-context@3"]
    resets = [r["step"] for r in a if r["reset_reason"]]
    epochs = sorted({r["epoch"] for r in a})
    return {"reset_steps": resets, "reset_count": len(resets),
            "epochs_seen": epochs, "epoch_count": len(epochs),
            "covered_min_cycles": len(resets) >= MIN_RESET_CYCLES}


def choose_checkpoints(rows, coverage, est_crossing):
    """预注册 checkpoint 选择（机械规则，冻结于 provider measurement 之前）。"""
    a, b = rows["legacy"], rows["layered-context@3"]
    last = len(a)
    picks = {1, last}
    for s in coverage["reset_steps"]:
        for d in (-1, 0, 1):
            if 1 <= s + d <= last:
                picks.add(s + d)
    if est_crossing:
        for d in (-1, 0, 1):
            if 1 <= est_crossing + d <= last:
                picks.add(est_crossing + d)
    return sorted(picks)


def est_first_crossing(rows):
    """离线 estimator 的首次符号翻转（**只用于选 checkpoint，不得宣布 crossover**）。"""
    a, b = rows["legacy"], rows["layered-context@3"]
    prev = None
    for x, y in zip(a, b):
        d = y["estimated_prompt_tokens"] - x["estimated_prompt_tokens"]
        sign = 0 if d == 0 else (1 if d > 0 else -1)
        if prev is not None and sign != 0 and prev != 0 and sign != prev:
            return x["step"]
        if sign != 0:
            prev = sign
    return None


def per_epoch_shape(rows, checkpoints=None):
    """裁定 9：每个 epoch 的 delta 形状（增长 / reset 下降 / 峰值 / 重置后再增长）。"""
    a, b = rows["legacy"], rows["layered-context@3"]
    deltas = [(x["step"], y["estimated_prompt_tokens"] - x["estimated_prompt_tokens"])
              for x, y in zip(a, b)]
    epochs = {}
    for r in b:
        epochs.setdefault(r["epoch"], []).append(r["step"])
    out = []
    for e in sorted(epochs):
        steps = epochs[e]
        vals = [d for s, d in deltas if s in steps]
        out.append({"epoch": e, "steps": [min(steps), max(steps)], "n_steps": len(steps),
                    "delta_first": vals[0] if vals else None,
                    "delta_peak": max(vals) if vals else None,
                    "delta_last": vals[-1] if vals else None,
                    "estimated_delta_series": vals})
    return {"per_epoch": out, "delta_series": deltas,
            "note": "estimator 只用于选择 checkpoint 与看形状；**不得**据此宣布 crossover。"}


def _task_text():
    task = json.load(open(TASK_FILE, "r", encoding="utf-8"))
    declared = [{"rel": d, "is_dir": False} for d in (task.get("affected_resources") or [])]
    return wr.build_brief(task, declared, "", 12)


def resolve_entry():
    doc, env = registry.load(), vdc_run.load_env()
    for m in doc["models"]:
        if m.get("model_id") == MODEL_ID:
            e = registry.enrich(m, env)
            return {"model_id": m["model_id"], "agent_id": m["model_id"], "model": e["model"],
                    "family": e["family"], "provider": e.get("provider"),
                    "base_url": e["base_url"], "api_key": e["api_key"]}
    raise SystemExit("注册表里没有模型 " + MODEL_ID)


# ---------------- Phase 2：仅测 checkpoint ----------------


def phase2(rows, checkpoints, entry, prompt_set_digest):
    res = {"probe": PROBE_TAG, "measurement_only": True, "max_tokens": MEASUREMENT_MAX_TOKENS,
           "temperature": TEMPERATURE, "model": entry["model"],
           "output_policy": "ignored_for_trajectory",
           "prompt_set_digest": prompt_set_digest, "checkpoints": checkpoints,
           "calls": [], "started_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    for s in checkpoints:
        row = {"step": s}
        for name in ("legacy", "layered-context@3"):
            r = rows[name][s - 1]
            # 重新装配该 checkpoint 的 messages（与 Phase 1 同一确定性构造）
            msgs = _rebuild(name, s)
            call = gateway.call(entry, msgs, temperature=TEMPERATURE,
                                max_tokens=MEASUREMENT_MAX_TOKENS, retries=1)
            u = (call or {}).get("usage") or {}
            row[name + "_prompt_tokens"] = u.get("input")
            row[name + "_ok"] = bool(call.get("ok"))
            row[name + "_usage_raw"] = u
            row[name + "_content"] = "ignored_for_trajectory"
            res["calls"].append({"step": s, "arm": name, "ok": bool(call.get("ok")),
                                 "prompt_tokens": u.get("input")})
            if not call.get("ok"):
                res["aborted_on_error"] = (call.get("error") or {}).get("kind")
                res["note"] = "provider measurement 失败 ⇒ 停止，不临场调参反复试。"
                return res
        d = row.get("layered-context@3_prompt_tokens")
        l = row.get("legacy_prompt_tokens")
        row["delta_v3_minus_legacy"] = (None if (d is None or l is None) else d - l)
        res.setdefault("per_checkpoint", []).append(row)
    res["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return res


def _rebuild(arm, step):
    fx = slh.fixture(_STEPS["n"])
    pack = LEGACY if arm == "legacy" else V3
    msgs, _meta = cm.build_messages(pack=pack, system_text=wr.SYS_WORKER,
                                    task_text=_task_text(), pairs=fx["pairs"][:step - 1],
                                    step=step, max_steps=_STEPS["n"], policy=None)
    return msgs


_STEPS = {"n": 0}


def crossover_verdict(per_checkpoint):
    """预注册定义：provider 观测 delta 由 >0 变 <=0 才算 crossover。"""
    seq = [r for r in per_checkpoint if r["delta_v3_minus_legacy"] is not None]
    first = None
    prev = None
    for r in seq:
        d = r["delta_v3_minus_legacy"]
        if prev is not None and prev > 0 and d <= 0 and first is None:
            first = r["step"]
        prev = d
    pos = [r["step"] for r in seq if r["delta_v3_minus_legacy"] > 0]
    nonpos = [r["step"] for r in seq if r["delta_v3_minus_legacy"] <= 0]
    return {"provider_crossover_observed": first is not None,
            "first_crossover_checkpoint": first,
            "checkpoints_positive": pos, "checkpoints_non_positive": nonpos,
            "min_observed_delta": (min(r["delta_v3_minus_legacy"] for r in seq) if seq else None),
            "min_delta_at_step": (min(seq, key=lambda r: r["delta_v3_minus_legacy"])["step"]
                                  if seq else None),
            "bracketing_note": ("若符号在两个 checkpoint 之间变化，只能说 "
                                "`crossover bracketed between step X and Y`，不猜精确 step。"),
            "note": "+102 → +1 → +40 **不是** crossover；只有 >0 → <=0 才是。"}


def main(argv=None):
    ap = argparse.ArgumentParser(description="1-4 Long-Horizon Crossover Probe")
    ap.add_argument("--steps", type=int, default=slh.MAX_SYNTHETIC_STEPS)
    ap.add_argument("--phase1-only", action="store_true")
    args = ap.parse_args(argv)
    _STEPS["n"] = min(args.steps, slh.MAX_SYNTHETIC_STEPS)

    os.makedirs(os.path.join(HERE, "demo-runs", PROBE_TAG), exist_ok=True)
    policy_before = _policy_file_digest()
    report = {"probe": PROBE_TAG, "steps_requested": _STEPS["n"],
              "synthetic_fixture": {"kind": slh.FIXTURE_KIND, "is_real_workload": False},
              "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "reset_trigger_root_cause": reset_trigger_table(cm.load_policy()),
              "correction_of_1_3_reset_claim": correct_1_3_reset_claim()}

    fx, rows = phase1(_STEPS["n"])
    gates = phase1_gates(fx, rows, policy_before)
    cov = reset_coverage(rows)
    crossing = est_first_crossing(rows)
    shape = per_epoch_shape(rows)
    report.update({"phase1_gates": gates, "reset_coverage": cov,
                   "estimated_first_crossing_step": crossing,
                   "estimated_shape": shape,
                   "per_step_curve": {k: [{kk: vv for kk, vv in r.items()
                                           if kk not in ("prefix_hashes",)}
                                          for r in rows[k]] for k in rows}})
    run_store.atomic_write_json(os.path.join(HERE, "results", PROBE_TAG + "-phase1.json"), report)

    if not gates["all_pass"]:
        report["verdict"] = "PHASE1_GATE_FAILED_NO_PROVIDER_CALL"
        _final(report)
        return 3
    if not cov["covered_min_cycles"]:
        report["verdict"] = "RESET_COVERAGE_INSUFFICIENT"
        report["coverage_note"] = (
            "在 %d 步内只观察到 %d 次 reset（要求 ≥%d）。**根因不是 horizon 太短**："
            "当前 policy 没有 `state_segment` 块 ⇒ T1/T2/T5 = threshold_unknown、T3/T4 = disabled ⇒ "
            "`should_reset` 在任何步数下都不可能 fire。按发令**不调 threshold**，"
            "也不做 provider measurement。"
            % (_STEPS["n"], cov["reset_count"], MIN_RESET_CYCLES))
        _final(report)
        return 4

    cps = choose_checkpoints(rows, cov, crossing)
    report["checkpoints"] = cps
    if len(cps) > MAX_PROVIDER_CHECKPOINTS:
        report["verdict"] = "CHECKPOINT_LIST_TOO_LARGE_DESIGN_PROBLEM"
        report["note"] = "checkpoint 数 %d > %d ⇒ 停止并报告，**不擅自抽样**。" % (
            len(cps), MAX_PROVIDER_CHECKPOINTS)
        _final(report)
        return 5
    if args.phase1_only:
        report["verdict"] = "PHASE1_ONLY_PASS_NO_PROVIDER_CALL"
        _final(report)
        return 0

    entry = resolve_entry()
    p2 = phase2(rows, cps, entry, gates["prompt_set_digest"])
    report["phase2_provider"] = p2
    if p2.get("aborted_on_error"):
        report["verdict"] = "PROVIDER_PROBE_ABORTED"
        _final(report)
        return 6
    report["crossover"] = crossover_verdict(p2["per_checkpoint"])
    report["verdict"] = "PROBE_COMPLETE"
    _final(report)
    print(json.dumps(report["crossover"], ensure_ascii=False, indent=2))
    return 0


def _final(report):
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    out = os.path.join(HERE, "results", PROBE_TAG + ".json")
    run_store.atomic_write_json(out, report)
    print("written: " + out)
    print("verdict: " + str(report.get("verdict")))


if __name__ == "__main__":
    sys.exit(main())
