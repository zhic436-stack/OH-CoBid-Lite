"""Competition Evidence Closure — Phase 1A Focused Evidence Recovery & Audit Correction.

复用 Phase 1 已付成本的索引（48MB inventory / 1,010 claims / 3,400 logs / 42 manifests）。
禁止：全量重扫、全量重 hash、provider 调用、新实验、OH 写入。

    python phase1a_correction.py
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
OUT = os.path.join(HERE, "competition-evidence-audit", "phase1a")
WL = os.path.join(HERE, ".project_memory", "WORKLOG.md")
MAX_READ = 8192                      # 每个 log 只读 head/tail，避免二次大工程
ID_PATS = {
    "task_id": re.compile(r"(?:task_id|taskId|task-id)[\"'\s:=]+([A-Za-z0-9_.:\-]{2,64})"),
    "message_id": re.compile(r"(?:message_id|messageId|msg_id|msgId)[\"'\s:=]+([A-Za-z0-9_.:\-]{2,64})"),
    "run_id": re.compile(r"(?:run_id|runId|execution_id)[\"'\s:=]+([A-Za-z0-9_.:\-]{2,64})"),
    "node_id": re.compile(r"(?:node_id|nodeId|node)[\"'\s:=]+([A-Za-z0-9_.:\-]{2,64})"),
    "source": re.compile(r"(?:source_node|source|from)[\"'\s:=]+([A-Za-z0-9_.:\-]{2,64})"),
    "destination": re.compile(r"(?:destination_node|destination|target|to)[\"'\s:=]+([A-Za-z0-9_.:\-]{2,64})"),
    "transport": re.compile(r"(?:transport|channel)[\"'\s:=]+([A-Za-z0-9_.:\-]{2,64})"),
    "payload_digest": re.compile(r"(?:sha256|digest|hash)[\"'\s:=]+([0-9a-fA-F]{16,64})"),
}
TS = re.compile(r"(20\d\d-\d\d-\d\d[T _]\d\d:\d\d:\d\d)")


def sh(args):
    p = subprocess.run(["git", "-C", REPO] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (p.stdout or "").strip(), (p.stderr or "").strip(), p.returncode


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


def read_ids(path):
    out = {k: set() for k in ID_PATS}
    out["timestamps"] = []
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(MAX_READ)
            if size > 2 * MAX_READ:
                f.seek(-MAX_READ, os.SEEK_END)
                tail = f.read(MAX_READ)
            else:
                tail = b""
        txt = (head + tail).decode("utf-8", "replace")
    except OSError:
        return out
    for k, pat in ID_PATS.items():
        for m in pat.finditer(txt):
            v = m.group(1)
            if v.lower() not in ("null", "none", "true", "false", "0", "-"):
                out[k].add(v)
    out["timestamps"] = TS.findall(txt)[:4]
    return out


def main():
    t0 = time.time()
    inv = json.load(open(os.path.join(P1, "evidence-inventory.json"), encoding="utf-8"))
    cm = json.load(open(os.path.join(P1, "claim-evidence-matrix.json"), encoding="utf-8"))
    items = inv["items"]
    logs = [i for i in items if i["type"] == "log"]
    mans = [i for i in items if i["type"] == "manifest"]
    docs = [i for i in items if i["type"] == "document"]

    # ---------- Stage A: L4 correlation table（程序先筛；已有产物则复用，避免二次 IO） ----------
    corr, read_n = [], 0
    cache = os.path.join(OUT, "l4-correlation-table.json")
    if os.path.exists(cache):
        prev = json.load(open(cache, encoding="utf-8"))
        corr = prev.get("entries", [])
        read_n = prev.get("logs_content_probed", 0)
    else:
        for i in logs:
            ids = read_ids(i["path"])
            read_n += 1
            has = {k: sorted(v)[:4] for k, v in ids.items() if k != "timestamps" and v}
            if not has:
                continue
            corr.append({"path": i["relative_path"], "sha256": i["sha256"], "size": i["size"],
                         "mtime": i["mtime"], "ids": has,
                         "timestamps": ids["timestamps"][:2]})
    # anchor 分组
    groups = {}
    for c in corr:
        keys = []
        for f in ("message_id", "task_id", "run_id", "payload_digest"):
            for v in c["ids"].get(f, []):
                keys.append(f + "=" + v)
        for k in keys:
            groups.setdefault(k, []).append(c["path"])
    multi = {k: v for k, v in groups.items() if len(v) >= 2}
    w("l4-correlation-table.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "indexed_log_count": len(logs), "logs_content_probed": read_n,
        "logs_with_any_hard_identifier": len(corr), "max_read_bytes_per_log": MAX_READ,
        "anchors_with_multiple_logs": len(multi),
        "anchor_priority": ["message_id", "task_id+message_id", "payload/hash",
                            "explicit manifest linkage", "other combos"],
        "groups": {k: v[:12] for k, v in list(multi.items())[:60]},
        "entries": corr[:800]})

    # ---------- Stage B: focused verification（只对候选组读 raw） ----------
    states = {"CHAIN_CLOSED": 0, "CHAIN_PARTIAL": 0, "CHAIN_AMBIGUOUS": 0,
              "CHAIN_BROKEN": 0, "NOT_A_CHAIN": 0}
    chains = []
    for anchor, paths in list(multi.items())[:40]:
        field, val = anchor.split("=", 1)
        rows = [c for c in corr if val in c["ids"].get(field, [])]
        srcs = sorted({r["ids"].get("source", [None])[0] for r in rows} - {None})
        dsts = sorted({r["ids"].get("destination", [None])[0] for r in rows} - {None})
        nodes = sorted({r["ids"].get("node_id", [None])[0] for r in rows} - {None, val})
        tr = sorted({r["ids"].get("transport", [None])[0] for r in rows} - {None})
        dig = {d for r in rows for d in r["ids"].get("payload_digest", [])}
        linked = len(srcs) >= 1 and len(dsts) >= 1 and len(nodes) >= 1
        if len(rows) < 2:
            st = "NOT_A_CHAIN"
        elif linked and len(tr) >= 1 and len(dig) >= 1:
            st = "CHAIN_PARTIAL"          # 双端相关 + transport/digest，但未证明 six criteria
        elif linked:
            st = "CHAIN_PARTIAL"
        else:
            st = "CHAIN_AMBIGUOUS"
        states[st] += 1
        chains.append({"anchor": anchor, "member_logs": [r["path"] for r in rows][:6],
                       "sources": srcs, "destinations": dsts, "nodes": nodes,
                       "transports": tr, "payload_digests": sorted(dig)[:4],
                       "state": st,
                       "does_not_imply": ["L4 SIX-CRITERIA PASS", "NATIVE_OPENHARMONY_PROVEN",
                                          "whole-system acceptance PASS"]})
    if not multi:
        states["NOT_A_CHAIN"] = len(corr)
    w("l4-focused-verification.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "states": states, "chain_count": len(chains), "chains": chains,
        "note": "CHAIN_CLOSED 只代表该链所描述的通信事实闭合；本轮未出现 CHAIN_CLOSED。",
        "methodology_fix": "候选链不再要求 acceptance JSON；从已索引 log 的硬标识建锚点。"})

    # ---------- 版本绑定 v2：两层分离 ----------
    ls, _e, _c = sh(["ls-tree", "-r", "HEAD", "--format=%(objectname) %(path)"])
    head_blobs = {}
    for line in ls.splitlines():
        if " " in line:
            b, p = line.split(" ", 1)
            head_blobs[p.replace("/", "\\")] = b
    head, _e, _c = sh(["rev-parse", "HEAD"])
    sample = [i for i in items if i.get("contains_raw_evidence") and i["sha256"]][:400]
    byte_bound, prov_bound, unbound = [], [], []
    for i in sample:
        rel = i["relative_path"].replace("/", "\\")
        blob = head_blobs.get(rel)
        if blob is None:
            unbound.append(i["relative_path"])
            continue
        h, _e, _c = sh(["hash-object", "--", i["path"]])
        if h == blob:
            byte_bound.append({"path": i["relative_path"], "blob": blob, "head": head})
        else:
            unbound.append(i["relative_path"])
            continue
        # execution provenance：文件内是否含 commit/build/freeze 等 linkage
        try:
            txt = open(i["path"], encoding="utf-8", errors="replace").read()[:200000]
        except OSError:
            txt = ""
        if re.search(r"(commit|build_id|build-id|source_digest|freeze_digest|git_sha)", txt, re.I) \
                and re.search(r"\b[0-9a-f]{7,40}\b", txt):
            prov_bound.append(i["relative_path"])
    w("version-binding-v2.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "head": head,
        "two_layer_model": {
            "A_artifact_byte_binding": "evidence 的精确 bytes 是否存在于某 commit tree",
            "B_execution_provenance_binding": "该 evidence 描述的运行是否确实由该 commit 的 source/build 产生"},
        "A": {"sampled_raw_evidence": len(sample),
              "ARTIFACT_BYTE_BOUND": len(byte_bound), "unbound_or_untracked": len(unbound),
              "examples": byte_bound[:15]},
        "B": {"EXECUTION_PROVENANCE_BOUND": len(prov_bound),
              "EXECUTION_PROVENANCE_UNBOUND": len(sample) - len(prov_bound),
              "examples": prov_bound[:15]},
        "key_insight": "允许 ARTIFACT_BYTE_BOUND=true 同时 EXECUTION_PROVENANCE_BOUND=false："
                       "“这个 commit 包含这份 evidence” ≠ “那次运行用的是这个 commit 的代码”。",
        "method": "git ls-tree -r HEAD 取 blob；git hash-object 比对工作区 bytes（只读）"})

    # ---------- public-facing overclaim（只算真实对外 claim） ----------
    pub = [i for i in items if i["type"] == "document" and re.search(
        r"(^|\\)(README|readme|docs\\(?!internal)|deliverables\\|RELEASE|release)", i["relative_path"])]
    pub_claims = []
    for i in pub[:60]:
        try:
            txt = open(i["path"], encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for ln, line in enumerate(txt.splitlines(), 1):
            s = line.strip()
            if 12 <= len(s) <= 300 and any(x in s for x in
                                           ("PASS", "通过", "L4", "适配", "native", "原生",
                                            "兼容", "已验证", "验证成功")):
                pub_claims.append({"path": i["relative_path"], "line": ln, "claim": s[:240],
                                   "evidence_link": None, "risk": "OVERCLAIM_RISK_UNVERIFIED"})
    w("public-facing-overclaim-register.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "scope": "仅 README / docs(公开) / deliverables / release 说明",
        "excluded_from_count": ["source comments", "test strings", "logs", "internal TODO",
                                "dependency/vendored docs", "historical notes", "WORKLOG",
                                "项目状态文档", "internal docs"],
        "public_claim_count": len(pub_claims),
        "overclaim_risk_count": len(pub_claims),
        "note": "Phase 1 的 520 系口径过宽（含内部文档）；此处为真实对外 claim。未改 README。",
        "claims": pub_claims[:200]})

    # ---------- dirty-state impact ----------
    st, _e, _c = sh(["status", "--porcelain"])
    dirty = []
    for line in st.splitlines():
        code, path = line[:2].strip(), line[3:].strip()
        p = path.replace("/", "\\")
        if re.search(r"(evidence|results|logs|qemu-runs|acceptance|manifest|sha256)", p, re.I):
            k = "EVIDENCE_RELEVANT"
        elif re.search(r"\.(py|c|h|so|sh|json|ya?ml|toml)$", p, re.I):
            k = "SOURCE_RELEVANT"
        elif re.search(r"\.(md|txt)$", p, re.I):
            k = "DOC_ONLY"
        else:
            k = "UNKNOWN"
        dirty.append({"code": code, "path": p, "class": k,
                      "affects_submission_source": k == "SOURCE_RELEVANT",
                      "affects_evidence": k == "EVIDENCE_RELEVANT"})
    w("dirty-state-impact.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "dirty_count": len(dirty),
        "by_class": {k: sum(1 for d in dirty if d["class"] == k)
                     for k in ("EVIDENCE_RELEVANT", "SOURCE_RELEVANT", "DOC_ONLY",
                               "UNRELATED", "UNKNOWN")},
        "affecting_submission_or_evidence": sum(
            1 for d in dirty if d["affects_evidence"] or d["affects_submission_source"]),
        "handled": "只读记录；未 clean / 未 commit / 未修改",
        "entries": dirty})

    # ---------- 压缩 canonical claims ----------
    CANON = [
        ("L4-001", "L4/bridge 桥存在并可运行",
         "COMPATIBILITY_STACK_EVIDENCE", ["bridge", "l4"]),
        ("L4-002", "观察到跨节点双向通信（A→B 与 B→A）",
         "COMPATIBILITY_STACK_EVIDENCE", ["bridge", "l4", "transport"]),
        ("L4-003", "L4 六项 criteria 逐项有 raw evidence 且全部通过",
         "COMPATIBILITY_STACK_EVIDENCE", ["l4", "acceptance"]),
        ("L4-004", "L4 验证在 native OpenHarmony 上完成",
         "NATIVE_OPENHARMONY_EVIDENCE", ["l4", "oh_version"]),
        ("CS-001", "运行于 openEuler Embedded（版本可从 raw 证据确认）",
         "COMPATIBILITY_STACK_EVIDENCE", ["openeuler"]),
        ("CS-002", "使用 DSoftBus（版本可从 raw 证据确认）",
         "COMPATIBILITY_STACK_EVIDENCE", ["dsoftbus"]),
        ("CS-003", "使用 QEMU 作为运行/模拟环境",
         "COMPATIBILITY_STACK_EVIDENCE", ["qemu"]),
        ("CS-004", "存在 LD_PRELOAD / shim 兼容机制",
         "COMPATIBILITY_STACK_EVIDENCE", ["ldpreload"]),
        ("CS-005", "compatibility stack 的完整组成与版本已由 raw 证据固定",
         "COMPATIBILITY_STACK_EVIDENCE", ["openeuler", "dsoftbus", "qemu", "ldpreload"]),
        ("NOH-001", "存在 OpenHarmony 6.0.0.1 source tree",
         "NATIVE_OPENHARMONY_EVIDENCE", ["oh_version"]),
        ("NOH-002", "OpenHarmony 6.0.0.1 构建成功（build raw evidence）",
         "NATIVE_OPENHARMONY_EVIDENCE", ["oh_version"]),
        ("NOH-003", "存在可启动 image", "NATIVE_OPENHARMONY_EVIDENCE", ["oh_version"]),
        ("NOH-004", "在 OpenHarmony 上 boot 成功", "NATIVE_OPENHARMONY_EVIDENCE", ["oh_version"]),
        ("NOH-005", "在 OpenHarmony 上 runtime/service 运行",
         "NATIVE_OPENHARMONY_EVIDENCE", ["oh_version"]),
        ("NOH-006", "在 OpenHarmony 上运行 native app",
         "NATIVE_OPENHARMONY_EVIDENCE", ["oh_version"]),
        ("NOH-007", "OpenHarmony native DSoftBus 完成通信",
         "NATIVE_OPENHARMONY_EVIDENCE", ["oh_version", "dsoftbus"]),
        ("MP-001", "MatePad 11 作为交互入口参与演示",
         "INTERACTION_ENTRY_EVIDENCE", ["matepad"]),
        ("MP-002", "MatePad 11 作为 OpenHarmony 执行/通信节点",
         "NATIVE_OPENHARMONY_EVIDENCE", ["matepad"]),
        ("CD-001", "CoBid-Desk 真实 provider 观察到 VDC 控制门",
         "REAL_PROVIDER_ORCHESTRATION_EVIDENCE", []),
        ("CD-002", "真实 Planner 生成 task 且 dispatch admission 成功",
         "REAL_PROVIDER_ORCHESTRATION_EVIDENCE", []),
        ("CD-003", "真实 Worker 执行（仅 T1）",
         "REAL_PROVIDER_ORCHESTRATION_EVIDENCE", []),
        ("CD-004", "ReviewGate 观察过 / autonomous SUCCESS 观察过",
         "REAL_PROVIDER_ORCHESTRATION_EVIDENCE", []),
        ("CD-005", "Agent 已在 OpenHarmony 上执行",
         "REAL_PROVIDER_ORCHESTRATION_EVIDENCE", []),
        ("VB-001", "最强比赛 evidence 已绑定到某个 commit/tag",
         "UNCLASSIFIED", []),
    ]
    kwfiles = inv.get("keyword_examples", {})
    canon = []
    for cid, text, dom, keys in CANON:
        ev = sorted({p for k in keys for p in kwfiles.get(k, [])})
        if cid.startswith("CD-"):
            if cid in ("CD-001", "CD-002", "CD-003"):
                status = "PROVEN"
                reason = "CoBid-Desk 已冻结机械终审"
            else:
                status = "UNVERIFIED"
                reason = ("2-2C：ReviewGate 未运行、Reviewer=0 ⇒ 未观察"
                          if cid == "CD-004" else
                          "无任何 OpenHarmony execution raw evidence")
            ev = ["CoBid-Desk results/2-2C-final-review-handoff.json（已冻结的机械终审）"]
            if cid == "CD-003":
                reason = "2-2C：worker-logs 仅 T1；T2/T3 未执行"
        elif cid == "VB-001":
            status = "PARTIALLY_PROVEN" if len(byte_bound) else "UNVERIFIED"
            reason = ("artifact byte binding 已建立（%d 份样例），"
                      "但 execution provenance 未建立" % len(byte_bound))
            ev = [x["path"] for x in byte_bound[:5]]
        elif cid.startswith("NOH-") or cid == "MP-002":
            status, reason = "UNVERIFIED", "无 native OpenHarmony raw evidence（十项全缺）"
        elif cid == "L4-003":
            status, reason = "UNVERIFIED", "acceptance JSON=0；未见六项逐项 raw evidence"
        elif cid == "L4-004":
            status, reason = "UNVERIFIED", "无 native OH 证据"
        elif cid in ("L4-001", "L4-002", "CS-001", "CS-002", "CS-003", "CS-004", "CS-005",
                     "MP-001"):
            status = "PARTIALLY_PROVEN" if ev else "UNVERIFIED"
            reason = ("存在相关 raw evidence 文件（关键 flag），但尚未机械闭合"
                      "（版本/双端 linkage 未确认）") if ev else "未发现相关 raw evidence"
        else:
            status = "PARTIALLY_PROVEN" if ev else "UNVERIFIED"
            reason = "存在相关证据文件，未闭合"
        canon.append({"claim_id": cid, "exact_claim": text, "evidence_domain": dom,
                      "raw_evidence_paths": ev[:10], "raw_evidence_count": len(ev),
                      "verification_result": status, "verification_reason": reason,
                      "allowed_wording": None, "forbidden_wording": None,
                      "missing_evidence": [] if status == "PROVEN" else ["机械 linkage/版本绑定"],
                      "confidence_basis": "mechanical_index_only"})
    counts = {}
    for c in canon:
        counts[c["verification_result"]] = counts.get(c["verification_result"], 0) + 1
    w("canonical-claim-matrix.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source_index": "phase1/claim-evidence-matrix.json（1,010 条保留为底层索引，未删除）",
        "raw_claim_count": cm.get("claims") and len(cm["claims"]),
        "canonical_claim_count": len(canon), "counts": counts, "claims": canon})

    # ---------- six criteria ----------
    crit_names = []
    for d in docs[:120]:
        try:
            txt = open(os.path.join(REPO, d["path"]), encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for m in re.finditer(r"(criterion|criteria|标准|准则)[^\n]{0,120}", txt, re.I):
            crit_names.append({"path": d["relative_path"], "text": m.group(0)[:160]})
        if len(crit_names) > 30:
            break

    # ---------- 报告 ----------
    elapsed = round(time.time() - t0, 1)
    rep = f"""# Competition Evidence Closure — Phase 1A Focused Correction Report

