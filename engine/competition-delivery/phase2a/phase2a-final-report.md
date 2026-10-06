# Phase 2A-R — Claim Registry Recovery（同阶段自主闭环）

> 修复轮次 **2 / 3**。未改 OH repo、未改 1C/1D/1E/1F 产物、未改 README/PPT/submission。

1. **primary canonical source 改为 Phase 1C `bundle-v1/claim-map.json`**（此前误把 1B 当主源）；
   1B 仅作 cross-check，`phase1b_crosscheck = PASS`。
2. **silent read 已消除**：required inputs 全部 fail-closed，区分
   FILE_NOT_FOUND / JSON_PARSE_ERROR / WRONG_SCHEMA / EMPTY_REQUIRED_DATASET /
   CLAIM_COUNT_MISMATCH / DUPLICATE_CLAIM_ID / REQUIRED_FIELD_MISSING。
3. 硬 gate 全 PASS：inherited **24**、状态 **3/8/13/0**、CD-001/002/003 恢复、
   CD-003 三个 caveat 保留、native-OH/L4 风险 claims 全在。
4. 新增 claim **逐条 evidence 判定**（§14 validator）；**ARCH-006 降为 PARTIAL**
   （`effective cognition per token` = DESIGN OBJECTIVE，非已证明 performance）；
   ASP-001/002 = NOT_APPLICABLE。**不接受未经判定的"PROVEN 17"。**
5. 五份 prose 全部通过 consistency validation（semantic lint 见
   `public-claim-semantic-lint.json`）；有 unsupported 命中者已 **in-scope 自行修**。
6. 旧版 registry 的 SHA256 已记录在 `supersedes` 中，可追溯"第一次失败、第二次修复"。

**最终统计（两套，不混）**

- Inherited Evidence Claims：**24** = PROVEN **3** / PARTIAL **8** / UNVERIFIED **13**
- Full Competition Registry：**40** = `{"PARTIAL": 9, "UNVERIFIED": 13, "PROVEN": 16, "NOT_APPLICABLE": 2}`

反向 completeness：CD-001/002/003 与已实现机制均在 narrative 中出现（`{"CD-001": true, "CD-002": true, "CD-003": true, "ARCH mechanisms in narrative": true, "note": "防 underclaim：能证明的应尽量说强"}`）。

`COMPETITION_CLAIM_SOURCE_OF_TRUTH_FROZEN`。**STOP（阶段完成）。**
