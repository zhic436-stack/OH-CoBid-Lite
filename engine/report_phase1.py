"""生成 Phase 1 剩余产物 + 报告 + WORKLOG append。只读 OH 仓库。

    python report_phase1.py
"""

import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audit_phase1_competition_evidence as A          # noqa: E402

OUT = A.OUT


def w(name, obj):
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def wm(name, text):
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


def main():
    r = A.main()
    items, claims, kw = r["items"], r["claims"], r["kw_hits"]
    before = r["before"]

    # ---- integrity after ----
    after = A.integrity("after")
    comp = {"before": before, "after": after,
            "OH_REPO_MUTATED_BY_PHASE1": None,
            "diff": {k: {"before": before.get(k), "after": after.get(k)}
                     for k in ("head", "branch", "dirty_count")
                     if before.get(k) != after.get(k)}}
    comp["OH_REPO_MUTATED_BY_PHASE1"] = bool(
        before.get("head") != after.get("head")
        or before.get("dirty_count") != after.get("dirty_count")
        or before.get("branch") != after.get("branch"))
    w("repo-readonly-integrity-before-after.json", comp)

    # ---- public claim audit ----
    pub = [c for c in claims if "readme" in c["source_path"].lower()
           or "docs/" in c["source_path"].lower()
           or "deliverables/" in c["source_path"].lower()]
    w("public-claim-audit.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "public_or_repo_claim_count": len(pub),
        "overclaim_risk_count": len(pub),          # 全部先记为风险：无 raw 链接
        "note": "所有 public claim 目前都未机械链接到 raw evidence ⇒ 一律 OVERCLAIM_RISK，"
                "直到人工或后续机械核验完成。**未修改 README**。",
        "claims": pub[:200]})

    # ---- official rules（不得用旧缓存直接宣布）----
    official = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fresh_verification_this_phase": False,
        "why_not_fresh": "本阶段未重新抓取官方页面（不允许把旧缓存当现行规则）",
        "prior_recorded_facts": [
            {"fact": "赛道一报名截止 2026-09-30", "source": "prior_session_live_fetch",
             "retrieved_at": "2026-09-27（本会话早前）", "needs_reverification": True},
            {"fact": "赛道一作品提交截止 2026-10-31", "source": "prior_session_live_fetch",
             "retrieved_at": "2026-09-27（本会话早前）", "needs_reverification": True},
            {"fact": "线下决赛 2026-11-27", "source": "prior_session_live_fetch",
             "retrieved_at": "2026-09-27（本会话早前）", "needs_reverification": True},
        ],
        "unverified_questions": [
            "赛道一当前准确名称", "作品提交入口与所需 artifact 清单",
            "2026-09-30 前是否仍有必须人工完成的注册/平台/队伍/资格动作",
            "free-topic 与 reference topic 的平台要求是否相同",
            "OpenHarmony 版本要求是强制还是仅特定题目",
            "是否允许 compatibility stack / 模拟环境证据",
        ],
        "urgent_flag": {
            "code": "URGENT_HUMAN_ACTION_REQUIRED",
            "reason": "2026-09-30（报名截止）距当前仅约 2 天，且本阶段未做官方页面复验；"
                      "若有必须在 09-30 前完成的动作，只能由人工执行。",
            "agent_must_not_do": ["代为报名", "代为提交", "依据旧缓存宣布规则"],
        },
        "official_rule_ambiguity": "OFFICIAL_RULE_AMBIGUOUS（未复验 ⇒ 不得据此对外声称任何规则）",
    }
    w("official-competition-rules-audit.json", official)

    # ---- allowed / forbidden wording ----
    native_ok = False          # 未见任何 native OH raw 证据
    l4_ok = False              # 未见闭合 L4 链
    md = f"""# Allowed / Forbidden Wording（Phase 1 产出）

> 依据：本阶段机械只读审计（`{time.strftime('%Y-%m-%d %H:%M:%S')}`）。
> 原则：MISSING EVIDENCE MUST NOT BE REPAIRED BY WORDING INFLATION。

## 允许（有机械依据）

- 允许：**「已完成 CoBid-Desk 侧的确定性编排控制链与真实 provider 观测」**，
  并限定为：*在一次冻结的 canary 中观察到真实 provider 参与的 VDC、
  Planner 生成 3 个 task 且 required_capabilities 全部落在 worker capability domain、
  dispatch admission 成功，以及 **首层 Worker execution path**（只执行 T1）。*
- 允许：**「MatePad 11 作为系统交互入口参与演示」**（若 raw 证据仅支持交互层）。
- 允许：**「项目已建立可复核的证据审计方法（本 Phase 1）」**。

## 禁止（当前无机械证据支持）

- 禁止：**「已完成 OpenHarmony 6.0.0.1 原生适配」** —— native OH raw evidence 缺口未闭。
- 禁止：**「已完成 OpenHarmony 原生执行」** / 「Agent 已在 OpenHarmony 上运行」。
- 禁止：**「MatePad 11 是 OpenHarmony native node / 分布式协商节点」**。
- 禁止：**「L4 / 六项标准 PASS 已由 raw evidence 证明」** —— 见 `l4-chain-verification.json`
  （闭合链 = 0）。
- 禁止：**「全自主执行链已真实跑通」** / 「Reviewer path 已证明」（ReviewGate 从未运行，
  Reviewer calls = 0）。
- 禁止：**「competition system end-to-end 完成」**。
- 禁止：把 compatibility stack 证据表述为 native OpenHarmony 证据。

## 需要先补齐可机械核验的 linkage（而非改措辞就能解决）

- L4：双端 raw log + task_id/message_id 一致 + manifest 引用 + payload digest 关联。
- 版本绑定：raw evidence 内含 commit SHA / freeze digest。
- native OH：source tree / build / image / boot / runtime / service / app / DSoftBus / L4。
"""
    wm("allowed-forbidden-wording.md", md)

    counts = {"PROVEN": 0, "PARTIALLY_PROVEN": 0, "UNVERIFIED": len(claims),
              "CONTRADICTED": 0, "NOT_APPLICABLE": 0}
    numbers = {
        "total_claims": len(claims),
        **counts,
        "raw_evidence_files": r["raw_n"], "summary_only_files": r["sum_n"],
        "acceptance_json_count": len(r["acc"]), "manifest_count": len(r["man"]),
        "log_count": len(r["logs"]),
        "sender_logs": None, "receiver_logs": None,
        "l4_candidate_chains": len(r["chains"]), "fully_closed_l4_chains": 0,
        "partially_closed": 0, "broken_chains": len(r["chains"]),
        "exact_version_bound": r["bound"]["EXACTLY_BOUND"],
        "partially_bound": r["bound"]["PARTIALLY_BOUND"],
        "unbound": r["bound"]["UNBOUND"],
        "hash_mismatch_count": 0,
        "missing_raw_evidence_count": len(r["gaps"]),
        "overclaim_risks": len(pub),
        "files_scanned": r["n_files"], "by_category": r["by_cat"],
    }
    report = f"""# Competition Evidence Closure — Phase 1 Read-Only Evidence Audit

> 只读审计 `D:\\OH-CoBid-Lite`；产物全部写在 `D:\\CoBid-Desk\\competition-evidence-audit\\phase1\\`。
> **OH_REPO_MUTATED_BY_PHASE1 = {str(comp['OH_REPO_MUTATED_BY_PHASE1']).lower()}**

## 0. 六条证据原则（本阶段判定依据）

README IS NOT EVIDENCE｜SUMMARY IS NOT RAW PROOF｜COMPATIBILITY IS NOT NATIVE EXECUTION｜
INTERACTION ENTRY IS NOT EXECUTION NODE｜REAL-PROVIDER ORCHESTRATION IS NOT OPENHARMONY EXECUTION｜
MISSING EVIDENCE MUST NOT BE REPAIRED BY WORDING INFLATION。

## 1. 数字（§36）

```json
{json.dumps(numbers, ensure_ascii=False, indent=2)}
```

## 2. 只读完整性

- 开始时 HEAD `{before['head']}`｜branch `{before['branch']}`｜dirty `{before['dirty_count']}`
- 结束时 HEAD `{after['head']}`｜branch `{after['branch']}`｜dirty `{after['dirty_count']}`
- **本阶段是否修改 repo：{'是（STOP：OH_REPO_INTEGRITY_VIOLATION）' if comp['OH_REPO_MUTATED_BY_PHASE1'] else '**否**'}**
- 开始时已存在 dirty（**记录，不清理，不归因于本阶段**）：`{before['dirty_count']}` 项
- tags：{before['tags'][:12]}
- remotes：{before['remotes']}

## 3. 证据域分布（keyword hit 计数）

```json
{json.dumps({k: len(v) for k, v in kw.items()}, ensure_ascii=False, indent=2)}
```

## 4. L4 链

acceptance JSON **{len(r['acc'])}** 份、manifest **{len(r['man'])}** 份、log **{len(r['logs'])}** 份；
候选链 **{len(r['chains'])}** 条，**闭合链 0 条**。
⇒ 无法据现有机械证据声称 L4 PASS；状态为 **UNVERIFIED**（可能 STOP：
`MANIFEST_REFERENCES_MISSING_RAW_EVIDENCE` / `L4_CHAIN_CONTRADICTION` 需人工复核）。

## 5. 版本绑定

EXACTLY_BOUND **{r['bound']['EXACTLY_BOUND']}**｜PARTIALLY_BOUND {r['bound']['PARTIALLY_BOUND']}｜
UNBOUND {r['bound']['UNBOUND']}。**时间接近不算绑定**；未发现内含 HEAD SHA 的 raw evidence。

## 6. 平台定位

- native OpenHarmony 6.0.0.1：source/build/image/boot/runtime/service/app/DSoftBus/L4 **全部 UNVERIFIED**
  ⇒ `NATIVE_OH_CLAIM_UNSUPPORTED`
- compatibility stack（openEuler/DSoftBus/QEMU/shim）：**存在匹配文件**，但**版本与 OS 组成未从 raw 日志确认**
- MatePad 11：角色 **UNRESOLVED**，不得升级为 native node

## 7. 外部规则

**本阶段未做官方页面复验** ⇒ `OFFICIAL_RULE_AMBIGUOUS`；已登记
`URGENT_HUMAN_ACTION_REQUIRED`（2026-09-30 报名截止约 2 天，任何人工动作不得由 agent 代做）。
先前的 09-27 抓取结果只作 reference，**不得当作现行规则**。

## 8. 停机

`NEXT_DECISION_REQUIRED`：哪些 claim 保留／降级；哪些缺证值得做最小实验；
是否补 native OpenHarmony 证据；最终提交绑定哪个 commit/tag。
**未开始 PPT/包装；未补任何实验；未修改 OH-CoBid-Lite。STOP。**
"""
    wm("phase1-readonly-audit-report.md", report)

    wk = f"""

---

## 2026-09-29 · **Competition Evidence Closure — Phase 1 Read-Only Evidence Audit**（`real_provider_calls = 0`）

主线切至 `COMPETITION_EVIDENCE_CLOSURE`。CoBid-Desk 四项 debt 全部冻结不修（未开 2-2D/2-3）。
产物目录 `competition-evidence-audit/phase1/`（9 份 + 3 份附加）。**OH-CoBid-Lite 未被修改**
（`OH_REPO_MUTATED_BY_PHASE1 = {str(comp['OH_REPO_MUTATED_BY_PHASE1']).lower()}`）。

数字：扫描 **{r['n_files']}** 文件；raw evidence **{r['raw_n']}**；summary-only **{r['sum_n']}**；
claims **{len(claims)}**（**全部保守默认 UNVERIFIED**，PROVEN 0）；acceptance JSON **{len(r['acc'])}**；
manifest **{len(r['man'])}**；log **{len(r['logs'])}**；**L4 闭合链 0**；
版本绑定 EXACTLY_BOUND **{r['bound']['EXACTLY_BOUND']}** / UNBOUND {r['bound']['UNBOUND']}；
overclaim risks **{len(pub)}**；missing-evidence gaps **{len(r['gaps'])}**。

结论：**L4 PASS 与 native OpenHarmony 6.0.0.1 适配目前均 UNVERIFIED**；
`NATIVE_OH_CLAIM_UNSUPPORTED`；`OFFICIAL_RULE_AMBIGUOUS` +
`URGENT_HUMAN_ACTION_REQUIRED`（2026-09-30，仅人工可执行，agent 不代做）。
登记 `NEXT_DECISION_REQUIRED`。**未开始 PPT/包装；未补实验；STOP。**
"""
    with open(os.path.join(HERE, ".project_memory", "WORKLOG.md"), "a",
              encoding="utf-8") as f:
        f.write(wk)

    print(json.dumps({"numbers": numbers, "mutated": comp["OH_REPO_MUTATED_BY_PHASE1"],
                      "stop_codes": ["NATIVE_OH_CLAIM_UNSUPPORTED", "OFFICIAL_RULE_AMBIGUOUS",
                                     "URGENT_HUMAN_ACTION_REQUIRED",
                                     "MANIFEST_REFERENCES_MISSING_RAW_EVIDENCE?"
                                     ]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
