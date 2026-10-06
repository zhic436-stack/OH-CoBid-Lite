<p align="center"><img src="docs/assets/banner.svg" alt="OH-CoBid-Lite" width="100%"></p>

# OH-CoBid-Lite

**三个模型说一样的话，不代表答案对。** 这套系统让它们没法靠互相附和过关：批评者同轮互不可见，
且强制来自不同模型家族；异议必须带上证据才生效。真实模型上跑通一次完整自主生命周期，
终态 `PROJECT SUCCESS`，独立闭包审计 **24 / 24**；同样 1.000 的任务成功率，模型调用 **1 次对 6 次**，
平均 tokens **170.0 对 1413.4**。

## 它解决什么痛

多 Agent 讨论最常见的失败不是聊得不够多，是**聊成了一个人**。让几个 Agent 共享完整推理，
它们就会给出高度一致的答案，交叉检查失效，错的答案照样被锁定。
我们遇到的真实场景：三个 Agent 讨论完毕，系统准备锁定结论，答案仍然是错的；
有时候错误已经被检出，最后还是没被修正。

这里的做法是把「一致」和「正确」拆开：不要求达成共识，只要求**每一条有效反对都被解决**。
只要还有未解决的 `VALIDATED` 异议，结论就只能是 `lock_disputed`，锁不上。

## 战绩（每个数都能点开查）

<p align="center"><img src="docs/assets/banner.svg" alt="headline numbers" width="100%"></p>

| 数字 | 是什么 | 证据 |
|---|---|---|
| **24 / 24** | 只读闭包审计 R1–R11 全过。真实模型上走完一次完整自主生命周期：全部必需任务 DONE → 终态 `PROJECT SUCCESS`，终态只提交一次 | [`engine/EVIDENCE-RUNS/r191/closure-24of24.log`](engine/EVIDENCE-RUNS/r191/closure-24of24.log) |
| **900** | 30 任务 × 5 种子 × 6 方法，`deepseek-chat`，`temperature = 0`；按任务聚合，配对 bootstrap + Bonferroni 校正 | [`RC2-EXPERIMENT-CLAIMS.md`](deliverables/converged-submission-rc2/docs/RC2-EXPERIMENT-CLAIMS.md) |
| **1 对 6** | 同样的成功率，G3 一个任务调一次模型，一轮 Debate 调六次 | 同上主结果表 |
| **170.0 对 1413.4** | 平均 tokens，G3 约为 G2 Debate 的 **1/8** | 同上主结果表 |
| **0.9333 → 1.0000** | 冷启动死锁修复前后：修复前 30 任务 × 2 种子的 60 次任务全被同一个 Agent 抢走，修完参与分布正常 | 同上 |
| **verified** | QEMU 上 L3 双端：hichain 信任 + CoAP 发现 + 双向 17 字节定向载荷；L4 最小 G3 `criteria_passed = true`（决策为 mock） | [`adapters/ohos/evidence/qemu-runs/`](adapters/ohos/evidence/qemu-runs)、[`results/l4-dsoftbus-formal-20261006.json`](results/l4-dsoftbus-formal-20261006.json) |

主结果表（仓库内文档原文，不是转述）：

| 方法 | 任务成功率 | 未被发现的错误率 | LLM 调用 | 平均 tokens |
|---|---|---|---|---|
| G0 单 Agent | 0.933 | 0.067 | 1 | 129.1 |
| G1 独立多 Agent | 0.927 | 0.073 | 3 | 522.5 |
| G2 Debate（1 轮） | 1.000 | 0.000 | 6 | 1413.4 |
| **G3 OH-CoBid-Lite** | **1.000** | **0.000** | **1** | **170.0** |

## 异质认知：让它们「不同」，而不是让它们「都同意」

三个硬约束，都写在代码里，不是提示词里的建议：

- **同轮批评者互不可见。** 谁也不知道别人说了什么，所以没有「跟着说」这条路。
- **强制异构模型家族。** Critic 与 Planner 必须不同家族，Critic 之间也两两不同。同源模型容易同错。
- **异议必须带证据，没证据的反对不生效。** 系统按「反对是否有证据、是否被解决」决定能不能锁定，
  不按多数票。这条把「有人不同意」和「有人反对并且有理由」分开了。

异议生命周期（VDR）管最后一段：`OPEN → VERIFYING → VALIDATED → RESOLVED / ARCHIVED`。
有界：`MAX_ROUNDS = 2`、`RESOLUTION_BUDGET = 1`、按内容哈希去重、归档不能重开。
异议由规则校验器产生，**不多花模型调用**（实测 `mean_llm_calls` 1.03× 基线）。

## 同样的活，更少的 token：我们把它当工程做

省 token 不是喊口号，是三层东西撑起来的：

**一、少调用。** 一个任务一次模型调用（G3 = 1 次），比一轮 Debate 的 6 次少 5 次。
成功率没有变差：两组都是 1.000。

**二、能不出网就不出网。** 调度层有 memo 复用：命中一次 memo，就是**一次 0 token 的调用**
（`memo_hit_rate` 是我们自己可算的事实，不依赖供应商）。这类「网络调用数」在计量层里是 `computed` 级别，
自己算得准，不猜。