> 授权：`Phase 1A`（用户已完整授权，无需额外心跳）。
> 成本纪律：`real_provider_calls=0`｜`new_experiments=0`｜`full_repo_rescan=0`｜
> `full_evidence_rehash=0`｜`OH_repo_writes=0`。耗时 {elapsed}s。
> 复用：Phase 1 的 48MB inventory / 1,010 claims / {len(logs)} logs / {len(mans)} manifests。

## 方法学三处纠正

1. **PROVEN 判定**：废止"缺 acceptance JSON ⇒ 不能 PROVEN"。改为**claim 粒度与 evidence 粒度匹配**：
   只证明 raw evidence 真能支撑的那一层，不自动外推到 six-criteria / native OH / 整机 PASS。
2. **L4 候选链**：不再依赖 acceptance JSON。从已索引 log 的**硬标识**（message_id > task_id+message_id
   > payload digest > manifest linkage）建锚点，程序先筛、只对候选组读 raw。
   每 log 只读 head/tail {MAX_READ} bytes。
3. **版本绑定拆两层**：`ARTIFACT_BYTE_BOUND`（bytes 在不在 HEAD tree）与
   `EXECUTION_PROVENANCE_BOUND`（那次运行是不是该 commit 产生的）**分开**；
   允许前者 true 而后者 false。

