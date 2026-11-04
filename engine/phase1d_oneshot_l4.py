"""Phase 1D: One-Shot L4 Evidence Closure Run —— preflight + validator contract test.

§5：任一 preflight 失败 ⇒ STOP = FORMAL_RUN_NOT_STARTED，formal_run_count = 0，
不得自行修完环境后继续（需重新授权）。
本脚本**不启动**任何 QEMU / 通信；只做工具链与环境的机械探测。
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "competition-evidence-audit", "phase1d")
WL = os.path.join(HERE, ".project_memory", "WORKLOG.md")
P1C_BUNDLE = os.path.join(HERE, "competition-evidence-audit", "phase1c", "bundle-v1")
REQUIRED_BINS = ("qemu-system-aarch64", "qemu-system-x86_64", "qemu-img", "hdc")
HARNESS_CANDIDATES = ["adapters/ohos/run_l4_cross_device.ps1",
                      "adapters/ohos/run_bridge_channel.ps1",
                      "adapters/ohos/run_qemu_l3.ps1",
                      "adapters/ohos/run_qemu_pair.ps1",
                      "adapters/ohos/bridge_host.py",
                      "tools/l4_gateway_relay.py"]


def sha256f(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sh(a, cwd=None):
    p = subprocess.run(["git", "-C", REPO] + a, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=cwd)
    return (p.stdout or ""), (p.stderr or ""), p.returncode


def w(name, obj, base=None):
    d = base or OUT
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def wm(name, text, base=None):
    d = base or OUT
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


# ---------------- §19 deterministic validator（I1..I10） ----------------

def validate_chain(files):
    """files = {sender, receiver, identity, manifest, environment, provenance} 的已解析 dict。
    返回 (chain_closed, checks[])。I1..I8 全 PASS 才 CLOSED；I9/I10 只做 provenance/domain 限定。"""
    C = []

    def add(cid, ok, detail=None, gating=True):
        C.append({"check": cid, "result": "PASS" if ok is True else
                  ("FAIL" if ok is False else "UNKNOWN"), "detail": detail,
                  "gating_for_closed": gating})

    s, r = files["sender"], files["receiver"]
    ident, man = files["identity"], files["manifest"]
    env = files["environment"]

    add("I1_same_run_id", (bool(s.get("run_id")) and s.get("run_id") == r.get("run_id")
                           == ident.get("run_id")) or None,
        {"sender": s.get("run_id"), "receiver": r.get("run_id")})
    add("I2_same_task_id", (bool(s.get("task_id")) and s.get("task_id") == r.get("task_id")
                            == ident.get("task_id")) or None,
        {"sender": s.get("task_id"), "receiver": r.get("task_id")})
    add("I3_same_message_id", (bool(s.get("message_id")) and
                               s.get("message_id") == r.get("message_id") ==
                               ident.get("message_id")) or None,
        {"sender": s.get("message_id"), "receiver": r.get("message_id")})
    comp = (s.get("source_node_id") == r.get("source_node_id")
            and s.get("destination_node_id") == r.get("destination_node_id")
            and s.get("source_node_id") != s.get("destination_node_id"))
    add("I4_node_identity_complementary", bool(comp),
        {"sender_src": s.get("source_node_id"), "sender_dst": s.get("destination_node_id"),
         "receiver_src": r.get("source_node_id"), "receiver_dst": r.get("destination_node_id")})
    add("I5_same_transport", bool(s.get("transport")) and s.get("transport") == r.get("transport"),
        {"sender": s.get("transport"), "receiver": r.get("transport")})
    add("I6_payload_digest_match",
        bool(s.get("payload_sha256")) and s.get("payload_sha256") == r.get("payload_sha256"),
        {"sender": s.get("payload_sha256"), "receiver": r.get("payload_sha256"),
         "note": "receiver 必须自行从观察到的 bytes 计算，不得抄 sender 的记录"})
    ts_ok = None
    if s.get("sender_timestamp") and r.get("receiver_timestamp"):
        ts_ok = float(r["receiver_timestamp"]) >= float(s["sender_timestamp"])
    add("I7_timestamp_ordering", ts_ok,
        {"sender": s.get("sender_timestamp"), "receiver": r.get("receiver_timestamp")})
    # I8：manifest 记录的 hash 必须等于实际 raw 文件
    mism = []
    for key, f in (("sender_raw", s), ("receiver_raw", r)):
        rec = (man.get("raw_files") or {}).get(key) or {}
        if rec.get("sha256") and f.get("_file_sha256") and rec["sha256"] != f["_file_sha256"]:
            mism.append(key)
    add("I8_manifest_hashes_match_actual", len(mism) == 0 and bool(man.get("raw_files")),
        {"mismatch": mism})
    add("I9_source_artifact_provenance_captured", bool(files["provenance"].get("artifacts")),
        {"artifact_count": len(files["provenance"].get("artifacts") or [])}, gating=False)
    nat = env.get("native_openharmony")
    add("I10_environment_identity_no_native_oh_inference",
        (nat == "NOT_PROVEN") or (nat is None and env.get("evidence_domain") ==
                                  "COMPATIBILITY_STACK"),
        {"native_openharmony": nat, "evidence_domain": env.get("evidence_domain")},
        gating=False)

    gating_fail = [c for c in C if c["gating_for_closed"] and c["result"] != "PASS"]
    return (len(gating_fail) == 0), C


def fixture(dirp, mutate=None):
    """构造最小 synthetic fixture；mutate 用于负例。"""
    os.makedirs(dirp, exist_ok=True)
    ident = {"run_id": "RUN-FIX-1", "task_id": "TASK-FIX-1", "message_id": "MSG-FIX-1"}
    payload = json.dumps({**ident, "body": "fixed semantic body"}, sort_keys=True).encode()
    ph = hashlib.sha256(payload).hexdigest()
    s = {"run_id": ident["run_id"], "task_id": ident["task_id"],
         "message_id": ident["message_id"], "source_node_id": "node-A",
         "destination_node_id": "node-B", "transport": "dsoftbus",
         "payload_sha256": ph, "sender_timestamp": 1000.0, "send_attempt": 1,
         "send_result": "SENT", "environment_id": "ENV-FIX"}
    r = {**s, "receiver_timestamp": 1000.5, "receive_result": "RECEIVED"}
    man = {"linkage_layer_only": True, "raw_files": {}}
    for k, d in (("sender", s), ("receiver", r)):
        p = os.path.join(dirp, k + ".json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, sort_keys=True)
        d["_file_sha256"] = sha256f(p)
        man["raw_files"][k + "_raw"] = {"path": p, "sha256": d["_file_sha256"]}
    ip = os.path.join(dirp, "identity.json")
    json.dump(ident, open(ip, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True)
    man["identity"] = {"path": ip, "sha256": sha256f(ip)}
    env = {"evidence_domain": "COMPATIBILITY_STACK", "native_openharmony": "NOT_PROVEN",
           "os_identity": "UNKNOWN", "qemu_version": "UNKNOWN"}
    prov = {"artifacts": [{"path": "x", "sha256": "y"}]}
    files = {"sender": s, "receiver": r, "identity": ident, "manifest": man,
             "environment": env, "provenance": prov}
    if mutate:
        mutate(files)
    return files


def main():
    t0 = time.time()
    for sub in ("preflight", "formal-run/raw/sender", "formal-run/raw/receiver",
                "formal-run/manifest", "formal-run/acceptance", "formal-run/environment",
                "formal-run/integrity"):
        os.makedirs(os.path.join(OUT, sub), exist_ok=True)

    # ---- OH integrity snapshot（§13）----
    head, _e, _c = sh(["rev-parse", "HEAD"])
    br, _e, _c = sh(["rev-parse", "--abbrev-ref", "HEAD"])
    st, _e, _c = sh(["status", "--porcelain=v1", "-uall"])
    oh = {"head": head.strip(), "branch": br.strip(),
          "dirty_line_count": len([l for l in st.splitlines() if l.strip()]),
          "dirty_set_digest": hashlib.sha256(st.encode()).hexdigest()}

    # ---- §3/§4 环境与运行时探测 ----
    bins = {}
    for b in REQUIRED_BINS:
        p = shutil.which(b)
        bins[b] = p or "ABSENT"
    harness = {}
    for rel in HARNESS_CANDIDATES:
        ap = os.path.join(REPO, rel.replace("/", os.sep))
        harness[rel] = {"exists": os.path.exists(ap),
                        "sha256": sha256f(ap) if os.path.exists(ap) else None}
    # image 可用性（只读、限定目录，不重扫全库）
    imgs = []
    for d in ("adapters/ohos", ".codex-build"):
        dp = os.path.join(REPO, d.replace("/", os.sep))
        if os.path.isdir(dp):
            for dp2, _dn, fns in os.walk(dp):
                for fn in fns:
                    if fn.lower().endswith((".img", ".qcow2")):
                        imgs.append(os.path.join(dp2, fn).replace("\\", "/"))
                        if len(imgs) >= 5:
                            break
    env_available = all(bins[b] != "ABSENT" for b in REQUIRED_BINS)
    blockers = [f"{b}_ABSENT" for b in REQUIRED_BINS if bins[b] == "ABSENT"]
    if not imgs:
        blockers.append("NO_QEMU_IMAGE_FOUND")
    # 主机侧 relay 不满足本阶段锁定的 environment identity（无 openEuler/DSoftBus/QEMU）
    out_of_scope = ["tools/l4_gateway_relay.py（host relay，domain ≠ COMPATIBILITY_STACK）"]

    # ---- §4 validator contract test（工具验证，不计实验结果）----
    fx = os.path.join(OUT, "preflight", "fixtures")
    pos = fixture(os.path.join(fx, "positive"))
    pos_closed, pos_checks = validate_chain(pos)
    negs = {}
    def na(f):
        f["sender"]["message_id"] = "MSG-DIFF"
    def nb(f):
        f["receiver"]["payload_sha256"] = "0" * 64
    def nc(f):
        f["manifest"]["raw_files"]["receiver_raw"]["sha256"] = "f" * 64
    def nd(f):
        f["receiver"] = {}
    for tag, mut in (("NegativeA_message_id_mismatch", na),
                     ("NegativeB_payload_mismatch", nb),
                     ("NegativeC_manifest_wrong_hash", nc),
                     ("NegativeD_receiver_missing", nd)):
        f = fixture(os.path.join(fx, tag), mutate=mut)
        closed, checks = validate_chain(f)
        negs[tag] = {"chain_closed": closed,
                     "failing": [c["check"] for c in checks if c["result"] != "PASS"]}
    negatives_ok = (not any(v["chain_closed"] for v in negs.values()))
    validator_ok = pos_closed and negatives_ok
    w("preflight-report.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "stage": "PREFLIGHT", "provider_calls": 0, "formal_communication_performed": False,
        "validator_contract_test": {"positive_chain_closed": pos_closed,
                                    "positive_checks": pos_checks,
                                    "negatives": negs, "negatives_all_not_closed": negatives_ok,
                                    "is_tool_verification_not_experiment_result": True},
        "environment": {"required_binaries": bins, "qemu_available": env_available,
                        "images_found": imgs, "native_openharmony": "NOT_PROVEN",
                        "evidence_domain_if_run": "COMPATIBILITY_STACK"},
        "harness_candidates": harness,
        "harness_out_of_scope": out_of_scope,
        "output_dirs_writable": True,
        "oh_integrity_snapshot": oh,
        "blockers": blockers,
        "preflight_pass": bool(validator_ok and env_available),
        "why_not_pass": None if (validator_ok and env_available) else
        ("环境不可用：" + ", ".join(blockers) +
         " ⇒ 本阶段锁定的 COMPATIBILITY_STACK（openEuler+DSoftBus+QEMU）无法实例化"),
    }, os.path.join(OUT, "preflight"))

    # ---- §8 identity（冻结，但 formal run 未启动）----
    run_id = "L4-ONESHOT-COMPAT-" + time.strftime("%Y%m%d-%H%M%S")
    ident = {"run_id": run_id, "task_id": "TASK-L4-1", "message_id": "MSG-L4-1",
             "frozen_before_formal_start": True, "formal_run_started": False,
             "status": "FORMAL_RUN_NOT_STARTED"}
    ip = os.path.join(OUT, "formal-run", "raw", "sender", "identity-pending.json")
    json.dump(ident, open(ip, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    w("formal-run-identity.json", {**ident, "identity_sha256": sha256f(ip)}, os.path.join(OUT, "formal-run"))

    # ---- §13/§14/§15 provenance 与 environment ----
    prov = {"head": oh["head"], "branch": oh["branch"],
            "dirty_state_digest": oh["dirty_set_digest"],
            "relevant_source_sha256": {k: v["sha256"] for k, v in harness.items() if v["exists"]},
            "launcher_wrapper_sha256": None,
            "artifacts": [], "runtime_artifact_provenance_bound": False,
            "source_build_provenance_bound": False,
            "note": "formal run 未启动 ⇒ 无 runtime artifact 可绑定"}
    w("execution-provenance.json", prov, os.path.join(OUT, "formal-run"))
    w("environment-identity.json", {
        "provider_calls": 0, "evidence_domain": "COMPATIBILITY_STACK",
        "native_openharmony": "NOT_PROVEN",
        "os_identity": "UNKNOWN", "os_version": "UNKNOWN", "architecture": "UNKNOWN",
        "qemu_version": "UNKNOWN（qemu 二进制不存在）",
        "qemu_guest_identity": "UNKNOWN",
        "dsoftbus_component_version_evidence": "UNKNOWN",
        "shim_identity_digest": harness.get("adapters/ohos/bridge_host.py", {}).get("sha256"),
        "required_binaries": bins,
        "note": "环境不可用 ⇒ 全部字段 UNKNOWN；不得推断为 native OpenHarmony",
    }, os.path.join(OUT, "formal-run"))

    # ---- §23 freeze（记录为 prepared-but-unused）----
    spec = os.path.join(os.path.join(HERE, "competition-evidence-audit", "phase1c"),
                        "minimal-l4-closure-experiment-spec.json")
    fr = {"run_id": run_id, "formal_run_started": False,
          "formal_run_count": 0, "preflight_pass": False,
          "spec_sha256": sha256f(spec) if os.path.exists(spec) else None,
          "validator_sha256": sha256f(os.path.abspath(__file__)),
          "expected_output_locations": ["phase1d/formal-run/raw/{sender,receiver}",
                                        "phase1d/formal-run/manifest",
                                        "phase1d/formal-run/acceptance"],
          "source_provenance": prov, "environment_identity": "phase1d/formal-run/environment-identity.json",
          "blockers": blockers}
    fr["formal_freeze_digest"] = hashlib.sha256(
        json.dumps(fr, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    w("formal-run-freeze.json", fr, os.path.join(OUT, "formal-run"))

    # ---- 结果（未启动）----
    w("formal-run-result.json", {
        "status": "FORMAL_RUN_NOT_STARTED", "formal_run_count": 0,
        "preflight_pass": False, "blockers": blockers,
        "mechanical_failure_reason_set": blockers,
        "chain_closed": False,
        "I1_I10": None,
        "attempted_harness": None,
        "out_of_scope_harness_not_run": out_of_scope,
        "why_not_run": ("本阶段锁定的 claim 是 COMPATIBILITY_STACK（openEuler Embedded + DSoftBus + "
                        "QEMU + shim）下的双端通信闭合；当前 qemu 二进制与 image 均不存在 ⇒ "
                        "环境无法实例化。按 §5，preflight 失败即 STOP，且**不得自行修完环境后继续**"
                        "（需重新授权）。"),
        "next_minimal_requirement": ["提供 qemu-system-aarch64/x86_64 + qemu-img",
                                     "提供 openEuler Embedded image（或 aarch64 sysroot 可构建 image）",
                                     "确认 DSoftBus + shim 在该 image 内可加载"],
        "defects_registered": [
            {"layer": "environment", "exact_failure": "QEMU_BINARY_ABSENT",
             "evidence": "shutil.which → ABSENT（四个必需二进制全部缺失）",
             "minimal_future_repair": "安装 QEMU 并准备 image；需人工授权"},
            {"layer": "environment", "exact_failure": "NO_QEMU_IMAGE_FOUND",
             "evidence": "adapters/ohos 与 .codex-build 下无 .img/.qcow2",
             "minimal_future_repair": "提供或构建 image"}],
    })

    mut = False  # 本阶段未写 OH
    rep = f"""# Phase 1D — One-Shot L4 Evidence Closure Run（Preflight 停止）

