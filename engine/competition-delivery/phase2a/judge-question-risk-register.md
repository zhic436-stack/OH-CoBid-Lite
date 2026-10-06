# Judge Question Risk Register（Phase 2A）

> 原则：**不许编数字、不许跨域、不许把未验证说成已完成。**

**Q1 你们真的在 OpenHarmony 上运行了吗？**
没有。Agent 协作内核与平台无关；我们完成的是面向 OpenHarmony 的适配层工程探索
（DSoftBus / bridge / shim / AARCH64），**native 端到端执行未验证**。

**Q2 为什么叫"面向 OpenHarmony"？**
因为目标场景、适配层工程与平台接口设计都围绕 OpenHarmony 分布式能力；
"面向"描述设计目标与适配工作，**不等于**"已原生运行"。

**Q3 和普通 multi-agent framework 有什么不同？**
三点：①critics 同轮互不可见 + family 异构硬门的**反趋同**设计；
②冲突由**证据门控 + 确定性 lock 状态**裁决，而非投票或互相说服；
③执行链的**权限边界由程序持有**（claim/租约/依赖/终态推导都不是模型说了算）。

**Q4 为什么不用投票？**
投票把"多数"当作真值来源；我们要求"每一条有效反对都被解决"。
未解决的 blocking objection 会直接导致 `execution_allowed=false`（`LOCK_DISPUTED`）。

**Q5 为什么多个 Agent 不共享所有上下文？**
共享完整 reasoning 会导致趋同（同质化），削弱交叉检查价值。我们共享**事实**，不共享**脑子**。

**Q6 如何防止 Agent 互相带偏？**
同轮隔离 + 异构硬门 + 证据门控（`kind=none` 永不 VERIFIED）+ 确定性裁决。

**Q7 谁决定任务最终能不能执行？**
程序。VDC 的 lock 状态、dispatch 校验、Workboard 状态机、ReviewGate 的
accept→DONE/reject→BLOCKED —— 都是确定性程序裁决。

**Q8 真实模型到底跑到了哪里？**
在一次冻结 canary 中：真实 VDC 控制门完成 → 真实 Planner 生成任务 + dispatch admission
成功 → **真实 Worker 执行了首层任务 T1**。
（T2/T3 未执行；ReviewGate 未观察到；Reviewer 调用 = 0。）

**Q9 哪些部分只是测试？**
编排与契约的自动化测试、validator 契约测试（含 4 个负例）属**测试**，
不计为真实通信证据。历史 L4 日志的闭合性**未建立**。

**Q10 DSoftBus 到底验证到了哪一级？**
现有 DSoftBus 库与 shim **工件存在**（AARCH64），静态 DT_NEEDED 字符串级近似未发现缺失
soname；但**没有真实 guest loader 执行**，因此**不能**声称运行时依赖已证明、
更不能声称 native OpenHarmony 上的 DSoftBus 通信已验证。

**Q11 为什么 L4 没有正式跑？**
机械 preflight 显示环境不满足：**缺可启动 kernel**（项目资产范围内 0 个），
现有 sysroot 是 SDK-only（无可启动 rootfs/init）。按纪律 fail-closed 停止，
**拒绝**用 host relay 替代正式环境。formal quota 0/1 仍保留。

**Q12 相比单 Agent 有什么意义？**
单 Agent 无法自我交叉检查；本系统把"不信任任何单一 agent 的自我评价"做成机制：
异构 critic + 证据门控 + 程序裁决。

**Q13 token efficiency 有实际数字吗？**
**没有可靠的 A/B 数字，因此不给任何百分比。** 目前只有设计原则与机制描述。

**Q14 系统是否已经全自动？**
必须区分：**架构层面**的控制链是自动的（程序调度、状态机、fail-closed）；
**真实 provider 全端到端**未被证明（只观察到首层 Worker）。

**Q15 下一步怎么落到真正 OpenHarmony 设备？**
工程路线：①补齐可启动 kernel + rootfs/init；②验证 harness 启动契约；
③执行保留的唯一一次正式 L4 run（compatibility-stack 域）；
④再单独评估 native OpenHarmony 路线。**不是**声称"已经完成"。


---

## Validation Note (Phase 2A-R)

以下行含高风险词但**未映射到 supported claim**，按 repaired registry 应视为 design/future/forbidden：

- L23 `完整` ⇒ 共享完整 reasoning 会导致趋同（同质化），削弱交叉检查价值。我们共享**事实**，不共享**脑子**。
- L44 `已验证` ⇒ 更不能声称 native OpenHarmony 上的 DSoftBus 通信已验证。
- L44 `native` ⇒ 更不能声称 native OpenHarmony 上的 DSoftBus 通信已验证。
- L65 `native` ⇒ ④再单独评估 native OpenHarmony 路线。**不是**声称"已经完成"。
