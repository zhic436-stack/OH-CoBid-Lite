# Submission Copy Bank V1（可直接复制）

## 项目名称
- 中文：**面向OpenHarmony的多Agent自主协商系统**
- 英文工作名：**CoBid**

## 一句话简介
CoBid 让认知不同的 AI Agent 在保持独立判断的前提下协作完成复杂任务：
冲突不靠投票、不靠互相说服，而靠结构化异议、证据门控与确定性程序裁决。

## 50 字简介
面向 OpenHarmony 场景的异构多 Agent 自主协商与任务执行系统：共享事实不共享脑子，
以证据门控与确定性锁解决冲突，权限与秩序由程序持有。

## 100 字简介
CoBid 是一个面向 OpenHarmony 场景的异构多 Agent 自主协商与任务执行系统。
它研究如何以较低 token 与协调成本组织认知能力不同的 AI Agent：
通过结构化异议、证据门控、能力约束、任务编排、执行与审查机制完成复杂任务。
核心主张是「共享事实，不共享脑子」与「程序控制秩序与权限，模型提供认知」，
系统不要求所有 Agent 达成共识，只要求所有有效反对都被解决。

## 200 字简介
CoBid 是一个面向 OpenHarmony 场景的异构多 Agent 自主协商与任务执行系统。
多 Agent 卡住的地方，多半不在模型数量：是协作太贵、大家想得一样、吵起来没结果、谁说了算也不清楚。
CoBid 用三层机制回应：①**异构认知协商**，critic 同轮互不可见并强制家族异构，
避免共享完整推理导致趋同；②**VDC + 证据门控**，异议必须是结构化对象，
没有证据的主张永不生效，未解决的阻塞异议直接使执行被拒绝（`LOCK_DISPUTED`）；
③**程序持有权威**，从计划成锁、任务 DAG、工作板状态机、资源锁到任务认领与审查裁决，
权限边界全部由确定性程序掌握，Review Gate 是唯一的完成权威。
其设计目标是提高「每 token 的有效认知」，即在不增加 Agent 数量的前提下提升协作质量。

## 500 字项目介绍
（在 200 字基础上补足以下两段）

**工程实现**：系统实现了完整控制链，VDC 协商（候选、盲批判、证据门控、有界修复、
确定性锁状态）、Planner（任务分解 + 确定性校验 + Plan Lock）、Workboard（状态机、租约、
依赖、阻塞传播）、Resource Lock、Worker Runtime（权威任务认领与执行）与 Review Gate
（唯一 DONE 权威）。崩溃恢复遵循安全边界续跑与副作用不明确即 fail-closed 的原则，
以不可变 checkpoint 保证已验证状态不被回退。能力约束采用角色范围执行能力契约
（role-scoped execution capabilities），并把「能力分类」与「运行时可用性」严格区分。

**验证现状（如实说明）**：在一次冻结的真实模型 canary 中，我们观察到三段真实路径，
VDC 控制门完成、Planner 真实生成任务且 dispatch 准入成功、以及**首层任务 T1 的真实 Worker 执行**；
历史上 T2/T3 未执行、Review Gate 未被观察到；**现已推进**：**r191 全链**：T1–T4 全 DONE → canonical PROJECT SUCCESS → 冻结闭包 R1–R11 **24/24**（ReviewGate 真实裁决 reviewer=[1,1,1,1]）。
在 OpenHarmony 方向上，项目已完成适配层的工程资产（AARCH64 的 DSoftBus 库、shim、
bridge 相关资产）与兼容性探索，但 **native OpenHarmony 端到端执行尚未被证明**。
我们同样明确：token 效率目前是设计目标，没有可靠 A/B 数字，因此不提供百分比。

## 项目背景
大模型能力提升后，"多接几个模型"成为自然直觉，但工程上会立刻遇到协作成本上升、
认知趋同、争论不收敛与权威归属不清的问题。OpenHarmony 的分布式设备协同场景
（DSoftBus、多设备协作）尤其需要**多方参与、结果可审查、执行可恢复**的自动化决策机制。

## 核心创新
1. **异构认知协商**（共享事实，不共享脑子）
2. **VDC + Evidence Gate**（证据门控 + 确定性锁；拒绝投票与无限辩论）
3. **Capability-aware Autonomous Execution**（权限分离的执行流水线）
4. **Token-efficient AI Organization**（设计目标：每 token 的有效认知）

## 技术路线
平台无关协作内核（VDC → Planner → Workboard → Worker → Review Gate）
＋ 平台适配层（DSoftBus / bridge / shim / AARCH64 工件）
＋ 目标设备场景（OpenHarmony 分布式协同）。

## OpenHarmony 相关性
采用三层结构说明：Layer 1 协作内核（平台无关，已实现并测试）；
Layer 2 面向 OpenHarmony 的兼容适配资产（已存在，流程未闭合）；
Layer 3 native OpenHarmony 执行（**未验证**）。
协作内核与适配层**刻意解耦**，使协商架构不依赖单一模型或单一设备运行时。

## 当前成果
- 已构建：完整控制平面（协商 / 规划 / 工作板 / 资源锁 / 执行 / 审查 / 恢复）
- 真实模型观察到：VDC 控制门、Planner 生成 + dispatch 准入、**首层 Worker 执行（仅 T1）**
- 已测试：上述机制的自动化测试
- 兼容资产：AARCH64 DSoftBus 库、shim、SDK sysroot、宿主 QEMU 可执行
- **尚未证明**：native OpenHarmony 执行、L4 双端跑通、Review Gate 真实路径、
  完整自主链、exactly-once、token 效率数字

## 应用价值
适用于需要多方决策、结果可审查、执行可恢复的自动化场景，
尤其是 OpenHarmony 生态中的分布式设备协同，以及异构模型混用的企业/科研协作。

## Future Work
1. 补齐可启动 guest 环境（kernel + rootfs/init）并验证启动契约；
2. 执行保留的**唯一一次**正式 L4 evidence run（compatibility-stack，成败皆留）；
3. 打通 T2/T3 与 Review Gate 的真实模型路径；
4. 独立评估 native OpenHarmony 设备落地。
