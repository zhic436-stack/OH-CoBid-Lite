# RC2 · 实验主张并入（两条线收敛的实证基础）

> 本文件把 **OH 线（A2/A3 实验）**的必需主张并入收敛包，使"一个作品"同时承载
> ①OH 实验证据（本文件）与 ②引擎线全链证据（`RC2-ENGINE-EVIDENCE-ADDENDUM.md`）
> 与 ③OpenHarmony 兼容栈证据（L3 复现 + 正式 L4 G3，见追加件 §2b 与索引 Layer 2+/3）。

## 1. 实验配置（逐字来源：`D:\OH-CoBid-Lite\deliverables\作品简介.md` L28）

> 主实验使用 DeepSeek 官方 `deepseek-chat`，固定 `temperature = 0`，在 30 个任务、5 个随机种子、
> 6 组方法上共运行 **900** 次。结果按任务聚合，并使用配对 bootstrap 和 Bonferroni 校正进行比较。

## 2. 主结果表（逐字来源：同上 L30–L35）

| 方法 | 任务成功率 | 未被发现的错误率 | LLM 调用 | 平均 tokens |
|---|---|---|---|---|
| G2 Debate（1 轮） | 1.000 | 0.000 | 6 | 1413.4 |
| **G3 OH-CoBid-Lite** | **1.000** | **0.000** | **1** | **170.0** |

## 3. 冷启动死锁修复（逐字来源：同上 L43）

> 修复前，30 个任务 × 2 个种子的运行中，60 次任务都由同一个 Agent 执行，成功率为 0.9333；
> 修复后，G3 成功率为 **1.0000**，参与分布也不再完全失衡。

## 4. 主张 ↔ 证据 ↔ 不证明什么

| 主张 | 证据 | **不**证明 |
|---|---|---|
| 900 次运行的主实验（6 方法 × 30 任务 × 5 seed） | `D:\OH-CoBid-Lite\deliverables\作品简介.md` + 其原始 results/ | 不证明跨设备；`D:\OH-CoBid-Lite` 的 180/900 runs 在 loopback 上跑 |
| G3 任务成功率 1.000、平均 tokens 170.0 | 同上主结果表 | 不证明 native OpenHarmony 执行 |
| 冷启动死锁修复（0.9333 → 1.0000） | 同上 L43 | 不替代对"机制是否生效"的持续验证 |

## 5. 待核项

- 演示稿校验器要求的 `258` 在 OH 文档中**未匹配到** ⇒ 标注**待核**，不编造（校验器记录见
  `D:\CoBid-Desk\results\competition-rc2-convergence.json` 的 `deck_claim_verification`）。