**三、给供应商创造缓存条件，并且证明我们没破坏它。** 计量层有两个指标：
`estimated_prefix_stability`（相邻调用的最长公共前缀占本次消息数的比例）与
`prefix_stability_append_only`（上一次 prompt 是否整体仍是本次的前缀，= 1.0 表示「只追加、不改写」没被破坏）。
换句话说：**我们从不把已经发过的上下文挖掉重写**，供应商那边的前缀缓存才有机会命中。

> 市面上爱写「缓存命中率 XX%」。我们写不了 —— 供应商在现有 15 次调用里**一次都没返回** `cached_tokens`，
> 所以这一项在我们的报告里是 `unknown`，**不是 0，也不是 95%**。引擎的纪律是：`fact` / `computed` / `estimated`
> 三级分开，估算字段必须带 `estimated_` 前缀，供应商不给就写 `unknown`。
> 见 [`0-1A-Token-Accounting.md`](engine/0-1A-Token-Accounting.md)（18 项离线验收测试）与
> [`0-1B-Token-Budget-Shadow.md`](engine/0-1B-Token-Budget-Shadow.md)（影子预算：策略文件写 `enforce` 也会被降级为 shadow 并留痕）。

## 分工与工作能力：一个人给目标，系统自己走完

```
目标
  → 协商控制门（组队 / 盲批判 / 证据门控 / 锁计划）
  → 真实规划出任务清单，过计划期契约门
  → 逐任务派发 → Worker 交付 → ReviewGate 独立验收
  → 全部必需任务 DONE
  → PROJECT SUCCESS（终态只提交一次）
  → 只读闭包审计 R1–R11：24 / 24
```

- **动态组队 + 三级调度**：人才库按能力 / 家族 / 成本 / 健康四维登记，**必须真的通过一次最小 completion
  才能进 `AVAILABLE`**（不允许「自称可用」）。一次任务只临时组一个小项目组。
- **权限分离**：模型管认知，程序管权限。计划锁定与验收分开跑，模型说「完成」不算完成。
- **验收有界**：每个任务最多问验收器 4 次，实测 `[1,1,1,1]`。
- **交付真的落地**：这次运行的产物 `pipeline-result.json`、`artifacts/project-result.json` 都在
  [`engine/EVIDENCE-RUNS/r191/`](engine/EVIDENCE-RUNS/r191) 里，不是截图。

计划期契约门挡在派发之前：证据必须此刻读得到、必须能被评审看见、极性必须写清楚、CLI 入口形态唯一、
每条已解决的异议都要有 `coverage` 指派。这些门的作用是让「看起来跑通了」在执行前就露馅。

## 限制与已知问题（先写在这里）

- **native OpenHarmony 没验证。** 正式 L4 跑在 QEMU + openEuler Embedded 兼容栈上，
  不等于 OpenHarmony 真机端到端跑通。华为 MatePad 11 是 HarmonyOS 商用平板，只能当演示与交互入口。
- **L4 的决策是 mock。** `criteria_passed = true` 成立，但那条链路里的 agent 决策不是真实模型输出。
- **缓存命中率：unknown。** 理由见上一节；供应商不返回这个字段，我们不填数。
- **不给 token 百分比。** token 效率是设计目标，我们没有可对外的 A/B 百分比数字，所以不写。
- **900 次实验是 loopback。** 跨设备能力由冻结的桥单独主张，不能把 loopback 的结果说成跨设备。
- **PPT 是 HTML/PPTX 两版，PDF 还没导出**（缺外部 renderer）；像素级视觉 QA 仍需人眼过一遍。
- **引擎与实验的代码已冻结**，后续只做小修与展示，不再新增实验。

## 30 秒跑起来

```bash
# 仓库自带测试（离线）
python -m pytest -q

# 三模式演示，不联网、不调模型
cd deliverables/converged-submission-rc2
python demo/run_demo.py --mode A     # B / C 同理
```

QEMU 侧复现步骤见 [`RC2-OHOS-L4-PREREQUISITES.md`](deliverables/converged-submission-rc2/docs/RC2-OHOS-L4-PREREQUISITES.md)；
引擎前置条件见 [`engine/README.md`](engine/README.md) 与 [`engine/docs/`](engine/docs)。

## 仓库地图

| 位置 | 内容 |
|---|---|
| [`ENGINE-OVERVIEW.md`](ENGINE-OVERVIEW.md) | 引擎一页说明（机制、证据、边界） |
| [`engine/`](engine) | 引擎全量：源码、测试、报告、[`competition-delivery/`](engine/competition-delivery)、[`competition-evidence-audit/`](engine/competition-evidence-audit)、[`results/`](engine/results) |
| [`deliverables/converged-submission-rc2/`](deliverables/converged-submission-rc2) | 收敛后的提交包，单源口径见 [`SUBMISSION-INDEX.md`](deliverables/converged-submission-rc2/SUBMISSION-INDEX.md) |
| [`adapters/ohos/`](adapters/ohos) | OpenHarmony 侧适配层与 QEMU 证据 |
| [`docs/使用手册.md`](docs/使用手册.md) | 完整操作手册 |

Apache-2.0。
