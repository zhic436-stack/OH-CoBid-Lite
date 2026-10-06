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
