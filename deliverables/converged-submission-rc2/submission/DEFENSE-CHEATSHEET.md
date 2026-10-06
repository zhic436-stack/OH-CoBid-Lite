# 答辩 Cheat Sheet（考前 5 分钟）

## One-liner
**让认知不同的 AI 保持独立判断，但仍然能够形成可执行的共同决策。**

## 四个创新（只记这四条）
1. **Heterogeneous cognition** — 共享事实，不共享脑子
2. **VDC + Evidence Gate** — 证据门控 + 确定性锁（`LOCK_DISPUTED` ⇒ 拒绝执行）
3. **Capability-aware autonomous execution** — authority-separated pipeline
4. **Token-efficient organization** — `Design Objective`（**无数字**）

## 架构路径（一口气说完）
VDC → Plan Lock → Planner/DAG → Workboard → Resource Lock → Worker → **Review Gate(唯一 DONE 权威)**

## 三个真实 provider 事实（必须带 caveat）
- **VDC**：REAL PROVIDER OBSERVED（`LOCK_RESOLVED`）
- **Planner**：REAL GENERATION + DISPATCH ADMISSION OBSERVED（3 tasks）
- **Worker**：REAL EXECUTION OBSERVED — **T1 ONLY**（历史回放证据；**另见 r191 全链证据：全部必需任务 DONE → PROJECT SUCCESS → 闭包 R1–R11 24/24**）；T2/T3 未执行；**ReviewGate 未观察到**

## OpenHarmony 边界（一个字都不许越）
> 面向 OpenHarmony 场景设计并完成适配层工程探索（DSoftBus / AARCH64 / shim）；
> **native OpenHarmony 端到端执行尚未被证明。**

## 十个最危险问题 · 一句话回答
1. **真跑在 OpenHarmony 上吗？** → 没有；三层区分，native 未验证。
2. **没跑为什么叫面向？** → 目标场景 + 适配层工程，且内核与平台刻意解耦。
3. **和 AutoGen/CrewAI 区别？** → 反趋同 + 证据判据 + 程序持有权限。
4. **多 Agent 不会更费 token？** → 是风险；我们提高每 token 有效认知，但**不给数字**。
5. **token 效率数据？** → 没有；是设计目标，相关优化路线已冻结。
6. **为什么不用投票？** → 多数不能裁定真值；我们要求每条有效反对被解决。
7. **谁有最终执行权？** → 程序；Review Gate 是唯一 DONE 权威。
8. **怎么防幻觉？** → 证据门控 + 盲批判 + 程序校验；不声称消灭幻觉，只让它拿不到权威。
9. **ReviewGate 为什么没跑通？** → T1 被程序契约打回（交付物为空）；Reviewer 调用 = 0，如实登记。
10. **L4 为什么没做？** → preflight 判定缺可启动 kernel/rootfs；fail-closed，额度保留未用。

## 禁止说的话
- 已适配 / 已在 OpenHarmony 6.0.0.1 运行 / 全面完成鸿蒙适配
- L4 已打通 / 六项通过 / 全自主执行链已跑通 / ReviewGate 已验证
- 节省 N% token / production ready / competition ready
- "本机不存在 kernel"（只能说：已检查的项目资产范围内未发现）