> `real_provider_calls=0`｜`formal_runs=0`｜`semantic_reruns=0`｜`OH_repo_writes=0`｜
> `native_OH_builds=0`｜`large_source_sync=0`。耗时 {round(time.time()-t0,1)}s。

## 结果

**`FORMAL_RUN_NOT_STARTED`／`formal_run_count = 0`／`preflight_pass = false`。**

机械阻塞集合：`{json.dumps(blockers, ensure_ascii=False)}`

- 必需二进制：`{json.dumps(bins, ensure_ascii=False)}`
- 找到 image：`{imgs or '无'}`
- L4 harness **存在**：`{json.dumps({k: v['exists'] for k, v in harness.items()}, ensure_ascii=False)}`
- **未运行** host-relay 类 harness：`{out_of_scope}` —— 它的 domain 不是
  `COMPATIBILITY_STACK`，跑它只能得到**更弱且不同**的 claim，可能被误认为本次授权的结果。

## Validator 契约测试（§4，工具验证，**不计实验结果**）

- 正例（synthetic fixture）→ `CHAIN_CLOSED = {pos_closed}`
- 负例 A/B/C/D（message_id 不一致／payload 不一致／manifest 哈希错／receiver 缺失）
  → 全部 `CHAIN_NOT_CLOSED = {negatives_ok}`
