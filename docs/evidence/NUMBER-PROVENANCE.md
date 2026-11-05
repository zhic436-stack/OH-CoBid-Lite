# 数字出处表（对外引用前必读）

**规则：仓库里的对外数字只允许来自下表两个来源之一；引用时必须写明是 A 还是 B。绝不允许把两套混用。**

## 源 A · `results/phase2A_baseline_v1/summary.json`

配置：30 个任务 × 6 组方法 × **1 个 seed** = **180 次**运行。字段来自该文件原文（`runs / task_success_rate / mean_llm_calls / mean_total_tokens`）。

| 方法 | runs | 任务成功率 | 平均 LLM 调用 | 平均 tokens |
| --- | --- | --- | --- | --- |
| `G0_single` | 30 | 0.9333 | 1 | 127.0 |
| `G1_independent` | 30 | 0.9333 | 3 | 536.3 |
| `G2_debate` | 30 | 0.9667 | 6 | 1410.1 |
| **`G3_ohcobid_full`** | 30 | **0.9333** | 1 | 126.6 |
| `G3_ohcobid_no_calibration` | 30 | 0.9333 | 1 | 127.0 |
| `G3_ohcobid_no_cross_check` | 30 | 0.9333 | 1 | 126.9 |

## 源 B · `deliverables/作品简介.md`（第 32–35 行的主结果表）

**底层数据文件：`results/real_5seeds_explore.json`** —— 2026-10-25 逐项核对过：

| 方法 | 作品简介 | `real_5seeds_explore` |
| --- | --- | --- |
| G0 | 0.933 / 0.067 / 1 / 129.1 | 0.9333 / 0.0667 / 1 / **129.13** |
| G1 | 0.927 / 0.073 / 3 / 522.5 | 0.9267 / 0.0733 / 3 / **522.51** |
| G2 | 1.000 / 0.000 / 6 / 1413.4 | 1.0 / 0.0 / 6 / **1413.44** |
| G3 | 1.000 / 0.000 / 1 / 170.0 | 1.0 / 0.0 / 1 / **169.96** |

**四项全部吻合 ⇒ 源 B 就是 `real_5seeds_explore`（exploration 开）。**

> **同一批 900 次还有另一个版本 `results/real_5seeds_main.json`（exploration 关）**，
> 其中 **G3 = 0.9333、129.1 tokens**（与单 Agent 持平）。
> **两个版本都在仓库里，差别全部来自 exploration 开关** —— 见
> [`MAIN-EXPERIMENT-TWO-RUNS.md`](../results/MAIN-EXPERIMENT-TWO-RUNS.md)。
> **对外引用必须写明是哪一个**，不能笼统说「900 次主实验」。

配置：30 个任务 × 5 个随机种子 × 6 组方法 = **900 次**运行；`deepseek-chat`、`temperature = 0`；配对 bootstrap + Bonferroni。

| 方法 | 任务成功率 | 未被发现的错误率（分母=全部运行） | **错误中未检出** | LLM 调用 | 平均 tokens |
| --- | --- | --- | --- | --- | --- |
| G0 单 Agent | 0.933 | 0.067 | **1.0000**（10/10 全漏） | 1 | 129.1 |
| G1 独立多 Agent | 0.927 | 0.073 | **1.0000**（11/11 全漏） | 3 | 522.5 |
| G2 Debate（1 轮） | **1.000** | 0.000 | **—（零错误）** | 6 | 1413.4 |
| **G3 OH-CoBid-Lite** | **1.000** | **0.000** | **—（零错误）** | 1 | **170.0** |

> **G2 / G3 的 `0.000` 是「根本没有错误」，不是「错误被检出了」** ——
> 它们成功率是 1.000，错误数是 0。
> **「0 个错误里 0 个未检出」不是比例**，所以新口径下这两格填 `—` 而不是 0。
> 这一步很重要：把「零错误」和「零漏检」写成同一个 0.000，会让人以为检出力满格。
>
> G0/G1 的 `0.067 / 0.073` 才是「全部运行分母」；换成「错误中未检出」都是 **1.0000**。
> 完整说明见 [`UNDETECTED-ERROR-TWO-DENOMINATORS.md`](../results/UNDETECTED-ERROR-TWO-DENOMINATORS.md)。

## 两套数据的角色不同（已用仓库原文查证，不是矛盾）

**源 A 是 Phase 2A 的"单 seed 管线复现轮"，不是效果对照实验。** 证据是仓库里它自己的预登记与报告：

> `docs/results/PHASE2A-REPORT.md`（2026-09-16）第 1 节：
> 「通信底座冻结（tag `bridge-channel-v1.0-verified`）之后，验证**在冻结实验管线下 G3 协商算法能否稳定复现**，
> 并产出**可追溯的 baseline artifact**。**本轮不承担科学结论，科学结论由 900 runs 多 seed 主实验承担。**」

> `docs/results/PHASE2A-REGISTRATION.md`（跑前登记，跑完未改）：
> 「通信底座冻结之后，**在固定实验环境下 G3 协商算法能否稳定复现**，即实验管线的可信度，
> **而不是重新发表统计结论（那由 900 runs 主实验承担）**。」

| 项 | 源 A | 源 B |
| --- | --- | --- |
| 角色 | **管线复现轮**（可追溯 baseline artifact） | **科学结论**（主实验） |
| 日期 | 2026-09-16 | 其后（A2/A3 一轮） |
| 规模 | 30 任务 × 6 方法 × **1 seed** = 180 次 | 30 × 6 × **5 seed** = 900 次 |
| 冻结配置 | `frozen_phase2A_v1.json` | `frozen_v1.json`（seeds `[0,1,2,3,4]`） |
| 能否用来主张 G3 增益 | **不能**（本轮不承担科学结论） | 能（需按源 B 原文引用） |

**剩余的事实（不粉饰）**：在源 A 那次配置下，`G3_ohcobid_full` 的任务成功率 **0.9333，与 `G0_single` 持平**。
这不构成对源 B 的反驳（两者角色、seed 数、配置不同），但也**不能**被引用为"机制有效"的证据。
**对外一律只引用源 B 主张增益；引用源 A 时只讲"管线可复现"。**

## 其它数字的出处

| 数字 | 出处 |
| --- | --- |
| 闭包审计 **24 / 24** | `engine/EVIDENCE-RUNS/r191/closure-24of24.log` |
| L3 `verified = true` | `adapters/ohos/evidence/qemu-runs/l3-report.json` |
| L4 `criteria_passed = true`（mock 决策） | `results/l4-dsoftbus-formal-20261006.json` |
| 异议率 `objection_rate = 0.0333`；`mean_llm_calls = 1` | `results/objection_v1/objection_v1.json` |
| 全仓 410 个 `.py`（含 153 个驱动脚本）· `engine/` 43,770 行 · 152 个测试文件 · 165 篇文档 | `engine/` 实测（命令见 `docs/evidence/CLAIM-EVIDENCE-MATRIX.md`） |
| 缓存命中率 | **无出处**（供应商 15 次调用 0 次返回 `cached_tokens`）⇒ 一律写 `unknown` |
