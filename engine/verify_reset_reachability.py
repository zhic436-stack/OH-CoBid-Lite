"""1-5 Reset Reachability Repair 自证（0 次真实模型调用）。

产物：`results/reset-reachability.json`

要证明的只有一件事：

    reset 的 production configuration path 从 `UNREACHABLE`
    变成 `REACHABLE_BUT_DEFAULT_DISABLED`。

**不**证明阈值合理、**不**证明 reset 有益、**不**选任何 production 阈值。
"""

import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import canary_orchestration as co       # noqa: E402
import canonical_trajectory as ct       # noqa: E402
import context_manager as cm            # noqa: E402
import context_pack as cp               # noqa: E402
import epoch_state as es                # noqa: E402
import run_fixed_trajectory_probe as fx_probe   # noqa: E402
import run_long_horizon_probe as lh     # noqa: E402
import run_store                        # noqa: E402
import synthetic_long_horizon as slh    # noqa: E402
import vdc_resumable as vr              # noqa: E402

PROD = os.path.join(HERE, "context_policy.json")
TESTONLY = os.path.join(HERE, "test-fixtures", "test_only_reset_policy.json")
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)
LEGACY = cp.legacy()
HEAVY = {"segment_tokens": 10 ** 9, "delta_count": 10 ** 9, "just_rejected": True,
         "just_failed": True, "stale_changed": True, "steps_remaining": 0}
# 1-5 修复**之前**的 recorded 值（作为 before/after 金标）
OLD_POLICY_DIGEST = "397f434dea0b3bd72c37fccb4071626aa59219c041f45ec551f4cbc07106dc45"
OLD_WF_LEGACY = "cf278390e3daa405a14a376bed3075cd3b0c1178deb1af8d3aec9822e9813ea7"
OLD_FROZEN_7STEP = "782dcadf8101ae02b1a0ef6dcf40a4884a14d2da967fb1ffc1308323812573df"
GOLDEN_MEMO_LEGACY = "c6b5e18f0798e35cecbe60761478ecd5"
GOLDEN_SF_V3 = "b70142cd3ef61c97715dce70abe0ce83023819aca17b06807e346fd0ae580587"
GOLDEN_MEMO_V3 = "a27fab7a157e97490e4ba25ff7cb17a1"


