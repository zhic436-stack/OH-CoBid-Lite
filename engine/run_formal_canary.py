"""正式 formal canary 运行器（一次性，用户 2026-09-27 发令 GO）。

序列（**预注册，写死在代码里**）：

  1. 从 canonical initial workspace 各建一份**干净副本**
  2. 机械 pre-run check：workspace_initial_digest(A) == workspace_initial_digest(B)
     且 verify_pair 只允许 pack/renderer 不同；**不通过就不开跑**
  3. 运行 A（legacy-full-history@1）**一次**
  4. 运行 B（layered-context@3 + epoch-segment-v1）**一次**
  5. 协议审计 → 报告

★ 冻结项：task / workspace initial digest / provider / model / temperature /
  **实际发送的** generation config / experiment seed label / seed_meaning / policy digest /
  tool availability / tool contract digest / arm pack / arm renderer。
★ 运行期间不许改 policy / 代码 / task / fixture / tool contract / temperature / model / threshold / tail / reset / renderer。
★ 若 A 之后发现代码或环境必须改动才能跑 B ⇒ **整个 formal canary 标 INVALID 并停止**，不现场修完继续。
★ 若 A 的**协议层**不成立（链断 / policy 三维不等 / freeze 漂移）⇒ 同样停止，不花 B 的钱。
★ 只出报告，**不做效果结论**。

用法：python run_formal_canary.py
"""

import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audit_run_evidence as audit      # noqa: E402
import canary_orchestration as co       # noqa: E402
import canary_readiness as cr           # noqa: E402
import context_pack as cp               # noqa: E402
import event_log                        # noqa: E402
import registry                         # noqa: E402
import run_store                        # noqa: E402
import vdc_run                          # noqa: E402
import workspace as ws_mod              # noqa: E402

# ---- 冻结常量（预注册；本文件在运行期间不得修改）----
RUN_TAG = "formal-canary-20260928"
FREEZE_ID = RUN_TAG
TASK_FILE = os.path.join(HERE, "demo-runs", "p1c_task.json")
SEED_DIR = os.path.join(HERE, "sandbox")
SEED_INTO = "sandbox"
POLICY_PATH = os.path.join(HERE, "context_policy.json")
STEPS = 12
MODEL_ID = "deepseek-chat"
TEMPERATURE = 0.2
MAX_TOKENS = 3000

LEGACY = cp.legacy()
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)

ARM_A = {"name": "A", "label": "legacy", "pack": LEGACY, "pack_cli": "legacy", "renderer": None}
ARM_B = {"name": "B", "label": "layered-context@3", "pack": V3,
         "pack_cli": "layered-context@3", "renderer": cp.RENDERER_V3}


def resolve_entry():
    """与 wr.main 完全同源地解析模型入口（保证 freeze 里记的就是真正会用的）。"""
    doc = registry.load()
    env = vdc_run.load_env()
    for m in doc["models"]:
        if m.get("model_id") == MODEL_ID:
            e = registry.enrich(m, env)
            return {"model_id": m["model_id"], "agent_id": m["model_id"], "model": e["model"],
                    "family": e["family"], "provider": e.get("provider"),
                    "base_url": e["base_url"], "api_key": e["api_key"]}
    raise SystemExit("注册表里没有模型 " + MODEL_ID)


def arm_paths(root, arm):
    return {
        "ws": os.path.join(root, "ws-" + arm["name"]),
        "log_dir": os.path.join(root, "log-" + arm["name"]),
    }


def build_bundle(entry, arm, ws_root):
    return co.freeze_bundle(freeze_id=FREEZE_ID, ws_root=ws_root, entry=entry,
                            temperature=TEMPERATURE, max_tokens=MAX_TOKENS,
                            policy_path=POLICY_PATH, arm_pack=arm["pack"],
                            arm_renderer=arm["renderer"], task_id="T1", steps_budget=STEPS)


