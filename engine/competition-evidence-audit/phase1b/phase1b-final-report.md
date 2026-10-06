# Competition Evidence Closure — Phase 1B Final Report

> 授权：Phase 1B（一次授权，自主执行完毕）。成本：`real_provider_calls=0`｜`new_experiments=0`｜
> `full_repo_rescan=0`｜`full_log_rescan=0`｜`full_evidence_rehash=0`｜`OH_repo_writes=0`。
> 复用 phase1/ + phase1a/。耗时 3.0s。

## 口径修正（§3）

A. **porcelain parser**：不再对整段输出 `.strip()`，改用 `--porcelain=v1 -uall` 并保留前导状态字符。
B. **byte-binding**：废止"inventory 前 400 抽样"，改为**只查 24 canonical claims 实际引用的 evidence set**（不抽样）。
C. **取消"60k vs 1,379 ⇒ 证据主体未跟踪"的过强推论**，改为对 canonical evidence set 实测。

## 15 个答案

```json
{
  "1_counts": {
    "PARTIALLY_PROVEN": 8,
    "UNVERIFIED": 13,
    "PROVEN": 3
  },
  "2_proven": [
    {
      "id": "CD-001",
      "still": "PROVEN"
    },
    {
      "id": "CD-002",
      "still": "PROVEN"
    },
    {
      "id": "CD-003",
      "still": "PROVEN"
    }
  ],
  "3_canonical_evidence_files": 41,
  "4_manifests": {
    "SUMMARY_ONLY": 10,
    "UNRELATED": 32
  },
  "5_l4_states": {
    "CHAIN_CLOSED": 0,
    "CHAIN_PARTIAL": 14,
    "CHAIN_AMBIGUOUS": 13,
    "CHAIN_BROKEN": 0,
    "NOT_A_CHAIN": 0
  },
  "6_first_closed": false,
  "7_minimal_missing": [
    "destination_present",
    "manifest_linkage",
    "payload_digest",
    "same_message_id",
    "same_task_id",
    "source_present"
  ],
  "8_six_criteria": "SIX_CRITERIA_DEFINITION_NOT_MECHANICALLY_RECOVERED",
  "9_git_binding": {
    "UNTRACKED": 36,
    "TRACKED_IN_HISTORY": 1,
    "TRACKED_AT_HEAD_EXACT": 3,
    "OUTSIDE_REPO_OR_MISSING": 1
  },
  "10_artifact_byte_bound": 3,
  "11_execution_provenance_bound": 0,
  "12_dirty": {
    "CANONICAL_EVIDENCE": 0,
    "OTHER_EVIDENCE": 192,
    "SOURCE": 0,
    "DOC": 4,
    "BUILD_ARTIFACT": 0,
    "CACHE": 0,
    "OTHER": 0
  },
  "13_affecting_reproducibility": 192,
  "14_need_new_experiment": false,
  "15_next_minimal_action": "evidence solidification（Option B/C 优先），非实验、非 packaging",
  "success_label": "COMPETITION_EVIDENCE_BINDING_BASELINE_CLOSED",
  "l4_raw_evidence_chain_closed": false,
  "elapsed_s": 3.0
}
```

## 结论

- canonical evidence set **41** 个文件；Git binding 分布 `{"UNTRACKED": 36, "TRACKED_IN_HISTORY": 1, "TRACKED_AT_HEAD_EXACT": 3, "OUTSIDE_REPO_OR_MISSING": 1}`
- manifest 分类 `{"SUMMARY_ONLY": 10, "UNRELATED": 32}`
- L4（27 组，已并入 manifest linkage）`{"CHAIN_CLOSED": 0, "CHAIN_PARTIAL": 14, "CHAIN_AMBIGUOUS": 13, "CHAIN_BROKEN": 0, "NOT_A_CHAIN": 0}`；
  **CHAIN_CLOSED = 0** ⇒ 未登记 `L4_RAW_EVIDENCE_CHAIN_CLOSED`
- 最小缺失 linkage：`['destination_present', 'manifest_linkage', 'payload_digest', 'same_message_id', 'same_task_id', 'source_present']`
- six criteria：`SIX_CRITERIA_DEFINITION_NOT_MECHANICALLY_RECOVERED`（不猜）
- **未执行** git add/commit/tag；只生成 solidification plan

`COMPETITION_EVIDENCE_BINDING_BASELINE_CLOSED`（仅代表 binding 现状已机械查清；
不代表 L4 proven、不代表 native OH proven、不代表 competition ready）。**STOP。**
