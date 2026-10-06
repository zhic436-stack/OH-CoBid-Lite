# Competition Wording Bank（Phase 2A）

> 所有对外材料（README / 说明书 / PPT / 答辩 / 演示 / 字幕 / submission）
> **必须从 `competition-claim-registry.json` 派生**，不得各写各的。

## 1. OpenHarmony（最敏感主题）

**Strongest Allowed**
> 系统面向 OpenHarmony 场景设计，并完成了相关兼容层、DSoftBus 组件与 AARCH64 适配资产的
> 工程探索与验证准备。

（据 registry：`ARCH-*` + `ENV-002` + `ENV-003`；**不含**任何 native 执行主张。）

**Conservative**
> 系统的 Agent 协作内核与平台无关；我们已完成面向 OpenHarmony 场景的适配层工程探索
> （DSoftBus / bridge / shim / AARCH64）。native OpenHarmony 端到端执行尚未验证。

**Forbidden**
> 系统已完整运行于 OpenHarmony 6.0.0.1。（见 `forbidden-claims.json` F-01/F-02）

## 2. 能力与编排

**Strongest Allowed**
> 已实现并测试了 VDC → Planner → Workboard → Worker → ReviewGate 的确定性控制链；
> 在一次冻结的真实 provider canary 中，观察到 VDC 控制门、真实 Planner 生成任务与 dispatch
> admission、以及**首层 Worker 执行（仅 T1）**。

**Forbidden**
> 全自主执行链已真实跑通 / ReviewGate 已验证。（F-07/F-09）

## 3. 证据纪律（可主动讲，是本项目优势）

**Allowed**
> 在正式证据运行前设置机械 preflight；环境不满足时 fail-closed；
> 拒绝用 host relay 替代正式环境，也拒绝把 synthetic validator 契约测试当作真实通信证据。

**Forbidden**
> 我们跑了 L4 并成功。（formal run 未启动）

## 4. Token 效率

**Allowed**
> 以 `effective cognition per token` 为设计目标：稳定事实复用、异构认知、
> 确定性控制平面、最小必要上下文、证据驱动升级。（**设计原则**）

**Forbidden**
> 相比单 Agent 节省 N% token —— **除非有可靠 A/B 数字；当前没有，不得编造。**

## 5. 平台位置（三层，必须保持）

| 层 | 内容 | 当前证据强度 |
|---|---|---|
| A | Agent 协作内核（平台无关） | **强** |
| B | 平台适配/兼容探索 | **中**（资产在、链未闭合） |
| C | native OpenHarmony 执行 | **未验证** |


---

## Validation Note (Phase 2A-R)

以下行含高风险词但**未映射到 supported claim**，按 repaired registry 应视为 design/future/forbidden：

- L15 `已完成` ⇒ > 系统的 Agent 协作内核与平台无关；我们已完成面向 OpenHarmony 场景的适配层工程探索
- L19 `完整` ⇒ > 系统已完整运行于 OpenHarmony 6.0.0.1。（见 `forbidden-claims.json` F-01/F-02）
- L24 `已实现` ⇒ > 已实现并测试了 VDC → Planner → Workboard → Worker → ReviewGate 的确定性控制链；
- L29 `已验证` ⇒ > 全自主执行链已真实跑通 / ReviewGate 已验证。（F-07/F-09）
- L29 `全自主` ⇒ > 全自主执行链已真实跑通 / ReviewGate 已验证。（F-07/F-09）
