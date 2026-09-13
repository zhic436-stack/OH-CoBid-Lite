# OH-CoBid Lite

> 基于 OpenHarmony 分布式设备的多 Agent 自主协商与可验证协作系统

本仓库是 **2026 开源鸿蒙大学生创新大赛 · 赛道一（系统与技术创新赛道）** 的参赛作品，对应华为命题
**「面向 OpenHarmony 的多 Agent 自主协商系统」**（命题底座：OpenHarmony 6.0.0.1 Release）。

## 一、是什么

OH-CoBid Lite 运行在 OpenHarmony 分布式设备环境中。每个 Agent 绑定一台设备，其局部信息、
能力评估与协作状态分布在各自设备上。Agent 之间通过一条**受限的协作流程**完成任务：

```
Bid → Calibration → Allocation → Cross-check → Lock → Execution
```

与传统多轮 Debate 相比，OH-CoBid Lite 只做**一次竞价、一次交叉校验**：不无限讨论、不无限
rebid、不因为结果不好而临时增加协商轮数。研究问题不是"哪种 Agent 更聪明"，而是：

> 在 OpenHarmony 分布式场景下，轻量协作机制能否以更低的通信与推理成本获得可接受的任务质量？

## 二、三层架构

```
┌─────────────────────────────────┐
│         Research Layer          │  协作到底有没有价值？
│  G0 / G1 / G2 / G3 + Ablation   │  Quality / Communication-Cost / AI-Cost
├─────────────────────────────────┤
│         OH-CoBid Layer          │  多个 Agent 如何低开销地协商并达成一致？
│  Bid→Calibration→Allocation     │
│  →Cross-check→Lock              │
├─────────────────────────────────┤
│       OpenHarmony Layer         │  多个 Agent 如何真正跨设备连起来？
│  Device Discovery / Trust       │
│  DSoftBus / Cross-device Comm   │
└─────────────────────────────────┘
```

详见 [`docs/architecture.md`](docs/architecture.md)。

## 三、传输层可插拔（关键设计）

协作协议**只依赖 `Transport` 抽象接口**，不关心底层通道：

| 后端 | 用途 | 状态 |
|---|---|---|
| `loopback` | 开发与实验期：进程内多节点，离线、确定性、可注入延迟与丢包 | ✅ 已实现 |
| `dsoftbus` | OpenHarmony 设备侧：设备发现 + 信任绑定 + 分布式软总线传输 | ⏳ 待设备条件具备 |

这样做的意义：**协议与实验逻辑可以在没有设备的环境中确定性验证**，而 OpenHarmony 侧承担
真实的跨设备通信。DSoftBus 的硬约束（须同一局域网、组网前须完成设备绑定认证、不支持跨子网）
不影响协议层的研究与验证。

传输层区分两种语义：**单播**（要求 ACK、超时重试）与**广播**（一次投递只算一条消息、不要求
ACK）。广播语义的依据是 DSoftBus 的 `PublishLNN`——它本身就是广播机制，真实链路上只产生
一份报文。

## 四、实验设计

| 组别 | 方法 |
|---|---|
| **G0** | Single Agent（最低基线） |
| **G1** | Independent Multi-Agent（各自独立作答后多数投票汇总） |
| **G2** | Debate（固定轮数讨论，`--debate-rounds` 可配） |
| **G3** | **OH-CoBid Lite**（Bid→Calibration→Allocation→Cross-check→Lock） |

消融实验：`Full` / `-Cross-check` / `-Calibration`（`-Bid` 为可选扩展）。

任务数据集：6 类**可自动验证**的任务模板，全部由程序判定 `Correct / Incorrect`，
不使用另一个 LLM 做主观评价。

| 编号 | 任务模板 | 自动验证 |
|---|---|---|
| T1 | 数学推理 | ✅ |
| T2 | 约束满足 | ✅ |
| T3 | 资源分配 | ✅ |
| T4 | 结构化数据抽取 | ✅ |
| T5 | 冲突检测 | ✅ |
| T6 | 简单任务规划 | ✅ |

当前规模：6 类 × 5 实例 = **30 个任务**（对齐方案设定的 30-Task E2E Gate）。

## 五、评价指标

| 类别 | 指标 |
|---|---|
| Task Quality | `task_success_rate`（validator 自动判定）、`error_rate` |
| 错误可见性 | `undetected_error_rate`、`objection_rate` |
| Communication Cost | 消息数、序列化字节数、延迟、重试、失败率 |
| AI Cost | LLM 调用次数、输入/输出 token |
| Execution Cost | 总耗时 |

两条口径纪律：

1. `messages_sent` 与 `messages_received` **分别报告、绝不相加**（全网视角下是同一批消息的两次计数）；
2. **ACK 计入通信成本**（真实网络中确认帧同样占带宽）。

核心权衡：Task Quality 与 Communication / AI Cost 之间的取舍。

## 六、关键设计取舍（容易被质疑的地方，主动说明）

**1. 校准为什么是两阶段的？**

若每个测试任务前都把校准档案清零，校准永远处于 cold start，`-Calibration` 消融会与 `Full`
完全同数（我们实际踩过这个坑）。现在改为：**热身**在独立训练集上积累档案 → **冻结** →
跑主实验。这与方案里 `datasets/train` 与 `datasets/frozen_test` 的分工一致。

**2. H4 的表述修正**

原假设"Cross-check 能降低可验证错误率"与机制设计冲突——发现异议后**仍然 Lock（不重做）**，
准确率本就不会改变。已改为 **"Cross-check 能降低*未被发现*的错误率"**，
对应指标 `undetected_error_rate`。

**3. 与合同网协议（Contract Net Protocol）的关系**

