# OH-CoBid-Lite

> 面向 OpenHarmony 的多 Agent 自主协商系统。

30 个任务、5 个种子、6 组方法、**900 次真实模型运行**。G3 和一轮 Debate 的任务成功率都是 **1.000**，
模型调用 **1 次对 6 次**，平均 tokens **170.0 对 1413.4**。

## 战绩，都能点开查

| 数字 | 是什么 | 去哪看 |
|---|---|---|
| **24 / 24** | 只读闭包审计 R1–R11 全过。真实模型上跑通一次完整自主生命周期：全部必需任务 DONE，终态 `PROJECT SUCCESS` | [`engine/EVIDENCE-RUNS/r191/closure-24of24.log`](engine/EVIDENCE-RUNS/r191/closure-24of24.log) |
| **900** | 30 任务 × 5 种子 × 6 方法，`deepseek-chat`，`temperature = 0`；结果按任务聚合，配对 bootstrap + Bonferroni 校正 | [`RC2-EXPERIMENT-CLAIMS.md`](deliverables/converged-submission-rc2/docs/RC2-EXPERIMENT-CLAIMS.md) |
| **170.0 对 1413.4** | 成功率一样是 1.000，G3 的平均 tokens 只有 G2 Debate 的约 1/8 | 同上主结果表 |
| **0.9333 → 1.0000** | 冷启动死锁修复前后。修复前 60 次任务全被同一个 Agent 抢走，修完参与分布正常 | 同上 |
| **verified** | QEMU 上 L3 双端：hichain 信任 + CoAP 发现 + 双向 17 字节定向载荷；L4 最小 G3 `criteria_passed = true`（决策为 mock） | [`adapters/ohos/evidence/qemu-runs/`](adapters/ohos/evidence/qemu-runs)、[`results/l4-dsoftbus-formal-20261006.json`](results/l4-dsoftbus-formal-20261006.json) |

主结果表（从仓库内文档抄的原文）：

| 方法 | 任务成功率 | 未被发现的错误率 | LLM 调用 | 平均 tokens |
|---|---|---|---|---|
| G0 单 Agent | 0.933 | 0.067 | 1 | 129.1 |
| G1 独立多 Agent | 0.927 | 0.073 | 3 | 522.5 |
| G2 Debate（1 轮） | 1.000 | 0.000 | 6 | 1413.4 |
| **G3 OH-CoBid-Lite** | **1.000** | **0.000** | **1** | **170.0** |

## 做法跟常见多 Agent 不一样的地方

三件事，都写成代码里的硬约束：

**批评者同轮互不可见，而且必须来自不同模型家族。** 让几个 Agent 共享完整推理，它们就会说一样的话，
交叉检查等于没做。系统强制异构：Critic 与 Planner 家族不同，Critic 之间也两两不同。

**异议必须带证据。** 没证据的反对不生效。系统不要求达成一致，只要求每条有效反对被解决；
只要还有未解决的 `VALIDATED` 异议，结论只能是 `lock_disputed`，锁不上。

**模型管认知，程序管权限。** 计划锁定和验收分开跑。模型说「完成」不算完成，验收器独立判断，
每个任务最多问它 4 次。

异议生命周期（VDR）管最后一段：`OPEN → VERIFYING → VALIDATED → RESOLVED / ARCHIVED`。
有界：`MAX_ROUNDS = 2`、`RESOLUTION_BUDGET = 1`、按内容哈希去重、归档不能重开。
异议由规则校验器产生，**不多花模型调用**（实测 `mean_llm_calls` 1.03× 基线）。

## 真人给一个目标，系统自己走完

```
目标
  → 协商控制门（组队 / 盲批判 / 证据门控 / 锁计划）
  → 真实规划出任务清单，过计划期契约门
  → 逐任务派发 → Worker 交付 → ReviewGate 独立验收
  → 全部必需任务 DONE
  → PROJECT SUCCESS（终态只提交一次）
  → 只读闭包审计 R1–R11：24 / 24
```

原始产物在 [`engine/EVIDENCE-RUNS/r191/`](engine/EVIDENCE-RUNS/r191)：
`pipeline-result.json`（终态 `SUCCESS`）、`artifacts/project-result.json`、`closure-24of24.log`。

闭包日志里的硬判据：CLI `--help` 含四个参数；源目录不存在时退出码 `3` 并给出明确错误；
源码静态引用 canonical 根（`call_path = True`）且正向调用退出 `0`、产出本次运行的成品；
`AUTO_APPLY_TO_SOURCE = false` 有代码与记录两份证据；验收器调用次数 `[1,1,1,1]`。

## OpenHarmony 做到哪一步

| 层 | 状态 |
|---|---|
| 内核 | 平台无关的协商与执行内核，已实现并测试 |
| 兼容栈 | QEMU + openEuler Embedded 22.03-LTS-SP4 + DSoftBus 3.1。L3 通过（同日复现，`verified = true`），L4 最小 G3 通过（mock 决策） |
| native | **没验证**。正式 L4 跑在兼容栈上，不等于 OpenHarmony 真机端到端跑通 |

华为 MatePad 11 是 HarmonyOS 商用平板，只能当演示与交互入口，不当运行节点。token 效率是设计目标，**不给百分比**。

## 凭什么信这些数字

数字能查，链条也交给了机器看：

约定不能改的判据先冻结，再由只读审计器逐条复核。审计器改不了被测对象，被测对象也不能自己宣布通过。
计划阶段的契约门挡在派发之前：证据必须此刻读得到、必须能被评审看见、极性必须写清楚、
CLI 入口形态唯一、每条已解决的异议都要有指派。
提交前的凭据扫描与替换记录在 [`engine/INCLUSION-MANIFEST.md`](engine/INCLUSION-MANIFEST.md)，
`.env` 不发布。仓库测试在本机与干净 clone 下都跑通。

## 30 秒跑起来

```bash
# 仓库自带测试（离线）
python -m pytest -q

# 三模式演示，不联网、不调模型
cd deliverables/converged-submission-rc2
python demo/run_demo.py --mode A     # B / C 同理
```

QEMU 侧的复现步骤见 [`RC2-OHOS-L4-PREREQUISITES.md`](deliverables/converged-submission-rc2/docs/RC2-OHOS-L4-PREREQUISITES.md)。

## 仓库地图

| 位置 | 内容 |
|---|---|
| [`ENGINE-OVERVIEW.md`](ENGINE-OVERVIEW.md) | 引擎一页说明（机制、证据、边界） |
| [`engine/`](engine) | 引擎全量：源码、测试、报告、[`competition-delivery/`](engine/competition-delivery)、[`competition-evidence-audit/`](engine/competition-evidence-audit)、[`results/`](engine/results) |
| [`deliverables/converged-submission-rc2/`](deliverables/converged-submission-rc2) | 收敛后的提交包，单源口径见其 [`SUBMISSION-INDEX.md`](deliverables/converged-submission-rc2/SUBMISSION-INDEX.md) |
| [`adapters/ohos/`](adapters/ohos) | OpenHarmony 侧适配层与 QEMU 证据 |
| [`results/`](results) | 实验与 L4 结果 JSON |
| [`docs/使用手册.md`](docs/使用手册.md) | 完整操作手册 |
