# CoBid — 面向OpenHarmony的多Agent自主协商系统（Narrative v1）

> **本文所有事实主张均可回溯到 `competition-claim-registry.json`。**
> 凡是 registry 里 status ≠ PROVEN 的内容，本文明示为"部分/未验证/设计目标"。

## 1. Problem

多 Agent 系统的瓶颈不是"模型不够多"，而是：协作成本、认知同质化、无效争论、
authority 归属不清、token 膨胀、执行不可问责。

## 2. Insight

**共享事实，不共享脑子。** 以及：**程序控制秩序，模型提供认知。**

## 3. System

`VDC → Planner → Workboard → Worker → ReviewGate`，每一段都有明确的
evidence / control authority 边界：模型提出与判断，程序裁决状态与权限。

## 4. Innovation（四个轴，均来自 registry 支持的架构 claim）

**I. 异构认知协商** —— critics 同轮互不可见 + family 异构硬门，抵抗趋同。
**II. VDC + Evidence Gate** —— 冲突不靠无限辩论/多数投票/互相说服，而靠结构化异议、
verifier、证据门控与确定性 lock 状态（含 `LOCK_DISPUTED`）。
**III. 能力感知自主执行** —— Plan Lock → DAG → Workboard → Resource Lock → Worker →
ReviewGate，权限边界由程序持有（含 role-scoped capability contract 与结构化 infeasibility）。
**IV. Token 效率组织** —— 目标 `effective cognition per token`：稳定事实复用、异构认知、
确定性控制平面、最小必要上下文、证据驱动升级（**设计原则**）。

## 5. OpenHarmony Relevance（三层，强度 A > B > C）

- **Layer A**：Agent 协作内核，平台无关 —— 已实现并测试。
- **Layer B**：DSoftBus / bridge / shim / AARCH64 兼容适配资产 —— **资产已在，链路未闭合**。
- **Layer C**：面向 OpenHarmony 的分布式协作场景 —— **native 执行未验证**。

**本节的允许表述上限**：见 `competition-wording-bank.md` §1。

## 6. What We Actually Validated

| 类别 | 状态 |
|---|---|
| 架构与测试 | 已实现（含 430+ 自动化测试通过） |
| **真实 provider 观察到的路径** | VDC 控制门 / Planner + dispatch admission / **首层 Worker 执行（仅 T1）** |
| 兼容适配资产 | 已存在（DSoftBus 库、shim、SDK sysroot、QEMU 宿主可执行） |
| native OpenHarmony 执行 | **未验证** |

## 7. Engineering Discipline

fail-closed 的 preflight；`evidence.kind=none` 永不 VERIFIED；不可变 checkpoint 与
append-only 记录；**拒绝**用 host relay 冒充正式环境、**拒绝**把 synthetic validator
契约测试当作真实通信证据、**拒绝**升级未闭合的证据。

## 8. Current Boundary

**目前没有证明 native OpenHarmony 端到端执行**；L4 正式运行未启动，historical 闭环为 0。

## 9. Next Step

环境就绪后执行**保留的唯一一次正式 L4 evidence run**（quota 0/1 未消耗）。
**不得**写成当前已经完成。


---

## Validation Note (Phase 2A-R)

以下行含高风险词但**未映射到 supported claim**，按 repaired registry 应视为 design/future/forbidden：

- L32 `已实现` ⇒ - **Layer A**：Agent 协作内核，平台无关 —— 已实现并测试。
- L42 `已实现` ⇒ | 架构与测试 | 已实现（含 430+ 自动化测试通过） |
