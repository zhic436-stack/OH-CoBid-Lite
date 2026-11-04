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

| 文件 | 是什么 | 被谁引用 |
|---|---|---|
| `architecture.png` · `architecture.svg` | 模块与功能全图（14 模块 / 56 功能点）| `README.md` |
| `banner.svg` | 仓库横幅 | `README.md` 顶部 |
| `vdr-lifecycle.svg` · `vdr-lifecycle-ppt.svg` | 异议生命周期状态机图（正文用 / PPT 用）| `README.md` |
| `demo_01_overview.png` · `demo_03_vdr_lifecycle.png` · `demo_04_lock_disputed.png` | 演示截图 | `docs/process/prep/PITCH-5MIN.md` · `docs/engineering/VIDEO-FRAME-AUDIT.md` |
| `device-offline-demo.png` | 设备侧离线演示 | `docs/evidence/` |
| `check-s10.png` | 对照表截图 | `docs/evidence/E2E-CLICK-EVIDENCE.md` |
| `emulator-ohcobid.jpg` · `emulator-appevent-l3-20261026.jpeg` | 模拟器上真机运行的留证 | `docs/FAQ.md` |
| `ohcobid-demo.mp4` | 演示视频（1920×1080 / 45.9s / 30fps，**无音轨**）| `deliverables/README.md` |

**每一份都被某份文档显式引用** —— 没有「放着备用」的文件。
没被引用的在清理时删掉了（`banner.png` / `deck-contact-sheet.png` /
`demo_02_negotiation.png` / `vdr-lifecycle-light.svg` 四个）。

如果新增了图但还没被引用，**要么马上在文档里用上，要么别提交**。

## 重新生成演示视频

```bash
python tools/make_demo_v3.py     # 输出 docs/assets/ohcobid-demo.mp4
```

需要 Pillow + numpy + ffmpeg（ffmpeg 在 PATH 上）。约 45 秒成片，渲染十几分钟。

**诚实说明**：仓库里**没有**任何脚本能逐字节重现现在这份 `ohcobid-demo.mp4`。
`make_demo_v3.py` 是留在仓库里的那一版，重渲出来是 **45.80s / 4.1 MB**，
而交付的那份是 **45.90s / 5.1 MB** —— 设计一致，但不是同一次渲染。

曾经有 5 个视频生成器和 4 个配乐生成器（v2 / v3 / video / animation / manim +
music / music_dj / music_fit / soundtrack），是同一个交付物的不同尝试。
2026-11-05 清掉了除 v3 以外的 8 个：它们的输出路径全都不存在，
其中 4 个配乐脚本对应的音轨在成片里根本没有（成片只有 1 条 `vide` 轨道）。
需要时可以从 git 历史取回。
