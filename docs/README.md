# 文档索引

`docs/` 下共 166 篇（含子目录）。

**2026-11-05 分过层**：原来 66 篇平铺在顶层，现在按主题进 9 个子目录，顶层只留 17 篇入口与核心机制。
移动是 `python tools/tier_docs.py` 做的 —— 它 `git mv` 之后**反查并重写所有相对链接**，
还有断链就整体退出、什么都不提交。

| 目录 | 篇数 | 内容 |
|---|---:|---|
| [`guide/`](guide/README.md) | 7 | 上手：安装、演示、复现、真机 runbook |
| [`review/`](review/README.md) | 6 | 证据总表、命题对照、十个文件导览 |
| [`architecture/`](architecture/README.md) | 15 | 架构、机制、创新对比、形式化、边界 |
| [`device/`](device/README.md) | 15 | 鸿蒙与设备：原生层、DSoftBus、QEMU、HAP 签名 |
| [`results/`](results/README.md) | 20 | 结果与口径：主实验、难题集、消融、外部基准 |
| [`safety/`](safety/README.md) | 12 | 安全与验证：威胁模型、对抗测试、假杀与漏检 |
| [`evidence/`](evidence/README.md) | 16 | 每个结论的出处与原始数据 |
| [`engineering/`](engineering/README.md) | 6 | 工程规范：闸门、术语表、仓库设置 |
| [`process/`](process/README.md) | 30 | 开发过程记录（任务日志、评审应答、演练材料）|
| `assets/` | — | 截图、图、演示视频等二进制件 |
| 本目录（顶层） | 17 | 下列各表 |

---

## 先读这几份

| 文档 | 内容 |
|---|---|
| [`GLOSSARY.md`](engineering/GLOSSARY.md) | **术语表**：Bid / VDR / lock_disputed / 口径 这些词是什么意思 |
| [`REPO-INTRO.md`](REPO-INTRO.md) | 仓库简介（平台描述栏那版） |
| [`SCENARIO-30S.md`](SCENARIO-30S.md) | 30 秒讲清这件事 |
| [`SUBMISSION-INTRO-2000.md`](SUBMISSION-INTRO-2000.md) | 作品简介（约 1900 字） |
| [`FAQ.md`](FAQ.md) | 常见问题 |
| [`REPO-LAYOUT.md`](REPO-LAYOUT.md) | 仓库为什么长这样，`engine/` 那一大块是什么 |
| [`EXECUTION-STATUS.md`](EXECUTION-STATUS.md) | 五个阶段的完成情况与证据 |
| [`ROADMAP.md`](ROADMAP.md) | 路线图：做到哪、还剩什么 |
| [`OPEN-ITEMS.md`](OPEN-ITEMS.md) | 未决清单，每条写明当前状态 |

## 机制与设计

| 文档 | 内容 |
|---|---|
| [`PROTOCOL.md`](PROTOCOL.md) | 协议说明：帧格式、状态机、F1–F5 故障分类 |
| [`FRAMEWORK-LAYER.md`](FRAMEWORK-LAYER.md) | 共享包 `@ohcobid/framework` 这一层到底是什么 |
| [`FIVE-LAYER-STACK.md`](FIVE-LAYER-STACK.md) | 五层技术链路，逐层对到真实代码 |
| [`IMPLEMENTATION-DIFFICULTY.md`](IMPLEMENTATION-DIFFICULTY.md) | 实现难度：难在哪，含规模明细 |
| [`IMPLEMENTATION-NOTES.md`](IMPLEMENTATION-NOTES.md) | 实现细节与硬点清单 |
| [`ATTRIBUTION.md`](results/ATTRIBUTION.md) | 收益归因：提升来自哪个机制 |
| [`ATTRIBUTION-SPLIT.md`](results/ATTRIBUTION-SPLIT.md) | 归因拆开写：选择收益 ≠ 检测收益 |
| [`EXPERIMENT-SPEC.md`](results/EXPERIMENT-SPEC.md) | 实验规范 |
| [`UNANSWERABLE-TASKSET.md`](safety/UNANSWERABLE-TASKSET.md) | 不可解题集：信息不足时应当拒答 |
| [`ARCHIVED-SUPERSESSION.md`](ARCHIVED-SUPERSESSION.md) | 归档之后又有新证据怎么办 |
| [`DIAGRAMS.md`](DIAGRAMS.md) | 三张图 |
| [`AI-COMPANY-VISION.md`](AI-COMPANY-VISION.md) | 设计纲要：为什么这样组织多个 Agent |

