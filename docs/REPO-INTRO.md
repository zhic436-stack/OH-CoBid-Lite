# 仓库介绍（可直接粘贴到平台描述栏）

## 一句话（约 60 字）

面向 OpenHarmony 场景的多 Agent 协商框架：一次模型调用加程序侧规则校验，异议必须带证据才生效（闭包审计 24/24）

## 短版（约 150 字）

OH-CoBid-Lite 是一个多 Agent 自主协商与执行系统。它不追求「大家一致」，只要求每条带证据的反对都被解决；质量门由程序侧规则校验器执行，模型只负责给出结论与证据。真实模型上跑通一次完整自主生命周期：全部必需任务 DONE，闭包审计 R1–R11 共 24 项全部通过；900 次主实验中，同等成功率下模型调用 1 次对 6 次、平均 tokens 170.0 对 1413.4。OpenHarmony 方向完成兼容栈验证（L3 与 L4 最小 G3，QEMU + openEuler Embedded）。

## 长版（约 400 字）

OH-CoBid-Lite 是一个多 Agent 自主协商与执行系统。它不追求「大家一致」，只要求每条带证据的反对都被解决；质量门由程序侧规则校验器执行，模型只负责给出结论与证据。真实模型上跑通一次完整自主生命周期：全部必需任务 DONE，闭包审计 R1–R11 共 24 项全部通过；900 次主实验中，同等成功率下模型调用 1 次对 6 次、平均 tokens 170.0 对 1413.4。OpenHarmony 方向完成兼容栈验证（L3 与 L4 最小 G3，QEMU + openEuler Embedded）。

工程上还有几处刻意的取舍：token 计量分 fact / computed / estimated 三级，供应商不返回的指标写 unknown 而不填 0；预算策略即使写成 enforce 也会被降级为影子模式并留痕；可恢复 run 带 workflow_fingerprint 保护，代码变了就拒绝静默恢复。仓库同时收录协商内核的全部实现与运行证据（engine/），以及收敛后的提交包。

## 产物可复算性（一句话）

成本侧（调用数 / tokens）可从仓库 per-task 产物复算且与汇总一致；成功率与 family 维度的判定环节不在仓库，2×2 消融尚缺格 ， 详见 `docs/DATA-COVERAGE-AUDIT.md` 与 `docs/CLAIM-EVIDENCE-MATRIX.md`。

## 框架层交付物（新增）

传输层已打包成 HarmonyOS 共享包 `@ohcobid/framework`（五个出口），本仓库 `entry` 模块已真实依赖它；
编译可用 SDK 自带 `es2abc` 复验，不依赖 DevEco。详见 `docs/FRAMEWORK-LAYER.md`。

## 关键词

`多 Agent` `自主协商` `异议驱动` `VDR` `异构模型家族` `证据门控` `Plan Lock` `Review Gate` `只读闭包审计` `token 计量纪律` `OpenHarmony` `DSoftBus` `QEMU` `openEuler Embedded` `L3` `L4` `可恢复 run` `Python`

## 三句话版（给不同读者）

- **给技术读者**：14 个模块、56 条能力；异议驱动收敛 + 异构家族硬约束 + 双层审计（计划期契约门 + 只读闭包审计）。
- **给评审**：真实模型跑通完整生命周期，终态 PROJECT SUCCESS，R1–R11 闭包审计 24/24；900 次主实验有表有来源。
- **给鸿蒙终端**：仓库含原生 ArkTS 工程（`ohos-app/`），能在鸿蒙上连接主机控制台、看协商状态、拉访问留证、并在二次确认后由鸿蒙发起一次主机侧协商；工程 87 项结构、15 项契约与 10 项逻辑检查全部通过。
- **给 OpenHarmony 方向**：内核平台无关，传输层可插拔；兼容栈上 L3 与 L4 最小 G3 均已验证（非真机）。

## 口径（对外一律这样写）

- 真机部署未做；L4 的 agent 决策为 mock；缓存命中率因供应商未返回而记为 `unknown`；不提供 token 百分比。
