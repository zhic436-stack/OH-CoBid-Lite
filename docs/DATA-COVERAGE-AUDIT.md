# 数据覆盖审计（仓库里到底有哪些实验产物）

用命令逐个数出来的，不是估计。**结论直接影响答辩能主张什么。**

## 1. per-task 产物的臂 × seed 矩阵（实测）

| 臂 | seed | 文件数 | 位置 |
| --- | --- | --- | --- |
| `G0_single` | **0** | 42 | `results/**/*_seed0.json` |
| `G1_independent` | **0** | 42 | 同上 |
| `G2_debate` | **0** | 42 | 同上 |
| `G3_ohcobid_full` | **0** | 72 | 同上 |
| `G3_ohcobid_no_calibration` | **0** | 42 | 同上 |
| `G3_ohcobid_no_cross_check` | **0** | 42 | 同上 |
| `G4_objection_loop` | **0** | 30 | `results/objection_v1_tasks/` |

**关键事实 1：仓库内的 per-task 数据只覆盖 seed 0。**
`seed1`–`seed4` 的 per-task 文件在仓库中**不存在** ⇒
主结果表（源 B）所声称的"5 个种子 / 900 次"**无法在本仓库内被独立复算**，
只能引用 `deliverables/作品简介.md` 的表格本身。

**关键事实 2：`G3_ohcobid_full` 的 72 个文件 = 两批不同题集的混合**
（`phase2A_baseline_v1_tasks` 30 个 + L4 题集 42 个），做统计时必须先按题集分组，不能直接合并。

**关键事实 3：per-task 文件里没有 `family` 字段**
（对样本文件做关键字计数：`family` = **0**）。异构家族约束是**代码层的设计**，
但**现有产物无法核验它在实验中真的发生过** ， 这正是评审第 1 点说的"叙事与实测脱节"。

## 2. 2×2 消融：缺哪一格（实测）

评审指出的"缺一格"**成立**：

| 格 | exploration = off | exploration = on |
| --- | --- | --- |
| cross_check = **on** | `G3_ohcobid_full`（seed 0，有 per-task） | **只有 `results/mock_expl_on.json` 顶层汇总，无 per-task** |
| cross_check = **off** | `G3_ohcobid_no_cross_check`（seed 0，有 per-task） | **缺失（连汇总都没有匹配的一份）** |

`mock_expl_on.json` / `mock_expl_off.json` / `mock_expl_on2.json` / `mock_expl_off2.json` 只是顶层汇总文件，
**没有与 cross_check 联动的成对 per-task 数据** ⇒ 不能据它们做 2×2 交互效应结论。

## 3. 最小补跑方案（把上面两个缺口一次补上）

一次跑完即可同时解决"缺格"与"无 family 维度"：

```
2（exploration: on / off）× 2（cross_check: on / off）× 30 题 × 1 seed(0) = 120 次运行
```

- 每次调用**额外记录**：`family`、`model`、`llm_calls`、`tokens`、`objection_count`、`undecided/disputed`；
- 跑完产出 `results/ablation-2x2-seed0/`（含 per-task + 汇总 + 一张 2×2 表）；
  原计划**另出一份** `results/family-dimension.json` 做家族维度切分 ——
  ** 2026-10-28 更正：这份文件从未产出。** 家族（异质性）维度实际由
  `results/hetero-B-s1/` 那组对照覆盖，`family-dimension.json` 不存在。；
- **预登记判据**（跑前写死）：主判据 =「未被发现的错误率」；机制有效 = cross_check=on 把未被发现的错误压到 0；
   **事后更正**：该主判据事后被证明是**恒等式**（checker 与评分器同函数），不能作为机制有效性的证据——见 `docs/CORRECTION-UNDETECTED-RATE.md`。此处保留跑前的原始判据，因为「预登记了什么」本身是审计对象。
  若 exploration=on 时四格全 1.000（天花板效应），则**必须**换更难题集，否则结论只能写成"该题集上无法区分"。

## 4. 对外的引用纪律（与 `NUMBER-PROVENANCE.md` 一致）

1. 主结果表（900 次）只能按 `deliverables/作品简介.md` 原文引用，并注明"per-task 数据不在本仓库"；
2. 仓库内可复核的对照只有 **seed 0** 的那几格，引用时必须写明 seed 数；
3. `family` 维度在补跑完成前，只能写成**设计意图**，不得写成已验证事实；
4. 两套数据（180 次管线复现轮 / 900 次主实验）角色不同，见 `NUMBER-PROVENANCE.md`。

## 5. 更正与已确认的接口（2026-10-07）

