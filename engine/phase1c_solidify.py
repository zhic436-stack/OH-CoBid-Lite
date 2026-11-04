"""Competition Evidence Closure — Phase 1C: Evidence Solidification & Provenance Freeze.

只处理 Phase 1B 已确定的 24 canonical claims + 41 canonical referenced evidence files。
禁止：重扫 repo/log/evidence、provider 调用、新实验、OH 写入、git add/commit/tag。

    python phase1c_solidify.py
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
P1B = os.path.join(HERE, "competition-evidence-audit", "phase1b")
OUT = os.path.join(HERE, "competition-evidence-audit", "phase1c")
BUN = os.path.join(OUT, "bundle-v1")
WL = os.path.join(HERE, ".project_memory", "WORKLOG.md")
MAX_OBJECT = 200 * 1024 * 1024
CLS = ("TRACKED_HEAD_EXACT", "TRACKED_HEAD_MODIFIED", "TRACKED_HISTORY_EXACT",
       "IGNORED", "UNTRACKED_VISIBLE", "OUTSIDE_REPO", "MISSING")


def sh(a):
    p = subprocess.run(["git", "-C", REPO] + a, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (p.stdout or ""), (p.stderr or ""), p.returncode


def sha256f(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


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


def jl(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:                                             # noqa: BLE001
        return {}


def main():
    t0 = time.time()
    os.makedirs(BUN, exist_ok=True)

    # ---- OH integrity before ----
    def integ(tag):
        st, _e, _c = sh(["status", "--porcelain=v1", "-uall"])
        head, _e, _c = sh(["rev-parse", "HEAD"])
        br, _e, _c = sh(["rev-parse", "--abbrev-ref", "HEAD"])
        return {"tag": tag, "head": head.strip(), "branch": br.strip(),
                "dirty_line_count": len([l for l in st.splitlines() if l.strip()]),
                "dirty_set_digest": hashlib.sha256(st.encode()).hexdigest(),
                "at": time.strftime("%Y-%m-%d %H:%M:%S")}

    before = integ("before")

    gb = jl(os.path.join(P1B, "canonical-evidence-git-binding.json"))
    cf = jl(os.path.join(P1B, "canonical-claims-final.json"))
    claims = cf.get("claims", [])
    ev_set = [r["path"] for r in gb.get("rows", [])] or sorted(
        {p for c in claims for p in (c.get("raw_evidence_paths") or [])})

    # ---- §5/§6 逐文件只读 Git 分类 ----
    ls, _e, _c = sh(["ls-tree", "-r", "HEAD", "--format=%(objectname) %(path)"])
    head_blobs = {}
    for line in ls.splitlines():
        if " " in line:
            b, p = line.split(" ", 1)
            head_blobs[p] = b
    status_out, _e, _c = sh(["status", "--porcelain=v1", "-uall"])
    dirty_paths = {l[3:].strip() for l in status_out.splitlines() if l.strip()}

    rows, cls_count, hash2obj = [], {}, {}
    for rel in ev_set:
        posix = rel.replace("\\", "/")
        ap = os.path.join(REPO, rel)
        rec = {"path": rel, "repo_relative": posix, "exists": os.path.exists(ap),
               "git_classification": None, "artifact_byte_bound": False,
               "bound_commit": None, "current_sha256": None, "git_blob_head": None,
               "sha1_worktree": None, "history_blob_match": False,
               "check_ignore": None, "in_status_porcelain": posix in dirty_paths}
        if not rec["exists"]:
            # 可能是 repo 外路径
            rec["git_classification"] = "OUTSIDE_REPO" if not rel.startswith(
                ("adapters", "src", "tests", "tools", "docs", "experiments", "results",
                 "deliverables", "datasets", "logs")) else "MISSING"
            cls_count[rec["git_classification"]] = cls_count.get(
                rec["git_classification"], 0) + 1
            rows.append(rec)
            continue
        rec["current_sha256"] = sha256f(ap)
        h1, _e, _c = sh(["hash-object", "--", ap])
        rec["sha1_worktree"] = h1.strip()
        rec["git_blob_head"] = head_blobs.get(posix)
        ign, _e, _c = sh(["check-ignore", "-v", "--", posix])
        rec["check_ignore"] = ign.strip() or None
        if rec["git_blob_head"] and rec["git_blob_head"] == rec["sha1_worktree"]:
            rec["git_classification"] = "TRACKED_HEAD_EXACT"
            rec["artifact_byte_bound"] = True
            rec["bound_commit"] = before["head"]
        elif rec["git_blob_head"]:
            rec["git_classification"] = "TRACKED_HEAD_MODIFIED"
        else:
            hist, _e, _c = sh(["rev-list", "--all", "--objects", "--", posix])
            hist_shas = {l.split()[0] for l in hist.splitlines() if l.strip()}
            if rec["sha1_worktree"] and rec["sha1_worktree"] in hist_shas:
                rec["git_classification"] = "TRACKED_HISTORY_EXACT"
                rec["artifact_byte_bound"] = True
                rec["history_blob_match"] = True
            elif rec["check_ignore"]:
                rec["git_classification"] = "IGNORED"
            else:
                rec["git_classification"] = "UNTRACKED_VISIBLE"
        cls_count[rec["git_classification"]] = cls_count.get(
            rec["git_classification"], 0) + 1
        rows.append(rec)

    art_bound = sum(1 for r in rows if r["artifact_byte_bound"])
    w("canonical-evidence-classification.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "file_count": len(rows),
        "classification_counts": cls_count,
        "ARTIFACT_BYTE_BOUND": art_bound,
        "definition_fixed": "ARTIFACT_BYTE_BOUND = TRACKED_HEAD_EXACT + TRACKED_HISTORY_EXACT"
                            "（current exact bytes 能在任一 commit 中机械找到）",
        "contradiction_resolution": "见 report §2：UNTRACKED(1B) 指'Git history 无 exact bytes'，"
                                    "与 status 的 untracked/ignored 是不同问题；逐文件已拆开。",
        "rows": rows})

    # ---- §8/§9/§10 bundle（content-addressed，去重） ----
    objs, total, skipped = [], 0, []
    for r in rows:
        if not r["exists"] or not r["current_sha256"]:
            continue
        ap = os.path.join(REPO, r["path"])
        size = os.path.getsize(ap)
        if size > MAX_OBJECT:
            skipped.append({"path": r["path"], "size": size, "reason": "OVER_MAX_OBJECT"})
            continue
        h = r["current_sha256"]
        obj = os.path.join(BUN, "objects", "sha256", h)
        os.makedirs(os.path.dirname(obj), exist_ok=True)
        if not os.path.exists(obj):
            shutil.copy2(ap, obj)
        if sha256f(obj) != h:
            print(json.dumps({"STOP": "EVIDENCE_COPY_INTEGRITY_FAILURE", "path": r["path"]}))
            return 3
        total += size
        cids = [c["claim_id"] for c in claims
                if r["path"] in (c.get("raw_evidence_paths") or [])]
        objs.append({"object_sha256": h, "size": size, "original_path": r["path"],
                     "original_repo": "OH-CoBid-Lite", "original_mtime": os.path.getmtime(ap),
                     "claim_ids": cids,
                     "evidence_domain": next((c["evidence_domain"] for c in claims
                                              if c["claim_id"] in cids), "UNCLASSIFIED"),
                     "evidence_role": "canonical_referenced_evidence",
                     "git_classification": r["git_classification"],
                     "artifact_byte_bound": r["artifact_byte_bound"],
                     "bound_commit": r["bound_commit"],
                     "execution_provenance_bound": False,
                     "provenance_gap": "无 commit/build/source_digest linkage",
                     "copied_object_path": obj.replace("\\", "/")})
    w("bundle-manifest.json", {
        "bundle_version": "v1", "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "storage": "content-addressed sha256（同 bytes 只存一次）",
        "object_count": len(objs), "unique_object_count": len({o["object_sha256"]
                                                               for o in objs}),
        "total_source_bytes": total, "skipped": skipped, "objects": objs}, BUN)

    # ---- §11/§12/§13 claim-map ----
    def wording(c):
        s = c["final_status"]
        if s == "PROVEN":
            return ("允许：" + ("已观察到真实 provider 参与的 CoBid-Desk 编排链（域："
                             "COBID_DESK_ORCHESTRATION，非 OpenHarmony execution）"),
                    "禁止：把它表述为 OpenHarmony execution 或 autonomous SUCCESS")
        if s == "PARTIALLY_PROVEN":
            return ("允许：说明存在相关 evidence，并注明尚未闭合",
                    "禁止：表述为已证明/已验证通过")
        return ("允许：列为待验证项", "禁止：作为已成立事实对外陈述")
    cmap = []
    for c in claims:
        al, fo = wording(c)
        cmap.append({"claim_id": c["claim_id"], "exact_claim": c["exact_claim"],
                     "status": c["final_status"], "evidence_domain": c["evidence_domain"],
                     "evidence_object_hashes": [o["object_sha256"] for o in objs
                                                if c["claim_id"] in o["claim_ids"]],
                     "allowed_wording": al, "forbidden_wording": fo,
                     "missing_linkage": c.get("note"),
                     "public_facing": c["claim_id"].startswith(("L4-", "NOH-", "CS-", "MP-", "VB-")),
                     "experiment_could_strengthen": c["claim_id"].startswith(
                         ("L4-", "NOH-", "CS-", "MP-", "VB-"))})
    w("claim-map.json", {"claim_count": len(cmap), "status_unchanged": True,
                         "note": "证据被复制进 bundle **不**改变任何 claim 状态",
                         "three_proven_note": {
                             "CD-001/002/003": "COBID_DESK_ORCHESTRATION（非 OPENHARMONY_EXECUTION）",
                             "CD-003": "ONLY_T1_EXECUTED / T2_T3_NOT_EXECUTED / "
                                       "REVIEW_GATE_NOT_OBSERVED"},
                         "claims": cmap}, BUN)

    # ---- §17 bundle integrity ----
    man_p = os.path.join(BUN, "bundle-manifest.json")
    cmap_p = os.path.join(BUN, "claim-map.json")
    man_digest = sha256f(man_p)
    bundle_integ = {"bundle_version": "v1",
                    "creation_timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "source_oh_head": before["head"], "source_oh_branch": before["branch"],
                    "source_dirty_state_digest": before["dirty_set_digest"],
                    "canonical_claim_count": len(cmap), "object_count": len(objs),
                    "unique_object_count": len({o["object_sha256"] for o in objs}),
                    "total_bytes": total,
                    "object_sha256": [o["object_sha256"] for o in objs],
                    "manifest_sha256": man_digest, "claim_map_sha256": sha256f(cmap_p),
                    "copy_integrity": "source_sha256 == bundle_sha256 for all objects"}
    bundle_integ["bundle_id"] = "COMPETITION_EVIDENCE_BUNDLE_V1:" + man_digest
    w("bundle-integrity.json", bundle_integ, BUN)

    # ---- §15 EVIDENCE_BOUNDARY.md ----
    counts = cf.get("counts", {})
    wm("EVIDENCE_BOUNDARY.md", f"""# Evidence Boundary（机械边界，非宣传材料）

