# docs/assets

本目录放**对外展示与证据**用的二进制件。

## 演示文稿

> ⚠️ **2026-10-27 更新**：下面三份 PPT **内容都已过期** ——
> 它们是重定位之前的稿子，缺原生层（2,941 行 C）、形式化验证（TLA+）、对抗测试。
> **当前版是** [`deliverables/OH-CoBid-展示PPT-17页.pptx`](../../deliverables/OH-CoBid-展示PPT-17页.pptx)
> （由 `python tools/build_deck.py` 生成）。下面三份**仅留档，不要拿去提交**。

| 文件 | 说明（**旧版，仅留档**）|
|---|---|
| [`ohcobid-deck-image.pptx`](ohcobid-deck-image.pptx) | 旧版（仅留档）· 17 页纯渲染图，版式由外部设计。 |
| [`OH-CoBid-deck.pptx`](OH-CoBid-deck.pptx) | 旧版（仅留档）· 14 页早期简版，`tools/make_deck.py` 的输出。 |
| [`ohcobid-deck-text.pptx`](ohcobid-deck-text.pptx) | 旧版（仅留档）· 17 页可检索文字版。 |

### 这两份是什么、不是什么

**是**：产品展示 PPT，不是比赛答辩模板。答辩用模板另做（内容稿见
[`../PPT-TEMPLATE-CONTENT.md`](../review/PPT-TEMPLATE-CONTENT.md)）。

**不是**：不是本项目所有数字的权威来源。PPT 里的每个数字都能追到
[`../../results/`](../../results/)，以仓库数据为准。

### 已知待修（诚实记录）

**第 9 页（异构认知）有一处措辞不准确**：

> 现状：「异构组 = Critic 与 Planner 取不同模型家族……本页是它在真实模型上的首次实测」

`engine/team_builder.py` 里确实有 Critic/Planner 家族分离约束，但**它没跑过**；
我们跑的异构实验是 `agent_A=deepseek / agent_B=glm / agent_C=gpt`，**不是 Critic/Planner 分家**。

正确说法见 [`../PPT-TEMPLATE-CONTENT.md`](../review/PPT-TEMPLATE-CONTENT.md) 第一节。
**本次上传保留了现状图，因为这是外部设计交付的成品；修正版在模板版里做。**

## 其他文件

`architecture.*`、`banner.*`、`demo_0*.png`、`deck-*.png`、`check-s10.png` 等为
架构图、横幅、演示截图与对照表，均被 `README.md` 或 `docs/*.md` 引用。