Bid → Allocation 在形式上与 1980 年的合同网同源。本项目的增量应表述为：
①**校准机制**（用历史成功率归一化 LLM 自报置信度）；②**质量–成本联合评价**；
③**OpenHarmony 分布式实证**。详见 [`docs/protocol.md`](docs/protocol.md) 第七节。

**4. H2 的限定表述，以及 AI 成本优势的前提**

H2 原表述"OH-CoBid 的通信开销低于 Debate"经实测**必须限定**：

- **消息条数**：Debate 讨论 ≥2 轮时 G3 更低（5.6 vs 6.0），但仅领先 0.4 条，属**边缘成立**；
- **字节数**：即使 Debate 跑 2 轮，G3 仍略多（1245 vs 1214）——**不成立**；
- 结构原因：G3 有 3 个通信阶段（bid / result / cross-check），Debate 只有 `rounds` 个。

G3 真正成立的优势在另外两条：

- **AI 成本**：1 次调用 / 28.6 tokens，是 2 轮 Debate（9 次调用 / 425 tokens）的 **1/15**；
- **错误可见性**：`undetected_error_rate = 0.000`，其余方法都在 0.267–0.533。

> ⚠️ **AI 成本优势的前提**：G3 的 Bid 由程序按 `capability` 生成，**Bid 阶段不调用 LLM**。
> 若真实实现里 Bid 也要调模型（方案第十九节曾假设 G3 = 5 calls/task），这个 1/15 会显著缩小。
> 答辩时必须主动交代该前提，不能把它当成无条件结论。

## 七、当前实验结果（⚠️ 全部来自离线 mock）

30 个任务 × 单 seed：

| 方法 | 成功率 | undetected_err | 消息数 | 字节 | LLM 调用 | tokens |
|---|---|---|---|---|---|---|
| G0_single | 0.467 | 0.533 | 0 | 0 | 1 | 28.9 |
| G1_independent | 0.733 | 0.267 | 0 | 0 | 3 | 85.5 |
| G2_debate（1 轮） | 0.700 | 0.300 | 3.0 | 607 | 6 | 255 |
| G2_debate（2 轮） | 0.733 | 0.267 | 6.0 | 1214 | 9 | 425 |
| **G3_full** | 0.600 | **0.000** | **5.6** | 1245 | **1** | **28.6** |
| G3_no_calibration | 0.467 | 0.000 | 6.1 | 1377 | 1 | 28.9 |
| G3_no_cross_check | 0.600 | 0.400 | 3.0 | 665 | 1 | 28.6 |

可读出的三条：

1. **校准有效**：Full 0.600 > `-Calibration` 0.467（+13.3 个百分点），同等 AI 成本下选对了 Agent；
2. **Cross-check 有效**：Full 的 `undetected_error_rate = 0.000`，`-Cross-check` 为 0.400；
3. **G3 与 G0 成本相同**（1 次调用 / 28.6 tokens）却成功率更高（0.600 vs 0.467）。

> ⚠️ **这些数字全部来自离线 mock 模型，只能证明框架与机制实现正确，不能作为任何性能结论。**
> 真实结论需接入真实 LLM 后重跑（实现同一个 `LLMClient` 接口即可）。且当前只有 **1 个 seed**，
> 严格说还不足以做显著性判断。

## 八、快速开始

```bash
# 运行全部离线测试（不触网、不依赖外部服务）
python -m pytest -q

# 生成任务数据集（30 个任务）
PYTHONPATH=src python -m ohcobid.tasks

# 跑一次完整对照实验（含热身 + 4 组方法 + 2 个消融）
PYTHONPATH=src python -m ohcobid.experiments --seeds 0 --name e2e

# 指定 Debate 轮数（H2 是否成立取决于它）
PYTHONPATH=src python -m ohcobid.experiments --name debate_r2 --no-ablation --debate-rounds 2
```

## 九、目录结构

```
.
├── src/ohcobid/
│   ├── transport/      # Transport 抽象 + loopback 后端（单播 ACK / 广播语义）
│   ├── agents/         # Agent 实体（绑定 device_id）、Bid、CalibrationProfile
│   ├── protocol/       # Allocation / Cross-check / Lock
│   ├── tasks/          # 6 类任务模板 + validator 注册表 + 数据集
│   ├── llm/            # LLMClient 抽象 + 离线确定性 mock
│   ├── baselines/      # G0 / G1 / G2 / G3 与消融变体
│   ├── evaluation/     # 指标、聚合、trace 日志、答案库
│   └── experiments/    # runner、Agent 组装、命令行入口
├── datasets/           # 任务数据集（tasks_v1.json）
├── docs/               # architecture.md / protocol.md / experiment_spec.md
├── tests/              # 离线测试（pytest -q）
├── logs/               # 运行 trace（.log 可读 + .jsonl 结构化）
└── results/            # 实验结果 JSON
```

## 十、状态

- [x] 仓库骨架
- [x] Transport 抽象 + loopback 后端（ACK / 超时 / 重试 / 丢包注入 / 广播语义）
- [x] 协议核心（Bid / Calibration / Allocation / Cross-check / Lock）
- [x] 任务数据集与 validators（6 类 × 5 = 30 个任务）
- [x] LLM 抽象 + 离线确定性 mock
- [x] G0 / G1 / G2 / G3 四组方法 + 两个消融
- [x] 实验 runner、指标采集、trace 日志
- [x] 通信开销优化（Bid/Result 广播、异议才回传、payload 精简）
- [ ] 多 seed 运行与统计检验（当前仅单 seed）
- [ ] 真实 LLM 接入
- [ ] OpenHarmony 设备侧（DSoftBus 后端）
- [ ] 交付物材料（作品简介 / 项目文档 / 视频）