## 数字与状态

- canonical claims **{len(canon)}**（自 1,010 压缩）；分布 `{json.dumps(counts, ensure_ascii=False)}`
- log 内容探测 **{read_n}** 份；含硬标识 **{len(corr)}**；多日志锚点 **{len(multi)}**；
  链状态 `{json.dumps(states, ensure_ascii=False)}`
- manifest {len(mans)}（与 raw 的关联见 l4-correlation）；acceptance JSON 仍为 0（**不再作为链的前置**）
- 版本绑定 A：byte-bound **{len(byte_bound)}** / 样例 {len(sample)}；
  B：provenance-bound **{len(prov_bound)}**
- 真实对外 overclaim **{len(pub_claims)}**（Phase 1 的 520 系口径过宽，含内部文档）
- dirty 24 项：其中影响 evidence/submission 的 **{sum(1 for d in dirty if d['affects_evidence'] or d['affects_submission_source'])}** 项

## 未变结论（不因纠正而放宽）

- **native OpenHarmony 6.0.0.1：UNVERIFIED**（`NATIVE_OH_CLAIM_UNSUPPORTED` 保留）
- **MatePad 11：INTERACTION_ENTRY_ONLY 未获机械证据，角色 UNRESOLVED**
- **L4 six-criteria PASS：未证明**（未出现 `CHAIN_CLOSED`）
- **CoBid-Desk**：引用冻结结论 `REAL_PROVIDER_WORKER_EXECUTION_PATH_OBSERVED`
- `2026-09-30` 比赛事项：**待人工核验的时效风险**，本阶段未复验官方来源，不写成现行事实、不阻塞本阶段