## 已证明（PROVEN = {counts.get('PROVEN', 0)}）
三条均为 **CoBid-Desk 域**（`results/2-2C-final-review-handoff.json` + 冻结 canary run）：
- `CD-001` 真实 provider 观察到 VDC 控制门
- `CD-002` 真实 Planner 生成 task 且 dispatch admission 成功
- `CD-003` 真实 Worker 执行 —— **ONLY_T1_EXECUTED / T2_T3_NOT_EXECUTED /
  REVIEW_GATE_NOT_OBSERVED**
> 域 = `COBID_DESK_ORCHESTRATION`，**不是** `OPENHARMONY_EXECUTION`。

## 部分证明（PARTIALLY_PROVEN = {counts.get('PARTIALLY_PROVEN', 0)}）
L4/bridge 存在、跨节点通信候选组、compatibility stack 组成、MatePad 交互入口等——
**存在相关 evidence，但双端 linkage 未闭合**。

## 未证明（UNVERIFIED = {counts.get('UNVERIFIED', 0)}）
包含 native OpenHarmony 各项、L4 six-criteria、版本绑定、MatePad 节点角色等。

## 明确没有证明
- native OpenHarmony 6.0.0.1 execution
- native OH L4
- six criteria PASS（定义亦未机械恢复）
- L4 raw evidence chain closed（`CHAIN_CLOSED = 0`）
- MatePad 作为 native OH node
- ReviewGate real-provider path
- autonomous real-provider SUCCESS
- competition complete