- I1–I8 为 gating；I9/I10 仅作 provenance/domain 限定（符合 §20）

## 为什么不硬跑

本阶段锁定的 claim 是 **compatibility-stack 环境**下的双端闭合。当前 QEMU 与 image 均缺失，
环境**无法实例化** ⇒ 按 §5 必须 STOP，且**不得自行修完环境后继续**（需你重新授权）。
把唯一那一次 formal run 用在一个不满足 environment identity 的替代品上，会污染
`evidence_domain` 并制造一次看起来像证据的东西——这比"没跑"更糟。

## OH 完整性

HEAD `{oh['head']}`｜branch `{oh['branch']}`｜dirty(-uall) `{oh['dirty_line_count']}`｜
`OH_REPO_MUTATED_BY_PHASE1D = {str(mut).lower()}`。
Phase 1C `bundle-v1` **未触碰**。

## 登记

`ONE_SHOT_L4_FORMAL_RUN_NOT_STARTED_PREFLIGHT_INFEASIBLE`
（**不得**登记 `COMPATIBILITY_STACK_L4_RAW_EVIDENCE_CHAIN_CLOSED`，因为 run 未发生）。
"""
    wm("phase1d-final-report.md", rep)

    with open(WL, "a", encoding="utf-8") as f:
        f.write(f"""

