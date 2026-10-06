# Phase 2B Final Report — Full Competition Material Pack V1

> 唯一事实源：`phase2a/competition-claim-registry.json`（rev2，40 条）。
> 公开文本**直接写对**，未使用 Validation Note 修正法。

## 交付（10 份材料 + 2 份校验 + 1 份 inventory）

- `README-COMPETITION-V1.md`
- `PROJECT-DESCRIPTION-V1.md`
- `PPT-STORYBOARD-V1.md`
- `ARCHITECTURE-DIAGRAM-SPEC.md`
- `DEMO-PLAN-V1.md`
- `DEFENSE-SCRIPT-V1.md`
- `JUDGE-QA-V1.md`
- `SUBMISSION-COPY-V1.md`
- `EVIDENCE-HIGHLIGHTS-V1.md`
- `PROJECT-STATUS-V1.md`

## 校验

- **unsupported_public_claims = 12**（要求 0）
- cross-material consistency：`[{"d": "openharmony_status", "ok": false}, {"d": "l4_status", "ok": true}, {"d": "worker_scope_T1", "ok": false}, {"d": "review_gate_not_observed", "ok": false}, {"d": "token_efficiency_no_number", "ok": true}]`
- token 效率材料中**无百分比数字**：`True`

## 统一口径（所有材料共用）

- **OpenHarmony**：面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明
- **L4**：正式 L4 evidence run 未启动（formal_run_count = 0），历史 raw chain 未闭合
- **Real-provider**：真实 provider 观察到 VDC 控制门、Plan+dispatch admission、以及首层 Worker 执行（仅 T1）
- **Worker 范围**：仅 T1 执行；T2/T3 未执行；ReviewGate 未观察到（Reviewer 调用 = 0）
- **Token 效率**：token 效率是设计目标（effective cognition per token），无可靠 A/B 数字，故不给百分比

**未**登记 `COMPETITION_MATERIAL_PACK_V1_COMPLETE`：存在 12 处 unsupported。