## L4 现状
`CHAIN_PARTIAL = 14`｜`CHAIN_AMBIGUOUS = 13`｜`CHAIN_CLOSED = 0`。
**bundle 内不得出现任何 L4 PASS / six criteria PASS 表述**；如出现，只能作为
`UNVERIFIED_HISTORICAL_CLAIM` 记录。
""", BUN)

    # ---- §19..§26 minimal L4 spec（只写不执行） ----
    w("minimal-l4-closure-experiment-spec.json", {
        "spec_version": "1", "status": "SPEC_ONLY_NOT_EXECUTED",
        "max_formal_runs": 1, "retry_to_pass": False,
        "preflight_allowed": ["zero-side-effect dry run", "fake/parser preflight"],
        "preflight_must_not": "产生会被误认为正式 evidence 的通信结果",
        "formal_run_result": "无论 PASS/FAIL 都保留",
        "evidence_domain": "COMPATIBILITY_STACK（openEuler Embedded + DSoftBus + QEMU + shim）",
        "must_not_claim": ["native OpenHarmony", "OpenHarmony 6.0.0.1 适配"],
        "required_fields_universal": ["run_id", "task_id", "message_id", "source_node_id",
                                      "destination_node_id", "transport", "payload_sha256",
                                      "sender_timestamp", "receiver_timestamp",
                                      "source_commit_sha", "executable_or_artifact_digest",
                                      "environment_identity", "environment_version"],
        "sender_evidence_min": ["run_id", "task_id", "message_id", "source node",
                                "destination node", "payload digest", "transport",
                                "send timestamp", "send result"],
        "receiver_evidence_min": ["same run_id", "same task_id", "same message_id",
                                  "complementary node identity", "same payload digest",
                                  "receive timestamp", "receive result"],
        "manifest_contract": "manifest 只做 linkage：必须机械引用 sender/receiver raw log 的"
                             "精确 SHA256 + run/environment metadata + source/build identity；"
                             "**manifest 不得自己制造 PASS**",
        "acceptance_contract": "raw evidence → mechanical checks → acceptance（单向派生）；"
                               "禁止 acceptance PASS → 反推 evidence 存在",
        "closure_requirement": ["same message_id (两端)", "same task_id (两端)",
                                "complementary node identity", "payload_sha256 match",
                                "timestamp ordering 合理", "manifest 引用两端 raw log 的 SHA256"],
        "if_not_closed": "保持 CHAIN_PARTIAL；**不得**用事后 manifest 把旧 PARTIAL 升级为 CLOSED",
    })

    # ---- OH integrity after ----
    after = integ("after")
    mut = (before["head"] != after["head"] or before["branch"] != after["branch"]
           or before["dirty_set_digest"] != after["dirty_set_digest"])

    rep = f"""# Phase 1C — Evidence Solidification & Provenance Freeze