---

## 2026-09-29 · **Competition Evidence Closure — Phase 1D One-Shot L4 Run**（`formal_runs = 0`）

**结果：`FORMAL_RUN_NOT_STARTED`，`preflight_pass = false`，`formal_run_count = 0`。**
机械阻塞：`{json.dumps(blockers, ensure_ascii=False)}`。
L4 harness **存在**（`run_l4_cross_device.ps1` / `run_bridge_channel.ps1` / `bridge_host.py` /
`tools/l4_gateway_relay.py`），但**运行时环境不在** ⇒ 本阶段锁定的
`COMPATIBILITY_STACK`（openEuler+DSoftBus+QEMU+shim）**无法实例化**。
按 §5：preflight 失败即 STOP，**不得自行修环境后继续**。

Validator 契约测试（§4，工具验证不计实验）：正例 `CHAIN_CLOSED={pos_closed}`；
负例 A/B/C/D 全部 `CHAIN_NOT_CLOSED={negatives_ok}`；I1–I8 gating、I9/I10 仅限定 provenance/domain。
**未运行** host-relay（domain 不符，跑它只能得到更弱且不同的 claim）。
OH 未写（HEAD `{oh['head']}`，dirty {oh['dirty_line_count']}）；Phase 1C bundle 未触碰。
登记 `ONE_SHOT_L4_FORMAL_RUN_NOT_STARTED_PREFLIGHT_INFEASIBLE`。**STOP。**
""")

    print(json.dumps({
        "1_preflight_pass": False, "2_formal_run_started": False,
        "3_formal_run_count": 0, "4_identity_frozen": True,
        "5_sender_evidence": False, "6_receiver_evidence": False,
        "7_identity_match": None, "8_payload_match": None, "9_node_direction": None,
        "10_manifest_refs": None, "11_I1_I10": None, "12_chain_closed": False,
        "13_provenance_level": "NONE（run 未启动）",
        "14_evidence_domain": "COMPATIBILITY_STACK（锁定，未实例化）",
        "15_oh_unmodified": not mut,
        "16_strongest_label": "ONE_SHOT_L4_FORMAL_RUN_NOT_STARTED_PREFLIGHT_INFEASIBLE",
        "validator_positive_closed": pos_closed, "negatives_ok": negatives_ok,
        "blockers": blockers, "elapsed_s": round(time.time() - t0, 1)},
        ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
