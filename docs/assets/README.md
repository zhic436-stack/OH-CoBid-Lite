# docs/assets

本目录放**对外展示与证据**用的二进制件。

## 演示文稿

| 文件 | 说明 |
|---|---|
| [`OH-CoBid-展示-图片版.pptx`](OH-CoBid-展示-图片版.pptx) | **产品展示版 · 正式**（17 页，每页一整张渲染图）。版式设计由外部完成，用于现场演示。 |
| [`OH-CoBid-deck.pptx`](OH-CoBid-deck.pptx) | **早期简版（14 页）**，`tools/make_deck.py` 的输出。**不是对外展示版**，仅作自动生成脚本的示例保留。 |
| [`OH-CoBid-展示-文字版.pptx`](OH-CoBid-展示-文字版.pptx) | 同一套内容的**可检索文字版**（17 页，含可选中文本），便于检索与二次编辑。 |

### 这两份是什么、不是什么

**是**：产品展示 PPT，不是比赛答辩模板。答辩用模板另做（内容稿见
[`../PPT-TEMPLATE-CONTENT.md`](../PPT-TEMPLATE-CONTENT.md)）。

**不是**：不是本项目所有数字的权威来源。PPT 里的每个数字都能追到
[`../../results/`](../../results/)，以仓库数据为准。

### 已知待修（诚实记录）

**第 9 页（异构认知）有一处措辞不准确**：

> 现状：「异构组 = Critic 与 Planner 取不同模型家族……本页是它在真实模型上的首次实测」

`engine/team_builder.py` 里确实有 Critic/Planner 家族分离约束，但**它没跑过**；
我们跑的异构实验是 `agent_A=deepseek / agent_B=glm / agent_C=gpt`，**不是 Critic/Planner 分家**。

正确说法见 [`../PPT-TEMPLATE-CONTENT.md`](../PPT-TEMPLATE-CONTENT.md) 第一节。
**本次上传保留了现状图，因为这是外部设计交付的成品；修正版在模板版里做。**

## 其他文件

`architecture.*`、`banner.*`、`demo_0*.png`、`deck-*.png`、`check-s10.png` 等为
架构图、横幅、演示截图与对照表，均被 `README.md` 或 `docs/*.md` 引用。
