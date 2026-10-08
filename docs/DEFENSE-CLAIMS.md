# 答辩主张（收敛版）与逐条支撑 / 暂不主张清单

> 原则：**主张 ≤ 证据**；任何超出下面"支撑"栏的更强说法，须**逐项补齐后再加入**。

---

## 一、主张（收敛版，建议照此表述）

> **项目已实现可审计的协作与异议处理机制，并完成兼容栈通信验证。**

拆成两句可辩护的子主张：

| # | 子主张 | 支撑证据（可复核） |
|---|---|---|
| **C1** | **可审计的协作与异议处理机制已实现**：不要求达成共识，只要求**每条有效反对被处理**；终态由确定性程序裁决，模型不能自行宣布完成 | `engine/EVIDENCE-RUNS/r191/closure-24of24.log`：`ALL required tasks DONE {T1..T4}`、`ReviewGate 真实裁决`、`reviewer 调用有界（≤4/task）=[1,1,1,1]`、`单一 terminal 提交（恰一次）`、`strict dispute-verifier audit 14 passed`、`canonical pytest -q → 709 passed`；异议机制的效果见 `docs/SINGLE-AGENT-VS-MULTI-AGENT.md`（未发现错误率 0.1333 → 0.0000，**归因到交叉检查**） |
| **C2** | **兼容栈通信验证已完成** | `results/l4-dsoftbus-formal-20261006.json`：`transport=dsoftbus`、`bridge tag=bridge-channel-v1.0-verified`、`build=cb285c3`、`runs=18`、`G3_ohcobid_full` 实发 **4 条 / 808 字节**、`broadcast_drops=0`、`criteria_passed=true`；执行位置以 `transport_run.scope` 原文为准（**Agent 决策在宿主机**） |

**三条链的执行位置**见 `docs/END-TO-END-TRACE.md`（引擎 r191 / 兼容栈 L4 / 鸿蒙端 App，逐步标注）。

---

## 二、随主张必须同时出现的边界（否则会被判为过度主张）

1. **不主张多 Agent 提高正确率**：四臂成功率同为 0.8667（`results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md`）；
2. **不主张"源项目不变"**：r191 的运行在源树内**创建了 3 个交付物**（`pyproject.toml`/`src/cli.py`/`tests/test_cli.py`），并产生缓存与字节码；`AUTO_APPLY_TO_SOURCE=false` 只表示**未回写**（见 `docs/EVIDENCE-FIELD-EXPLAINERS.md`，含 `project-diff.patch` 全文）；
3. **不主张"最终一致 / 无冲突 / 安全执行"**：`MAX_ROUNDS=2`、`budget=3/4`、`reviewer≤4` **只界定轮数/次数上限**，不蕴含这些结论；要主张须**另行给出定义、假设、证明范围与可检验形式**（见 `docs/END-TO-END-TRACE.md` §5）；
4. **不主张"Agent 运行在鸿蒙设备上"**：设备只做**交互与展示**，服务端记录是硬证据（`deliverables/converged-submission-rc2/EMULATOR-RUN-EVIDENCE.md`）；
5. **不提供 token 百分比**：token 效率是**设计目标**，无可靠 A/B 数字。

---

## 三、「逐项补齐后再加入」的更强主张（现在**不得**使用）

| 暂不主张 | 现状（如实） | 补齐条件 |
|---|---|---|
| **native OpenHarmony 端到端执行** | 未验证；已完成的是**适配层工程探索**（DSoftBus / AARCH64 / shim）与**兼容栈通信验证** | 需在原生 OH 环境跑通并留下同等强度的记录 |
| **真机侧 Agent 执行** | 未发生（Agent 决策在宿主机；平板定位为用户侧交互终端） | 需真机侧执行体 + 同口径证据 |
| **安全性/一致性形式化结论** | 未提供定义/假设/证明范围 | 按 `END-TO-END-TRACE.md` §5.2 补齐四项 |
| **多 Agent 协商提升效果** | 成功率无差异；差异可归因到交叉检查单一机制 | 需同题集、开辩论、与 `G0/G3` 同口径的对照实验 |
| **异议生命周期的量化价值** | **未测**（2×2 消融跑的是 `--no-debate`） | 补跑：同题集开辩论，与 `G0_single`/`G3_full` 同口径 |

---

## 四、一句话答辩稿

> 我们实现了**可审计的协作与异议处理机制**：不要求所有 Agent 达成共识，只要求每条有效反对被处理，终态由确定性程序裁决，`r191` 上走完一次完整生命周期，T1–T4 全 DONE、ReviewGate 真实裁决、闭包审计 **24/24**。
> 我们也**完成了兼容栈通信验证**：冻结的桥 + DSoftBus，在正式 run 里真实发出 4 条消息 / 808 字节、零丢包。
> 我们要主动说明边界：**成功率上单 Agent 与我们相同（0.8667）**，我们的可测差异在**未被发现的错误率（0.1333 → 0.0000）**，且该差异**归因到交叉检查**这一机制；
> **原生 OpenHarmony 端到端执行与安全性形式化结论，我们尚未证明**，会逐项补齐后再加入主张。
