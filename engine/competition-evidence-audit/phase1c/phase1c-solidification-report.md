# Phase 1C — Evidence Solidification & Provenance Freeze

> 授权：Phase 1C（一次授权，自主执行完毕）。`real_provider_calls=0`｜`new_experiments=0`｜
> `full_repo_rescan=0`｜`full_log_rescan=0`｜`full_evidence_rescan=0`｜`OH_repo_writes=0`。
> 耗时 3.9s。

## 1. 机械矛盾已拆开（§4）

- `UNTRACKED`（1B）的含义是"**Git history 中找不到该 exact bytes**"，
  与 `git status` 的 untracked / ignored 是**不同问题**。
- 逐文件只读分类结果：`{"IGNORED": 36, "TRACKED_HISTORY_EXACT": 1, "TRACKED_HEAD_EXACT": 3, "OUTSIDE_REPO": 1}`
- 由于 canonical evidence 多为 **IGNORED / UNTRACKED_VISIBLE**，
  它们**不会**出现在 `status --porcelain` 中 ⇒ 这正是
  "41 中 36 UNTRACKED" 与 "dirty 192 中 0 CANONICAL" **同时成立且不矛盾**的原因。

## 2. artifact-byte-bound 定义修正（§6）

新定义：`ARTIFACT_BYTE_BOUND = TRACKED_HEAD_EXACT + TRACKED_HISTORY_EXACT`。
1B 的 `TRACKED_IN_HISTORY = 1` 已逐字节复核：**精确匹配（计入）**
⇒ artifact-byte-bound = **4**。

## 3. Bundle

- object（去重后）**40**｜总 bytes **120874**｜skip 0
- **复制完整性：source_sha256 == bundle_sha256，全部通过**
- bundle_id = **`COMPETITION_EVIDENCE_BUNDLE_V1:a24fd015284370cc1c0bef52a10e64f1b9f682ffbfc7618c3413c54f1cf041c9`**
- claim 状态**未变**（复制不升级任何 claim）；三条 PROVEN 仍限 `COBID_DESK_ORCHESTRATION`

## 4. 明确未做

未 `git add`/`commit`/`tag`；未迁移证据；未跑实验；未改 README；未开始 packaging。
`OH_REPO_MUTATED_BY_PHASE1C = false`（HEAD/branch/dirty-set 三者一致）。

`COMPETITION_EVIDENCE_BUNDLE_V1_SOLIDIFIED`。**STOP。**