## 鸿蒙与设备

| 文档 | 内容 |
|---|---|
| [`HARMONYOS-ROLE.md`](device/HARMONYOS-ROLE.md) | 鸿蒙端在系统里承担什么角色 |
| [`HARMONYOS-EVIDENCE.md`](device/HARMONYOS-EVIDENCE.md) | 鸿蒙侧证据清单（一页看全） |
| [`OHOS-NATIVE-DESIGN.md`](device/OHOS-NATIVE-DESIGN.md) | 把 OpenHarmony 的能力用起来（不只是适配） |
| [`OHOS-TASK-SET.md`](device/OHOS-TASK-SET.md) | 鸿蒙多设备任务集 |
| [`OPENHARMONY-BASE-PLAN.md`](device/OPENHARMONY-BASE-PLAN.md) | 命题底座可行性评估与本机构建机方案 |
| [`SDK-AND-RUNTIME.md`](device/SDK-AND-RUNTIME.md) | 编译 SDK 与运行时镜像：三组数字，不是一组 |
| [`DSOFTBUS-API-USAGE.md`](device/DSOFTBUS-API-USAGE.md) | DSoftBus 桥调用了哪些系统 API |
| [`QEMU-ENVIRONMENT.md`](device/QEMU-ENVIRONMENT.md) | QEMU 环境三件套：镜像 / 启动 / 日志 |
| [`TRANSPORT-BASE-FREEZE-V1.0.md`](TRANSPORT-BASE-FREEZE-V1.0.md) | 通信底座冻结 v1.0 |
| [`HAP-SIGNING.md`](device/HAP-SIGNING.md) | HAP 签名：做到了哪一步、卡在哪 |
| [`DELIVERABLE-HAP-SYNCED.md`](device/DELIVERABLE-HAP-SYNCED.md) | 交付包里的 HAP 是否含当前功能 |
| [`CROSS-DEVICE-VDR-LOOP.md`](device/CROSS-DEVICE-VDR-LOOP.md) | 跨设备 VDR 闭环：真实双设备 |
| [`DISCONNECT-RECONNECT-VERIFIED.md`](device/DISCONNECT-RECONNECT-VERIFIED.md) | 断连、重连与节点退出实测 |
| [`END-TO-END-TRACE.md`](device/END-TO-END-TRACE.md) | 一次运行里每一步跑在哪里 |
| [`DEVICE-GAP-LEDGER.md`](device/DEVICE-GAP-LEDGER.md) | 真机会多验证什么 |

## 结果与口径

