# 数字出处表（对外引用前必读）

**规则：仓库里的对外数字只允许来自下表两个来源之一；引用时必须写明是 A 还是 B。绝不允许把两套混用。**

## 源 A · `results/phase2A_baseline_v1/summary.json`

配置：30 个任务 × 6 组方法 × **1 个 seed** = **180 次**运行。字段来自该文件原文（`runs / task_success_rate / mean_llm_calls / mean_total_tokens`）。

| 方法 | runs | 任务成功率 | 平均 LLM 调用 | 平均 tokens |
|---|---|---|---|---|
| `G0_single` | 30 | 0.9333 | 1 | 127.0 |
| `G1_independent` | 30 | 0.9333 | 3 | 536.3 |
| `G2_debate` | 30 | 0.9667 | 6 | 1410.1 |
| **`G3_ohcobid_full`** | 30 | **0.9333** | 1 | 126.6 |
| `G3_ohcobid_no_calibration` | 30 | 0.9333 | 1 | 127.0 |
| `G3_ohcobid_no_cross_check` | 30 | 0.9333 | 1 | 126.9 |

## 源 B · `deliverables/作品简介.md`（第 32–35 行的主结果表）

配置（该文第 28 行）：30 个任务 × 5 个随机种子 × 6 组方法 = **900 次**运行；`deepseek-chat`、`temperature = 0`；配对 bootstrap + Bonferroni。

| 方法 | 任务成功率 | 未被发现的错误率 | LLM 调用 | 平均 tokens |
|---|---|---|---|---|
| G0 单 Agent | 0.933 | 0.067 | 1 | 129.1 |
| G1 独立多 Agent | 0.927 | 0.073 | 3 | 522.5 |
| G2 Debate（1 轮） | **1.000** | 0.000 | 6 | 1413.4 |
| **G3 OH-CoBid-Lite** | **1.000** | **0.000** | 1 | **170.0** |

## ⚠️ 两套数据在关键结论上互相矛盾（必须在答辩前处理）

| 指标 | 源 A（180 次） | 源 B（900 次） | 矛盾性质 |
|---|---|---|---|
| G3 任务成功率 | **0.9333** | **1.000** | 源 A 里 **G3 与 G0 完全持平**（同为 0.9333）⇒ 在源 A 口径下看不到 G3 的增益 |
| G2 任务成功率 | 0.9667 | 1.000 | 两者不一致 |
| G3 平均 tokens | 126.6 | 170.0 | 两者不一致（差 43.4） |
| 运行规模 | 180 | 900 | seed 数不同（1 个 vs 5 个） |

**处理原则（本仓库的执行口径）**

1. **不混用**：README 的头牌表出自**源 B**；平板 App 的离线快照出自**源 A**（UI 上已标注 `phase2A baseline`）。两者并列出现时，必须各自标源。
2. **不掩盖**：任何对外材料若引用 G3 的增益，都必须同时说明"另一套数据（源 A）显示 G3 与单 Agent 持平"，并给出解释或标注为**待解决**。
3. **待解决项（答辩前必须闭环，二选一）**
   - ① 定位差异来源（seed 数？判分口径？代码版本？）并给出可复现的对照实验；
   - ② 若差异无法解释，则**对外只引用源 A**（更保守：G3 与 G0 持平、但把未被发现的错误率作为唯一主张），并把源 B 标注为历史口径。
4. **引用格式**：`数字（来源：results/phase2A_baseline_v1/summary.json）` 或 `数字（来源：deliverables/作品简介.md 主结果表）`。

## 其它数字的出处

| 数字 | 出处 |
|---|---|
| 闭包审计 **24 / 24** | `engine/EVIDENCE-RUNS/r191/closure-24of24.log` |
| L3 `verified = true` | `adapters/ohos/evidence/qemu-runs/run-20261006-100239/l3-report.json` |
| L4 `criteria_passed = true`（mock 决策） | `results/l4-dsoftbus-formal-20261006.json` |
| 异议率 `objection_rate = 0.0333`；`mean_llm_calls = 1` | `results/objection_v1/objection_v1.json` |
| 引擎规模 414 `.py`（含 153 驱动脚本）· 55,302 行 · 84 测试 · 159 文档 | `engine/` 实测（命令见 `docs/CLAIM-EVIDENCE-MATRIX.md`） |
| 缓存命中率 | **无出处**（供应商 15 次调用 0 次返回 `cached_tokens`）⇒ 一律写 `unknown` |
