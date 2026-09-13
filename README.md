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
| `dsoftbus` | OpenHarmony 设备侧：设备发现 + 信任绑定 + 分布式软总线传输 | 🟡 桥接层已实现并有 8 项离线测试；设备侧 ArkTS 网关待上设备验证 |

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

**4. H2 的成立完全取决于 Debate 轮数——在方案对齐值下并不成立**

H2（"OH-CoBid 的通信开销低于 Debate"）**不是一个能简单说成立或不成立的命题**，
它取决于给 Debate 多少轮。两个配置都实测过（30 tasks × 3 seeds，Bonferroni α' = 0.01）：

| Debate 配置 | G2 消息 | G2 字节 | G3 消息 | G3 字节 | H2（消息数） |
|---|---|---|---|---|---|
| **1 轮**（6 calls/task，**方案 §19 的对齐值**） | 3.0 | 1018 | **4.27** | 928 | **不成立**（+1.27，显著） |
| 2 轮（9 calls/task） | 6.0 | 1915 | **4.27** | 928 | 成立（−1.73，显著） |

**方案第十九节写的是 `G2 = 6 calls/task`，它对应 1 轮**（3 个 Agent × (1 次初始 + 1 轮) = 6）。
所以**对方案而言 H2 不成立**：G3 有 3 个通信阶段（bid / result / cross-check），
比 1 轮 Debate 的 1 个阶段多，消息数反而更多。这是**结构性**的，不是调参问题。

> ⚠️ 我在中途犯过一次错：把 "6 calls" 误读为 2 轮，据此宣称"H2 成立"。
> **1 轮才是 6 calls。** 教训：**对齐配置前必须回到代码或方案确认它对应哪个参数值**，
> 只凭"这个配置看起来更保守/更有利"就换掉，会得出方向相反的结论。
>
> 这条教训和"用错配置否定方案"是同一枚硬币的两面：**配置对齐是结论的前提，双向适用。**

**G3 真正稳固的贡献是 AI 成本**（见第七节），它与 Debate 轮数无关：

- 1 轮 Debate：G3 **129** vs G2 **1414** tokens → **约 1/11**（显著）
- 2 轮 Debate：G3 **129** vs G2 **2241** tokens → **约 1/17**（显著）

**5. AI 成本优势的前提（已量化，两种口径都实测）**

G3 的 Bid 由程序按 `capability` 生成，**Bid 阶段不调用 LLM**。这是优势的来源，也是它的边界：

| 口径 | G3 调用 | G3 tokens | 相对 G1（525.8） |
|---|---|---|---|
| 程序 Bid（默认） | **1** | **129.1** | 省约 4 倍 |
| **LLM Bid**（`--llm-bid`） | **4** | **744.6** | **贵约 1.4 倍** |

**若 Bid 也调模型，成本优势消失甚至反超。** 答辩时必须主动交代这个前提，
不能把它当成无条件结论。

> 附带发现：LLM 自评的 `capability`/`confidence` 普遍偏高，合成后撞上界
> （实测 `mean_bid = 1.0`），导致**区分度退化**（都取 1.0 → 退化为按 `agent_id` 平局选择）。
> 用 LLM 自评时输出尺度需要校准，或改用相对排序。

## 七、实验结果（真实 LLM，非 mock）

**配置**：30 tasks × 3 seeds × 6 方法 = **540 runs**；DeepSeek 官方 `deepseek-chat`；
`temperature = 0.0`；两阶段校准（热身每类 5 实例 → 冻结）；执行顺序**交错**
（让外部扰动均匀分布到各方法）；请求节流 + 限流退避已启用。
**Debate 取方案对齐的 1 轮（6 calls/task）。**

| 方法 | 成功率 | undetected_err | 消息数 | 字节 | LLM 调用 | tokens |
|---|---|---|---|---|---|---|
| G0_single | 0.911 | 0.089 | 0 | 0 | 1 | 128.5 |
| G1_independent | 0.911 | 0.089 | 0 | 0 | 3 | 525.8 |
| G2_debate（**1 轮**） | **1.000** | **0.000** | **3.0** | 1018.5 | 6 | **1414.1** |
| **G3_full** | 0.933 | **0.000** | 4.27 | 927.8 | **1** | **129.1** |
| G3_no_calibration | 0.922 | 0.000 | 4.31 | 942.0 | 1 | 131.0 |
| G3_no_cross_check | 0.933 | 0.067 | 3.0 | 665.7 | 1 | 126.9 |

**统计检验**（配对 bootstrap，Bonferroni α' = 0.05/5 = 0.01，N = 30 个 task 级观测）：

| 指标 | G3 vs G2 | 结论 |
|---|---|---|
| `messages_sent` | **+1.27**，CI[+1.00, +1.80] | **H2 不成立**（G3 更多）❌ |
| `bytes_sent` | −90.8，CI[−423, +138] | 不显著 |
| `total_tokens` | **−1285**，CI[−1738, −930] | **成本优势约 1/11** ✅ |
| `correct` | −0.067，CI[−0.200, +0.000] | 不显著 |
| `undetected_error` | 0.000 | 两者均为 0.000 |