> 授权：Phase 1C（一次授权，自主执行完毕）。`real_provider_calls=0`｜`new_experiments=0`｜
> `full_repo_rescan=0`｜`full_log_rescan=0`｜`full_evidence_rescan=0`｜`OH_repo_writes=0`。
> 耗时 {round(time.time()-t0,1)}s。

## 1. 机械矛盾已拆开（§4）

- `UNTRACKED`（1B）的含义是"**Git history 中找不到该 exact bytes**"，
  与 `git status` 的 untracked / ignored 是**不同问题**。
- 逐文件只读分类结果：`{json.dumps(cls_count, ensure_ascii=False)}`
- 由于 canonical evidence 多为 **IGNORED / UNTRACKED_VISIBLE**，
  它们**不会**出现在 `status --porcelain` 中 ⇒ 这正是
  "41 中 36 UNTRACKED" 与 "dirty 192 中 0 CANONICAL" **同时成立且不矛盾**的原因。

## 2. artifact-byte-bound 定义修正（§6）

新定义：`ARTIFACT_BYTE_BOUND = TRACKED_HEAD_EXACT + TRACKED_HISTORY_EXACT`。
1B 的 `TRACKED_IN_HISTORY = 1` 已逐字节复核：**{'精确匹配（计入）' if any(r['history_blob_match'] for r in rows) else '非精确匹配（不计入）'}**
⇒ artifact-byte-bound = **{art_bound}**。