def _raw_digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    rep = {"probe": "1-5-reset-reachability", "provider_calls": 0,
           "classification": "PRODUCTION_RESET_REACHABILITY_BROKEN (repaired)"}
    prod = cm.load_policy(PROD)
    test = cm.load_policy(TESTONLY)

    # ---- RCH-1：默认明确 disabled，且 0 reset ----
    fired, reason, detail = es.should_reset(HEAVY, prod)
    fx24, rows24 = lh.phase1(24)
    seg_default = es.build_segments(fx24["pairs"], prod)
    rep["RCH_1_default_disabled"] = {
        "reachability": es.reset_reachability(prod),
        "fired_under_max_pressure": fired, "reason": reason,
        "trigger_states": sorted({d["state"] for d in detail}),
        "resets_on_24_step_fixture":
            len([s for s in seg_default["segments"] if s.get("reset_reason")]),
        "verdict": "PASS" if (fired is False
                              and {d["state"] for d in detail} == {"disabled"}
                              and not [s for s in seg_default["segments"]
                                       if s.get("reset_reason")]) else "FAIL",
    }

    # ---- RCH-1b：disabled 与 legacy_missing 可机械区分 ----
    legacy_pol = dict(prod)
    legacy_pol.pop("state_segment", None)
    rep["RCH_1b_disabled_vs_unreachable_distinguishable"] = {
        "disabled_basis": es.reset_reachability(prod)["basis"],
        "legacy_missing_basis": es.reset_reachability(legacy_pol)["basis"],
        "legacy_trigger_states": sorted({d["state"] for d in
                                         es.should_reset(HEAVY, legacy_pol)[2]}),
        "verdict": "PASS" if (es.reset_reachability(prod)["basis"]
                              != es.reset_reachability(legacy_pol)["basis"]) else "FAIL",
    }

    # ---- RCH-2：真 loader 路径到达 should_reset ----
    r2_fired, r2_reason, _d = es.should_reset({"delta_count": 2}, test)
    rep["RCH_2_explicit_policy_through_real_loader"] = {
        "loader_source": test.get("_source"),
        "effective_state_segment": test.get("state_segment"),
        "reaches_should_reset": bool(r2_fired), "reason": r2_reason,
        "verdict": "PASS" if (test.get("_source") == os.path.abspath(TESTONLY)
                              and test["state_segment"]["enabled"] is True
                              and test["state_segment"]["max_deltas"] == 2
                              and r2_fired) else "FAIL",
    }

    # ---- RCH-3：>=3 resets ----
    seg_t = es.build_segments(fx24["pairs"], test)
    resets = [s for s in seg_t["segments"] if s.get("reset_reason")]
    rep["RCH_3_multiple_epochs_reachable"] = {
        "reset_count": len(resets),
        "reset_reasons": [s["reset_reason"] for s in resets],
        "epoch_sequence": [c["epoch"] for c in seg_t["calls"]],
        "reconciliations_all_match": all(r["match"] for r in seg_t["reconciliations"]),
        "verdict": "PASS" if (len(resets) >= 3
                              and all("T2" in s["reset_reason"] for s in resets)
                              and all(r["match"] for r in seg_t["reconciliations"])) else "FAIL",
    }
    rep["RCH_3_note"] = ("只证明 mechanism reachable；**不**证明 threshold good，"
                         "**不**证明 reset beneficial。")

    # ---- RCH-4：默认 prompt 逐字节不变 ----
    log_a = os.path.join(HERE, "demo-runs", "formal-canary-20260928", "log-A")
    log_b = os.path.join(HERE, "demo-runs", "formal-canary-20260928", "log-B")
    r4 = {"recorded_replay": {}}
    if os.path.isdir(log_a):
        import audit_run_evidence as audit
        task = json.load(open(os.path.join(HERE, "demo-runs", "p1c_task.json"), encoding="utf-8"))
        for arm, pack in (("log-A", LEGACY), ("log-B", V3)):
            r = audit.audit(os.path.join(HERE, "demo-runs", "formal-canary-20260928", arm),
                            pack=pack, task=task, scheme_text="", max_steps=12, policy=None)
            r4["recorded_replay"][arm] = r["replay_fidelity"]
        fxn = ct.build(log_a)
        pr = fx_probe.build_prompts(fxn)
        pfs = fx_probe.preflight(fxn, pr)
        r4["frozen_7step_digest_now"] = pfs["frozen_prompt_set_digest"]
        r4["frozen_7step_digest_before"] = OLD_FROZEN_7STEP
        r4["preflight_all_pass"] = pfs["all_pass"]
    lh_recorded = json.load(open(os.path.join(HERE, "results", "long-horizon-20260928.json"),
                                 encoding="utf-8"))
    _, rows64 = lh.phase1(64)
    g64 = lh.phase1_gates(slh.fixture(64), rows64, lh._policy_file_digest())
    r4["long_horizon_64step_prompt_set_digest_now"] = g64["prompt_set_digest"]
    r4["long_horizon_64step_prompt_set_digest_before"] = \
        lh_recorded["phase1_gates"]["prompt_set_digest"]
    rep["RCH_4_default_prompt_byte_identical"] = r4
    rep["RCH_4_default_prompt_byte_identical"]["verdict"] = (
        "PASS" if (r4["recorded_replay"].get("log-A") == "PASS"
                   and r4["recorded_replay"].get("log-B") == "PASS"
                   and r4.get("frozen_7step_digest_now") == OLD_FROZEN_7STEP
                   and r4["long_horizon_64step_prompt_set_digest_now"]
                   == r4["long_horizon_64step_prompt_set_digest_before"]) else "FAIL")

    # ---- RCH-5：reset 真的改变装配 ----
    k = [c["call"] for c in seg_t["calls"] if c["reset_after"]][0]
    text = lh._task_text()
    _mt, mt = cm.build_messages(pack=V3, system_text="SYS", task_text=text,
                                pairs=fx24["pairs"][:k + 1], step=k + 1,
                                max_steps=24, policy=test)
    _md, md = cm.build_messages(pack=V3, system_text="SYS", task_text=text,
                                pairs=fx24["pairs"][:k + 1], step=k + 1,
                                max_steps=24, policy=prod)
    rep["RCH_5_reset_changes_assembly"] = {
        "first_reset_call": k, "epoch_test_policy": mt.get("epoch"),
        "epoch_default_policy": md.get("epoch"),
        "messages_digest_differ": mt["canonical_digest"] != md["canonical_digest"],
        "deltas_after_reset": mt["state_segment"]["deltas"],
        "max_deltas_threshold": test["state_segment"]["max_deltas"],
        "verdict": "PASS" if (mt["canonical_digest"] != md["canonical_digest"]
                              and mt.get("epoch", 0) > 0 and md.get("epoch") == 0
                              and mt["state_segment"]["deltas"]
                              <= test["state_segment"]["max_deltas"]) else "FAIL",
    }

    # ---- RCH-6：确定性 ----
    outs = []
    for _ in range(2):
        s = es.build_segments(slh.fixture(24)["pairs"], cm.load_policy(TESTONLY))
        outs.append(([x["reset_reason"] for x in s["segments"]],
                     [x["epoch"] for x in s["calls"]],
                     [x["snapshot_digest"] for x in s["calls"]]))
    rep["RCH_6_determinism"] = {"identical": outs[0] == outs[1],
                                "epoch_sequence": outs[0][1],
                                "verdict": "PASS" if outs[0] == outs[1] else "FAIL"}

    # ---- F：memo / call identity 跨 policy 碰撞对照 ----
    sf, rid = run_store.RunStore.call_identity(V3, "deepseek-chat", "deepseek")
    first_div, keys, same_sf = None, None, None
    for kk in range(1, len(fx24["pairs"]) + 1):
        pairs = fx24["pairs"][:kk - 1]
        m1, me1 = cm.build_messages(pack=V3, system_text="SYS", task_text=text, pairs=pairs,
                                    step=kk, max_steps=24, policy=test)
        m2, me2 = cm.build_messages(pack=V3, system_text="SYS", task_text=text, pairs=pairs,
                                    step=kk, max_steps=24, policy=prod)
        if me1["canonical_digest"] != me2["canonical_digest"]:
            first_div = kk
            keys = (run_store.RunStore.call_key("s%d" % kk, "W", "deepseek-chat", "deepseek",
                                                m1, context_pack=V3, semantics_fingerprint=sf),
                    run_store.RunStore.call_key("s%d" % kk, "W", "deepseek-chat", "deepseek",
                                                m2, context_pack=V3, semantics_fingerprint=sf))
            same_sf = (run_store.RunStore.call_identity(V3, "deepseek-chat", "deepseek")[0] == sf)
            break
    rep["F_memo_policy_isolation"] = {
        "first_divergent_call": first_div,
        "memo_keys": keys, "keys_differ": (keys[0] != keys[1]) if keys else None,
        "policy_not_in_semantics_fingerprint": same_sf,
        "isolation_mechanism": "call_key 的 body 含 `messages`（run_store.py:376-377）"
                               "⇒ 不同 prompt 必然不同 key；policy 不进入 sf，也不靠 sf 隔离",
        "verdict": "MEMO_POLICY_ISOLATION = PASS" if (keys and keys[0] != keys[1]) else
                   "MEMO_POLICY_COLLISION_RISK",
    }

    # ---- G：policy identity / digest / freeze 可读性 ----
    bundle_prod = co.freeze_bundle(freeze_id="F", ws_root=HERE, entry={"model": "m",
                                  "provider": "p", "family": "f"}, temperature=0.2,
                                  max_tokens=1, policy_path=PROD, arm_pack=LEGACY,
                                  arm_renderer=None, task_id="T", steps_budget=1)
    bundle_test = co.freeze_bundle(freeze_id="F", ws_root=HERE, entry={"model": "m",
                                  "provider": "p", "family": "f"}, temperature=0.2,
                                  max_tokens=1, policy_path=TESTONLY,
                                  arm_pack=LEGACY, arm_renderer=None, task_id="T",
                                  steps_budget=1)
    rep["G_policy_identity"] = {
        "raw_policy_digest_before": OLD_POLICY_DIGEST,
        "raw_policy_digest_after": _raw_digest(PROD),
        "raw_policy_digest_changed": _raw_digest(PROD) != OLD_POLICY_DIGEST,
        "effective_policy_digest_prod": cm.effective_policy_digest(prod),
        "effective_policy_digest_testonly": cm.effective_policy_digest(test),
        "freeze_can_show_reset_state": {
            "prod_basis": bundle_prod["reset_reachability"]["basis"],
            "testonly_basis": bundle_test["reset_reachability"]["basis"]},
        "historical_run_interpretation": bundle_prod["historical_run_interpretation"],
        "note": "policy_digest 是审计/freeze identity，**不**自动证明 prompt semantics identity；"
                "memo 安全以 F 项的实际碰撞对照为准。",
    }

    # ---- 指纹 / 黄金向量 ----
    rep["fingerprints_and_golden_vectors"] = {
        "wf_fingerprint_legacy_before": OLD_WF_LEGACY,
        "wf_fingerprint_legacy_now": vr.wf_fingerprint(),
        "wf_fingerprint_v3_now": vr.wf_fingerprint(V3),
        "changed_files": ["context_manager.py", "epoch_state.py"],
        "change_reason": "reset configuration reachability repair",
        "memo_legacy_golden": run_store.RunStore.call_key(
            "s1", "a1", "deepseek-chat", "deepseek",
            [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}],
            context_pack=LEGACY) == GOLDEN_MEMO_LEGACY,
        "sf_v3_golden": sf == GOLDEN_SF_V3,
        "memo_v3_golden": run_store.RunStore.call_key(
            "s1", "a1", "deepseek-chat", "deepseek",
            [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}],
            context_pack=V3, semantics_fingerprint=sf) == GOLDEN_MEMO_V3,
    }
    rep["T5_registered_not_fixed"] = {
        "finding": "T5_OBSERVED_VALUE_NEVER_COMPUTED",
        "detail": "epoch_state._stats() 把 steps_remaining 恒置 None ⇒ 即使配上 "
                  "min_steps_remaining，T5 也停在 threshold_unknown、永不触发。",
        "fixed_this_round": False,
        "why": "修它需要 max_steps 的取值决策，属 reachability 之外的语义变更。",
    }

    gates = {k: v.get("verdict") for k, v in rep.items() if isinstance(v, dict) and "verdict" in v}
    rep["gate_summary"] = gates
    rep["all_pass"] = all(str(v).startswith("PASS") or str(v).startswith("MEMO_POLICY_ISOLATION = PASS")
                          for v in gates.values())
    out = os.path.join(HERE, "results", "reset-reachability.json")
    run_store.atomic_write_json(out, rep)
    print(json.dumps({"gate_summary": gates, "all_pass": rep["all_pass"],
                      "fingerprints": rep["fingerprints_and_golden_vectors"]},
                     ensure_ascii=False, indent=2))
    print("written: " + out)
    return 0 if rep["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