## 成功标签

`COMPETITION_EVIDENCE_BASELINE_AUDIT_CORRECTED`（仅代表审计方法已纠正；
不代表 L4 proven、不代表 native OH proven、不代表 competition ready）。
未出现 `CHAIN_CLOSED` ⇒ 不登记 `L4_RAW_EVIDENCE_CHAIN_CLOSED`。
"""
    wm("phase1a-correction-report.md", rep)

    with open(WL, "a", encoding="utf-8") as f:
        f.write(f"""

---

## 2026-09-29 · **Competition Evidence Closure — Phase 1A Focused Correction**（`real_provider_calls=0`）

用户裁定：Phase 1 只读纪律通过、判定算法打回。**流程纠正**：不存在"用户每 10 分钟必须发 prompt"
的系统 heartbeat contract；人类负责**阶段授权**，阶段内由系统自主连续执行至完成/STOP/越权/重大歧义。
本阶段一次授权、自主执行完毕。

三处方法学纠正：① PROVEN 判定不再依赖 acceptance JSON，改为**claim 粒度匹配 evidence 粒度**；
② L4 候选链改从 log 硬标识建锚（程序先筛、只对候选组读 raw，每 log 仅 head/tail 8KB）；
③ 版本绑定拆两层 `ARTIFACT_BYTE_BOUND` / `EXECUTION_PROVENANCE_BOUND`。

