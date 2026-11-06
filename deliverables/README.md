# 提交材料

2026 开源鸿蒙大学生创新大赛 · 赛道一（系统与技术创新）

| 项 | 内容 |
| --- | --- |
| 赛题 | 面向 OpenHarmony 的多 Agent 自主协商系统 |
| 团队 | 倾城似海 |
| 仓库 | `atomgit.com/zhichen1024/OH-CoBid-Lite` |

---

## 参赛作品简介

| 文件 | 说明 |
| --- | --- |
| [`作品简介.md`](作品简介.md) | 网页可直接阅读 |
| [`作品简介.docx`](作品简介.docx) | 同一内容，便于评审在本地查看 |

## 项目文档

| 文件 | 说明 |
| --- | --- |
| [`开发设计文档-赛道一.docx`](开发设计文档-赛道一.docx) | **按赛事给定模板排版**：官方封面、目录、三级标题样式。正文 21 页 |
| [`开发设计文档-赛道一.md`](开发设计文档-赛道一.md) | 同一内容的 Markdown 源，含内嵌截图 |

文档结构按模板：1 简介（背景 / 目的）→ 2 设计描述（总体设计 / 实现思路 / 系统结构 /
模块功能 / 业务流程 / 接口 / UI 设计）→ 3 其他（成员分工 / 困难与思考 / 参考）。

模板原件在 [`templates/赛道一-开发设计文档-官方模板.docx`](templates/赛道一-开发设计文档-官方模板.docx)。

## 答辩 PPT

[`OH-CoBid-答辩PPT-赛道一官方模板.pptx`](OH-CoBid-答辩PPT-赛道一官方模板.pptx)，14 页。

按赛事指定版式（开放原子开源基金会 / OpenHarmony 页眉），六节：
项目背景 → 方案与创新点 → 技术实现 → 实验结果 → 作品演示 → 收尾。

## 展示 PPT

[`OH-CoBid-展示PPT.pptx`](OH-CoBid-展示PPT.pptx)，18 页。

深色主题，四章结构：问题 / 方法 / 证据 / 落地。与答辩 PPT 内容不重复。

## 演示视频

[`OH-CoBid-Lite-演示视频.mp4`](OH-CoBid-Lite-演示视频.mp4)，49 秒，1920×1080 / 30fps，6.7 MB。

**内容**：一句定位 → 现场跑一次协商（`tools/demo_g3.py`，离线 0.6 秒）→
证据可重算（`tools/verify_evidence.py --tamper`，篡改被拒）→ 三个数字 → 边界。

赛制要求「项目视频**或** PPT」，本作品**两样都交了**。


## 可安装应用

| 文件 | 用途 |
| --- | --- |
| [`OH-CoBid-Lite-terminal-signed.hap`](OH-CoBid-Lite-terminal-signed.hap) | 主应用，已签名 |
| [`OH-CoBid-Lite-terminal-unsigned.hap`](OH-CoBid-Lite-terminal-unsigned.hap) | 复现构建用 |
| [`OH-CoBid-Lite-terminal-debug-signed.hap`](OH-CoBid-Lite-terminal-debug-signed.hap) | 调试签名版 |
| [`OH-CoBid-Lite-consumer-fixture-signed.hap`](OH-CoBid-Lite-consumer-fixture-signed.hap) | 复用演示：另一个包名的应用，一行依赖接入 |

装机、验签与 sha256 见 [`HAP-INSTALL.md`](HAP-INSTALL.md)。

## 其他材料

| 文件 | 内容 |
| --- | --- |
| [`项目文档.md`](项目文档.md) | 传统软件工程章节（概述 / 需求 / 设计 / 实现 / 实验 / 结果） |
| [`设计说明.md`](设计说明.md) | 设计取舍：为什么不用多轮 Debate、架构分几层、哪些部分尚未实现 |
| [`方法论-从共识驱动到冲突驱动.md`](方法论-从共识驱动到冲突驱动.md) | 立意与方法论 |

---

## 数据与证据

| 想核什么 | 位置 |
| --- | --- |
| 七个评审维度的证据索引 | [`../docs/review/COMPETITION-EVIDENCE-MATRIX.md`](../docs/review/COMPETITION-EVIDENCE-MATRIX.md) |
| 每个数字的出处 | [`../docs/evidence/NUMBER-PROVENANCE.md`](../docs/evidence/NUMBER-PROVENANCE.md) |
| 异议生命周期的边界与故障注入 | [`../docs/evidence/VDR-GATE-AUDIT.md`](../docs/evidence/VDR-GATE-AUDIT.md) |
| DSoftBus 四种网络模式的原始日志 | [`../docs/OPEN-ITEMS.md`](../docs/OPEN-ITEMS.md) |
| 端到端点击截图（真实点击 → 请求 → 界面更新）| [`../docs/evidence/E2E-CLICK-EVIDENCE.md`](../docs/evidence/E2E-CLICK-EVIDENCE.md) |
| 鸿蒙侧适配与运行证据 | [`../docs/device/HARMONYOS-EVIDENCE.md`](../docs/device/HARMONYOS-EVIDENCE.md) |
| 实验原始输出 | [`../results/`](../results/) |
