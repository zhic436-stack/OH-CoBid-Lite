# 数据覆盖审计（仓库里到底有哪些实验产物）

用命令逐个数出来的，不是估计。**结论直接影响答辩能主张什么。**

## 1. per-task 产物的臂 × seed 矩阵（实测）

| 臂 | seed | 文件数 | 位置 |
|---|---|---|---|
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
但**现有产物无法证明它在实验中真的发生过** —— 这正是评审第 1 点说的"叙事与实测脱节"。

## 2. 2×2 消融：缺哪一格（实测）

评审指出的"缺一格"**成立**：

| 格 | exploration = off | exploration = on |
|---|---|---|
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
- 跑完产出 `results/ablation-2x2-seed0/`（含 per-task + 汇总 + 一张 2×2 表）与 `results/family-dimension.json`；
- **预登记判据**（跑前写死）：主判据 =「未被发现的错误率」；机制有效 = cross_check=on 把未被发现的错误压到 0；
  若 exploration=on 时四格全 1.000（天花板效应），则**必须**换更难题集，否则结论只能写成"该题集上无法区分"。

## 4. 对外的引用纪律（与 `NUMBER-PROVENANCE.md` 一致）

1. 主结果表（900 次）只能按 `deliverables/作品简介.md` 原文引用，并注明"per-task 数据不在本仓库"；
2. 仓库内可复核的对照只有 **seed 0** 的那几格，引用时必须写明 seed 数；
3. `family` 维度在补跑完成前，只能写成**设计意图**，不得写成已验证事实；
4. 两套数据（180 次管线复现轮 / 900 次主实验）角色不同，见 `NUMBER-PROVENANCE.md`。
