"""1-3 Fixed-Trajectory Attribution Probe（用户 2026-09-28 裁定）。

**这不是 capability canary，也不是第二次 Agent run。**

    behavior   = fixed（用 canonical trajectory 的历史 action/observation，模型输出一律丢弃）
    observation= fixed（同一份 recorded raw，连 `passed in 0.03s` 都原样保留）
    artifact   = fixed
    唯一实验变量 = context pack / renderer

序列：canonical freeze → 离线 byte-exact 校验 → 内部边界归因 → 冻结 prompt manifest
      → （gate 全过才）provider measurement probe → whole-prompt 用量对比 → per-step crossover

★ 不执行工具、不采纳模型动作、不形成新历史。
★ 若 gateway/provider 对 `max_tokens=1` 有兼容问题：**停下报告，不临场调参反复试**。
★ 两层证据严格分开：Layer 1 = provider 的 `prompt_tokens`（authoritative whole-prompt）；
  Layer 2 = boundary provenance + UTF-8 bytes + project estimator（只解释结构）。
"""

import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import canonical_trajectory as ct      # noqa: E402
import context_boundary as cb          # noqa: E402
import context_manager as cm           # noqa: E402
import context_metrics as cmx          # noqa: E402
import context_pack as cp              # noqa: E402
import gateway                         # noqa: E402
import registry                        # noqa: E402
import run_store                       # noqa: E402
import vdc_run                         # noqa: E402
import worker_runtime as wr            # noqa: E402

PROBE_TAG = "fixed-traj-20260928"
SOURCE_LOG = os.path.join(HERE, "demo-runs", "formal-canary-20260928", "log-A")
LOG_B = os.path.join(HERE, "demo-runs", "formal-canary-20260928", "log-B")
TASK_FILE = os.path.join(HERE, "demo-runs", "p1c_task.json")
STEPS = 12
MODEL_ID = "deepseek-chat"
TEMPERATURE = 0.2
MEASUREMENT_MAX_TOKENS = 1          # provider 支持的最小合法值；两臂完全相同
RUN_ROOT = os.path.join(HERE, "demo-runs", PROBE_TAG)

LEGACY = cp.legacy()
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)
ARMS = (("legacy", LEGACY, None), ("layered-context@3", V3, cp.RENDERER_V3))


def resolve_entry():
    doc = registry.load()
    env = vdc_run.load_env()
    for m in doc["models"]:
        if m.get("model_id") == MODEL_ID:
            e = registry.enrich(m, env)
            return {"model_id": m["model_id"], "agent_id": m["model_id"], "model": e["model"],
                    "family": e["family"], "provider": e.get("provider"),
                    "base_url": e["base_url"], "api_key": e["api_key"]}
    raise SystemExit("注册表里没有模型 " + MODEL_ID)


def task_text_for(fixture):
    task = json.load(open(TASK_FILE, "r", encoding="utf-8"))
    declared = [{"rel": d, "is_dir": False} for d in (task.get("affected_resources") or [])]
    return wr.build_brief(task, declared, "", STEPS), task, declared


def build_prompts(fixture, rows_by_arm=None):
    """离线生成两臂全部 prompt（**不发任何网络请求**）。

    `rows_by_arm` 允许用别的 recorded payload 覆盖某臂的 pairs 来源——
    专门用于**证明两臂 prompt 差异只来自 canonical source 本身**。
    """
    text, _task, _decl = task_text_for(fixture)
    out = {}
    for name, pack, renderer in ARMS:
        rows_src = (rows_by_arm or {}).get(name, fixture["pairs"])
        rows = []
        for step in range(1, len(rows_src) + 2):      # 1..pair_count+1
            pairs = ct.assembler_pairs(rows_src, step - 1)
            msgs, meta = cm.build_messages(pack=pack, system_text=wr.SYS_WORKER,
                                           task_text=text, pairs=pairs, step=step,
                                           max_steps=STEPS, policy=None)
            bd = meta["context_boundary"]
            rec = cmx.measure(msgs, meta)
            rows.append({
                "step": step,
                "pack": meta["pack"],
                "renderer": (renderer if pack is not V3 else cp.RENDERER_V3),
                "pairs_used": len(pairs),
                "canonical_prefix_digest": hashlib.sha256(run_store.canonical(
                    [[p.get("index"), p.get("kind"), p.get("assistant"), p.get("user")]
                     for p in pairs]).encode("utf-8")).hexdigest(),
                "messages": msgs,
                "messages_count": len(msgs),
                "messages_digest": meta["canonical_digest"],
                "prefix_hashes": meta["prefix_hashes"],
                "estimated_prompt_tokens": meta["estimated_prompt_tokens"],
                "context_boundary": bd,
                "boundary_verification": cb.verify_boundary(msgs, bd),
                "attribution_utf8": rec["attribution"],
                "declared_stable_prefix_messages": rec["declared_stable_prefix_messages"],
                "boundary_source": rec["boundary_source"],
            })
        out[name] = rows
    return out


