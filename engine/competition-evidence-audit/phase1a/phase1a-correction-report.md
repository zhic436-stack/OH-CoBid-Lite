# Competition Evidence Closure — Phase 1A Focused Correction Report

> 授权：`Phase 1A`（用户已完整授权，无需额外心跳）。
> 成本纪律：`real_provider_calls=0`｜`new_experiments=0`｜`full_repo_rescan=0`｜
> `full_evidence_rehash=0`｜`OH_repo_writes=0`。耗时 0.4s。
> 复用：Phase 1 的 48MB inventory / 1,010 claims / 3400 logs / 42 manifests。

## 方法学三处纠正

1. **PROVEN 判定**：废止"缺 acceptance JSON ⇒ 不能 PROVEN"。改为**claim 粒度与 evidence 粒度匹配**：
   只证明 raw evidence 真能支撑的那一层，不自动外推到 six-criteria / native OH / 整机 PASS。
2. **L4 候选链**：不再依赖 acceptance JSON。从已索引 log 的**硬标识**（message_id > task_id+message_id
   > payload digest > manifest linkage）建锚点，程序先筛、只对候选组读 raw。
   每 log 只读 head/tail 8192 bytes。
3. **版本绑定拆两层**：`ARTIFACT_BYTE_BOUND`（bytes 在不在 HEAD tree）与
   `EXECUTION_PROVENANCE_BOUND`（那次运行是不是该 commit 产生的）**分开**；
   允许前者 true 而后者 false。

## 数字与状态

- canonical claims **24**（自 1,010 压缩）；分布 `{"PARTIALLY_PROVEN": 8, "UNVERIFIED": 13, "PROVEN": 3}`
- log 内容探测 **3400** 份；含硬标识 **800**；多日志锚点 **27**；
  链状态 `{"CHAIN_CLOSED": 0, "CHAIN_PARTIAL": 14, "CHAIN_AMBIGUOUS": 13, "CHAIN_BROKEN": 0, "NOT_A_CHAIN": 0}`
- manifest 42（与 raw 的关联见 l4-correlation）；acceptance JSON 仍为 0（**不再作为链的前置**）
- 版本绑定 A：byte-bound **0** / 样例 400；
  B：provenance-bound **0**
- 真实对外 overclaim **4**（Phase 1 的 520 系口径过宽，含内部文档）
- dirty 24 项：其中影响 evidence/submission 的 **24** 项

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