def protocol_audit(res, task):
    """协议层先于 token：链 / R1 / R2 / R3 / 证据 / 越界 / 协议错误 / replay。"""
    log_dir = res["log_dir"]
    pack = LEGACY if res["pack"] == ARM_A["pack_cli"] else V3
    expected_renderer = res["bundle"].get("renderer")     # None 或 "epoch-segment-v1"
    el = event_log.EventLog(log_dir)
    evs, corrupt = el.events()
    kinds = {}
    for e in evs:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1

    declared = set(task.get("affected_resources") or [])
    writes = sorted({(e["payload"] or {}).get("path") for e in evs
                     if e["kind"] == "write_file" and (e["payload"] or {}).get("path")})
    out_of_scope = sorted(p for p in writes if p not in declared)

    failed_actions = [{"kind": e["kind"], "path": (e["payload"] or {}).get("path")}
                      for e in evs
                      if e["kind"] in ("list_dir", "read_file", "write_file", "run_command")
                      and (e["payload"] or {}).get("ok") is False]
    rejected = [e["kind"] for e in evs
                if "reject" in e["kind"] or "invalid" in e["kind"] or "denied" in e["kind"]]

    recon = kinds.get("list_dir", 0) + kinds.get("read_file", 0)
    progress = kinds.get("write_file", 0) + kinds.get("run_command", 0)
    total = recon + progress

    jd = os.path.join(log_dir, "journal", "worker-T1")
    r1 = cr.check_pack_identity(jd, expected_pack=pack, expected_renderer=expected_renderer)

    rep = audit.audit(log_dir, pack=pack, task=task, scheme_text="",
                      max_steps=STEPS, policy=None)

    trajectory = [{"step": i + 1, "kind": e["kind"], "path": (e["payload"] or {}).get("path"),
                   "command": (e["payload"] or {}).get("command")}
                  for i, e in enumerate([e for e in evs if e["kind"] in
                                         ("list_dir", "read_file", "write_file",
                                          "run_command", "submit")])]

    return {
        "terminal_status": res["terminal"],
        "worker_rc": res["worker_rc"],
        "run_error": res["run_error"],
        "event_chain": res["event_chain"],
        "corrupt_events": len(corrupt),
        "event_kinds": kinds,
        "freeze_first_event": evs[0]["kind"] if evs else None,
        "policy_three_way": res["policy"],
        "R1": r1,
        "evidence": (res.get("out") or {}).get("evidence_results"),
        "changed_resources": (res.get("out") or {}).get("changed_resources"),
        "write_file_paths": writes,
        "out_of_scope_writes": out_of_scope,
        "failed_actions": failed_actions,
        "rejection_events": rejected,
        "unexpected_changes": "unknown/unavailable",
        "behavior": {"calls": kinds.get("model_call", 0), "recon_events": recon,
                     "progress_events": progress,
                     "recon_rate": round(recon / total, 4) if total else None,
                     "failed_events": len(failed_actions),
                     "submit_events": kinds.get("submit", 0),
                     "trajectory": trajectory},
        "replay": {"replay_fidelity": rep.get("replay_fidelity"),
                   "evidence_class": rep.get("evidence_class"),
                   "rows": rep.get("rows")},
        "usage": usage_block(evs),
    }


def usage_block(evs):
    tin = tout = 0
    max_in = 0
    cached = []
    per_call = []
    for e in evs:
        if e["kind"] != "model_call":
            continue
        p = e["payload"] or {}
        u = p.get("usage") or {}
        i = u.get("prompt_tokens")
        o = u.get("completion_tokens")
        if i is None or o is None:
            per_call.append({"input": "unknown/unverified", "output": "unknown/unverified"})
            continue
        tin += i
        tout += o
        max_in = max(max_in, i)
        cached.append(u.get("cached_tokens", u.get("cached")))
        per_call.append({"input": i, "output": o,
                         "estimated_prompt_tokens": p.get("estimated_prompt_tokens"),
                         "stable_prefix_segments": len(p.get("prompt_prefix_hashes") or []),
                         "kept_pairs": p.get("kept_pairs"),
                         "dropped_pairs": p.get("dropped_pairs")})
    n = len(per_call)
    return {"calls": n, "total_input": tin, "total_output": tout, "max_input": max_in,
            "normalized_input_per_call": round(tin / n, 1) if n else None,
            "provider_cache_realization": "unknown",
            "cache_note": "cache 未 carry-through 到 calls/ 台账 ⇒ 不得由缺失推断 0",
            "per_call": per_call}