可读出的四条：

1. **H2 不成立**：在方案对齐的 1 轮配置下，G3 的消息数**显著更多**（4.27 vs 3.0）；
2. **AI 成本约 1/11**：129.1 vs 1414.1 tokens（显著，CI 全负）；
3. **G2 质量满分但代价昂贵**：G2 成功率 1.000 > G3 0.933，但差值**不显著**
   （CI[−0.200, +0.000]）。为这 6.7 个百分点（统计上站不住）付出的是 **11 倍 token**；
4. **消融方向正确**：`-Cross-check` 的 `undetected_error` 从 0.000 升到 **0.067**；
   `-Calibration` 成功率从 0.933 降到 0.922。

**Debate 轮数的对照（同一套 Agent 与任务）**

| Debate 配置 | G2 成功率 | G2 消息 | G2 tokens | H2 | G3 成本优势 |
|---|---|---|---|---|---|
| 1 轮（方案对齐） | 1.000 | 3.0 | 1414 | ❌ 不成立 | 1/11 |
| 2 轮 | 0.989 | 6.0 | 2241 | ✅ 成立 | 1/17 |

**结论的边界（诚实声明）**

- 本组 Agent **同质**（都用 `deepseek-chat`）。异质性实验另行在智谱三档模型上完成，
  两组互为补充；
- G2 的质量优势在 N = 30 下**不显著**，因此**不能宣称"G2 更好"**，
  只能说"没测出质量差异，但代价显著更高"；
- 校准与 Cross-check 对**成功率**的贡献不显著（受样本量限制），
  但方向与设计预期一致，且在 `undetected_error` 上有可见效果；
- **H2 不成立是结构性结果**（G3 的通信阶段更多），不应通过调参去"修"它。

> 复现：`PYTHONPATH=src python -m ohcobid.experiments --real --seeds 0,1,2 --name my_run`
> 若进程中断，可用 `python -m ohcobid.experiments.recover logs/my_run.jsonl` 从增量日志恢复结果。

## 八、快速开始

```bash
# 运行全部离线测试（不触网、不依赖外部服务）
python -m pytest -q

# 生成任务数据集（30 个任务）
PYTHONPATH=src python -m ohcobid.tasks

# 跑一次完整对照实验（含热身 + 4 组方法 + 2 个消融）
PYTHONPATH=src python -m ohcobid.experiments --seeds 0 --name e2e

# Debate 轮数：默认 1 = 6 calls/task，即方案 §19 的对齐值（H2 成立与否取决于它）
PYTHONPATH=src python -m ohcobid.experiments --name debate_r2 --no-ablation --debate-rounds 2

# 真实模型 + 多 seed（H2 / 成本结论的正式口径）
PYTHONPATH=src python -m ohcobid.experiments --real --seeds 0,1,2 --name real_run

# Bid 也走 LLM（量"Bid 调模型"口径下的成本）
PYTHONPATH=src python -m ohcobid.experiments --real --seeds 0 --llm-bid --name cost_llm_bid
```

## 九、目录结构

```
.
├── src/ohcobid/
│   ├── transport/      # Transport 抽象 + loopback / dsoftbus 后端（单播 ACK / 广播语义）
│   ├── agents/         # Agent 实体（绑定 device_id）、Bid、CalibrationProfile
│   ├── protocol/       # Allocation / Cross-check / Lock
│   ├── tasks/          # 6 类任务模板 + validator 注册表 + 数据集
│   ├── llm/            # LLMClient 抽象 + 离线确定性 mock
│   ├── baselines/      # G0 / G1 / G2 / G3 与消融变体
│   ├── evaluation/     # 指标、聚合、trace 日志、答案库
│   └── experiments/    # runner、Agent 组装、命令行入口
├── datasets/           # 任务数据集（tasks_v1.json）
├── docs/               # architecture.md / protocol.md / experiment_spec.md
├── adapters/ohos/      # OpenHarmony 侧适配层：桥接协议规格 + ArkTS 网关骨架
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
- [x] 真实 LLM 接入（DeepSeek 官方 / 智谱官方 / 中转站均已实测）
- [x] 多 seed 运行与统计检验（30 tasks × 3 seeds，Bonferroni 校正）
- [x] 完整对照实验（G0 / G1 / G2 / G3 + 2 个消融，共 540 runs）
- [x] LLM-Bid 口径成本测量（量化"Bid 调 LLM"的代价）
- [x] 实验健壮性（限流退避 + 请求节流 + 连续失败止损 + jsonl 断点恢复）
- [x] DSoftBus 桥接层（Python 侧 Transport + 桥接协议规格 + 8 项离线测试）
- [ ] OpenHarmony 设备侧 **ArkTS 网关上设备验证**（需 OpenHarmony 6.0.0.1 设备 + DevEco 工程）
- [ ] 交付物材料（作品简介 / 项目文档 / 视频）