| 文档 | 内容 |
|---|---|
| [`RESULT-SCOPES.md`](results/RESULT-SCOPES.md) | 结果口径的三层分级 |
| [`MAIN-EXPERIMENT-TWO-RUNS.md`](results/MAIN-EXPERIMENT-TWO-RUNS.md) | 主实验是两套 900 次运行，数字不同 |
| [`HARD20-FIVE-ARM.md`](results/HARD20-FIVE-ARM.md) | 难题集 20 题的五组对比 |
| [`PER-TASK-MATRIX-AND-ABLATION.md`](results/PER-TASK-MATRIX-AND-ABLATION.md) | 逐题矩阵与剔除后重算 |
| [`PER-CATEGORY-BREAKDOWN.md`](results/PER-CATEGORY-BREAKDOWN.md) | 按任务类别拆分：100% 集中在哪 |
| [`RESOURCE-MATRIX-BOOTSTRAP.md`](results/RESOURCE-MATRIX-BOOTSTRAP.md) | resource 两题的贡献有多大 |
| [`EXTERNAL-BENCHMARK-GSM8K.md`](results/EXTERNAL-BENCHMARK-GSM8K.md) | 外部基准 GSM8K 前 20 题 |
| [`COST-LATENCY.md`](results/COST-LATENCY.md) | 成本、延迟与可靠性 |
| [`PERFORMANCE-STABILITY.md`](results/PERFORMANCE-STABILITY.md) | 设备侧性能与稳定性 |
| [`TEST-COVERAGE.md`](results/TEST-COVERAGE.md) | 测试覆盖率 |
| [`DATA-COVERAGE-AUDIT.md`](results/DATA-COVERAGE-AUDIT.md) | 仓库里到底有哪些实验产物 |
| [`EXPERIMENT-METADATA-SELFPROOF.md`](results/EXPERIMENT-METADATA-SELFPROOF.md) | 实验元数据：有什么、缺什么 |
| [`PHASE2A-REGISTRATION.md`](results/PHASE2A-REGISTRATION.md) | Phase 2-A 预登记 |
| [`PHASE2A-REPORT.md`](results/PHASE2A-REPORT.md) | Phase 2-A 报告 |

## 安全与验证

| 文档 | 内容 |
|---|---|
| [`THREAT-MODEL.md`](safety/THREAT-MODEL.md) | 威胁模型：哪些攻击防住了、哪些没有 |
| [`SECURITY.md`](../SECURITY.md) | 部署安全与故障可诊断性 |
| [`ADVERSARIAL-VALIDATION.md`](safety/ADVERSARIAL-VALIDATION.md) | 对抗测试集与两个独立校验器 |
| [`NO-EXPECTED-VALIDATION.md`](safety/NO-EXPECTED-VALIDATION.md) | 不读标准答案的校验：能发现什么 |
| [`SAFETY-UTILITY.md`](safety/SAFETY-UTILITY.md) | 安全性与可用性的量化权衡 |
| [`VDR-THRESHOLD-SENSITIVITY.md`](safety/VDR-THRESHOLD-SENSITIVITY.md) | 阻断阈值 0.6 的敏感性分析 |
| [`FAULT-INJECTION-LEDGER.md`](safety/FAULT-INJECTION-LEDGER.md) | 故障注入账本闭合 |
| [`UNDETECTED-ERROR-TWO-DENOMINATORS.md`](results/UNDETECTED-ERROR-TWO-DENOMINATORS.md) | 未检出错误的两个分母 |
| [`CORRECTION-UNDETECTED-RATE.md`](results/CORRECTION-UNDETECTED-RATE.md) | 「未被发现 = 0」是恒等式，不是发现 |
| [`EVIDENCE-FIELD-EXPLAINERS.md`](safety/EVIDENCE-FIELD-EXPLAINERS.md) | r191 记录的三个易误读字段 |
| [`SINGLE-AGENT-VS-MULTI-AGENT.md`](safety/SINGLE-AGENT-VS-MULTI-AGENT.md) | 单 Agent vs 多 Agent：能说什么 |
| [`CROSS-IMPLEMENTATION-CONFORMANCE.md`](safety/CROSS-IMPLEMENTATION-CONFORMANCE.md) | Python 与 ArkTS 对同一规则的结论 |

## 工程

| 文档 | 内容 |
|---|---|
| [`PRE-COMMIT-HOOK.md`](engineering/PRE-COMMIT-HOOK.md) | 提交前闸门怎么挂 |
| [`ATOMGIT-REPO-SETTINGS.md`](engineering/ATOMGIT-REPO-SETTINGS.md) | 仓库简介、标题、话题的文案 |
| [`RETROSPECTIVE.md`](engineering/RETROSPECTIVE.md) | 跨平台复现踩过的坑 |
| [`VIDEO-FRAME-AUDIT.md`](engineering/VIDEO-FRAME-AUDIT.md) | 演示视频逐帧检查与修复清单 |
