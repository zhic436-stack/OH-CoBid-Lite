# 断言–证据矩阵（对外口径的唯一依据）

规则：**每一条对外断言都要指到一个可打开的实测证据**；指不到的，必须写成「设计意图（未实测）」。
评审只要点进 `results/` 就能核对，所以这里不留任何解释空间。

| 对外断言 | 证据 | **不证明什么** |
|---|---|---|
| 900 次真实模型主实验（30 任务 × 5 种子 × 6 方法） | `deliverables/作品简介.md`、`results/`、`docs/experiment_spec.md` | 不证明跨设备；运行在 loopback |
| G3 与 G2 Debate 成功率同为 1.000，平均 tokens 170.0 对 1413.4 | 同上主结果表 | 单模型、`temperature = 0`，方差不体现 |
| **G3 每次任务只调 1 次模型**（`mean_llm_calls = 1`） | `results/objection_v1/objection_v1.json` | **不能**据此说「多 Agent 协商」；G3 是**单次调用 + 程序侧质量门** |
| cross-check / VDR 由**规则校验器**产生，不额外花模型调用 | 代码与 `mean_llm_calls ≈ 1` | 不能声称「多模型交叉验证提高了准确率」 |
| 关闭探索时，cross-check 把**未被发现的错误率**从 0.0667 压到 0.0000 | 仓库内消融结果（`*_no_cross_check_*` 与 full 对照） | 样本量小（0.0667 × 30 ≈ **2 道题**），不作为统计显著效果主张 |
| 开启探索时两组都是 1.000 / 0.0000，差异消失 | 同上 | 说明**任务集已到天花板**，不是机制无效 |
| 异议率 `objection_rate ≈ 0.033–0.0667` | `results/objection_v1/objection_v1.json` | 样本为个位数 ⇒ 只能说明「机制在跑」，不能说明效果量 |
| 闭环审计 R1–R11 24/24 | `engine/EVIDENCE-RUNS/r191/closure-24of24.log` | 这是**引擎侧**（协商内核）的审计，与鸿蒙实验无关 |
| OpenHarmony 侧 L3 通过（信任+发现+双向定向载荷） | `adapters/ohos/evidence/qemu-runs/run-20261006-100239/l3-report.json` | QEMU + openEuler 兼容栈，**不是真机** |
| OpenHarmony 侧 L4 最小 G3 通过 | `results/l4-dsoftbus-formal-20261006.json`（`criteria_passed = true`） | 其中 **agent 决策为 mock** |
| 引擎规模：414 个 `.py`（**含 153 个一次性驱动脚本 `_fire_r*.py`**） | `engine/` | —— |
| 代码行数：总 **55,302** 行；**排除驱动脚本后 261 文件 / 41,658 行** | 实测（`Get-ChildItem … Measure-Object -Line`） | 对外引用必须写清是哪种口径 |
| 测试文件：**84 个 `test_*.py`** | `engine/` 实测 | —— |
| 缓存命中率 | 供应商在现有 15 次调用里 0 次返回 `cached_tokens` | **写 `unknown`**，不填 0、不编百分比 |
| 「Critic 与 Planner 必须不同模型家族」「同轮互不可见」 | 代码：`engine/team_builder.py` | **设计意图**：实验指标里**没有** family 维度，尚未被数据验证 |
| 「VDR 把『没人反对』和『已经解决』分开」 | 代码 + 状态机 | 设计意图；实验只观测到个位数异议 |
| native OpenHarmony 端到端执行 | 无 | **未做**，任何材料不得暗示已完成 |

## 附：产物可复算性（2026-10-07 实测，见 `docs/DATA-COVERAGE-AUDIT.md` 与 `results/ablation-2x2-seed0/`）

| 事实 | 证据 | 对外怎么用 |
|---|---|---|
| **成本侧（调用数 / tokens）可从仓库 per-task 复算，且与 `summary.json` 完全一致**：`G0` 1 次 / **127.0**，`G1` 3 次 / **536.27**，`G2` 6 次 / **1410.13** | `python tools/ablation_2x2.py --analyze-existing` → `results/ablation-2x2-seed0/analysis.json` | ✅ 可以直接主张"同成功率下调用数与 tokens 的差异" |
| **per-task 产物里没有"成功/正确"字段**（探测 `passed / correct / is_correct / success / task_success / score` 六键，全为 None） | 同上 | ⚠️ 引用 0.9333 / 1.000 时必须注明"判定与聚合环节不在本仓库" |
| **per-task 无 `family` 字段**（312/312 行缺失） | 同上 | ⚠️ 异构家族在补跑前只能写"设计意图" |
| **2×2 消融已补齐（2026-10-07，真实模型，15 题 × seed0）**：`G3_full` 未发现错误 **0.0000**；关掉交叉检查回到 **0.1333**（＝单 Agent）；exploration / calibration 无差异；代价 +8.2 tokens、仍 1 次调用。边界：单 seed ⇒ 方向性证据。见 `results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md` | 同上 + `docs/DATA-COVERAGE-AUDIT.md` | ⚠️ 不得写"2×2 交互效应已验证" |
| 仓库内 per-task 仅覆盖 **seed 0**；900 次（5 seed）的 per-task **不在仓库** | 同上 | ⚠️ 主结果表按 `作品简介.md` 原文引用并注明这一点 |

**补跑方案（把后三项一次补齐）**：`2 × 2 × 30 × seed0 = 120 次`，分析器与预登记已就位
（`tools/ablation_2x2.py`，产物落 `results/ablation-2x2-seed0/`）。

| **异议条数已实测（不是比例）**：`G3_full` 每格 **4 条**、检出错误 **2 个**；`G0`/`G1`/关交叉检查的 `G3` 均为 **0 条 0 检出** ⇒ 交叉检查是异议的来源。token 归因：`G3_full` 与 `G0` 输入 tokens **完全相同（102.3）**，+8.2 全在输出侧（6.7→14.9）。见 `results/ablation-2x2-seed0-analysis/objections-and-token-attribution.md` |