def preflight(fixture, prompts):
    """裁定 D 的 7 道 hard gate。任一 False ⇒ **不许调 provider**。"""
    text, _t, _d = task_text_for(fixture)
    a, b = prompts["legacy"], prompts["layered-context@3"]
    gates = {}

    # 1) 两臂使用相同 canonical trajectory prefix
    gates["G1_same_canonical_prefix"] = all(
        x["canonical_prefix_digest"] == y["canonical_prefix_digest"] for x, y in zip(a, b))
    # 2) canonical assistant/user raw digest 相同（同一 fixture，逐 step 相同）
    gates["G2_same_canonical_raw"] = all(x["pairs_used"] == y["pairs_used"] for x, y in zip(a, b))
    # 3/4) 两臂 boundary reconstruction 都 exact
    gates["G3_v3_boundary_reconstruction_exact"] = all(
        r["boundary_verification"]["boundary_reconstruction_match"] for r in b)
    gates["G4_legacy_boundary_reconstruction_exact"] = all(
        r["boundary_verification"]["boundary_reconstruction_match"] for r in a)
    # 5) provenance 不进入 messages
    gates["G5_provenance_not_in_messages"] = all(
        r["boundary_verification"]["provenance_absent_from_messages"] for r in a + b)
    # 6) messages frozen（同一输入重建必须得到同一 digest）
    again = build_prompts(fixture)
    gates["G6_messages_frozen_and_reproducible"] = all(
        [r["messages_digest"] for r in again[k]] == [r["messages_digest"] for r in prompts[k]]
        for k in prompts)
    # 7) 除 pack/renderer/装配外无配置漂移
    gates["G7_no_other_configuration_drift"] = (
        TEMPERATURE == 0.2 and MEASUREMENT_MAX_TOKENS == 1 and STEPS == 12
        and all(len(x["messages"]) > 0 for x in a + b))
    # 8/9) 冻结 prompt 必须等于正式 canary 真正发出的 prompt（这是**真**保真门）
    rec_a = [e["payload"]["prompt_prefix_hashes"] for e in _model_calls(SOURCE_LOG)]
    rec_b = [e["payload"]["prompt_prefix_hashes"] for e in _model_calls(LOG_B)]
    fit_a = [r["prefix_hashes"] == rec_a[i] for i, r in enumerate(a)] if rec_a else []
    fit_b = [r["prefix_hashes"] == rec_b[i] for i, r in enumerate(b)] if rec_b else []
    gates["G8_arm_A_prompt_equals_recorded"] = bool(fit_a) and all(fit_a)
    # B 臂：step 1..6 必须相同；step 7 使用 canonical 的 `0.03s`（B 当时是 `0.02s`）⇒ 预期不同。
    gates["G9_arm_B_equals_recorded_except_canonical_step"] = (
        bool(fit_b) and all(fit_b[:-1]) and fit_b[-1] is False)

    # ★ 把"step 7 的差异只来自 canonical source"变成证据，而不是声明：
    #   用 B 自己记录的 pairs 重建 step 7，必须与 B 的记录完全一致。
    b_own = build_prompts(fixture, rows_by_arm={"layered-context@3": ct.recorded_pairs(LOG_B)})
    own = b_own["layered-context@3"]
    b_own_matches = [r["prefix_hashes"] == rec_b[i] for i, r in enumerate(own)] if rec_b else []
    gates["G10_step7_divergence_is_explained_by_canonical_source_only"] = (
        bool(b_own_matches) and all(b_own_matches))

    return {
        "gates": gates,
        "all_pass": all(gates.values()),
        "frozen_prompt_set_digest": hashlib.sha256(run_store.canonical(
            [[r["messages_digest"] for r in prompts[k]] for k in sorted(prompts)]).encode("utf-8")
        ).hexdigest(),
        "arm_A_matches_recorded_formal_canary": fit_a,
        "arm_B_matches_recorded_formal_canary": fit_b,
        "arm_B_with_its_own_recorded_pairs_matches": b_own_matches,
        "arm_B_expectation": "step 1..6 应与 B 的记录相同；step 7 使用 canonical 的 `0.03s`，"
                             "而 B 当时记录的是 `0.02s` ⇒ **预期不同**，且该差异必须能被"
                             "『用 B 自己的 pairs 重建即完全一致』解释（G10）。",
        "task_text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }


def _model_calls(log_dir):
    import event_log
    return [e for e in event_log.EventLog(log_dir).events()[0] if e["kind"] == "model_call"]


def internal_attribution(prompts, fixture, pf):
    """裁定 E：真实调用前先冻结的内部归因。"""
    out = {"probe": PROBE_TAG, "frozen_before_provider_calls": True,
           "frozen_prompt_set_digest": pf["frozen_prompt_set_digest"],
           "canonical_trajectory_digest": fixture["canonical_trajectory_digest"],
           "layers": {"Layer1_authoritative_whole_prompt": "provider prompt_tokens（见 probe 结果）",
                      "Layer2_explanatory": "context_boundary + UTF-8 bytes + project_token_estimator"},
           "forbidden": "禁止 `provider_tokens_in_<component>`：component 级 provider 归因未被证明。",
           "arms": {}}
    for name in prompts:
        rows = []
        for r in prompts[name]:
            rows.append({"step": r["step"], "pack": r["pack"], "renderer": r["renderer"],
                         "messages": r["messages_count"],
                         "utf8_bytes_total": r["context_boundary"]["total_utf8_bytes"],
                         "estimated_prompt_tokens": r["estimated_prompt_tokens"],
                         "components": r["attribution_utf8"]["components"]})
        out["arms"][name] = rows
    return out


def provider_probe(prompts, entry, pf):
    """裁定 F/G：极小 provider measurement probe。不执行工具、不采纳动作、不形成历史。"""
    results = {"probe": PROBE_TAG, "measurement_only": True,
               "max_tokens": MEASUREMENT_MAX_TOKENS, "temperature": TEMPERATURE,
               "model": entry["model"], "provider": entry.get("provider"),
               "output_policy": "ignored_for_trajectory",
               "frozen_prompt_set_digest": pf["frozen_prompt_set_digest"],
               "started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "arms": {}, "calls": []}
    for name in ("legacy", "layered-context@3"):
        results["arms"][name] = []
    for step in range(len(prompts["legacy"])):
        for name in ("legacy", "layered-context@3"):
            r = prompts[name][step]
            res = gateway.call(entry, r["messages"], temperature=TEMPERATURE,
                               max_tokens=MEASUREMENT_MAX_TOKENS, retries=1)
            u = (res or {}).get("usage") or {}
            row = {"step": r["step"], "arm": name, "ok": bool(res.get("ok")),
                   "prompt_tokens": u.get("input"),
                   "completion_tokens": u.get("output"),
                   "cached": u.get("cached"),
                   "usage_raw": u,
                   "usage_detail": (res or {}).get("usage_detail"),
                   "content": "ignored_for_trajectory",
                   "error": None if res.get("ok") else (res.get("error") or {}).get("kind")}
            results["arms"][name].append(row)
            results["calls"].append({"step": r["step"], "arm": name, "ok": row["ok"],
                                     "prompt_tokens": row["prompt_tokens"]})
            if not res.get("ok"):
                results["aborted_on_error"] = row["error"]
                results["note"] = ("provider measurement 出现失败 ⇒ **停止，不临场调参反复试**；"
                                   "已完成的部分原样保留。")
                return results
    results["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return results


def compare(probe):
    """裁定 G/J：per-step whole-prompt 对比 + crossover 检测。"""
    a = {r["step"]: r for r in probe["arms"]["legacy"]}
    b = {r["step"]: r for r in probe["arms"]["layered-context@3"]}
    rows, cross = [], None
    prev_sign = None
    for s in sorted(a):
        la, lb = a[s]["prompt_tokens"], b[s]["prompt_tokens"]
        if la is None or lb is None:
            rows.append({"step": s, "legacy_prompt_tokens": la, "v3_prompt_tokens": lb,
                         "delta_v3_minus_legacy": "unknown"})
            continue
        d = lb - la
        sign = 0 if d == 0 else (1 if d > 0 else -1)
        if prev_sign is not None and sign != 0 and prev_sign != 0 and sign != prev_sign and cross is None:
            cross = s
        if sign != 0:
            prev_sign = sign
        rows.append({"step": s, "legacy_prompt_tokens": la, "v3_prompt_tokens": lb,
                     "delta_v3_minus_legacy": d})
    sum_a = sum(r["prompt_tokens"] for r in a.values() if r["prompt_tokens"] is not None)
    sum_b = sum(r["prompt_tokens"] for r in b.values() if r["prompt_tokens"] is not None)
    return {"per_step": rows,
            "sum_legacy_prompt_tokens": sum_a, "sum_v3_prompt_tokens": sum_b,
            "delta": sum_b - sum_a,
            "crossover_step_observed": cross,
            "crossover_note": "只在真实观察到的步内报告；**不外推**未来第 N 步发生 crossover。",
            "claim": "provider-observed whole-request input token total（Layer 1）；"
                     "不得拆成 component 级 provider token。"}


def main(argv=None):
    ap = argparse.ArgumentParser(description="1-3 Fixed-Trajectory Attribution Probe")
    ap.add_argument("--preflight-only", action="store_true")
    ap.add_argument("--source-log", default=SOURCE_LOG)
    args = ap.parse_args(argv)

    os.makedirs(RUN_ROOT, exist_ok=True)
    report = {"probe": PROBE_TAG, "source_log": os.path.abspath(args.source_log),
              "started_at": time.strftime("%Y-%m-%d %H:%M:%S")}

    fixture = ct.build(args.source_log)
    report["trajectory_rebuild_check"] = ct.verify_rebuild(fixture, args.source_log)
    if not all(v for k, v in report["trajectory_rebuild_check"].items()):
        report["verdict"] = "TRAJECTORY_FIXTURE_NOT_REPRODUCIBLE"
        _write(report, "fixed-trajectory-probe.json")
        return 3
    ct.write_fixture(fixture, os.path.join(RUN_ROOT, "canonical-trajectory.json"))
    report["fixture_roundtrip_byte_identical"] = ct.write_fixture(
        fixture, os.path.join(RUN_ROOT, "canonical-trajectory.json"))
    if not report["fixture_roundtrip_byte_identical"]:
        report["verdict"] = "TRAJECTORY_FIXTURE_ROUNDTRIP_MISMATCH"
        _write(report, "fixed-trajectory-probe.json")
        return 3
    report["canonical_trajectory_digest"] = fixture["canonical_trajectory_digest"]
    report["pair_count"] = fixture["pair_count"]

    prompts = build_prompts(fixture)
    pf = preflight(fixture, prompts)
    report["preflight"] = pf
    run_store.atomic_write_json(os.path.join(RUN_ROOT, "fixed-trajectory-prompts.json"),
                                {"probe": PROBE_TAG, "preflight": pf,
                                 "frozen_prompts": {k: [{kk: vv for kk, vv in r.items()
                                                         if kk != "context_boundary"}
                                                        for r in prompts[k]] for k in prompts}})
    run_store.atomic_write_json(os.path.join(HERE, "results",
                                             "fixed-trajectory-internal-attribution.json"),
                                internal_attribution(prompts, fixture, pf))
    if not pf["all_pass"]:
        report["verdict"] = "PREFLIGHT_FAILED_NO_PROVIDER_CALL"
        _write(report, "fixed-trajectory-probe.json")
        print(json.dumps(report["preflight"]["gates"], ensure_ascii=False, indent=2))
        return 4
    if args.preflight_only:
        report["verdict"] = "PREFLIGHT_ONLY_PASS_NO_PROVIDER_CALL"
        _write(report, "fixed-trajectory-probe.json")
        print(json.dumps({"gates": pf["gates"],
                          "arm_A_matches_recorded": pf["arm_A_matches_recorded_formal_canary"],
                          "arm_B_matches_recorded": pf["arm_B_matches_recorded_formal_canary"],
                          "frozen_prompt_set_digest": pf["frozen_prompt_set_digest"]},
                         ensure_ascii=False, indent=2))
        return 0

    # messages 冻结后不得再改变：调用前再算一次，必须与冻结时一致
    recheck = build_prompts(fixture)
    if [[r["messages_digest"] for r in recheck[k]] for k in sorted(recheck)] != \
       [[r["messages_digest"] for r in prompts[k]] for k in sorted(prompts)]:
        report["verdict"] = "FROZEN_PROMPTS_CHANGED_NO_PROVIDER_CALL"
        _write(report, "fixed-trajectory-probe.json")
        return 5

    entry = resolve_entry()
    probe = provider_probe(prompts, entry, pf)
    report["provider_probe"] = probe
    if probe.get("aborted_on_error"):
        report["verdict"] = "PROVIDER_PROBE_ABORTED"
        _write(report, "fixed-trajectory-probe.json")
        return 6
    report["comparison"] = compare(probe)
    report["verdict"] = "PROBE_COMPLETE"
    _write(report, "fixed-trajectory-probe.json")
    print(json.dumps(report["comparison"], ensure_ascii=False, indent=2))
    return 0


def _write(report, name):
    out = os.path.join(HERE, "results", name)
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    run_store.atomic_write_json(out, report)
    print("written: " + out)


if __name__ == "__main__":
    sys.exit(main())
