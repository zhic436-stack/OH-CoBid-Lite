# 文档索引

`docs/` 下共 159 篇（含子目录）。分五层：

| 目录 | 篇数 | 内容 |
|---|---:|---|
| [`guide/`](guide/README.md) | 7 | 上手：安装、演示、复现、真机 runbook |
| [`review/`](review/README.md) | 6 | 证据总表、命题对照、十个文件导览 |
| [`architecture/`](architecture/README.md) | 15 | 架构、机制、创新对比、形式化、边界 |
| [`evidence/`](evidence/README.md) | 16 | 每个结论的出处与原始数据 |
| [`process/`](process/README.md) | 42 | 开发过程记录（任务日志、评审应答、演练材料）|
| 顶层 | 72 | 专题文档 |

---

## 机制与创新

| 文档 | 内容 |
|---|---|
| [`HARMONYOS-ROLE.md`](HARMONYOS-ROLE.md) | 鸿蒙端在系统里承担什么角色 |
| [`architecture/ARCHITECTURE-TWO-DIAGRAMS.md`](architecture/ARCHITECTURE-TWO-DIAGRAMS.md) | 两张架构图 |
| [`architecture/INNOVATION-COMPARISON.md`](architecture/INNOVATION-COMPARISON.md) | 与常见多 Agent 协商方式的逐维差异 |
| [`CROSS-IMPLEMENTATION-CONFORMANCE.md`](CROSS-IMPLEMENTATION-CONFORMANCE.md) | Python 与 ArkTS 对同一条规则的结论 |
| [`ATTRIBUTION.md`](ATTRIBUTION.md) | 收益归因：提升来自哪个机制 |
| [`IMPLEMENTATION-DIFFICULTY.md`](IMPLEMENTATION-DIFFICULTY.md) | 实现难度的四个具体来源 |

## 数据与实验

| 文档 | 内容 |
|---|---|
| [`evidence/NUMBER-PROVENANCE.md`](evidence/NUMBER-PROVENANCE.md) | 每个数字的出处与算法 |
| [`MAIN-EXPERIMENT-TWO-RUNS.md`](MAIN-EXPERIMENT-TWO-RUNS.md) | 主实验的两套 900 次配置 |
| [`PER-TASK-MATRIX-AND-ABLATION.md`](PER-TASK-MATRIX-AND-ABLATION.md) | 逐题矩阵与剔除后重算 |
| [`HARD20-FIVE-ARM.md`](HARD20-FIVE-ARM.md) | 难题集五组对比 |
| [`EXTERNAL-BENCHMARK-GSM8K.md`](EXTERNAL-BENCHMARK-GSM8K.md) | 外部基准 GSM8K 前 20 题 |
| [`NO-EXPECTED-VALIDATION.md`](NO-EXPECTED-VALIDATION.md) | 不读标准答案的校验：能发现什么 |
| [`ADVERSARIAL-VALIDATION.md`](ADVERSARIAL-VALIDATION.md) | 对抗测试集与两个独立校验器 |
| [`COST-LATENCY.md`](COST-LATENCY.md) | 成本、延迟与可靠性 |
| [`PERFORMANCE-STABILITY.md`](PERFORMANCE-STABILITY.md) | 设备侧性能与稳定性 |

## 鸿蒙与原生层

| 文档 | 内容 |
|---|---|
| [`HARMONYOS-EVIDENCE.md`](HARMONYOS-EVIDENCE.md) | 鸿蒙侧证据清单 |
| [`DSOFTBUS-API-USAGE.md`](DSOFTBUS-API-USAGE.md) | DSoftBus 桥调用了哪些系统 API |
| [`FRAMEWORK-LAYER.md`](FRAMEWORK-LAYER.md) | `@ohcobid/framework` 这一层是什么 |
| [`OHOS-TASK-SET.md`](OHOS-TASK-SET.md) | 鸿蒙多设备任务集 |
| [`HAP-SIGNING.md`](HAP-SIGNING.md) | HAP 签名做到了哪一步 |
| [`FIVE-LAYER-STACK.md`](FIVE-LAYER-STACK.md) | 五层技术链路逐层对到代码 |
| [`END-TO-END-TRACE.md`](END-TO-END-TRACE.md) | 一次运行里每一步跑在哪里 |

## 边界与未决

| 文档 | 内容 |
|---|---|
| [`OPEN-ITEMS.md`](OPEN-ITEMS.md) | 未决清单，每条写明当前状态 |
| [`DEVICE-GAP-LEDGER.md`](DEVICE-GAP-LEDGER.md) | 真机会多验证什么 |
| [`THREAT-MODEL.md`](THREAT-MODEL.md) | 威胁模型 |
| [`CORRECTION-UNDETECTED-RATE.md`](CORRECTION-UNDETECTED-RATE.md) | 「未被发现的错误率 = 0」是恒等式，不是实验发现 |

## 工程与合规

| 文档 | 内容 |
|---|---|
| [`review/COMPETITION-EVIDENCE-MATRIX.md`](review/COMPETITION-EVIDENCE-MATRIX.md) | 七个评审维度，每格指到文件、命令、原始数据 |
| [`review/PROPOSITION-COMPLIANCE.md`](review/PROPOSITION-COMPLIANCE.md) | 与赛事命题的逐条对照 |
| [`review/TEN-FILE-TOUR.md`](review/TEN-FILE-TOUR.md) | 用十个文件讲完这个项目 |
| [`REPRODUCE.md`](../REPRODUCE.md) | 从零复现 |
| [`FAQ.md`](FAQ.md) | 常见问题 |

## 过程记录

放在 [`process/`](process/README.md)：任务日志（A / B / C / D / F / 3B 系列）、
评审应答、演示演练材料。按日期与任务编号组织，用于追溯每一条结论是什么时候、
在什么证据下得出的。
