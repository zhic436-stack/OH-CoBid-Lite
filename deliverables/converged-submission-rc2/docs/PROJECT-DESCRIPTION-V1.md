# CoBid 项目说明书 V1

**项目名称**：面向OpenHarmony的多Agent自主协商系统
**英文工作名**：CoBid

---

## 1. 项目背景

大模型能力提升后，一个自然的工程直觉是"多接几个模型会更聪明"。
但实际工程中，多 Agent 系统面临的问题与单 Agent 完全不同：

- **协作成本**：Agent 之间的上下文传递本身就是 token 开销；
- **认知同质化**：一旦共享完整推理，Agent 迅速趋同，交叉检查失效；
- **无效争论**：辩论没有终止条件，也没有真值判据；
- **权威模糊**：谁有权决定"这件事可以执行"？
- **执行不可问责**：模型说"完成"不等于完成。

OpenHarmony 生态中的分布式设备协同场景（DSoftBus、多设备协作）恰恰需要
**多方参与、结果可审查、执行可恢复**的自动化决策机制。CoBid 面向这一场景设计。

---

## 2. 问题定义

**核心问题**：如何在有限 token 预算与不确定环境下，让认知不同的 Agent
保持独立判断、有效处理冲突，并最终形成**可执行、可审查、可恢复**的结果。

形式化地说，系统必须在三类压力下保持正确：
① 模型会自信地给出错误主张；② 模型会互相带偏；③ 执行阶段的副作用不可撤销。

---

## 3. 设计目标

1. **不信任任何单一 Agent 的自我评价**——包括"我说完了"与"我做得对"。
2. **所有 AI 至少发布一条异议**——异议是一等对象，不是失败信号。
3. **三类机制收敛**：历史校准、交叉检查、可验证反对。
4. **系统不要求共识**——只要求所有有效反对都被解决。
5. **权限与秩序由程序持有**——模型不掌握权威状态。
6. **每 token 的有效认知**（`effective cognition per token`）——这是**设计目标**，
   当前**没有**可靠 A/B 数字，因此本说明书不给任何效率百分比。

---

## 4. 总体架构

四层职责划分：

1. **协商层（VDC）**：候选提出、盲批判、证据门控、有界修复、确定性锁。
2. **规划层（Planner）**：任务分解 + 确定性校验 + Plan Lock。
3. **执行控制层（Workboard / Resource Lock / Worker Runtime）**：状态机、租约、依赖、领任务。
4. **审查层（Review Gate）**：唯一 DONE 权威。

贯穿原则：**模型提供认知，程序提供裁决。**

---

## 5. Agent Roles

- **Proposer**：提出候选方案/解。
- **Critic（盲）**：同轮互不可见，强制家族异构，提出结构化异议。
- **Verifier**：对异议的证据充分性做判定（受 evidence gate 约束）。
- **Planner/Decomposer**：把锁定方案拆成可执行任务 DAG。
- **Worker**：领取并执行任务，产出交付物。
- **Reviewer**：审查交付物，裁决 DONE / 打回 / 阻塞。

能力约束：每个角色有**角色范围的执行能力契约**（role-scoped execution capability
contract @1）。任务所需能力取自**被指派角色**的能力域——能力分类不等于运行时可用性，
两者被显式区分。

---

## 6. VDC Negotiation

```
Propose ──▶ Blind Critique ──▶ Evidence Gate ──▶ Bounded Repair ──▶ LOCK_RESOLVED / LOCK_DISPUTED
```

- 异议是**结构化对象**（主张 / 依据 / 严重度 / 是否阻塞）。
- `evidence.kind = none` 的异议**永不** VALIDATED ⇒ 无证据不能靠措辞取胜。
- **blocking objection 未解决 ⇒ `execution_allowed = False`**。
- 修复是**有界的**，不是无限辩论。

---

## 7. Evidence Gate

判定原则（本项目最核心的纪律之一）：

- **README IS NOT EVIDENCE**；**SUMMARY IS NOT RAW PROOF**；
- **COMPATIBILITY IS NOT NATIVE EXECUTION**；
- **INTERACTION ENTRY IS NOT EXECUTION NODE**；
- **MISSING EVIDENCE MUST NOT BE REPAIRED BY WORDING INFLATION**。

证据门控只回答一个问题：**这条主张是否被 raw evidence 按其精确粒度支持？**

---

## 8. Planner / DAG

- 分解结果必须通过**确定性校验**（结构与可执行性），否则 `DISPATCH_INVALID`。
- 能力不可行时**结构化早退**（`PLANNER_CAPABILITY_INFEASIBLE`），而不是让执行阶段莫名失败。
- 规划器**不把答案预先写进任务提示**——任务必须是"要做的事"，不是"要抄的答案"。

---

## 9. Workboard

确定性状态机：任务状态转移、依赖满足、认领与租约、阻塞传播。
**权威认领归 Worker Runtime**；编排器只表达确定的调度意图（刻意的权限分离）。

已知登记缺陷（未修，如实记录）：`DERIVE_RUN_STATUS_BLOCKAGE_NOT_TRANSITIVE`
——因果阻塞的传递性推导在多层链上不完整。

---

## 10. Resource Lock

