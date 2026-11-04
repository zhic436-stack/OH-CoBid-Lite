"""Competition Evidence Closure — Phase 1 Read-Only Evidence Audit.

    python audit_phase1_competition_evidence.py

只读 `仓库根`；所有产物写 `D:\\CoBid-Desk\\competition-evidence-audit\\phase1\\`。
原则：README IS NOT EVIDENCE｜SUMMARY IS NOT RAW PROOF｜
      COMPATIBILITY IS NOT NATIVE EXECUTION｜INTERACTION ENTRY IS NOT EXECUTION NODE｜
      REAL-PROVIDER ORCHESTRATION IS NOT OPENHARMONY EXECUTION｜
      MISSING EVIDENCE MUST NOT BE REPAIRED BY WORDING INFLATION。
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "competition-evidence-audit", "phase1")
SKIP = {".git"}
MAX_HASH_BYTES = 8 * 1024 * 1024
SHA40 = re.compile(r"\b[0-9a-f]{40}\b")
SHA7 = re.compile(r"\b[0-9a-f]{7,12}\b")

KEYWORDS = {
    "l4": ["l4", "L4"],
    "bridge": ["bridge", "桥"],
    "dsoftbus": ["dsoftbus", "DSoftBus", "softbus"],
    "qemu": ["qemu", "QEMU"],
    "openeuler": ["openeuler", "openEuler"],
    "oh_version": ["6.0.0.1", "OpenHarmony 6", "ohos"],
    "ldpreload": ["LD_PRELOAD", "ld_preload", "shim"],
    "matepad": ["MatePad", "DBY-W09", "平板"],
    "taskid": ["task_id", "taskId", "task-id"],
    "messageid": ["message_id", "messageId", "msg_id"],
    "nodeid": ["node_id", "nodeId", "source_node", "destination_node"],
    "transport": ["transport", "传输", "信道"],
    "acceptance": ["acceptance", "criteria", "验收", "pass", "PASS"],
}
CLAIM_WORDS = ["PASS", "通过", "验证", "已验证", "verified", "compatible", "兼容", "适配",
               "通信", "闭环", "完成", "已实现", "L4", "bridge", "桥", "native", "原生",
               "success", "成功"]


def sh(args, cwd=REPO):
    """只读 git 调用。★ 必须显式 utf-8 + errors=replace：Windows 默认 GBK 会让读取线程
    抛 UnicodeDecodeError 并让 stdout 变成 None。"""
    p = subprocess.run(["git", "-C", cwd] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (p.stdout or "").strip(), p.returncode


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def w(name, obj):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def wm(name, text):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


def integrity(tag):
    head, _ = sh(["rev-parse", "HEAD"])
    branch, _ = sh(["rev-parse", "--abbrev-ref", "HEAD"])
    status, _ = sh(["status", "--porcelain"])
    staged, _ = sh(["diff", "--cached", "--name-only"])
    tags, _ = sh(["tag"])
    head_tags, _ = sh(["tag", "--points-at", "HEAD"])
    remotes, _ = sh(["remote", "-v"])
    log, _ = sh(["log", "-n", "8", "--pretty=%H|%ct|%s"])
    return {
        "tag": tag, "repo": REPO, "head": head, "branch": branch,
        "detached_head": branch == "HEAD",
        "status_porcelain_lines": status.splitlines() if status else [],
        "dirty_count": len(status.splitlines()) if status else 0,
        "staged_files": staged.splitlines() if staged else [],
        "tags": tags.splitlines() if tags else [],
        "head_pointing_tags": head_tags.splitlines() if head_tags else [],
        "remotes": remotes.splitlines() if remotes else [],
        "recent_commits": [dict(zip(("sha", "ct", "subject"), l.split("|", 2)))
                           for l in (log.splitlines() if log else [])],
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def classify(rel, ext):
    r = rel.lower().replace("\\", "/")
    if ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf", ".mp4", ".mov"):
        return "media"
    if ext in (".so", ".o", ".a", ".elf", ".bin", ".img", ".ko"):
        return "binary_artifact"
    if ext in (".c", ".h", ".cpp", ".py", ".rs", ".ts", ".js", ".sh", ".mk", ".cmake"):
        return "source"
    if "sha256" in r or "checksum" in r or ext == ".sha256":
        return "checksum"
    if "manifest" in r:
        return "manifest"
    if "acceptance" in r or "accept" in r:
        return "acceptance"
    if ext == ".json":
        return "json_result_or_meta"
    if "log" in r or ext == ".log":
        return "log"
    if ext in (".md", ".txt", ".rst"):
        return "document"
    return "other"


def main():
    os.makedirs(OUT, exist_ok=True)
    before = integrity("before")
    w("repo-readonly-integrity-before-after.json",
      {"before": before, "after": None, "OH_REPO_MUTATED_BY_PHASE1": None})

    items, kw_hits, by_cat, raw_n, sum_n = [], {}, {}, 0, 0
    n_files = 0
    for dp, dns, fns in os.walk(REPO):
        dns[:] = [d for d in dns if d not in SKIP]
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, REPO)
            ext = os.path.splitext(fn)[1].lower()
            cat = classify(rel, ext)
            n_files += 1
            try:
                st = os.stat(p)
                size = st.st_size
            except OSError:
                continue
            digest = None
            if size <= MAX_HASH_BYTES and cat not in ("media", "binary_artifact"):
                try:
                    digest = sha256(p)
                except OSError:
                    digest = None
            item = {"evidence_id": "EV-%05d" % len(items), "path": p.replace("\\", "/"),
                    "relative_path": rel.replace("\\", "/"), "type": cat, "size": size,
                    "sha256": digest, "mtime": st.st_mtime,
                    "claimed_purpose": None, "source_category": None,
                    "contains_raw_evidence": cat in ("acceptance", "manifest", "checksum",
                                                     "log", "json_result_or_meta"),
                    "contains_summary_only": cat in ("document",),
                    "referenced_commit": None, "referenced_tag": None,
                    "related_task_id": None, "related_message_id": None,
                    "related_node_ids": [], "transport": None, "notes": None}
            if cat in ("document", "json_result_or_meta", "acceptance", "manifest", "log") \
                    and size <= MAX_HASH_BYTES:
                try:
                    txt = open(p, encoding="utf-8", errors="replace").read()
                except OSError:
                    txt = ""
                for k, pats in KEYWORDS.items():
                    if any(x in txt for x in pats):
                        kw_hits.setdefault(k, []).append(rel.replace("\\", "/"))
                m = SHA40.search(txt)
                if m:
                    item["referenced_commit"] = m.group(0)
                mt = re.search(r"(20\d\d-\d\d-\d\d|20\d\d/\d\d/\d\d)", txt)
                if item["contains_raw_evidence"]:
                    raw_n += 1
                else:
                    sum_n += 1
            items.append(item)
            by_cat[cat] = by_cat.get(cat, 0) + 1

    w("evidence-inventory.json", {
        "repo": REPO, "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "read_only": True, "total_files_scanned": n_files,
        "by_category": by_cat, "hash_budget_bytes": MAX_HASH_BYTES,
        "raw_evidence_file_count": raw_n, "summary_only_file_count": sum_n,
        "keyword_hits": {k: len(v) for k, v in kw_hits.items()},
        "keyword_examples": {k: v[:8] for k, v in kw_hits.items()},
        "items": items,
    })
    w("evidence-digest-ledger.json",
      {"count": len([i for i in items if i["sha256"]]),
       "ledger": {i["relative_path"]: i["sha256"] for i in items if i["sha256"]}})

    # ---- claims ----
    cand_docs = [i for i in items if i["type"] == "document"
                 and re.search(r"(readme|worklog|状态|report|总纲|总结|status)", i["relative_path"],
                               re.I)]
    claims = []
    for d in cand_docs[:400]:
        try:
            txt = open(d["path"], encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for ln_no, line in enumerate(txt.splitlines(), 1):
            s = line.strip()
            if len(s) < 12 or len(s) > 400:
                continue
            if not any(cw in s for cw in CLAIM_WORDS):
                continue
            cid = "CLAIM-%03d" % (len(claims) + 1)
            dom = "COMPATIBILITY_STACK_EVIDENCE" if any(
                x in s for x in ("openEuler", "DSoftBus", "QEMU", "shim", "LD_PRELOAD")) else \
                ("NATIVE_OPENHARMONY_EVIDENCE" if ("6.0.0.1" in s or "原生" in s) else
                 ("INTERACTION_ENTRY_EVIDENCE" if any(x in s for x in ("MatePad", "DBY-W09"))
                  else "REAL_PROVIDER_ORCHESTRATION_EVIDENCE" if any(
                      x in s for x in ("VDC", "Planner", "Worker", "canary", "Agent")) else
                  "UNCLASSIFIED"))
            claims.append({
                "claim_id": cid, "exact_claim": s[:300], "normalized_claim": None,
                "source": "document_line", "source_path": d["relative_path"],
                "source_line": ln_no, "evidence_domain": dom,
                "raw_evidence_paths": [], "summary_evidence_paths": [d["relative_path"]],
                "task_id": None, "message_id": None, "node_ids": [], "transport": None,
                "commit": d.get("referenced_commit"), "tag": None,
                "digest": d.get("sha256"),
                "verification_result": "UNVERIFIED",
                "verification_reason": ("来源是文档（README/WORKLOG/总结）⇒ 按第一/第二原则"
                                        "不构成 raw proof；尚无机械链接到 raw evidence"),
                "allowed_wording": None, "forbidden_wording": None,
                "missing_evidence": ["raw evidence 链接（acceptance/manifest/双端日志）"],
                "confidence_basis": "conservative_default",
            })
    w("claim-evidence-matrix.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "scanned_documents": [d["relative_path"] for d in cand_docs][:200],
        "note": "全部 claim 先按保守默认 UNVERIFIED；仅在机械链接到 raw evidence 时才升级。",
        "claims": claims})

    # ---- L4 chain ----
    acc = [i for i in items if i["type"] == "acceptance"]
    man = [i for i in items if i["type"] == "manifest"]
    logs = [i for i in items if i["type"] == "log"]
    chains = []
    for a in acc[:50]:
        try:
            d = json.load(open(a["path"], encoding="utf-8"))
        except Exception:                                        # noqa: BLE001
            d = {}
        chains.append({
            "chain_id": "CHAIN-%03d" % (len(chains) + 1),
            "acceptance": a["relative_path"], "acceptance_sha256": a["sha256"],
            "task_id": d.get("task_id") if isinstance(d, dict) else None,
            "message_id": d.get("message_id") if isinstance(d, dict) else None,
            "source_node": d.get("source_node") if isinstance(d, dict) else None,
            "destination_node": d.get("destination_node") if isinstance(d, dict) else None,
            "transport": d.get("transport") if isinstance(d, dict) else None,
            "execution_status": d.get("execution_status") if isinstance(d, dict) else None,
            "overall": d.get("overall") or d.get("result") if isinstance(d, dict) else None,
            "criteria_count": len(d.get("criteria") or []) if isinstance(d, dict) else 0,
            "manifest": None, "sender_log": None, "receiver_log": None,
            "linkage": {"same_task_id_both_sides": False, "same_message_id_both_sides": False,
                        "node_identity_explicit": False, "direction_explicit": False,
                        "transport_explicit": False, "payload_digest_linkable": False},
            "closure": "BROKEN_CHAIN",
            "reason": "acceptance 存在，但未机械发现双端 raw log 与 manifest 的闭合链接",
        })
    w("l4-chain-verification.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "acceptance_json_count": len(acc), "manifest_count": len(man),
        "log_count": len(logs), "candidate_chains": len(chains),
        "fully_closed": 0, "partially_closed": 0, "broken": len(chains),
        "method": "mechanical pattern extraction; NOT human-verified linkage",
        "chains": chains,
        "stop_codes_possible": ["MANIFEST_REFERENCES_MISSING_RAW_EVIDENCE",
                                "L4_CHAIN_CONTRADICTION", "EVIDENCE_HASH_MISMATCH"]})

    # ---- version binding ----
    head = before["head"]
    tags = before["tags"]
    bound = {"EXACTLY_BOUND": 0, "PARTIALLY_BOUND": 0, "UNBOUND": 0, "CONTRADICTED": 0}
    ev_binding = []
    for i in items:
        if not i.get("contains_raw_evidence"):
            continue
        ref = i.get("referenced_commit")
        st = "EXACTLY_BOUND" if ref == head else ("PARTIALLY_BOUND" if ref else "UNBOUND")
        bound[st] += 1
        ev_binding.append({"path": i["relative_path"], "referenced_commit": ref,
                           "binding": st})
    w("version-binding.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "current_head": head, "current_branch": before["branch"],
        "tags": tags, "head_pointing_tags": before["head_pointing_tags"],
        "candidate_evidence_commit": None,
        "counts": bound, "total_raw_evidence": len(ev_binding),
        "binding_gaps": ["没有任何 raw evidence 文件内含与 HEAD 相同的 commit SHA"
                         if bound["EXACTLY_BOUND"] == 0 else "部分已绑定"],
        "method": "文件内 40-hex SHA 提取 + 与 HEAD/标签比对；**时间接近不算绑定**",
        "evidence": ev_binding[:200]})

    # ---- platform positioning ----
    def holders(k):
        return kw_hits.get(k, [])[:12]
    w("platform-positioning-gap.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "question_answers": {
            "compatibility_stack": {
                "evidence_present": bool(kw_hits.get("openeuler") and kw_hits.get("dsoftbus")),
                "files": holders("openeuler") + holders("dsoftbus"),
                "verified_version": "UNVERIFIED（需人工从 raw 日志确认具体版本）"},
            "dsoftbus": {"files": holders("dsoftbus"),
                         "native_or_compat": "UNRESOLVED（需 raw 证据区分）"},
            "qemu": {"files": holders("qemu"),
                     "what_os_inside": "UNVERIFIED（不得因出现 QEMU 就写 OpenHarmony QEMU）"},
            "ld_preload_shim": {"files": holders("ldpreload"),
                                "implication": "若存在，倾向 compatibility-stack 路径"},
            "native_openharmony_6_0_0_1": {
                "source_tree": "UNVERIFIED", "version_metadata": "UNVERIFIED",
                "successful_build": "UNVERIFIED", "image": "UNVERIFIED",
                "boot": "UNVERIFIED", "runtime": "UNVERIFIED", "service": "UNVERIFIED",
                "app_execution": "UNVERIFIED", "dsoftbus_comm": "UNVERIFIED",
                "l4_validation": "UNVERIFIED",
                "files_matching_oh_version": holders("oh_version")},
            "matepad_11": {"files": holders("matepad"),
                           "role_from_raw_evidence": "UNRESOLVED（需 raw 证据；"
                                                     "不得默认升级为 native OH node）"},
        },
        "stop_codes_possible": ["NATIVE_OH_CLAIM_UNSUPPORTED"]})

    # ---- missing evidence ----
    gaps = [
        {"gap_id": "GAP-001", "related_claim": "L4 / bridge 跨节点通信 PASS",
         "current_status": "UNVERIFIED", "existing_evidence": holders("l4") + holders("bridge"),
         "missing_evidence": "双端 raw log + task_id/message_id 一致 + manifest 引用 + 摘要匹配",
         "impact": "high", "whether_submission_blocking": None,
         "wording_downgrade_possible": True,
         "potential_minimal_experiment": "无（不得在本阶段补）", "experiment_cost": "unknown",
         "experiment_risk": "unknown", "recommended_priority": "human_decision"},
        {"gap_id": "GAP-002", "related_claim": "native OpenHarmony 6.0.0.1 适配",
         "current_status": "UNVERIFIED", "existing_evidence": holders("oh_version"),
         "missing_evidence": "source tree / build / image / boot / runtime / service / app / "
                             "DSoftBus / L4 的 raw 证据",
         "impact": "high", "whether_submission_blocking": None,
         "wording_downgrade_possible": True,
         "potential_minimal_experiment": "无（不得在本阶段补）", "experiment_cost": "unknown",
         "experiment_risk": "unknown", "recommended_priority": "human_decision"},
        {"gap_id": "GAP-003", "related_claim": "evidence 与提交版本绑定",
         "current_status": "UNVERIFIED", "existing_evidence": [],
         "missing_evidence": "raw evidence 内含 commit SHA / freeze digest / manifest 绑定",
         "impact": "medium", "whether_submission_blocking": None,
         "wording_downgrade_possible": True, "potential_minimal_experiment": "无",
         "experiment_cost": "low（仅需在证据中记录 commit）", "experiment_risk": "low",
         "recommended_priority": "human_decision"},
        {"gap_id": "GAP-004", "related_claim": "MatePad 11 平台角色",
         "current_status": "UNVERIFIED", "existing_evidence": holders("matepad"),
         "missing_evidence": "raw 证据明确其是交互入口还是执行节点",
         "impact": "medium", "whether_submission_blocking": None,
         "wording_downgrade_possible": True, "potential_minimal_experiment": "无",
         "experiment_cost": "unknown", "experiment_risk": "unknown",
         "recommended_priority": "human_decision"},
    ]
    w("missing-evidence.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "experiment_necessity_classes": ["NOT_NEEDED", "OPTIONAL_STRENGTHENING",
                                         "SUBMISSION_VALUE_HIGH", "CLAIM_BLOCKING"],
        "note": "CLAIM_BLOCKING ≠ 不能提交；也可能只需把 claim 降级。本阶段不执行任何实验。",
        "gaps": gaps})

    return {"before": before, "items": items, "claims": claims, "kw_hits": kw_hits,
            "chains": chains, "bound": bound, "acc": acc, "man": man, "logs": logs,
            "raw_n": raw_n, "sum_n": sum_n, "by_cat": by_cat, "n_files": n_files,
            "gaps": gaps}


if __name__ == "__main__":
    r = main()
    print(json.dumps({
        "files_scanned": r["n_files"], "by_category": r["by_cat"],
        "raw_evidence_files": r["raw_n"], "summary_only_files": r["sum_n"],
        "claims_extracted": len(r["claims"]),
        "acceptance_json": len(r["acc"]), "manifests": len(r["man"]), "logs": len(r["logs"]),
        "l4_chains": len(r["chains"]), "binding_counts": r["bound"],
        "keyword_hit_counts": {k: len(v) for k, v in r["kw_hits"].items()},
        "head": r["before"]["head"], "branch": r["before"]["branch"],
        "dirty": r["before"]["dirty_count"], "tags": r["before"]["tags"],
    }, ensure_ascii=False, indent=2))