def main():
    preflight_only = "--preflight-only" in sys.argv
    root = os.path.join(HERE, "demo-runs", RUN_TAG)
    if os.path.exists(root):
        raise SystemExit("运行根目录已存在，拒绝覆盖（一次性实验）：" + root)
    os.makedirs(root)
    task = json.load(open(TASK_FILE, "r", encoding="utf-8"))
    entry = resolve_entry()

    report = {"run_tag": RUN_TAG, "freeze_id": FREEZE_ID, "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "task_file": os.path.relpath(TASK_FILE, HERE), "model": entry["model"],
              "provider": entry.get("provider"), "family": entry.get("family"),
              "steps": STEPS, "temperature": TEMPERATURE, "max_tokens": MAX_TOKENS,
              "policy_digest": cr.policy_digest(POLICY_PATH), "run_root": root}

    # ---------- 1) 干净副本 + 2) pre-run mechanical check ----------
    paths = {a["name"]: arm_paths(root, a) for a in (ARM_A, ARM_B)}
    for a in (ARM_A, ARM_B):
        os.makedirs(paths[a["name"]]["ws"], exist_ok=True)
        ws_mod.Workspace(paths[a["name"]]["ws"], require_lock=False).seed(
            os.path.abspath(SEED_DIR), into=SEED_INTO)

    bundle_a = build_bundle(entry, ARM_A, paths["A"]["ws"])
    bundle_b = build_bundle(entry, ARM_B, paths["B"]["ws"])
    pair = co.verify_pair(bundle_a, bundle_b)
    preflight = {
        "workspace_initial_digest_equal": (bundle_a["workspace_initial_digest"]
                                           == bundle_b["workspace_initial_digest"]),
        "workspace_initial_digest": bundle_a["workspace_initial_digest"],
        "files_hashed": bundle_a.get("workspace_files_hashed"),
        "pair": pair,
        "freeze_id": FREEZE_ID,
        "only_pack_renderer_differ": pair["unexpected_field_differences"] == [],
    }
    report["preflight"] = preflight
    report["frozen_bundles"] = {"A": bundle_a, "B": bundle_b}
    gate_ok = (preflight["workspace_initial_digest_equal"]
               and pair["verdict"] == co.VERDICT_PASS
               and preflight["only_pack_renderer_differ"])
    if not gate_ok:
        report["verdict"] = "ABORTED_AT_PREFLIGHT"
        report["note"] = "pre-run mechanical check 未通过 ⇒ 按发令**不开跑**（0 次真实调用）"
        write(report)
        return 3

    if preflight_only:
        # 只验机械门，不跑任何臂；跑完把目录删掉，保证正式运行从全新根目录开始。
        import shutil
        shutil.rmtree(root, ignore_errors=True)
        report.pop("frozen_bundles", None)
        report["verdict"] = "PREFLIGHT_ONLY_PASS"
        report["note"] = "仅机械门预演；已删除该目录；0 次真实模型调用"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    # ---------- 3) 运行 A 一次 ----------
    res_a = co.run_arm(freeze_id=FREEZE_ID, ws_root=paths["A"]["ws"],
                       log_dir=paths["A"]["log_dir"],
                       journal_root=os.path.join(paths["A"]["log_dir"], "journal"),
                       task_file=TASK_FILE, pack=ARM_A["pack"], pack_label=ARM_A["pack_cli"],
                       entry=entry, policy_path=POLICY_PATH, renderer=ARM_A["renderer"],
                       temperature=TEMPERATURE, max_tokens=MAX_TOKENS, steps=STEPS,
                       seed_dir=SEED_DIR, seed_into=SEED_INTO)
    audit_a = protocol_audit(res_a, task)
    report["arm_A"] = {"pack": ARM_A["label"], "bundle_matches_preflight":
                       canonical(res_a["bundle"]) == canonical(bundle_a), "audit": audit_a}

    # 协议层不成立 ⇒ 停止，不花 B 的钱（发令 §2）
    a_protocol_ok = (audit_a["event_chain"]["ok"] is True
                     and audit_a["policy_three_way"]["verdict"] == co.VERDICT_PASS
                     and report["arm_A"]["bundle_matches_preflight"])
    if not a_protocol_ok:
        report["verdict"] = "CANARY_INVALID_STOPPED_AFTER_A"
        report["note"] = ("A 的协议层不成立（链/policy 三维/freeze 漂移）⇒ 按发令停止，"
                          "不现场修完继续 B")
        write(report)
        return 4

    # ---------- 4) 运行 B 一次 ----------
    res_b = co.run_arm(freeze_id=FREEZE_ID, ws_root=paths["B"]["ws"],
                       log_dir=paths["B"]["log_dir"],
                       journal_root=os.path.join(paths["B"]["log_dir"], "journal"),
                       task_file=TASK_FILE, pack=ARM_B["pack"], pack_label=ARM_B["pack_cli"],
                       entry=entry, policy_path=POLICY_PATH, renderer=ARM_B["renderer"],
                       temperature=TEMPERATURE, max_tokens=MAX_TOKENS, steps=STEPS,
                       seed_dir=SEED_DIR, seed_into=SEED_INTO)
    audit_b = protocol_audit(res_b, task)
    report["arm_B"] = {"pack": ARM_B["label"], "bundle_matches_preflight":
                       canonical(res_b["bundle"]) == canonical(bundle_b), "audit": audit_b}

    both_ok = (audit_a["event_chain"]["ok"] and audit_b["event_chain"]["ok"]
               and audit_a["policy_three_way"]["verdict"] == co.VERDICT_PASS
               and audit_b["policy_three_way"]["verdict"] == co.VERDICT_PASS
               and report["arm_A"]["bundle_matches_preflight"]
               and report["arm_B"]["bundle_matches_preflight"])
    report["formal_canary_validity"] = "VALID" if both_ok else "INVALID"
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    write(report)
    print(json.dumps({k: report[k] for k in ("formal_canary_validity", "preflight")},
                     ensure_ascii=False, indent=2))
    return 0 if both_ok else 5


def canonical(obj):
    return hashlib.sha256(run_store.canonical(obj).encode("utf-8")).hexdigest()


def write(report):
    out = os.path.join(HERE, "results", RUN_TAG + ".json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    run_store.atomic_write_json(out, report)
    print("written: " + out)


if __name__ == "__main__":
    sys.exit(main())