**更正**：本文件早先版本写过"exploration 维度在 per-task 层完全不存在、需另写实验"，**不准确**。
事实是：**实验 harness 一直有这两个开关**，缺的只是"这四格的真实层从未跑过、产物从未入库"。

已确认的 harness 接口（`python -m ohcobid.experiments --help` 实测输出）：

```
[--real] [--model MODEL] [--env-file ENV_FILE] [--seeds SEEDS] [--limit LIMIT]
[--output-dir OUTPUT_DIR] [--no-ablation] [--no-exploration] [--explore-cold-start]
[--agent-models AGENT_MODELS] [--transport {loopback,dsoftbus}] …
```

- `--no-exploration` ⇒ exploration 关闭臂；
- `--no-ablation` ⇒ 消融（校准/交叉检查）关闭臂；
- `--real --env-file .env` ⇒ 真实模型（凭据从 env-file 读；`factory.py` 注明"真实模型（OpenAI 兼容协议，DeepSeek 走这套）"）。

**补跑四条命令（每条一格的 per-task 与汇总）**：

```powershell
cd D:\OH-CoBid-Lite; $env:PYTHONPATH='src'
python -m ohcobid.experiments --real --env-file .env --seeds 0 --output-dir results\ablation-2x2-seed0
python -m ohcobid.experiments --real --env-file .env --seeds 0 --no-exploration --output-dir results\ablation-2x2-seed0
python -m ohcobid.experiments --real --env-file .env --seeds 0 --no-ablation  --output-dir results\ablation-2x2-seed0
python -m ohcobid.experiments --real --env-file .env --seeds 0 --no-exploration --no-ablation --output-dir results\ablation-2x2-seed0
python tools\ablation_2x2.py --analyze-existing
```

### 已补齐（2026-10-07，真实模型）

两个开关都跑完了，四格产物全部入库（各 75 个 per-task + e2e.json）：

> **「未发现」这个数的分母是「全部运行」，不是「错误数」。**
> 15 题里 2 题错（成功率 0.8667 ⇒ 13.33% 错），
> `0.1333` = 2/15；**换成「错误中未检出」是 2/2 = 1.0000**。
> 两个口径的完整说明见 [`UNDETECTED-ERROR-TWO-DENOMINATORS.md`](UNDETECTED-ERROR-TWO-DENOMINATORS.md)。

| 臂 | exploration=ON | exploration=OFF |
| --- | --- | --- |
| `G0_single` | 0.8667 / 未发现 0.1333 / 1 次 / 109.0 tk | 0.8667 / 0.1333 / 1 / 108.8 |
| `G3_full` | 0.8667 / **0.0000** / 1 / 117.2 | 0.8667 / **0.0000** / 1 / 117.3 |
| `G3_no_cross_check` | 0.8667 / **0.1333** / 1 / 109.1 | 0.8667 / **0.1333** / 1 / 109.1 |
| `G3_no_calibration` | 0.8667 / 0.0000 / 1 / 117.3 | 0.8667 / 0.0000 / 1 / 117.5 |

⇒ **有效机制＝交叉检查**（关掉即回到单 Agent 水平）；exploration 与 calibration 在本子集上无差异。

> **换成「错误中未检出」口径再看一遍**（15 题里 2 题错）：
>
> | 臂 | 未发现/全部运行 | **未发现/错误数** |
> |---|---|---|
> | `G0_single` | 0.1333 | **1.0000**（2/2 全漏）|
> | `G3_full` | 0.0000 | **0.0000**（0/2 全检出）|
> | `G3_no_cross_check` | 0.1333 | **1.0000**（2/2 全漏）|
> | `G3_no_calibration` | 0.0000 | **0.0000**（0/2 全检出）|
>
> **两个口径的结论方向一致**（交叉检查是唯一有效的开关），
> 但「100% 全漏 vs 100% 全检出」比「13.33% vs 0%」更能说明差距。
完整报告：[`../results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md`](../results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md)。
边界：单 seed、15 题、`--no-debate` ⇒ 方向性证据，非显著性检验。

**结论**：补跑不是"新增实验能力"，而是"把仓库自带 harness 的两个开关跑全、产物入库"，
这比另写实验代码更可辩护。规模约 **120 次调用**（4 格 × 30 题 × seed0）。

## 更正（2026-10-07）

| **更正（2026-10-07）**：**新跑出的 2×2 产物里成功字段存在**（`metrics.correct`），因此成功率**可从这些新产物复算**；此前"per-task 无成功字段"只适用于**旧产物**（`result` 段无该字段）。新产物另有 `error_detected` / `objection_count` / `input_tokens` / `output_tokens`。
