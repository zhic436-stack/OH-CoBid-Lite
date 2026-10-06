# SUBMISSION READY CHECKLIST（收敛后，只剩人工/授权动作）

> 唯一提交物：competition-delivery/package-rc2（FROZEN_ACCEPTED；rc1 逐字节保留）。
> 状态：两条线均已做好（引擎线 r191 全链 + 闭包 24/24；鸿蒙线 L3 复现 + 正式 L4 G3 verified）。

## 1. 推送（需你执行；我未触碰任何远端）
`
cd D:\\OH-CoBid-Lite
git log --oneline origin/codex/l4-submission-hardening..HEAD   # 查看待推送提交（实测 8 个）
git push origin codex/l4-submission-hardening
`
已做：秘密扫描 0 命中（sk-/api key/Bearer/.env 变量名）；推送前建议：git diff --stat origin/codex/l4-submission-hardening..HEAD 过一眼范围（仅 adapters/ohos/**、results/l4-*、docs/execution_status.md）。

## 2. 上传/提交（需你的账号与授权）
- 提交物：D:\\CoBid-Desk\\competition-delivery\\package-rc2（内含 SUBMISSION-INDEX / submission copy / presentation / demo / evidence-cards / MANIFEST）。
- 平台表单与字数：见 submission/SUBMISSION-COPY-FINAL-CANDIDATE.md 与 docs/SUBMISSION-COPY-V1.md 的 50/100/200/500/1000 字档。
- **不要**上传 package-rc1（已冻结、被 rc2 取代）与 D:\\CoBid-ProjectRuns（本地运行证据）。

## 3. 人工视觉 QA（PPT）
- 目标：package-rc2/presentation/CoBid-Competition-Presentation-V1.pptx（13 页；第 13 页为本轮新增的实验表 + 三层状态页）。
- 检查项：第 13 页表格字号/换行、与既有 12 页风格一致、无溢出。
- 如需 PDF：需先安装外部 renderer（rc1 起挂账）。

## 4. 提交前最后三查（我可随时代跑）
- MANIFEST 逐文件 sha256 复核 = 0 处不符（当前已通过）。
- demo A/B/C 
c=0（当前已通过）。
- 禁用表述扫描 0 命中（当前已通过）。
