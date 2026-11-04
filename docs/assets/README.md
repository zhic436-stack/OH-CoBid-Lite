# docs/assets

本目录放**对外展示与证据**用的二进制件。

## 演示文稿

**当前版是 [`deliverables/OH-CoBid-展示PPT.pptx`](../../deliverables/OH-CoBid-展示PPT.pptx)**（18 页）。

| 文件 | 说明 |
|---|---|
| [`ohcobid-deck-image.pptx`](ohcobid-deck-image.pptx) | **交付版的上游**：17 页纯渲染图，版式由外部设计。交付版在它基础上加了一页，并做了内容校对。 |

**改 PPT 的流程**：图片重导会清空文字，所以内容源单独放在
[`tools/deck-content.json`](../../tools/deck-content.json)，写完跑一次
`python tools/apply_deck_text.py` 写回备注页与图片 alt。
详见该脚本开头的说明。

### 这两份是什么、不是什么

**是**：产品展示 PPT，不是比赛答辩模板。答辩用模板另做（内容稿见
[`../review/PPT-TEMPLATE-CONTENT.md`](../review/PPT-TEMPLATE-CONTENT.md)）。

**不是**：不是本项目所有数字的权威来源。PPT 里的每个数字都能追到
[`../../results/`](../../results/)，以仓库数据为准。

### 上游图里的一处已知措辞问题

**第 9 页（异构认知）的图内文字不准确**：

> 图上写：「异构组 = Critic 与 Planner 取不同模型家族……本页是它在真实模型上的首次实测」

`engine/team_builder.py` 里确实有 Critic/Planner 家族分离约束，但它没跑过；
实际跑的异构实验是 `agent_A=deepseek / agent_B=glm / agent_C=gpt`，**不是 Critic/Planner 分家**。

正确说法见 [`../review/PPT-TEMPLATE-CONTENT.md`](../review/PPT-TEMPLATE-CONTENT.md) 第一节。
图是外部设计交付的成品，所以保留了原图；**要改就得重做第 9 页的图**，改文字无效（图是位图）。

## 其他文件

`architecture.*`、`banner.*`、`demo_0*.png`、`deck-*.png`、`check-s10.png` 等为
架构图、横幅、演示截图与对照表，均被 `README.md` 或 `docs/*.md` 引用。
