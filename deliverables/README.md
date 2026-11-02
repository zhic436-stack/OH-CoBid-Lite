# 提交材料

> 赛事要求：仓库内放置**参赛作品简介**、**项目文档**、**PPT**。
> 这一页告诉你**交哪几份、用哪个格式**，以及哪些是过程稿不要交。

---

## 一、必交三件

| # | 要交的 | 交这个文件 | 说明 |
|---|---|---|---|
| 1 | **参赛作品简介** | [`作品简介.md`](作品简介.md)（50 KB）<br>[`作品简介.docx`](作品简介.docx)（61 KB） | 两种格式内容一致，docx 便于评审查阅 |
| 2 | **项目文档** | [`开发设计文档-赛道一.md`](开发设计文档-赛道一.md)<br>[`开发设计文档-赛道一（脱敏）.docx`](开发设计文档-赛道一（脱敏）.docx)（601 KB） | 首页是一页纸（定位 / 三项创新 / 三个机制证据 / 四层边界），后面是完整设计文档与参赛信息 |
| 3 | **答辩 PPT** | [`OH-CoBid-答辩PPT-赛道一官方模板.pptx`](OH-CoBid-答辩PPT-赛道一官方模板.pptx)（14 页）| **用赛事给定模板做的**（OpenAtom / OpenHarmony 版式）。六节：背景 / 创新 / 技术实现 / 结果 / 演示 / 收尾 |
| 4 | **展示 PPT** | [`OH-CoBid-展示PPT-17页.pptx`](OH-CoBid-展示PPT-17页.pptx)（17 页，5.4 MB）| **视觉设计版**，深色主题。与答辩 PPT 不重复 |

**参赛信息**

| 项 | 内容 |
|---|---|
| 赛题 | 面向 OpenHarmony 的多 Agent 自主协商系统 |
| 赛道 | 2026 开源鸿蒙大学生创新大赛 · 赛道一（系统与技术创新）|
| 团队 | 倾城似海 |
| 仓库账号 | `zhichen1024` |
| 学校 / 队长姓名 | 见报名信息（仓库公开，故不落真名）|

---

## 二、可选补充

| 文件 | 是什么 |
|---|---|
| [`项目文档.md`](项目文档.md)（490 行）| 更偏传统软件工程章节（概述 / 需求 / 设计 / 实现 / 实验 / 结果）。**与上面的开发设计文档互补，不是重复** |
| [`方法论-从共识驱动到冲突驱动.md`](方法论-从共识驱动到冲突驱动.md) | 立意与方法论，适合答辩开场 |
| [`DEMO-CARD.md`](DEMO-CARD.md) | 三十秒演示卡 |
| [`HAP-INSTALL.md`](HAP-INSTALL.md) | 装机与验签步骤 |
| [`视频脚本.md`](视频脚本.md) | 演示视频脚本（视频另行提交）|

## 三、可安装的应用

| 文件 | 用途 |
|---|---|
| [`OH-CoBid-Lite-terminal-signed.hap`](OH-CoBid-Lite-terminal-signed.hap) | **主应用**，已签名，可直接安装 |
| [`OH-CoBid-Lite-terminal-unsigned.hap`](OH-CoBid-Lite-terminal-unsigned.hap) | 只用于复现构建 |
| [`OH-CoBid-Lite-terminal-debug-signed.hap`](OH-CoBid-Lite-terminal-debug-signed.hap) | 调试签名版 |
| [`OH-CoBid-Lite-consumer-fixture-signed.hap`](OH-CoBid-Lite-consumer-fixture-signed.hap) | 复用演示：另一个包名的 app，一行依赖接入 |

验签命令与装机步骤见 [`HAP-INSTALL.md`](HAP-INSTALL.md)。

## 四、**不要交的**

| 文件 / 目录 | 为什么不交 |
|---|---|
| `converged-submission-rc2/` | 10 月 6~25 日的旧完整包，**已被本页列出的当前版取代** |
| `开发设计文档.md`（113 行）| 早期短稿，已被 `开发设计文档-赛道一.md` 取代 |
| [`报名文案-多长度.md`](报名文案-多长度.md) | 报名用文案，不是评审材料 |
| [`第三轮评审12条落实报告.md`](第三轮评审12条落实报告.md) | **内部整改报告**，把缺陷清单摊给评委看没有意义 |
| [`提交材料检查报告.md`](提交材料检查报告.md) | 同上，内部自查记录 |
| `figures/` | 插图源文件，正文已内嵌 |

---

## 五、仓库里还有哪些证据

评审如果需要核数据，不在本目录，在这几处：

| 想核什么 | 去哪 |
|---|---|
| 七个评审维度的证据索引 | [`../docs/review/COMPETITION-EVIDENCE-MATRIX.md`](../docs/review/COMPETITION-EVIDENCE-MATRIX.md) |
| 每个数字的出处 | [`../docs/evidence/NUMBER-PROVENANCE.md`](../docs/evidence/NUMBER-PROVENANCE.md) |
| 异议生命周期的边界与故障注入 | [`../docs/evidence/VDR-GATE-AUDIT.md`](../docs/evidence/VDR-GATE-AUDIT.md) |
| DSoftBus 四种网络模式的原始日志 | [`../docs/OPEN-ITEMS.md`](../docs/OPEN-ITEMS.md) |
| 实验原始输出 | [`../results/`](../results/) |
