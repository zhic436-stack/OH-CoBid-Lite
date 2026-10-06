"""V1-V5 一键离线验证入口（0 次模型调用）。

用法：python verify_l3_v1_v5.py
产出：results/l3_v1_v5_verdict.json（含每条的判据、观测值与裁决）。

★ evidence_class = offline_fixture：全部数字来自确定性合成轨迹，
  只能支撑"机制成立/不成立"，不能支撑任何关于真实运行的结论（I9）。
★ 任一条 FAIL => 不调用真实模型，先修机制。
"""

import json
import os
import sys

import epoch_state as es
import l3_fixtures as fx

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
OUT_PATH = os.path.join(OUT_DIR, "l3_v1_v5_verdict.json")


def _run():
    checks = []

    def add(vid, name, passed, criteria, observed, note=""):
        checks.append({"id": vid, "name": name, "verdict": "PASS" if passed else "FAIL",
                       "criteria": criteria, "observed": observed, "note": note})

    budget = fx.TEST_POLICY_BOUNDED["state_segment"]["segment_token_budget"]

    # ---- V1 有界性 ----
    short = es.build_segments(fx.synthetic_trajectory(40), fx.TEST_POLICY_BOUNDED)
    long_ = es.build_segments(fx.synthetic_trajectory(240), fx.TEST_POLICY_BOUNDED)
    s_short, s_long = es.summarize(short), es.summarize(long_)
    c_short = es.summarize(es.build_segments(fx.synthetic_trajectory(40), fx.TEST_POLICY_UNBOUNDED))
    c_long = es.summarize(es.build_segments(fx.synthetic_trajectory(240), fx.TEST_POLICY_UNBOUNDED))
    v1 = (s_long["max_segment_tokens"] <= budget
          and abs(s_long["max_segment_tokens"] - s_short["max_segment_tokens"]) <= 0.2 * budget
          and long_["reset_storm_steps"] <= 2
          and c_long["max_segment_tokens"] > 3 * c_short["max_segment_tokens"])
    add("V1", "Boundedness",
        v1,
        "有界臂 max_segment_tokens <= budget 且不随步数增长；对照臂（阈值缺省）必须线性增长",
        {"bounded_40": s_short["max_segment_tokens"], "bounded_240": s_long["max_segment_tokens"],
         "budget": budget, "unbounded_40": c_short["max_segment_tokens"],
         "unbounded_240": c_long["max_segment_tokens"],
         "reset_storm_steps": long_["reset_storm_steps"]},
        "对照臂是必需的：没有它就分不清'有界'与'恒真断言'")

    # ---- V2 reset 确定性 ----
    pol = {"state_segment": {"segment_token_budget": 100, "max_deltas": 3,
                             "reset_on_reject": True, "reset_on_failure": True,
                             "reset_on_artifact_churn": True, "min_steps_remaining": 5}}
    cases = {
        "T1": ({"segment_tokens": 100}, "T1"),
        "T2": ({"delta_count": 3}, "T2"),
        "T3": ({"just_rejected": True}, "T3"),
        "T4": ({"stale_changed": True}, "T4"),
        "T5": ({"steps_remaining": 5}, "T5"),
    }
    base = {"segment_tokens": 0, "delta_count": 0, "just_rejected": False,
            "just_failed": False, "stale_changed": False, "steps_remaining": 100}
    fired_ok = {}
    for tid, (patch, expect) in cases.items():
        st = dict(base)
        st.update(patch)
        fired, reason, _ = es.should_reset(st, pol)
        fired_ok[tid] = bool(fired and reason.startswith(expect))
    _, _, det = es.should_reset(base, {"state_segment": {}})
    states = {d["trigger"]: d["state"] for d in det}
    stable = es.should_reset(base, {"state_segment": {}}) == es.should_reset(base, {"state_segment": {}})
    v2 = all(fired_ok.values()) and states["T1"] == "threshold_unknown" \
        and states["T3"] == "disabled" and stable \
        and es.should_reset(dict(base, segment_tokens=99),
                            {"state_segment": {"segment_token_budget": 100}})[0] is False
    add("V2", "Reset Determinism", v2,
        "should_reset(stats, policy) 是纯函数；T1-T5 逐个可触发且 reason 指明触发器；阈值未知必须 threshold_unknown",
        {"triggers": fired_ok, "unknown_states": states, "repeatable": stable},
        "阈值一律来自 policy，代码内不内置任何阈值（D1）")

    # ---- V3 snapshot 保真（硬门） ----
    pairs = fx.synthetic_trajectory(120)
    r = es.build_segments(pairs, fx.TEST_POLICY_BOUNDED)
    mismatch = [x for x in r["reconciliations"] if not x["match"]]
    snap = es.snapshot_of(pairs, epoch=1)
    reloaded = json.loads(json.dumps(snap, ensure_ascii=False, sort_keys=True))
    digest_ok = es.canonical_digest(reloaded) == es.canonical_digest(snap)
    facts_ok = es.missing_required_facts(snap) == [] and es.prose_violations(snap) == []
    v3 = (not mismatch) and digest_ok and facts_ok and r["state_grounding_errors"] == 0
    add("V3", "Snapshot Fidelity (HARD GATE)", v3,
        "每一步 增量链(snapshot+deltas) digest == 全量重算 digest；digest 落盘往返不变；必含集齐且无自由文本；无 grounding 违规",
        {"steps_checked": len(r["reconciliations"]), "mismatches": len(mismatch),
         "digest_after_roundtrip_ok": digest_ok, "required_facts_ok": facts_ok,
         "state_grounding_errors": r["state_grounding_errors"]},
        "这就是 A-G1 在 snapshot 层的对应物；不过就不准产出任何 structural 结论")

    # ---- V4 段内 append-only ----
    flags = [c for c in r["calls"] if c["append_only"] is not None]
    broken = [c for c in flags if not c["append_only"]]
    within_ok = all(c["append_only"] for c in flags if not c["epoch_changed"])
    s = es.summarize(r)
    v4 = within_ok and r["prefix_resets"] == r["boundary_resets"] == len(broken) and s["prefix_resets"] >= 1
    add("V4", "Segment Append-Only", v4,
        "段内每一次连续调用都必须是前缀延长；断点必须恰好等于换段次数（两个独立计数器一致）",
        {"comparisons": len(flags), "breaks": len(broken), "prefix_resets": r["prefix_resets"],
         "boundary_resets": r["boundary_resets"], "within_epoch_all_append": within_ok,
         "segment_append_only_ratio": s["segment_append_only_ratio"]},
        "目标不是 append_only 永远 = 1，而是每两次必要 reset 之间有效工作量最大")

    # ---- V5 事实保全 ----
    pairs2 = fx.synthetic_trajectory(180)
    r2 = es.build_segments(pairs2, fx.TEST_POLICY_BOUNDED)
    full = es.snapshot_of(pairs2, epoch=9)
    windowed = es.snapshot_of(pairs2[-6:], epoch=9)
    dropped_by_window = [f for f in es.REQUIRED_FACTS
                         if es._nonempty(full.get(f)) and not es._nonempty(windowed.get(f))]
    later = [seg for seg in r2["segments"] if seg["start"] > fx.FAIL_AT and seg.get("reset_reason")]
    failure_kept = bool(later) and all(
        es.snapshot_of(pairs2[:seg["start"]], epoch=seg["epoch"])["last_failure"] is not None
        for seg in later)
    v5 = (r2["dropped_facts_after_reset"] == 0 and failure_kept and bool(dropped_by_window))
    add("V5", "Fact Preservation", v5,
        "reset 前后 必含事实 required_before − required_after = 空集；最后一次失败跨 reset 仍在；窗口式实现对照片必须被抓到",
        {"dropped_facts_after_reset": r2["dropped_facts_after_reset"],
         "last_failure_survives_resets": failure_kept,
         "windowed_control_dropped": dropped_by_window},
        "dropped_facts_after_reset > 0 直接失败，不谈 token")

    return checks


def main():
    checks = _run()
    failed = [c["id"] for c in checks if c["verdict"] == "FAIL"]
    report = {
        "title": "L3 / epoch-segment 免费离线验证 V1-V5",
        "evidence_class": fx.EVIDENCE_CLASS,
        "claims_about_real_runs": False,
        "note": "全部数字来自确定性合成轨迹（l3_fixtures.synthetic_trajectory），0 次模型调用；"
                "只支撑机制裁决，不构成对任何真实运行的结论（I9）。",
        "policy_used": fx.TEST_POLICY_BOUNDED,
        "gate_order": ["V1", "V2", "V3", "V4", "V5"],
        "checks": checks,
        "verdict": "PASS" if not failed else "FAIL",
        "failed": failed,
        "next_if_pass": "1 legacy + 1 v3 真实 canary（仍不比 3x3）；canary 硬门不变",
        "next_if_fail": "停：不调用真实模型，先修机制",
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, sort_keys=True)
    for c in checks:
        print("%-3s %-34s %s" % (c["id"], c["name"], c["verdict"]))
    print("VERDICT:", report["verdict"])
    print("written:", OUT_PATH)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
