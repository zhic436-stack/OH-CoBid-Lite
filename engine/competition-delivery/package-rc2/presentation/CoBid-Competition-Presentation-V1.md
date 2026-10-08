# CoBid Presentation V1（source，共 12 页）

## 1. CoBid

> 让认知不同的 AI 保持独立判断，但仍然能够形成可执行的共同决策。

- 面向 OpenHarmony 的多 Agent 自主协商系统
- 共享事实，不共享脑子
- 程序控制秩序，模型提供认知
- Domain: Agent coordination core (platform-agnostic)

_Notes_: Opening: establish this is an AI organization governance system, not a chatbot.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 2. Problem

> 多 Agent 的问题不是 Agent 不够多，而是它们如何保持独立判断、处理冲突，并安全进入执行。

- 协作成本随 Agent 数量上升
- 共享完整推理 ⇒ 认知同质化 ⇒ 交叉检查失效
- 辩论没有终止条件与真值判据
- 权威模糊：谁有权决定『可以执行』？
- 模型说『完成』≠ 完成

_Notes_: Make the audience agree the problem is real before showing the system.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 3. Core Insight

> 共享事实，不共享脑子。

- critics 同轮互不可见 + 强制异构家族
- 异议必须留下证据，否则永不生效
- 程序控制秩序与权限，模型提供认知
- 不要求共识，只要求所有有效反对被解决

_Notes_: This is the single most important slide of the project.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 4. Overall Architecture

> 四层职责分离的平台无关协作内核。

- VDC → Plan Lock → Planner/DAG → Workboard → Resource Lock → Worker → Review Gate
- Evidence Gate 横向控制关键决策
- 每个环节的状态与权限由确定性程序持有
- 已实现并有自动化测试覆盖

_Notes_: Show engineering completeness: this is a control system, not a prompt chain.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 5. VDC Negotiation

> 冲突靠结构化异议 + 证据门控 + 确定性锁解决。

- Proposer · Independent Critics · Verifier · Evidence Gate · Objection Ledger
- evidence.kind = none ⇒ 永不 VALIDATED
- blocking objection ⇒ execution_allowed = false
- 终局：LOCK_RESOLVED 或 LOCK_DISPUTED

_Notes_: Explain the original mechanism; this is where judges decide originality.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 6. Why Not Voting / Debate

> 多数不能裁定真值，只有证据能。

- Voting: 少数异议被淹没，无证据要求，权威=多数
- Free-form debate: 无终止条件，token 膨胀，易互相说服
- CoBid VDC: 异议保留 + 证据要求 + 有界收敛 + 程序裁决
- 不声称任何未经验证的性能数字

_Notes_: Pre-empt the most likely technical challenge.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 7. Autonomous Execution

> Authority separation: 模型不能自己宣布完成。

- 控制平面（程序）：Plan Lock · DAG · dispatch 校验 · Workboard · Resource Lock
- 执行平面（模型）：Worker 领取（权威 claim）并产出交付物
- Review Gate 拥有唯一 DONE 裁决权
- fail-closed 拒绝路径：DISPATCH_INVALID / CAPABILITY_INFEASIBLE / 交付物为空

_Notes_: Emphasize that authority is program-held, not model-declared.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 8. OpenHarmony Relationship

> 协商内核与平台适配刻意解耦；OpenHarmony 是目标设备场景。

- Layer 1 Agent Coordination Core — 已实现并测试（强度高）
- Layer 2 Compatibility / DSoftBus / AARCH64 — 资产存在，流程未闭合（中）
- Layer 3 Native OpenHarmony Target — NOT YET PROVEN
- 『面向』描述设计目标与适配层工程，不等于已原生运行

_Notes_: State the boundary proactively and visibly; this builds credibility.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 9. What Actually Ran

> Real-provider observed — 三段，限制同样明确。

- VDC: REAL PROVIDER OBSERVED（控制门完成，LOCK_RESOLVED）
- Planner: REAL GENERATION + DISPATCH ADMISSION OBSERVED（3 tasks）
- Worker: REAL EXECUTION OBSERVED — T1 ONLY（历史回放证据；**另见 r191 全链证据：全部必需任务 DONE → PROJECT SUCCESS → 闭包 R1–R11 24/24**）（6 steps，随后被程序契约打回）
- ReviewGate（历史回放）: NOT OBSERVED；**现已观察到真实裁决**（r191，reviewer=[1,1,1,1]）
- T2 / T3（历史回放）未执行；**现已 T1–T4 全 DONE**（r191）

_Notes_: The honesty here is what makes the other claims believable.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 10. Demo / Evidence

> 即使模型想继续，程序也可以因为未解决的异议拒绝执行。

- REAL: LOCK_DISPUTED fail-closed → 执行被拒绝
- REAL: 证据补足 → LOCK_RESOLVED → 进入 planning / execution control
- 屏幕级标识：REAL PROVIDER EVIDENCE / SIMULATION / ARCHITECTURE VISUALIZATION
- L4 formal run 未启动；不拿替代品冒充（见 boundary）

_Notes_: This is AI organization governance, not multi-model chat.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 11. Four Innovations

> 四个主创新（不是功能列表）。

- 1 Heterogeneous cognition — 共享事实，不共享脑子
- 2 VDC + Evidence Gate — 证据门控与确定性锁
- 3 Capability-aware autonomous execution — authority-separated pipeline
- 4 Token-efficient organization — Design Objective（无 A/B 数字，不给百分比）

_Notes_: Keep token efficiency as #4 and explicitly labeled as a design objective.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明

## 12. Vision

> 从『多个 AI 一起聊天』，走向『多个 AI 像一个有制度的组织一样工作』。

- OpenHarmony 分布式设备协同是目标场景
- 下一步：补齐可启动 guest 环境 → 验证启动契约
- 执行保留的唯一一次正式 L4 run（compatibility-stack，成败皆留）
- native OpenHarmony 落地作为独立实验评估

_Notes_: Close with an engineering roadmap, not a slogan.

_BOUNDARY_: 面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明
