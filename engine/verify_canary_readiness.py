"""canary readiness review 一键执行。

用法：
  python verify_canary_readiness.py --selftest     # 用合成 run 验证「检查器本身有效」（含反向对照）
  python verify_canary_readiness.py --run-dir <dir> --log-dir <dir> --policy <context_policy.json>
"""

import argparse
import json
import os
import shutil
import sys
import tempfile

import canary_readiness as cr
import context_pack as cp
import run_store

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
OUT_PATH = os.path.join(OUT_DIR, "canary_readiness.json")


def _tamper(path, mutate):
    """改一处字段并**重算 checksum**（模拟「事后被改动」：checksum 自洽也不代表内容对）。"""
    with open(path, "r", encoding="utf-8") as f:
        doc = json.load(f)
    mutate(doc)
    doc["checksum"] = run_store._digest({k: v for k, v in doc.items() if k != "checksum"})
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2, sort_keys=True)
    return path


def _fake_v3_run(root, run_id="CANARY-V3"):
    """造一个**真的** @3 run（走真实 RunStore 与真实 call_key），用来验证检查器本身。

    ★ 算 key 与写台账用的是**同一对** (semantics_fingerprint, renderer_id)，取自
      `RunStore.call_identity()` —— 这正是 canary harness 唯一被许可的取法。
    """
    store = run_store.RunStore(root, run_id=run_id, wf_fingerprint="fp-canary",
                               context_pack=cr.V3)
    store.start(meta={"arm": "v3"})
    sf, renderer_id = run_store.RunStore.call_identity(cr.V3, "deepseek-chat", "deepseek")
    key = run_store.RunStore.call_key("step", "worker", "deepseek-chat", "deepseek",
                                      [{"role": "user", "content": "x"}],
                                      context_pack=cr.V3, semantics_fingerprint=sf)
    store.record_call(key, "step", "worker", "deepseek-chat", "deepseek", "{}",
                      semantics_fingerprint=sf, renderer_id=renderer_id)
    return os.path.join(root, run_id)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run-dir", default="")
    ap.add_argument("--log-dir", default="")
    ap.add_argument("--policy", default="")
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="canaryready-")
    try:
        if args.selftest or not args.run_dir:
            run_dir = _fake_v3_run(tmp)
            log_dir = os.path.join(tmp, "log")
            pol = os.path.join(tmp, "context_policy.json")
            with open(pol, "w", encoding="utf-8") as f:
                json.dump({"state_segment": {"segment_token_budget": 320}}, f)
            cr.record_policy_digest(log_dir, "start", pol)
            cr.record_policy_digest(log_dir, "end", pol)
            freeze_a = {"workspace_initial_digest": "ws1", "seed": 7, "model": "deepseek-chat",
                        "temperature": 0.0, "policy_digest": cr.policy_digest(pol),
                        "tool_availability": ["list_dir", "read_file", "write_file", "run_command"],
                        "pack": "legacy-full-history@1", "renderer": None}
            freeze_b = dict(freeze_a, pack="layered-context@3", renderer=cp.RENDERER_V3)
        else:
            run_dir, log_dir, pol = args.run_dir, args.log_dir, args.policy
            freeze_a = freeze_b = {}

        r1 = cr.check_pack_identity(run_dir)
        r3 = cr.check_policy_digests(log_dir) if log_dir and os.path.isdir(log_dir) else {
            "verdict": "FAIL", "observed": {}, "note": "没有事件日志"}
        r2 = cr.check_freeze(freeze_a, freeze_b) if freeze_a else {
            "verdict": "FAIL", "missing": [], "violations": [], "note": "未提供 freeze"}

        # 反向对照：改坏一处，检查器必须变 FAIL / 或明确失去可核对性
        def _copy(tag):
            d = os.path.join(tmp, tag)
            shutil.copytree(run_dir, d)
            return d

        def _first_call(d):
            return os.path.join(d, "calls", sorted(os.listdir(os.path.join(d, "calls")))[0])

        d1 = _copy("tamper-pack")
        _tamper(os.path.join(d1, "manifest.json"),
                lambda doc: doc.__setitem__("context_pack",
                                            {"id": cp.LAYERED_ID, "version": cp.LAYERED_V2}))
        r1_bad = cr.check_pack_identity(d1)

        d2 = _copy("tamper-renderer")
        _tamper(_first_call(d2),
                lambda doc: doc.__setitem__("renderer_id", "some-other-renderer"))
        r1_renderer_bad = cr.check_pack_identity(d2)

        d3 = _copy("tamper-drop-field")
        _tamper(_first_call(d3), lambda doc: doc.pop("renderer_id", None))
        r1_dropped = cr.check_pack_identity(d3)

        freeze_bad = dict(freeze_b, seed=8)
        r2_bad = cr.check_freeze(freeze_a, freeze_bad)
        pol2 = os.path.join(tmp, "context_policy2.json")
        with open(pol2, "w", encoding="utf-8") as f:
            json.dump({"state_segment": {"segment_token_budget": 999}}, f)
        cr.record_policy_digest(log_dir, "end", pol2)
        r3_bad = cr.check_policy_digests(log_dir)

        negative_controls = {
            "R1_manifest_pack_tampered": r1_bad["verdict"],
            "R2_seed_differs": r2_bad["verdict"],
            "R3_policy_changed_midway": r3_bad["verdict"],
        }
        # 台账侧的两条：改值必须 FAIL；**删字段不能还是「可核对」**（否则审计只是装饰）
        ledger_controls = {
            "R1_ledger_renderer_tampered": r1_renderer_bad["verdict"],
            "R1_ledger_field_removed": ("UNVERIFIABLE" if not r1_dropped["audit_complete"]
                                        else "STILL_COMPLETE"),
        }
        verdict = "PASS" if (r1["verdict"] == "PASS" and r1["audit_complete"]
                             and r2["verdict"] == "PASS" and r3["verdict"] == "PASS"
                             and all(v == "FAIL" for v in negative_controls.values())
                             and ledger_controls["R1_ledger_renderer_tampered"] == "FAIL"
                             and ledger_controls["R1_ledger_field_removed"] == "UNVERIFIABLE") else "FAIL"
        rep = {"title": "canary readiness review",
               "claims_about_real_runs": False,
               "R1_pack_identity": r1, "R2_freeze": r2, "R3_policy_digest": r3,
               "negative_controls": negative_controls,
               "ledger_controls": ledger_controls,
               "interpretation_gate": cr.interpret(stable_tokens=0, tail_tokens=0),
               "verdict": verdict,
               "note": "本工具只做准入检查；negative_controls 必须全部 FAIL、"
                       "ledger_controls 必须 FAIL/UNVERIFIABLE，否则说明检查器无效。"}
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT_PATH, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2, sort_keys=True)
        for k in ("R1_pack_identity", "R2_freeze", "R3_policy_digest"):
            print("%-22s %s" % (k, rep[k]["verdict"]))
        print("R1.audit_complete    %s  (unverifiable=%s, records=%d)"
              % (r1["audit_complete"], r1["unverifiable_fields"], r1["records"]))
        print("negative_controls:", json.dumps(negative_controls, ensure_ascii=False))
        print("ledger_controls:  ", json.dumps(ledger_controls, ensure_ascii=False))
        print("VERDICT:", verdict)
        print("written:", OUT_PATH)
        return 0 if verdict == "PASS" else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
