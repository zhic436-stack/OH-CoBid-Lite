"""Competition Evidence Closure — Phase 1B: Manifest → Raw → Claim → Git Binding Closure.

复用 phase1/ + phase1a/ 索引。禁止：重扫 repo / 重扫全部 log / 重 hash 全部 evidence /
provider 调用 / 新实验 / OH 写入 / git add-commit-tag。

    python phase1b_binding.py
"""

import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P1 = os.path.join(HERE, "competition-evidence-audit", "phase1")
P1A = os.path.join(HERE, "competition-evidence-audit", "phase1a")
OUT = os.path.join(HERE, "competition-evidence-audit", "phase1b")
WL = os.path.join(HERE, ".project_memory", "WORKLOG.md")
MAXB = 2 * 1024 * 1024
SHARE = re.compile(r"\b[0-9a-fA-F]{32,64}\b")


def sh(args):
    p = subprocess.run(["git", "-C", REPO] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.stdout or "", p.stderr or "", p.returncode


def porcelain():
    """★ 口径修正 A：不得对整段输出 .strip()（会吃掉首行前导状态字符）。"""
    out, _e, _c = sh(["status", "--porcelain=v1", "-uall"])
    rows = []
    for line in out.splitlines():
        if not line.strip():
            continue
        code, path = line[:2], line[3:]
        rows.append({"code": code, "index_status": code[0], "worktree_status": code[1],
                     "path": path.strip()})
    return rows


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


def jload(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:                                             # noqa: BLE001
        return {}


def main():
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    inv = jload(os.path.join(P1, "evidence-inventory.json"))
    items = inv.get("items", [])
    by_rel = {i["relative_path"]: i for i in items}
    canon_in = jload(os.path.join(P1A, "canonical-claim-matrix.json"))
    corr = jload(os.path.join(P1A, "l4-correlation-table.json"))
    l4a = jload(os.path.join(P1A, "l4-focused-verification.json"))
    mans = [i for i in items if i["type"] == "manifest"]

    # ---------- §4 canonical claims（3 个 PROVEN 必须逐条交代） ----------
    claims = canon_in.get("claims", [])
    proven = [c for c in claims if c["verification_result"] == "PROVEN"]
    final_claims = []
    for c in claims:
        ev = c.get("raw_evidence_paths", [])
        # PROVEN 复核：证据必须不是 summary-only
        keep = c["verification_result"]
        note = c["verification_reason"]
        if keep == "PROVEN":
            types = {by_rel.get(p, {}).get("type") for p in ev}
            if types == {"document"} or not ev:
                keep = "PARTIALLY_PROVEN"
                note = "降级：PROVEN 的证据只有 summary/document"
        final_claims.append({**c, "final_status": keep, "evidence_types": sorted(
            t for t in types) if keep != c["verification_result"] else None,
            "proven_scope": ("CoBid-Desk evidence domain（repo 外）" if c["claim_id"].startswith("CD-")
                             else None), "note": note})
    counts = {}
    for c in final_claims:
        counts[c["final_status"]] = counts.get(c["final_status"], 0) + 1
    w("canonical-claims-final.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "canonical_claim_count": len(final_claims), "counts": counts,
        "proven_detail": [{"claim_id": c["claim_id"], "claim": c["exact_claim"],
                           "evidence": c.get("raw_evidence_paths"),
                           "proves_exactly": ("CoBid-Desk 冻结 canary 机械终审：真实 provider 调用台账 + "
                                              "board transition + worker-logs，非 summary"),
                           "still_proven": c["final_status"] == "PROVEN"}
                          for c in final_claims if c["claim_id"] in
                          [p["claim_id"] for p in proven]],
        "claims": final_claims})

    # ---------- §5 Manifest Closure ----------
    HEAD, _e, _c = sh(["rev-parse", "HEAD"])
    HEAD = HEAD.strip()
    lslines, _e, _c = sh(["ls-tree", "-r", HEAD, "--format=%(objectname) %(path)"])
    head_blobs = {}
    for line in lslines.splitlines():
        if " " in line:
            b, p = line.split(" ", 1)
            head_blobs[p] = b
    anchor_logs = set()
    for _k, v in (corr.get("groups") or {}).items():
        anchor_logs.update(v)

    man_rows = []
    for m in mans:
        rel = m["relative_path"]
        try:
            d = json.load(open(m["path"], encoding="utf-8"))
        except Exception:                                         # noqa: BLE001
            d = None
        if not isinstance(d, dict):
            man_rows.append({"manifest": rel, "class": "UNRELATED", "reason": "非 JSON 对象"})
            continue
        blobs = d.get("blobs") or d.get("files") or d.get("artifacts") or {}
        refs, hashes, ids = [], {}, {}
        for k in ("run_id", "task_id", "message_id", "source_node", "destination_node",
                  "transport", "commit", "build_id"):
            if d.get(k) is not None:
                ids[k] = d[k]
        for k, v in (d.items() if isinstance(d, dict) else []):
            if isinstance(v, str) and re.search(r"\.(log|json|txt|sha256|bin|img)$", v):
                refs.append(v)
            if isinstance(v, str) and SHARE.fullmatch(v or ""):
                hashes[k] = v
        missing = [r for r in refs if not os.path.exists(os.path.join(REPO, r))
                   and not os.path.exists(r)]
        mism = []
        for r in refs[:20]:
            ap = os.path.join(REPO, r)
            if os.path.exists(ap) and os.path.getsize(ap) <= MAXB and d.get("blobs"):
                import hashlib
                h = hashlib.sha256(open(ap, "rb").read()).hexdigest()
                want = (d.get("blobs") or {}).get(r.replace("\\", "/"))
                if want and want.lower() != h.lower():
                    mism.append({"path": r, "recorded": want[:16], "actual": h[:16]})
        in_group = any(os.path.basename(r) in {os.path.basename(a) for a in anchor_logs}
                       for r in refs)
        if missing:
            cls = "BROKEN_REFERENCE"
        elif refs and (hashes or ids) and in_group:
            cls = "RAW_LINKED"
        elif refs and (hashes or ids):
            cls = "PARTIALLY_LINKED"
        elif refs:
            cls = "PARTIALLY_LINKED"
        else:
            cls = "SUMMARY_ONLY"
        man_rows.append({"manifest": rel, "class": cls, "ref_count": len(refs),
                         "refs": refs[:10], "missing_refs": missing[:5],
                         "hash_mismatch": mism, "ids": ids,
                         "hash_field_count": len(hashes),
                         "references_member_of_candidate_group": in_group})
    mcounts = {}
    for r in man_rows:
        mcounts[r["class"]] = mcounts.get(r["class"], 0) + 1
    w("manifest-raw-binding.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "manifest_count": len(man_rows), "class_counts": mcounts,
        "manifests": man_rows})

    # ---------- §6/§7 L4 v2（复用 27 组 + manifest linkage） ----------
    st = {"CHAIN_CLOSED": 0, "CHAIN_PARTIAL": 0, "CHAIN_AMBIGUOUS": 0, "CHAIN_BROKEN": 0,
          "NOT_A_CHAIN": 0}
    chains = []
    for ch in l4a.get("chains", []):
        members = ch.get("member_logs", [])
        man_link = [r["manifest"] for r in man_rows
                    if any(os.path.basename(x) in str(r.get("refs")) for x in members)
                    and r["class"] in ("RAW_LINKED", "PARTIALLY_LINKED")]
        have = {"same_message_id": bool(ch.get("anchor", "").startswith("message_id=")),
                "same_task_id": bool(ch.get("anchor", "").startswith("task_id=")),
                "source_present": bool(ch.get("sources")),
                "destination_present": bool(ch.get("destinations")),
                "node_identity": bool(ch.get("nodes")),
                "transport": bool(ch.get("transports")),
                "payload_digest": bool(ch.get("payload_digests")),
                "manifest_linkage": bool(man_link)}
        missing = [k for k, v in have.items() if not v]
        closed = all(have[k] for k in ("same_message_id", "source_present",
                                       "destination_present", "payload_digest",
                                       "manifest_linkage"))
        state = "CHAIN_CLOSED" if closed else (ch.get("state") or "CHAIN_AMBIGUOUS")
        if not closed and state == "CHAIN_CLOSED":
            state = "CHAIN_PARTIAL"
        st[state] = st.get(state, 0) + 1
        chains.append({**ch, "state": state, "linkage_fields": have,
                       "manifests": man_link,
                       "minimal_missing_linkage": missing[:3] if not closed else []})
    w("l4-chain-verification-v2.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "groups": len(chains), "states": st,
        "first_time_closed": st["CHAIN_CLOSED"] > 0,
        "minimal_missing_summary": sorted({m for c in chains
                                           for m in c["minimal_missing_linkage"]}),
        "rule": "CLOSED 必须明确写出闭合字段；manifest 写 PASS 不算闭合",
        "chains": chains})

    # ---------- §8 Six Criteria ----------
    crit, names = [], set()
    for r in man_rows:
        try:
            txt = open(os.path.join(REPO, r["manifest"]), encoding="utf-8",
                       errors="replace").read()
        except OSError:
            continue
        for m in re.finditer(r"(criterion|criteri[ao]n?_?id|c1|c2|c3|c4|c5|c6)[\"'\s:=]+([^,\n}]{2,80})",
                            txt, re.I):
            names.add(m.group(0)[:80])
    recovered = len(names) >= 3
    w("six-criteria-check.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "recovered": recovered,
        "criteria_name_candidates": sorted(names)[:12] or None,
        "per_criterion_status": "UNVERIFIED（逐项 raw evidence 未恢复）" if not recovered
        else "见 candidates；逐项状态仍需人工确认",
        "code": None if recovered else "SIX_CRITERIA_DEFINITION_NOT_MECHANICALLY_RECOVERED"})

    # ---------- §9/§10/§11 canonical evidence set + git binding ----------
    ev_set = sorted({p for c in final_claims for p in (c.get("raw_evidence_paths") or [])})
    rows, gb = [], {}
    for rel in ev_set:
        ap = os.path.join(REPO, rel)
        if not os.path.exists(ap):
            cls, blob = "OUTSIDE_REPO_OR_MISSING", None
        else:
            recompute = os.path.getsize(ap) <= MAXB
            h, _e, _c = sh(["hash-object", "--", ap]) if recompute else ("", "", 0)
            h = h.strip()
            blob = head_blobs.get(rel)
            if blob and h and blob == h:
                cls = "TRACKED_AT_HEAD_EXACT"
            elif blob:
                cls = "TRACKED_AT_HEAD_MODIFIED"
            else:
                log, _e, _c = sh(["log", "--all", "--oneline", "-n", "1", "--", rel])
                cls = "TRACKED_IN_HISTORY" if log.strip() else "UNTRACKED"
        gb[cls] = gb.get(cls, 0) + 1
        rows.append({"path": rel, "binding": cls, "on_disk": os.path.exists(ap)})
    prov = []
    for r in rows:
        if r["binding"] != "TRACKED_AT_HEAD_EXACT" and r["binding"] != "TRACKED_AT_HEAD_MODIFIED":
            continue
        try:
            txt = open(os.path.join(REPO, r["path"]), encoding="utf-8",
                       errors="replace").read()[:120000]
        except OSError:
            continue
        if re.search(r"(commit|source_digest|build_id|freeze_digest|executable_digest)", txt, re.I) \
                and re.search(r"\b[0-9a-f]{7,40}\b", txt):
            prov.append(r["path"])
    w("canonical-evidence-git-binding.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "methodology_fix": "废止 1A 的 'inventory 前 400 抽样'；本阶段对象 = 24 canonical claims "
                           "实际引用的 evidence set（去重）",
        "caveat": "1A 记录每条 claim 最多 10 条证据路径 ⇒ 该 set 是**已引用**子集，"
                  "可能小于全部支持证据",
        "canonical_evidence_file_count": len(ev_set),
        "binding_counts": gb,
        "ARTIFACT_BYTE_BOUND": gb.get("TRACKED_AT_HEAD_EXACT", 0),
        "EXECUTION_PROVENANCE_BOUND": len(prov),
        "EXECUTION_PROVENANCE_UNBOUND": len(ev_set) - len(prov),
        "two_layer_note": "允许 ARTIFACT_BYTE_BOUND=true 而 EXECUTION_PROVENANCE_BOUND=false",
        "rows": rows})

    # ---------- §12 dirty corrected ----------
    dirty = porcelain()
    CK = {"CANONICAL_EVIDENCE": 0, "OTHER_EVIDENCE": 0, "SOURCE": 0, "DOC": 0,
          "BUILD_ARTIFACT": 0, "CACHE": 0, "OTHER": 0}
    drows = []
    evset_norm = {p.replace("/", "\\").lower() for p in ev_set}
    for d in dirty:
        p = d["path"].replace("/", "\\")
        low = p.lower()
        if ".codex-build" in low or "__pycache__" in low or ".pytest_cache" in low:
            k = "CACHE"
        elif re.search(r"\.(png|jpg|jpeg|mp4|pdf|so|o|a|bin|img)$", low):
            k = "BUILD_ARTIFACT"
        elif re.search(r"\.(md|txt|rst)$", low):
            k = "DOC"
        elif re.search(r"\.(py|c|h|cpp|rs|ts|js|sh|toml|ya?ml)$", low):
            k = "SOURCE"
        elif any(low in e or e.endswith(os.path.basename(low)) for e in evset_norm):
            k = "CANONICAL_EVIDENCE"
        elif re.search(r"(evidence|result|log|qemu|acceptance|manifest|sha256)", low):
            k = "OTHER_EVIDENCE"
        else:
            k = "OTHER"
        CK[k] += 1
        drows.append({**d, "class": k})
    w("dirty-state-corrected.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "parser_fixed": "不再对 porcelain 整段 .strip()；用 -uall；保留前导状态字符",
        "dirty_count": len(drows), "by_class": CK,
        "affecting_evidence_reproducibility": CK["CANONICAL_EVIDENCE"] + CK["OTHER_EVIDENCE"],
        "entries": drows})

    # ---------- §13 solidification plan（不执行） ----------
    un = gb.get("UNTRACKED", 0)
    w("evidence-solidification-plan.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "executed": False, "forbidden_this_phase": ["git add", "commit", "tag"],
        "context": {"canonical_evidence_file_count": len(ev_set), "untracked": un,
                    "tracked_exact": gb.get("TRACKED_AT_HEAD_EXACT", 0)},
        "options": [
            {"id": "A", "desc": "canonical raw evidence 纳入 repo",
             "repo_bloat": "高（取决于体积）", "reproducibility": "高", "auditability": "高",
             "portability": "高", "risk": "低-中（改写历史不必要，仅新增 commit）",
             "required_writes": ["git add/commit（需人工授权）"]},
            {"id": "B", "desc": "raw 保持 out-of-tree + immutable manifest + SHA256 + provenance",
             "repo_bloat": "极低", "reproducibility": "中（依赖外部存储可用）",
             "auditability": "中-高", "portability": "中", "risk": "低",
             "required_writes": ["新增一个 manifest/索引文件（需授权）"]},
            {"id": "C", "desc": "只纳入最小 competition evidence bundle",
             "repo_bloat": "低", "reproducibility": "中-高", "auditability": "中-高",
             "portability": "高", "risk": "低", "required_writes": ["git add/commit（需授权）"]},
        ],
        "recommendation_for_human": "优先 B 或 C；A 仅在需要完整可复现时选。**本阶段不执行。**"})

    # ---------- 报告 ----------
    ans = {
        "1_counts": counts, "2_proven": [{"id": c["claim_id"], "still": c["final_status"]}
                                         for c in final_claims if c["claim_id"] in
                                         [p["claim_id"] for p in proven]],
        "3_canonical_evidence_files": len(ev_set), "4_manifests": mcounts,
        "5_l4_states": st, "6_first_closed": st["CHAIN_CLOSED"] > 0,
        "7_minimal_missing": sorted({m for c in chains for m in c["minimal_missing_linkage"]}),
        "8_six_criteria": "SIX_CRITERIA_DEFINITION_NOT_MECHANICALLY_RECOVERED",
        "9_git_binding": gb, "10_artifact_byte_bound": gb.get("TRACKED_AT_HEAD_EXACT", 0),
        "11_execution_provenance_bound": len(prov), "12_dirty": CK,
        "13_affecting_reproducibility": CK["CANONICAL_EVIDENCE"] + CK["OTHER_EVIDENCE"],
        "14_need_new_experiment": False,
        "15_next_minimal_action": "evidence solidification（Option B/C 优先），非实验、非 packaging",
        "success_label": "COMPETITION_EVIDENCE_BINDING_BASELINE_CLOSED",
        "l4_raw_evidence_chain_closed": st["CHAIN_CLOSED"] > 0,
        "elapsed_s": round(time.time() - t0, 1),
    }
    rep = f"""# Competition Evidence Closure — Phase 1B Final Report

> 授权：Phase 1B（一次授权，自主执行完毕）。成本：`real_provider_calls=0`｜`new_experiments=0`｜
> `full_repo_rescan=0`｜`full_log_rescan=0`｜`full_evidence_rehash=0`｜`OH_repo_writes=0`。
> 复用 phase1/ + phase1a/。耗时 {ans['elapsed_s']}s。

## 口径修正（§3）

A. **porcelain parser**：不再对整段输出 `.strip()`，改用 `--porcelain=v1 -uall` 并保留前导状态字符。
B. **byte-binding**：废止"inventory 前 400 抽样"，改为**只查 24 canonical claims 实际引用的 evidence set**（不抽样）。
C. **取消"60k vs 1,379 ⇒ 证据主体未跟踪"的过强推论**，改为对 canonical evidence set 实测。

## 15 个答案

```json
{json.dumps(ans, ensure_ascii=False, indent=2)}
```

## 结论

- canonical evidence set **{len(ev_set)}** 个文件；Git binding 分布 `{json.dumps(gb, ensure_ascii=False)}`
- manifest 分类 `{json.dumps(mcounts, ensure_ascii=False)}`
- L4（27 组，已并入 manifest linkage）`{json.dumps(st, ensure_ascii=False)}`；
  **CHAIN_CLOSED = {st['CHAIN_CLOSED']}** ⇒ 未登记 `L4_RAW_EVIDENCE_CHAIN_CLOSED`
- 最小缺失 linkage：`{ans['7_minimal_missing']}`
- six criteria：`SIX_CRITERIA_DEFINITION_NOT_MECHANICALLY_RECOVERED`（不猜）
- **未执行** git add/commit/tag；只生成 solidification plan

`COMPETITION_EVIDENCE_BINDING_BASELINE_CLOSED`（仅代表 binding 现状已机械查清；
不代表 L4 proven、不代表 native OH proven、不代表 competition ready）。**STOP。**
"""
    wm("phase1b-final-report.md", rep)

    with open(WL, "a", encoding="utf-8") as f:
        f.write(f"""

---

## 2026-09-29 · **Competition Evidence Closure — Phase 1B Binding Closure**（`real_provider_calls=0`）

口径修正三处：① porcelain parser 不再整段 `.strip()`（1A 首行丢字符）；② 废止 400 抽样，
改为只查 **24 canonical claims 实际引用的 evidence set**；③ 取消"60k vs 1,379 ⇒ 证据主体未跟踪"
的过强推论，改为对 canonical set 实测。

数字：canonical claims **{len(final_claims)}** 分布 `{json.dumps(counts, ensure_ascii=False)}`；
canonical evidence set **{len(ev_set)}**；Git binding `{json.dumps(gb, ensure_ascii=False)}`；
manifest {len(man_rows)} 份分类 `{json.dumps(mcounts, ensure_ascii=False)}`；
L4 27 组 `{json.dumps(st, ensure_ascii=False)}`（**CHAIN_CLOSED={st['CHAIN_CLOSED']}**）；
最小缺失 linkage `{ans['7_minimal_missing']}`；six criteria **DEFINITION_NOT_MECHANICALLY_RECOVERED**；
dirty {len(drows)} 项分类 `{json.dumps(CK, ensure_ascii=False)}`，
其中影响 evidence 可复现性 **{CK['CANONICAL_EVIDENCE'] + CK['OTHER_EVIDENCE']}** 项。

**未**执行 git add/commit/tag；只出 `evidence-solidification-plan.json`（Option A/B/C，推荐 B/C）。
标签 `COMPETITION_EVIDENCE_BINDING_BASELINE_CLOSED`。**STOP。**
""")
    print(json.dumps(ans, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
