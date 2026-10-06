# 证据纪律（答辩现场版）

四句话记住，被问到任何数字都能答上，且答得住。

## 1. 我们说数字，永远带出处

| 数字 | 出处 | 能不能独立复算 |
|---|---|---|
| 900 次主实验、`G3 1.000 / 170.0 tokens`、`G2 1.000 / 1413.4` | `deliverables/作品简介.md` 主结果表 | ❌ per-task 不在仓库；引用时须注明"判定与聚合不在本仓库" |
| `G0 1 次 / 127.0`、`G1 3 次 / 536.27`、`G2 6 次 / 1410.13` | `results/phase2A_baseline_v1/summary.json` + per-task | ✅ 可复算（`python tools/ablation_2x2.py --analyze-existing`） |
| 闭包审计 24/24 | `engine/EVIDENCE-RUNS/r191/closure-24of24.log` | ✅ |
| L3 verified / L4 `criteria_passed`（mock 决策） | `adapters/ohos/evidence/qemu-runs/…`、`results/l4-dsoftbus-formal-20261006.json` | ✅ |
| 缓存命中率 | **无出处**（供应商 15 次调用 0 次返回 `cached_tokens`） | ❌ 一律写 `unknown` |

完整版：`docs/NUMBER-PROVENANCE.md`、`docs/DATA-COVERAGE-AUDIT.md`、`docs/CLAIM-EVIDENCE-MATRIX.md`。

## 2. 两套数据不是矛盾，是角色不同（已用仓库原文查证）

- **180 次**（`phase2A_baseline_v1`）：Phase 2A 的**单 seed 管线复现轮**。其预登记原文写着
  「**不是重新发表统计结论**（那由 900 runs 主实验承担）」。
- **900 次**：主实验，承担科学结论。

**对外只引用 900 次主张增益；引用 180 次时只讲"管线可复现"。** 且须知：180 次那次 `G3` 与 `G0` 同为 0.9333。

## 3. 三个"目前还不能说"（补跑完成前）

1. **不能说**"2×2 消融已验证"——`exploration` 维度在 per-task 层不存在，`cross_check` 仅 seed 0 两格；
2. **不能说**"异构家族在实验中生效"——per-task 无 `family` 字段（312/312 行缺失），目前是**设计意图**；
3. **不能说**"成功率可从仓库复算"——per-task 无成功/正确字段。

**补齐方案已就位**：`2 × 2 × 30 × seed0 = 120 次`，分析器 `tools/ablation_2x2.py` + 预登记判据（主判据＝未被发现的错误率）。

## 4. 鸿蒙侧的边界一句话

本项目使用 HarmonyOS 终端作为**用户侧交互入口**，展示分布式 Agent 协商过程；
核心协商实验与通信验证运行于 OpenHarmony 兼容环境（openEuler Embedded + DSoftBus 兼容栈 + QEMU）中。
**未在 OpenHarmony 真机部署**；L4 的 agent 决策为 mock；访问记录（UA/来源 IP）**只能**证明该终端访问过控制台。

## 5. 真实层冒烟（2026-10-07，已入库）

命令（可复跑）：

```powershell
cd D:\OH-CoBid-Lite; $env:PYTHONPATH='src'
python -m ohcobid.experiments --real --env-file .env --seeds 0 --limit 3 --output-dir results\ablation-2x2-seed0
```

实测结果（`exit=0`；3 个任务，全套 6 个臂）：

| 臂 | runs | 任务成功率 | 未发现错误率 | 平均调用 | 平均 tokens |
|---|---|---|---|---|---|
| `G3_ohcobid_no_cross_check` | 3 | 1.0 | 0.0 | 1 | 71.33 |

- 产物：`results/ablation-2x2-seed0/e2e_tasks/math_00{1,2,3}_G0_single|G1_independent|G2_debate|G3_ohcobid_full|G3_ohcobid_no_calibration|G3_ohcobid_no_cross_check_seed0.json`
  （**真实模型的 per-task 产物第一次进仓库**），另有 `e2e.json`（17.3 KB）。
- 单任务耗时约 4.9 s。

**这条证据能说明什么 / 不能说明什么**

- ✅ 能说明：真实模型路径**通了**（凭据、模型调用、产物落盘、逐臂汇总都成立）；
- ❌ 不能说明：任何**效果结论**（3 个任务、单 seed，样本量不足）；
  `exploration × cross_check` 的 2×2 交互仍需补跑（规模已更正为约 **210–420 次调用**，
  用 `--no-exploration` / `--no-ablation` 两种开关组合，`--no-debate` 可省去 G2 的 6 次/题）。
