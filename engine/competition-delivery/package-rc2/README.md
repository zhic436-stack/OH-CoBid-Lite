# CoBid — Competition Package V1 (staging)

_staging only — 未上传、未提交任何比赛平台。_

| 目录 | 内容 |
|---|---|
| `presentation/` | 演示文稿（.pptx / .html / .md source） |
| `visuals/` | 架构图 / VDC 状态流 / 执行流水线 / 三层关系（SVG + PNG） |
| `demo/` | 可操作 demo 包（3 模式 + runbook + fallback + 屏幕脚本） |
| `submission/` | 最终报名文案候选 + 答辩 Cheat Sheet |
| `evidence-cards/` | 展示用证据卡（事实来自冻结 registry） |
| `docs/` | Phase 2B 材料（README / 说明书 / 状态 / 证据亮点 / Q&A …） |
| `internal-validation/` | 校验与裁定（含 2B adjudication ledger） |


# Phase 2C Final Report — Artifact Production & Demo Productization

> 阶段内自闭环。`provider_calls = 0`｜未改 OH repo｜未改 production architecture。

## 交付

- **Presentation**：`D:/CoBid-Desk/competition-delivery/package-v1/presentation/CoBid-Competition-Presentation-V1.pptx`（生成成功）｜HTML deck｜Markdown source
  - PDF 未生成：本环境无 LibreOffice/PowerPoint 转换器（不伪造 PDF）
- **Visuals**：SVG 4 张；PNG ['architecture-overview.png', 'vdc-state-flow.png', 'execution-pipeline.png', 'openharmony-three-layer.png']
- **Demo**：`demo/`（README / run_demo.py / demo_config.json / operator-runbook.md /
  expected-output.md / fallback-plan.md / DEMO-SCREEN-SCRIPT.md）；三模式自检 `{'A': {'rc': 0, 'screens': 162, 'has_boundary': True, 'ok': True}, 'B': {'rc': 0, 'screens': 152, 'has_boundary': True, 'ok': True}, 'C': {'rc': 0, 'screens': 144, 'has_boundary': True, 'ok': True}}`
- **Submission**：SUBMISSION-COPY-FINAL-CANDIDATE.md（50/100/200/500/1000，含实际字符数）
- **Defense**：DEFENSE-CHEATSHEET.md
- **Evidence cards**：3 张
- **Staging package**：`D:/CoBid-Desk/competition-delivery/package-v1`（38 个文件）

## 2B 封口（adjudication ledger）

raw lexical findings = **12**｜adjudicated false positives = **12**｜
true unsupported = **0**｜效果口径 `effective_known_unsupported_public_claims = 0`
（**未修改 raw 输出，未隐藏 raw 12**）

## Public claim final pass

6 个敏感维度 targeted check：problems = **3** ⇒ `NEEDS_WORDING_FIX`

## 口径（全材料一致）

- one-liner：让认知不同的 AI 保持独立判断，但仍然能够形成可执行的共同决策。
- OpenHarmony：面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明
- L4：正式 L4 G3 **已于 2026-10-06 执行并 verified**（mock 决策，`criteria_passed=true`、`problems=[]`；证据 `adapters/ohos/evidence/qemu-runs/20261006-100822-l4`）
- Worker（历史回放）：仅 T1 执行；T2/T3 未执行；ReviewGate 未观察到 —— 但 **r191 全链**：T1–T4 全 DONE → canonical PROJECT SUCCESS → 冻结闭包 R1–R11 **24/24**（ReviewGate 真实裁决 reviewer=[1,1,1,1]）
- Token：token 效率是设计目标（effective cognition per token），无可靠 A/B 数字，故不给百分比（**已降为第四创新点**，首屏不再作卖点）

## 边界

OH HEAD `121f9506fb31b418028dee655e293e118d56c171` 未变；未修改正式 README / 未提交任何平台。
