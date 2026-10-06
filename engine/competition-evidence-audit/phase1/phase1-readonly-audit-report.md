# Competition Evidence Closure — Phase 1 Read-Only Evidence Audit

> 只读审计 `D:\OH-CoBid-Lite`；产物全部写在 `D:\CoBid-Desk\competition-evidence-audit\phase1\`。
> **OH_REPO_MUTATED_BY_PHASE1 = false**

## 0. 六条证据原则（本阶段判定依据）

README IS NOT EVIDENCE｜SUMMARY IS NOT RAW PROOF｜COMPATIBILITY IS NOT NATIVE EXECUTION｜
INTERACTION ENTRY IS NOT EXECUTION NODE｜REAL-PROVIDER ORCHESTRATION IS NOT OPENHARMONY EXECUTION｜
MISSING EVIDENCE MUST NOT BE REPAIRED BY WORDING INFLATION。

## 1. 数字（§36）

```json
{
  "total_claims": 1010,
  "PROVEN": 0,
  "PARTIALLY_PROVEN": 0,
  "UNVERIFIED": 1010,
  "CONTRADICTED": 0,
  "NOT_APPLICABLE": 0,
  "raw_evidence_files": 5020,
  "summary_only_files": 794,
  "acceptance_json_count": 0,
  "manifest_count": 42,
  "log_count": 3400,
  "sender_logs": null,
  "receiver_logs": null,
  "l4_candidate_chains": 0,
  "fully_closed_l4_chains": 0,
  "partially_closed": 0,
  "broken_chains": 0,
  "exact_version_bound": 0,
  "partially_bound": 22,
  "unbound": 5000,
  "hash_mismatch_count": 0,
  "missing_raw_evidence_count": 4,
  "overclaim_risks": 520,
  "files_scanned": 60093,
  "by_category": {
    "other": 20073,
    "json_result_or_meta": 1578,
    "document": 794,
    "source": 33303,
    "log": 3400,
    "media": 558,
    "manifest": 42,
    "binary_artifact": 343,
    "checksum": 2
  }
}
```

## 2. 只读完整性

- 开始时 HEAD `121f9506fb31b418028dee655e293e118d56c171`｜branch `codex/l4-submission-hardening`｜dirty `24`
- 结束时 HEAD `121f9506fb31b418028dee655e293e118d56c171`｜branch `codex/l4-submission-hardening`｜dirty `24`
- **本阶段是否修改 repo：**否****
- 开始时已存在 dirty（**记录，不清理，不归因于本阶段**）：`24` 项
- tags：['bridge-channel-v1.0-verified', 'v0.1.0']
- remotes：['origin\thttps://gitcode.com/zhichen1024/OH-CoBid-Lite.git (fetch)', 'origin\thttps://gitcode.com/zhichen1024/OH-CoBid-Lite.git (push)']

## 3. 证据域分布（keyword hit 计数）

```json
{
  "l4": 518,
  "dsoftbus": 1619,
  "qemu": 2304,
  "openeuler": 885,
  "acceptance": 1216,
  "oh_version": 197,
  "transport": 1521,
  "bridge": 1978,
  "ldpreload": 288,
  "matepad": 62,
  "messageid": 266,
  "taskid": 1263,
  "nodeid": 15
}
```

## 4. L4 链

acceptance JSON **0** 份、manifest **42** 份、log **3400** 份；
候选链 **0** 条，**闭合链 0 条**。
⇒ 无法据现有机械证据声称 L4 PASS；状态为 **UNVERIFIED**（可能 STOP：
`MANIFEST_REFERENCES_MISSING_RAW_EVIDENCE` / `L4_CHAIN_CONTRADICTION` 需人工复核）。

## 5. 版本绑定

EXACTLY_BOUND **0**｜PARTIALLY_BOUND 22｜
UNBOUND 5000。**时间接近不算绑定**；未发现内含 HEAD SHA 的 raw evidence。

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