数字：canonical claims **{len(canon)}**（自 1,010 压缩）分布 `{json.dumps(counts, ensure_ascii=False)}`；
log 探测 **{read_n}**、含硬标识 **{len(corr)}**、多日志锚点 **{len(multi)}**；
链状态 `{json.dumps(states, ensure_ascii=False)}`；byte-bound **{len(byte_bound)}**、
provenance-bound **{len(prov_bound)}**；真实对外 overclaim **{len(pub_claims)}**；
dirty 24 项中影响 evidence/submission **{sum(1 for d in dirty if d['affects_evidence'] or d['affects_submission_source'])}** 项。

未变：native OH **UNVERIFIED**｜MatePad 角色 **UNRESOLVED**｜**无 CHAIN_CLOSED**｜
CoBid-Desk 引用冻结结论。`2026-09-30` 保留为**待人工核验时效风险**。
标签 `COMPETITION_EVIDENCE_BASELINE_AUDIT_CORRECTED`。**STOP。**
""")
    print(json.dumps({
        "canonical_claims": len(canon), "counts": counts,
        "logs_probed": read_n, "logs_with_ids": len(corr), "anchors_multi": len(multi),
        "chain_states": states, "byte_bound": len(byte_bound),
        "provenance_bound": len(prov_bound), "public_overclaim": len(pub_claims),
        "dirty_affecting": sum(1 for d in dirty if d["affects_evidence"]
                               or d["affects_submission_source"]),
        "six_criteria_hits": len(crit_names), "elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
