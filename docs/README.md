# 文档索引

> 本目录共 **36** 篇文档。按用途分组，点标题即可打开。
> 想快速了解项目，先看根目录的 [README](../README.md)，或看 [评委导航](README-FOR-REVIEWERS.md)。

## 评审入口

- [给评审的一页导航（按提问索引）](README-FOR-REVIEWERS.md) — `README-FOR-REVIEWERS.md`
- [30 秒讲清这件事（给评委复述用）](SCENARIO-30S.md) — `SCENARIO-30S.md`
- [现场演示流程（固定顺序，5 分钟）](DEMO-FLOW-5MIN.md) — `DEMO-FLOW-5MIN.md`
- [仓库介绍（可直接粘贴到平台描述栏）](REPO-INTRO.md) — `REPO-INTRO.md`
- [常见问题](FAQ.md) — `FAQ.md`

## 证据与数字

- [断言–证据矩阵（对外口径的唯一依据）](CLAIM-EVIDENCE-MATRIX.md) — `CLAIM-EVIDENCE-MATRIX.md`
- [数字出处表（对外引用前必读）](NUMBER-PROVENANCE.md) — `NUMBER-PROVENANCE.md`
- [数据覆盖审计（仓库里到底有哪些实验产物）](DATA-COVERAGE-AUDIT.md) — `DATA-COVERAGE-AUDIT.md`
- [证据字段解释：r191 的三个可疑字段（评委追问预案）](EVIDENCE-FIELD-EXPLAINERS.md) — `EVIDENCE-FIELD-EXPLAINERS.md`
- [端到端贯通 trace：一次运行里每一步跑在哪里](END-TO-END-TRACE.md) — `END-TO-END-TRACE.md`
- [答辩主张（收敛版）与逐条支撑 / 暂不主张清单](DEFENSE-CLAIMS.md) — `DEFENSE-CLAIMS.md`

## 鸿蒙与设备

- [鸿蒙侧证据清单（一页看全）](HARMONYOS-EVIDENCE.md) — `HARMONYOS-EVIDENCE.md`
- [鸿蒙运行手册（零签名路径，今天就能跑）](DEVICE-RUNBOOK.md) — `DEVICE-RUNBOOK.md`
- [鸿蒙现场演示脚本（HarmonyOS 终端 · 5 步）](DEVICE-DEMO-SCRIPT.md) — `DEVICE-DEMO-SCRIPT.md`
- [端侧分布式行为：现状、方案与阻塞（如实说明）](DISTRIBUTED-DEMO-PLAN.md) — `DISTRIBUTED-DEMO-PLAN.md`

## 设计与实现

- [实现细节与硬点清单](IMPLEMENTATION-NOTES.md) — `IMPLEMENTATION-NOTES.md`
- [架构说明](architecture.md) — `architecture.md`
- [协议说明](protocol.md) — `protocol.md`
- [Execution status](execution_status.md) — `execution_status.md`
- [实验规范](experiment_spec.md) — `experiment_spec.md`

## 边界声明

- [DSoftBus 兼容 ≠ 分布式协商](DISTRIBUTION-BOUNDARY.md) — 有唯一标识与来源，但没有完整性校验/去重/乱序/重连；成果限定为传输层验证

## 图解

- [三张图](DIAGRAMS.md) — 总体架构、异议生命周期、实验数据流，每张都标注已实现/未做

## 创新点

- [创新点：一个真实案例两分钟看懂](WHY-THIS-WORKS.md) — 同一题四个方法答案都错、决策不同；与投票/辩论/自我反思的区别

## 答辩

- [三个必问风险的 30 秒答案](DEFENSE-30S.md) — 赛道错位 / 成功率等于单 Agent / 跨设备实证偏薄，每条含口述版、追问接法与证据位置

## 归因拆分

- [选择收益 ≠ 检测收益](ATTRIBUTION-SPLIT.md) — 成功率增益来自校准/探索（只靠 2 道题），交叉检查对正确率零贡献

## 收益归因

- [收益归因](ATTRIBUTION.md) — 五组对比、交叉检查的决策语义、代价几乎为零、三种子波动

## 机制审计

- [VDR 0.6 阈值敏感性分析](VDR-THRESHOLD-SENSITIVITY.md) — 236 条异议扫描：0.1~0.8 结果相同；severity 全部 ≥0.8，分级从未触发


- [VDR 门控审计](VDR-GATE-AUDIT.md) — 异议状态机、G3/G4 两条锁定路径的区别、八类异常路径核对、不变量与测试覆盖

## 目标系统适配

- [适配证据](ADAPTATION-EVIDENCE.md) — 实测系统版本/API/架构、OpenHarmony 6.0.0.1 未验证声明、三份分离的测试报告

## 安全与可诊断性

- [部署安全与故障可诊断](SECURITY.md) — 密钥扫描结果（.env 从未提交）、超时与重试、失败不静默成功、演示降级预案

## 成本与延迟

- [成本、延迟与可靠性](COST-LATENCY.md) — 输入/输出 token、中位数与 P95 延迟、重试与传输失败、失败分类、哪些场景不值得用

## 性能与稳定性

- [性能与稳定性](PERFORMANCE-STABILITY.md) — `PERFORMANCE-STABILITY.md`：协商耗时、通信开销、超时重试与故障注入

## 提交与发布

- [框架层说明](FRAMEWORK-LAYER.md) — `FRAMEWORK-LAYER.md`：为什么算框架层、HAR 交付物、我们没做什么
- [提交界面填法](SUBMISSION-FORM.md) — `SUBMISSION-FORM.md`：项目地址、命题、应用名称、提交说明的逐项答案
- [平台作品简介](SUBMISSION-INTRO-2000.md) — `SUBMISSION-INTRO-2000.md`：1500 字作品简介，可直接粘贴到提交表单
- [仓库字段设置](ATOMGIT-REPO-SETTINGS.md) — `ATOMGIT-REPO-SETTINGS.md`：AtomGit 简介、标题、话题标签的粘贴稿

## 其他

- [逐条回应评审意见（四点）](REVIEW-RESPONSE.md) — `REVIEW-RESPONSE.md`
- [路线图](ROADMAP.md) — `ROADMAP.md`
- [单 Agent + 同一校验器 vs 多 Agent：能说什么、不能说什么](SINGLE-AGENT-VS-MULTI-AGENT.md) — `SINGLE-AGENT-VS-MULTI-AGENT.md`
- [演示脚本（3 分钟）：OH-CoBid 协商机制可视化演示](demo_plan.md) — `demo_plan.md`
- [把 OpenHarmony 的能力用起来（而不只是"适配"）](ohos_native_design.md) — `ohos_native_design.md`
- [命题底座（OpenHarmony 6.0.0.1）可行性评估与本机构建机方案](openharmony-base-plan.md) — `openharmony-base-plan.md`
- [Phase 2-A 预登记（跑前登记，跑完不改）](phase2A-registration.md) — `phase2A-registration.md`
- [Phase 2-A 报告：冻结实验管线后的单 seed 复现轮](phase2A-report.md) — `phase2A-report.md`
- [复现环境复盘](retrospective.md) — `retrospective.md`
- [使用手册（本项目怎么用）](使用手册.md) — `使用手册.md`
- [通信底座冻结 v1.0（Communication Baseline v1.0）](通信底座冻结-v1.0.md) — `通信底座冻结-v1.0.md`

