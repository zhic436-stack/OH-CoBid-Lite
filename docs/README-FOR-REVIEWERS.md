# 给评审的一页导航（按提问索引）

材料很多，这里按"你可能想问什么"列出来。每个答案都能点开核对。

| 你可能想问 | 点这里 |
|---|---|
| **这个系统在解决什么问题？** | [`../README.md`](../README.md)（一句话 + 战绩 + 架构）· [`../ENGINE-OVERVIEW.md`](../ENGINE-OVERVIEW.md)（引擎一页） |
| **架构长什么样？** | [`assets/architecture.png`](assets/architecture.png)（14 模块 / 56 功能点，PNG）· [`architecture.md`](architecture.md) |
| **你们在鸿蒙上到底做了什么？** | [`HARMONYOS-EVIDENCE.md`](HARMONYOS-EVIDENCE.md)（工程 74 项 + 契约 15 项 + 原生能力 + 到 HAP 的路） |
| **怎么在平板上跑起来？** | [`DEVICE-DEMO-SCRIPT.md`](DEVICE-DEMO-SCRIPT.md)（5 步现场演示 + 追问应答 + 回退）· [`TABLET-RUNBOOK.md`](TABLET-RUNBOOK.md) |
| **怎么构建 HAP？** | [`../ohos-app/README-BUILD.md`](../ohos-app/README-BUILD.md) · [`../ohos-app/BUILD-TOOLCHAIN.md`](../ohos-app/BUILD-TOOLCHAIN.md)（工具链实测：SDK 可公开下载、`hvigor` 属 DevEco） |
| **你们的数字是哪来的？** | [`NUMBER-PROVENANCE.md`](NUMBER-PROVENANCE.md)（每个数字的出处 + 两套数据的角色） |
| **实验数据全吗？有没有缺的？** | [`DATA-COVERAGE-AUDIT.md`](DATA-COVERAGE-AUDIT.md)（只有 seed 0、2×2 缺格、缺什么、怎么补） |
| **机制到底是哪一项在起作用？** | [`../results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md`](../results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md)（2×2 消融：**交叉检查**是有效机制） |
| **哪句话能信、哪句只是设计意图？** | [`CLAIM-EVIDENCE-MATRIX.md`](CLAIM-EVIDENCE-MATRIX.md)（断言 → 证据 → 不证明什么） |
| **答辩怎么讲？** | [`../deliverables/converged-submission-rc2/docs/RC3-PPT-SKELETON.md`](../deliverables/converged-submission-rc2/docs/RC3-PPT-SKELETON.md)（12 页骨架 + 每页不能说的地方）· [`RC3-EVIDENCE-DISCIPLINE.md`](../deliverables/converged-submission-rc2/docs/RC3-EVIDENCE-DISCIPLINE.md) |
| **提交物是什么？** | [`../deliverables/converged-submission-rc2/SUBMISSION-INDEX.md`](../deliverables/converged-submission-rc2/SUBMISSION-INDEX.md)（单源口径索引） |
| **实验怎么跑？** | [`experiment_spec.md`](experiment_spec.md) · `python tools/ablation_2x2.py --analyze-existing` |
| **系统状态与里程碑？** | [`execution_status.md`](execution_status.md) · [`../README.md`](../README.md) 的「里程碑」一节 |

## 三条"我们主动说清"的边界（不必替我们圆）

1. **鸿蒙侧**：HarmonyOS 终端是**用户侧交互入口**；核心协商实验与通信验证跑在 **QEMU + openEuler Embedded 的 DSoftBus 兼容栈**上；**未在 OpenHarmony 真机部署**。
2. **数据侧**：仓库内 per-task 只覆盖 **seed 0**；900 次主实验的 per-task **不在仓库**；`exploration × cross_check` 的 2×2 **尚未跑全**（补齐方案与预登记已就位）。
3. **指标侧**：缓存命中率因供应商未返回而记为 `unknown`；**不提供 token 百分比**。

## 两条 30 秒自证命令（不需要装任何东西）

```bash
python ohos-app/verify-structure.py     # 鸿蒙工程完整性：74 项
python ohos-app/contract-test.py        # App 与主机的接口契约：15 项
node  ohos-app/logic-test.mjs           # App 逻辑层真执行（对随包真实快照）：10 项
```
