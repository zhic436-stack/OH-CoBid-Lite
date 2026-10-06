"""production-path readiness 自证：R2/R3 是否真的接到了**生产运行路径**上。

与 `verify_canary_readiness.py --selftest` 的分工（**证的东西不同，不许混读**）：

    verify_canary_readiness.py --selftest   ->  checker_verified   检查器自己有效
    verify_canary_production_wiring.py      ->  production_wired   真实 runner 产生证据
    （尚无）                                 ->  run_verified       某次正式 run 真正通过

★ 本脚本**不调用任何模型**：执行相用「真 WorkerRuntime + 假模型」接缝（与
  test_canary_orchestration.py 用的是同一条装置路径，避免两套 fixture 漂移）。
★ 正向必须全 PASS，**负向必须全 FAIL/INVALID**；否则说明接线无效，退出码非 0。

用法：python verify_canary_production_wiring.py
产物：results/canary_production_wiring.json
"""

import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import canary_orchestration as co          # noqa: E402
import canary_readiness as cr              # noqa: E402
import context_pack as cp                  # noqa: E402
import run_store                           # noqa: E402
import test_canary_orchestration as t      # noqa: E402  （复用同一条离线执行相接缝）

LEGACY = cp.legacy()
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)


def _policy(root, name="context_policy.json", body='{"max_segment_tokens": 320}\n'):
    p = os.path.join(root, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(body)
    return p


def _arm(root, name, pack, label, renderer, policy, runner=None):
    task_file = os.path.join(root, "task_%s.json" % name)
    with open(task_file, "w", encoding="utf-8") as f:
        json.dump(t.TASK, f, ensure_ascii=False)
    seed = os.path.join(root, "seed")
    os.makedirs(os.path.join(seed, "sandbox"), exist_ok=True)
    with open(os.path.join(seed, "sandbox", "port_util.py"), "w", encoding="utf-8") as f:
        f.write("BUG\n")
    log_dir = os.path.join(root, "log-%s" % name)
    return co.run_arm(freeze_id="FREEZE-WIRING", ws_root=os.path.join(root, "ws-%s" % name),
                      log_dir=log_dir, journal_root=os.path.join(log_dir, "journal"),
                      task_file=task_file, pack=pack, pack_label=label,
                      entry=t.ENTRY, policy_path=policy, renderer=renderer,
                      steps=2, seed_dir=seed, runner=runner or t._offline_runner)


def main():
    root = tempfile.mkdtemp(prefix="canary-wiring-")
    runner = t._offline_runner
    try:
        # ---------- 正向：两臂走生产路径 ----------
        policy = _policy(root)
        a = _arm(root, "a", LEGACY, "legacy", None, policy, runner)
        b = _arm(root, "b", V3, "layered-context@3", cp.RENDERER_V3, policy, runner)

        r2 = co.verify_pair(a["bundle"], b["bundle"])
        r1_a = cr.check_pack_identity(os.path.join(a["log_dir"], "journal", "worker-T-CO"),
                                      expected_pack=LEGACY, expected_renderer=None)
        r1_b = cr.check_pack_identity(os.path.join(b["log_dir"], "journal", "worker-T-CO"),
                                      expected_pack=V3, expected_renderer=cp.RENDERER_V3)
        r3_a, r3_b = a["policy"], b["policy"]

        # ---------- 负向 1：运行期间改 policy ----------
        policy2 = _policy(root, "policy2.json")

        def tamper(**kw):
            rc = runner(**kw)
            with open(policy2, "w", encoding="utf-8") as f:
                f.write('{"max_segment_tokens": 1}\n')
            return rc

        neg_policy = _arm(root, "neg1", LEGACY, "legacy", None, policy2, tamper)["policy"]

        # ---------- 负向 2：抹掉 policy_digest(start) ----------
        policy3 = _policy(root, "policy3.json")

        def bypass(**kw):
            rc = runner(**kw)
            d = os.path.join(kw["log_dir"], "events")
            for fn in sorted(os.listdir(d)):
                if fn.endswith("-policy_digest.json"):
                    p = os.path.join(d, fn)
                    body = run_store.read_checked_json(p)
                    if (body.get("payload") or {}).get("phase") == "start":
                        body["payload"]["policy_digest"] = None
                        body.pop("checksum", None)
                        run_store.atomic_write_json(p, run_store._with_checksum(body))
            return rc

        neg_start = _arm(root, "neg2", LEGACY, "legacy", None, policy3, bypass)["policy"]

        checks = {
            "R2_pair": r2["verdict"],
            "R2_shared_freeze_id": (a["bundle"]["freeze_id"] == b["bundle"]["freeze_id"]),
            "R2_only_pack_renderer_differ": (r2["unexpected_field_differences"] == []),
            "R3_arm_a_three_way": r3_a["verdict"],
            "R3_arm_b_three_way": r3_b["verdict"],
            "R1_arm_a_not_applicable_not_verified": (r1_a["verdict"] == "PASS"
                                                     and r1_a["applicable"] is False
                                                     and r1_a["audit_complete"] is False),
            "R1_arm_b_audit_complete": (r1_b["verdict"] == "PASS"
                                        and r1_b["audit_complete"] is True),
            "event_chain_ok": bool(a["event_chain"]["ok"] and b["event_chain"]["ok"]),
            "seed_recorded_not_sent": (a["bundle"]["generation"]["params"]["seed"]["status"]
                                       == co.NOT_SENT),
            "journal_terminal_not_running": (
                a["finalization"]["manifest"]["status"] != "RUNNING"
                and b["finalization"]["manifest"]["status"] != "RUNNING"),
        }
        negatives = {"NEG_policy_changed_midway": neg_policy["verdict"],
                     "NEG_start_digest_bypassed": neg_start["verdict"]}

        ok = (all(v in (co.VERDICT_PASS, True) for v in checks.values())
              and all(v == co.CANARY_INVALID for v in negatives.values()))

        report = {
            "title": "canary production wiring self-verification",
            "evidence_level": "production_wired",
            "note": "本脚本证的是『真实 runner 产生了检查所需证据』；"
                    "『某次正式 run 真正通过』= run_verified，仍未发生。",
            "model_calls": 0,
            "checks": checks,
            "negatives": negatives,
            "verdict": "PASS" if ok else "FAIL",
            "not_shown_here": {
                "checker_verified": "见 results/canary_readiness.json（--selftest）",
                "run_verified": "NOT_YET_RUN",
            },
        }
        out = os.path.join(HERE, "results", "canary_production_wiring.json")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        run_store.atomic_write_json(out, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print("written: " + out)
        return 0 if ok else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