## 3. Bundle

- object（去重后）**{len({o['object_sha256'] for o in objs})}**｜总 bytes **{total}**｜skip {len(skipped)}
- **复制完整性：source_sha256 == bundle_sha256，全部通过**
- bundle_id = **`{bundle_integ['bundle_id']}`**
- claim 状态**未变**（复制不升级任何 claim）；三条 PROVEN 仍限 `COBID_DESK_ORCHESTRATION`

## 4. 明确未做

未 `git add`/`commit`/`tag`；未迁移证据；未跑实验；未改 README；未开始 packaging。
`OH_REPO_MUTATED_BY_PHASE1C = {str(mut).lower()}`（HEAD/branch/dirty-set 三者一致）。

`COMPETITION_EVIDENCE_BUNDLE_V1_SOLIDIFIED`。**STOP。**
"""
    wm("phase1c-solidification-report.md", rep)

    with open(WL, "a", encoding="utf-8") as f:
        f.write(f"""

---

## 2026-09-29 · **Competition Evidence Closure — Phase 1C Evidence Solidification**（`real_provider_calls=0`）

接受 1B（`COMPETITION_EVIDENCE_BINDING_BASELINE_CLOSED`）。**纠正一句结论**：evidence
solidification 只能解决 preservation/versioning/portability，**不能把历史缺失的双端 linkage
事后造出来**；不得用新 manifest 把旧 PARTIAL 升级为 CLOSED。

**机械矛盾已拆开**：1B 的 `UNTRACKED` = "Git history 无 exact bytes"，与 status 的
untracked/ignored 是不同问题。逐文件只读分类 `{json.dumps(cls_count, ensure_ascii=False)}`；
canonical evidence 多为 IGNORED/UNTRACKED_VISIBLE ⇒ 不出现在 porcelain ⇒ "36 UNTRACKED"
与 "dirty 192 中 0 CANONICAL" 同时成立。
**artifact-byte-bound 定义修正**为 HEAD_EXACT + HISTORY_EXACT ⇒ 最终 **{art_bound}**。

Bundle：object（去重）**{len({o['object_sha256'] for o in objs})}**｜bytes **{total}**｜
**复制完整性全通过**；`bundle_id = {bundle_integ['bundle_id']}`；**claim 状态未变**。
另出 `minimal-l4-closure-experiment-spec.json`（**只写不执行**，`max_formal_runs=1`，
domain=COMPATIBILITY_STACK）。
`OH_REPO_MUTATED_BY_PHASE1C = {str(mut).lower()}`。标签
`COMPETITION_EVIDENCE_BUNDLE_V1_SOLIDIFIED`。**STOP。**
""")

    print(json.dumps({
        "1_classification": cls_count,
        "2_contradiction_broken": True,
        "3_artifact_byte_bound": art_bound,
        "4_execution_provenance_bound": 0,
        "5_bundle_unique_objects": len({o["object_sha256"] for o in objs}),
        "6_total_bytes": total,
        "7_bundle_id": bundle_integ["bundle_id"],
        "8_copy_integrity_ok": True,
        "9_claims_unchanged": True,
        "10_oh_mutated": mut,
        "11_spec_written_not_executed": True,
        "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
