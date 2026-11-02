# 给评审的一页导航（按提问索引）

材料很多，这里按"你可能想问什么"列出来。每个答案都能点开核对。

| 你可能想问 | 点这里 |
| --- | --- |
| **这个系统在解决什么问题？** | [`../README.md`](../README.md)（一句话 + 战绩 + 架构）· [`../ENGINE-OVERVIEW.md`](../../ENGINE-OVERVIEW.md)（引擎一页） |
| **架构长什么样？** | [`assets/architecture.png`](../assets/architecture.png)（14 模块 / 56 功能点，PNG）· [`architecture.md`](../architecture/architecture.md) |
| **你们在鸿蒙上到底做了什么？** | [`HARMONYOS-EVIDENCE.md`](../HARMONYOS-EVIDENCE.md)（工程 **105 项** + 契约 15 项 + 逻辑 10 项 + 原生能力 + **已真的编出 HAP 并装进模拟器**） |
| **App 用了鸿蒙分布式能力吗？** | [`DISTRIBUTED-DEMO-PLAN.md`](prep/DISTRIBUTED-DEMO-PLAN.md)（软总线网关已在仓库；**2026-10-25 起了第二台模拟器**，跑通了**设备发起的 A→B 协商**（B 用本地 MT19937 算 Bid 回传，VDR 闭环 `lock_disputed`，与 Python 验算 `diff_count=0`）——**但传输层是 TCP 桥，不是 DSoftBus**，见 [`C14-C15-DUAL-EMULATOR-RESULT.md`](C14-C15-DUAL-EMULATOR-RESULT.md)） |
| **怎么在鸿蒙上跑起来？** | [`DEVICE-DEMO-SCRIPT.md`](prep/DEVICE-DEMO-SCRIPT.md)（5 步现场演示 + 追问应答 + 回退）· [`DEVICE-RUNBOOK.md`](../guide/DEVICE-RUNBOOK.md) |
| **怎么构建 HAP？** | [`../ohos-app/README-BUILD.md`](../../ohos-app/README-BUILD.md) · [`../ohos-app/BUILD-TOOLCHAIN.md`](../../ohos-app/BUILD-TOOLCHAIN.md)（工具链实测：SDK 可公开下载、`hvigor` 属 DevEco） |
| **你们的数字是哪来的？** | [`NUMBER-PROVENANCE.md`](../evidence/NUMBER-PROVENANCE.md)（每个数字的出处 + 两套数据的角色） |
| **实验数据全吗？有没有缺的？** | [`DATA-COVERAGE-AUDIT.md`](../DATA-COVERAGE-AUDIT.md)（只有 seed 0、2×2 缺格、缺什么、怎么补） |
| **换了难题，机制还成立吗？（最硬的差异点）** | [`../results/hard-20-ANALYSIS-3SEED.md`](../../results/hard-20-ANALYSIS-3SEED.md)（20 道多步推理题 × 3 seed：**未被发现的错误率 单 Agent 0.65 / 0.55 / 0.60 / 0.65 / 0.55 / 0.60 / 0.65 / 0.55 / 0.60 vs 全机制 0.0000 / 0.0000 / 0.0000**；成本 170.2 vs 874.7 tokens） |
| **机制到底是哪一项在起作用？** | [`../results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md`](../../results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md)（2×2 消融：**交叉检查**是有效机制） |
| **哪句话能信、哪句只是设计意图？** | [`CLAIM-EVIDENCE-MATRIX.md`](../evidence/CLAIM-EVIDENCE-MATRIX.md)（断言 → 证据 → 不证明什么） |
| **答辩怎么讲？** | [`../deliverables/converged-submission-rc2/docs/RC3-PPT-SKELETON.md`](../../deliverables/converged-submission-rc2/docs/RC3-PPT-SKELETON.md)（12 页骨架 + 每页不能说的地方）· [`RC3-EVIDENCE-DISCIPLINE.md`](../../deliverables/converged-submission-rc2/docs/RC3-EVIDENCE-DISCIPLINE.md) |
| **有没有正规的开发设计文档？** | [`../deliverables/开发设计文档-赛道一.docx`](../../deliverables/开发设计文档-赛道一.docx)（**按赛事官方模板填写**：简介/背景/目的/设计描述/总体设计/实现思路/系统结构/模块/流程/接口/UI/分工/困难）；另有 [`.md` 版](../../deliverables/开发设计文档-赛道一.md) 便于在线浏览 |
| **提交物是什么？** | [`../deliverables/converged-submission-rc2/SUBMISSION-INDEX.md`](../../deliverables/converged-submission-rc2/SUBMISSION-INDEX.md)（单源口径索引） |
| **实验怎么跑？** | [`experiment_spec.md`](../experiment_spec.md) · `python tools/ablation_2x2.py --analyze-existing` |
| **系统状态与里程碑？** | [`execution_status.md`](../execution_status.md) · [`../README.md`](../README.md) 的「里程碑」一节 |

## 四条"我们主动说清"的边界（不必替我们圆）

1. **鸿蒙侧**：HarmonyOS 终端是**用户侧交互入口**；核心协商实验与通信验证跑在 **QEMU + openEuler Embedded 的 DSoftBus 兼容栈**上；**未在 OpenHarmony 真机部署**。
2. **L4 侧**：~~跨设备 L4 实验里的 agent 决策是 mock~~ → **2026-10-25 起已不是 mock**：两台真实模拟器各跑一个 App，A 主动发起 TCP 连接、B 用本地 MT19937 算 Bid 回传，跨设备 VDR 闭环判出 `lock_disputed`，`diff_count=0`。**但传输层是 `hdc fport`+TCP，不是 DSoftBus；且是同一主机上的两个模拟器实例。** 900 次主实验仍全部跑在 **loopback** 上。跨设备能力由**已冻结的桥**（`bridge-channel-v1.0-verified` / `cb285c3`，4 条 / 808 字节 / 零丢包）单独主张，两者不混说。
3. **数据侧**：仓库内 per-task 只覆盖 **seed 0**；900 次主实验的 per-task **不在仓库**；`exploration × cross_check` 的 2×2 **尚未跑全**（补齐方案与预登记已就位）。
4. **指标侧**：缓存命中率因供应商未返回而记为 `unknown`；**不提供 token 百分比**。

## 三条 30 秒自证命令（不需要装任何东西，也不需要网络）

```bash
python ohos-app/verify-structure.py     # 鸿蒙工程完整性：105 项
python ohos-app/contract-test.py        # App 与主机的接口契约：15 项
node  ohos-app/logic-test.mjs           # App 逻辑层真执行（对随包真实快照）：10 项
```

## 评委 5 分钟路径

1. 打开 [`../README.md`](../README.md) —— 先读「**先把边界说清楚**」一节（30 秒知道我们不吹什么）；
2. 跳到 README 的「**难度提上来之后**」小节 —— 这是我们最硬的差异点；
3. 点开 [`../results/hard-20-ANALYSIS-3SEED.md`](../../results/hard-20-ANALYSIS-3SEED.md) —— 3 个 seed 的完整复现表；
4. 想验真：`git clone` 后跑 **`python tools/presubmit.py`**（preflight + 死链 + 表述一致性 + 全量测试，约 170 秒；退出码 0 = 全绿）。只想要快的用 `--fast`（约 1 秒）；
5. 想看现场：`python tools/dashboard_v2_server.py`（只读 console，含「成本对比」页）。