任务在执行前必须获得其声明的资源锁；释放与续租幂等。
**零资源需求是一致空操作**（`NO_RESOURCES_REQUIRED`），不产生幻影锁行——
这个修复来自真实缺陷：早期版本会让"不需要资源的任务"无法被 worker 执行。

---

## 11. Worker Runtime

- 领取任务 → 执行 → 产出交付物 → 提交。
- 与 `worker_runtime` 程序契约交互；交付物为空会被**程序打回**（真实发生过）。
- **执行能力受角色域约束**：不在域内的能力需求在派单阶段就会被拒绝。

---

## 12. Review Gate

**唯一的 DONE 权威**。审查通过 → DONE；不通过 → 打回或阻塞。
Worker 的自我评价**不构成**完成。

---

## 13. Crash / Resume

- 原则：`safe_boundary_resume` + `ambiguous_side_effect_fail_closed`。
- **不可变 checkpoint**：已验证的持久步骤是权威来源；manifest 落后时以步骤为准且不重写；
  manifest 超前或序号重复则判定 checkpoint 损坏并 `fail_closed`。
- `EXACTLY_ONCE_CLAIM = False`：**我们不声称**已实现恰好一次语义。

---

## 14. Capability Contract

`role-scoped-execution-capabilities@1`：
`required_capabilities(task)` 取**被指派角色**的最小执行能力集合。
**能力分类（角色域）≠ 运行时可用性**——这个区分避免了"注册表里有某能力"被误当成
"该角色能执行该能力"，也避免了把不可行任务推给执行阶段。

---

## 15. OpenHarmony Compatibility Architecture

三层，必须分开陈述：

| 层 | 内容 | 状态 |
|---|---|---|
| Layer 1 | Agent Coordination Core（平台无关） | **已实现并测试** |
| Layer 2 | OpenHarmony-oriented Compatibility Layer（DSoftBus 库 / bridge / shim / AARCH64 工件） | **资产存在；链路未闭合** |
| Layer 3 | Native OpenHarmony 执行 | **未验证** |

环境事实（机械记录）：
- 宿主存在 QEMU 可执行文件（绝对路径已知，不在 PATH）；
- 存在 AARCH64 openEuler **SDK sysroot**（非 bootable rootfs：无 `/bin`、无 shell、无 init）；
- 存在 AARCH64 DSoftBus 库与 shim 工件；静态 `DT_NEEDED` 字符串级近似未发现缺失 soname
  （**这是静态近似，不是运行时加载验证**）；
- **已检查的项目资产范围内未发现可启动 kernel**（不推断为"整机不存在 kernel"）。

---

## 16. 实验与验证

- **自动化测试**：协作内核控制链（状态机、租约、依赖、审查、恢复）有测试覆盖；
- **真实验证**：一次冻结的真实 provider canary（累计真实调用 36 次），观察到
  VDC 控制门、Planner 真实生成 + dispatch admission、以及**首层 Worker 执行**；并已 **r191 全链**：T1–T4 全 DONE → canonical PROJECT SUCCESS → 冻结闭包 R1–R11 **24/24**（ReviewGate 真实裁决 reviewer=[1,1,1,1]）；
- **证据流水线验证**：机械 validator 的契约测试（正例 + 4 个负例）已通过——
  这不计为通信实验结果，只证明判定工具本身可靠；
- **环境可行性**：正式 L4 run **未启动**（preflight 因缺少可启动 guest 环境而 fail-closed）。

---

## 17. 当前成果

**BUILT**：VDC / Planner / Workboard / Resource Lock / Worker / Review Gate 全链控制平面。
**REAL-PROVIDER OBSERVED**：VDC 控制门、Planner 生成 + dispatch admission、首层 Worker（仅 T1）。
**TESTED**：上述机制的自动化测试。
**COMPATIBILITY ASSETS**：DSoftBus 库、shim、SDK sysroot、宿主 QEMU。
**NOT YET PROVEN**：native OpenHarmony 执行、L4 双端闭环、ReviewGate 真实路径、完整自主链、
exactly-once 语义、token 效率改善数字。

---

## 18. 已知边界

（与 §17 NOT YET PROVEN 同口径；**任何材料不得越过这条线**。）
MatePad 11 为**交互/演示终端**，不是 native OpenHarmony 执行节点。

---

## 19. 创新性

四个主创新（其余为工程实现细节）：
① **异构认知协商**（共享事实，不共享脑子）；
② **VDC + Evidence Gate**（证据门控 + 确定性锁，拒绝投票/无限辩论/拍板）；
③ **Capability-aware Autonomous Execution**（authority-separated 执行流水线）；
④ **Token-efficient AI Organization**（设计目标：每 token 的有效认知）。

---

## 20. 应用场景

- OpenHarmony 分布式设备协同中的**多方决策与任务编排**；
- 需要**可审查、可恢复**的自动化执行链的工程场景；
- 异构模型混用的企业/科研协作场景（不同能力、不同成本的模型协同）。

---

## 21. 后续路线

1. 补齐可启动 guest 环境 → 验证 harness 启动契约；
2. 执行保留的唯一一次正式 L4 run（compatibility-stack；`max_formal_runs = 1`，成败皆留）；
3. 打通 T2/T3 与 ReviewGate 的真实 provider 路径；
4. 独立评估 native OpenHarmony 设备落地（**不与 compatibility-stack 证据混用**）。
