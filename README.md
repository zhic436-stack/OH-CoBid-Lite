# OH-CoBid Lite

> 基于 OpenHarmony 分布式设备的多 Agent 自主协商与可验证协作系统

本仓库是 **2026 开源鸿蒙大学生创新大赛 · 赛道一（系统与技术创新赛道）** 的参赛作品，对应华为命题
**「面向 OpenHarmony 的多 Agent 自主协商系统」**（命题底座：OpenHarmony 6.0.0.1 Release）。

> **文档入口**：第一次打开请先看 [docs/README.md](docs/README.md) —— 它按「我想做什么」导航
> （5 分钟入门 / 验证实验 / 了解通信可靠性 / 准备答辩），不必从头翻 13 篇文档。
> 想直接看系统跑：[tools/demo_g3.py](tools/demo_g3.py)，执行 `python tools/demo_g3.py` 离线秒级出结果
> （Bid → 打分 → 分配 → 互检 → 出答案 + 同任务成本对照）。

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
③**发现并修复"冷启动死锁"**（校准与探索配额的门槛组合会让协作者被永久锁死）；
④**OpenHarmony 分布式实证**。详见 [`docs/protocol.md`](docs/protocol.md) 第七、十节。

**4. H2 的成立完全取决于 Debate 轮数——在方案对齐值下并不成立**

H2（"OH-CoBid 的通信开销低于 Debate"）**不是一个能简单说成立或不成立的命题**，
它取决于给 Debate 多少轮。三个配置都实测过（30 tasks × 3 seeds，Bonferroni α' = 0.01）：

| Debate 配置 | G2 消息 | G2 字节 | G3 消息 | G3 字节 | H2（消息数） |
|---|---|---|---|---|---|
| **1 轮**（6 calls/task，**方案 §19 的对齐值**） | 3.00 | 1032 | **4.00** | 992 | **不成立**（+1.00，显著） |
| 2 轮（9 calls/task） | 6.00 | 1918 | **4.00** | 1003 | 成立（−2.00，显著） |
| 3 轮（12 calls/task） | 9.00 | 2902 | **4.00** | 999 | 成立（−5.00，显著） |

**关键观察：G3 的消息数与字节数几乎恒定（4 条 / 约 1000 字节），完全不受 Debate 轮数影响；
而 Debate 随轮数线性增长。** 两条曲线恰好在 `rounds=1` 附近交叉。

**方案第十九节写的是 `G2 = 6 calls/task`，它对应 1 轮**（3 个 Agent × (1 次初始 + 1 轮) = 6）。
所以**对方案而言 H2 不成立**：G3 有 3 个通信阶段（bid / result / cross-check），
比 1 轮 Debate 的 1 个阶段多，消息数反而更多。这是**结构性**的，不是调参问题。

> ⚠️ 我在中途犯过一次错：把 "6 calls" 误读为 2 轮，据此宣称"H2 成立"。
> **1 轮才是 6 calls。** 教训：**对齐配置前必须回到代码或方案确认它对应哪个参数值**，
> 只凭"这个配置看起来更保守/更有利"就换掉，会得出方向相反的结论。
>
> 这条教训和"用错配置否定方案"是同一枚硬币的两面：**配置对齐是结论的前提，双向适用。**

**G3 真正稳固的贡献是 AI 成本**（见第七节），它与 Debate 轮数无关：

- 1 轮 Debate：G3 **170** vs G2 **1413** tokens → **约 1/8**（显著）
- 2 轮 Debate：G3 **174** vs G2 **2251** tokens → **约 1/13**（显著）
- 3 轮 Debate：G3 **173** vs G2 **3098** tokens → **约 1/18**（显著）

**5. AI 成本优势的前提（已量化，两种口径都实测）**

G3 的 Bid 由程序按 `capability` 生成，**Bid 阶段不调用 LLM**。这是优势的来源，也是它的边界：

| 口径 | G3 调用 | G3 tokens | 相对 G1（522.5） |
|---|---|---|---|
| 程序 Bid（默认） | **1** | **170.0** | 省约 3 倍 |
| **LLM Bid**（`--llm-bid`） | **4** | **744.6** | **贵约 1.4 倍** |

**若 Bid 也调模型，成本优势消失甚至反超。** 答辩时必须主动交代这个前提，
不能把它当成无条件结论。

> 附带发现：LLM 自评的 `capability`/`confidence` 普遍偏高，合成后撞上界
> （实测 `mean_bid = 1.0`），导致**区分度退化**（都取 1.0 → 退化为按 `agent_id` 平局选择）。
> 用 LLM 自评时输出尺度需要校准，或改用相对排序。

## 七、实验结果（真实 LLM，非 mock）

**配置**：30 tasks × 5 seeds × 6 方法 = **900 runs**；DeepSeek 官方 `deepseek-chat`；
`temperature = 0.0`；两阶段校准（热身每类 5 实例 → 冻结）；执行顺序**交错**
（让外部扰动均匀分布到各方法）；请求节流 + 限流退避已启用。
**Debate 取方案对齐的 1 轮（6 calls/task）；探索配额用 `--explore-cold-start`**（见下方第 5 条）。

| 方法 | 成功率 | undetected_err | 消息数 | 字节 | LLM 调用 | tokens |
|---|---|---|---|---|---|---|
| G0_single | 0.933 | 0.067 | 0.00 | 0 | 1 | 129.1 |
| G1_independent | 0.927 | 0.073 | 0.00 | 0 | 3 | 522.5 |
| G2_debate（**1 轮**） | **1.000** | **0.000** | **3.00** | 1032 | 6 | **1413.4** |
| **G3_full** | **1.000** | **0.000** | 4.00 | 992 | **1** | **170.0** |
| G3_no_calibration | **0.933** | 0.000 | 4.27 | 930 | 1 | 130.1 |
| G3_no_cross_check | 1.000 | 0.000 | 3.00 | 665 | 1 | 169.1 |

**G3 的 Agent 选中分布：`{agent_A: 109, agent_B: 40, agent_C: 1}`** —— 三个 Agent 都真正参与了。

**统计检验**（配对 bootstrap，Bonferroni α' = 0.05/5 = 0.01，N = 30 个 task 级观测）：

| 指标 | G3 vs | 差值 | 结论 |
|---|---|---|---|
| `correct` | G0 | **+0.0667** | 显著 ✅ |
| `correct` | G1 | **+0.0733** | 显著 ✅ |
| `correct` | G2 | +0.0000 | **追平** ✅ |
| `correct` | `-Calibration` | **+0.0667** | **校准有效** ✅ |
| `total_tokens` | G1 | **−352.6** | 显著 ✅ |
| `total_tokens` | G2 | **−1243.5** | **约 1/8** ✅ |
| `messages_sent` | G2 | **+1.00** | **H2 不成立** ❌ |
| `bytes_sent` | G2 | −40.4 | 不显著 |

可读出的四条：

1. **质量**：G3 **1.000**，显著优于 G0（0.933）与 G1（0.927），**追平** G2（1.000）
   ——而 G2 的 LLM 调用次数是它的 6 倍；
2. **AI 成本约 1/8**：170.0 vs 1413.4 tokens（显著，CI 全负）；
3. **校准确实起作用**：去掉校准，成功率从 1.000 掉到 **0.933**（−0.0667，显著）；
4. **H2 不成立**：在方案对齐的 1 轮配置下，G3 的消息数**显著更多**（4.00 vs 3.00）。

**Debate 轮数的对照（同一套 Agent 与任务）**

| Debate 配置 | G2 成功率 | G2 消息 | G2 tokens | G3 tokens | H2 | G3 成本优势 |
|---|---|---|---|---|---|---|
| 1 轮（方案对齐） | 1.000 | 3.00 | 1413 | **170** | ❌ 不成立 | **1/8** |
| 2 轮 | 0.978 | 6.00 | 2251 | **174** | ✅ 成立 | **1/13** |
| 3 轮 | 1.000 | 9.00 | 3098 | **173** | ✅ 成立 | **1/18** |

**5. 我们修复了一个自己造出来的死锁（重要）**

修复前的主实验中，`G3_full` 的选中分布是 `{agent_A: 60}` —— **某个 Agent 在 60 次机会中
一次都没被选中**，G3 成功率只有 0.933、**与单 Agent 持平**：多 Agent 协作在质量上毫无收益。

**根因**：校准与探索配额是**两个各自正确**的机制，但**门槛条件互相咬合**：

| 机制 | 门槛 | 后果 |
|---|---|---|
| 校准 | `history >= min_history(5)` 才生效 | 历史不足者**完全不校准** |
| 探索配额 | 默认只探索 `history == 0` 的 Agent | 有 1 次历史者**也不被探索选中** |

只要 Agent 被**热身**刷出 1 次历史，就同时落在两个门槛之外：

```
自评低 → 不被选中 → 历史停在 1（仅来自热身）→ 永远 cold start
      → 永远不校准 → 永远不被选中
```

**修复**：让探索配额覆盖所有 cold start 的 Agent（CLI 开关 `--explore-cold-start`，
**默认值不变**以保持既有实验可复现）。验证（30 tasks × 2 seeds）：

| | G3 选中分布 | G3 成功率 |
|---|---|---|
| 修复前 | `{agent_A: 60}` | 0.9333 |
| **修复后** | `{A: 43, B: 16, C: 1}` | **1.0000** |

> **教训**：**机制"实现了"不等于机制"生效了"。**
> 两个模块各自都有单元测试、都按设计工作，但门槛的**组合**只有在端到端真实数据上
> 才暴露问题。mock 实验的刻意设定恰好掩盖了这一环。详见
> [`docs/protocol.md`](docs/protocol.md) 第十节。

**结论的边界（诚实声明）**

- 主实验的三个 Agent **同质**（都用 `deepseek-chat`）；异质性对照另行完成
  （`deepseek-chat` × 2 + `deepseek-reasoner`，30 tasks × 2 seeds）；
- `-Cross-check` 消融在 1 轮配置下与 `Full` 同数（两者 `undetected_error` 均为 0.000）；
  在 3 轮配置下开始出现差异（`-Cross-check` 掉到 0.989 / `undetected_error` 0.011）；
- 样本量仍是主要限制：N = 30 个任务在检出小效应时功效不足，
  因此我们**只报告显著项**，不把不显著解释为"没有差异"；
- **H2 不成立是结构性结果**（G3 的通信阶段更多），不应通过调参去"修"它。

**6. 网络劣化下的表现（mock 实验，仅用于证明"劣化可观测"）**

在 loopback 上注入丢包（0 / 10 / 30 / 50%），每档 30 tasks × 2 seeds × 4 方法 = 240 runs：

| 丢包率 | G3 成功率 | G3 的 `broadcast_drops` |
|---|---|---|
| 0% | 0.600 | 0.00 |
| 10% | 0.600 | 0.00 |
| 30% | 0.600 | **1.50** |
| 50% | 0.600 | **4.00** |

两点值得看：

1. **丢包率升高时 `broadcast_drops` 单调上升**——说明广播丢失**没有静默**。
   这正是当初把 `_wire_put` 的返回值设计成 `bool | None` 的原因：
   广播不重传，若再不记录投递结果，链路劣化在指标上会**完全不可见**；
2. **G3 成功率在 0→50% 丢包下恒定 0.600**——协议对链路劣化不敏感。

> ⚠️ **这组数据只能说明机制，不能引用绝对数值**：它是 **mock 模型**跑出来的
> （每任务仅约 28.6 tokens），且用的是 **2 轮 Debate** 的旧配置，
> 与第 1 节的最终结论不是同一套设置。

**哪个数字来自哪份文件**：见 [`results/README.md`](results/README.md) ——
37 个结果文件按「最终结论 / 修复前对照 / 过程产物」三类标注，
并列出各实验的 Agent 选中分布（那正是死锁的可见证据）。

> 复现：`PYTHONPATH=src python -m ohcobid.experiments --real --seeds 0,1,2 --name my_run`
> 若进程中断，可用 `python -m ohcobid.experiments.recover logs/my_run.jsonl` 从增量日志恢复结果。

## 八、快速开始

> **完整操作手册见 [docs/使用手册.md](docs/使用手册.md)**（按「我想做什么」组织：PowerShell 命令、产物位置、常见坑、口径边界）。
>
> ⚠️ 下面的代码块是 **bash 语法**，Windows PowerShell 里抄不动：先执行 `$env:PYTHONPATH = "src"`，
> 再运行 `python -m ohcobid.experiments ...`（去掉开头的 `PYTHONPATH=src`）。
>
> 只想先看看系统怎么协商（**不需要凭据、秒级**）：`python tools/demo_g3.py`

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
├── docs/               # 文档入口见 docs/README.md（按用途导航的索引）
├── adapters/ohos/      # OpenHarmony 侧适配层：DSoftBus 桥 + QEMU 验收证据
├── tools/              # 演示与产物工具（demo_g3.py / run_cross_device_g3.py / statistics_report.py）
├── deliverables/       # 作品简介 / 视频脚本 / 项目文档（答辩 pptx 为内部草稿，不入库）
├── tests/              # 离线测试（pytest -q）
├── logs/               # 运行 trace（.log 可读 + .jsonl 结构化）
├── results/            # 实验结果 JSON（索引见 results/README.md）
├── WORKLOG.md          # 全过程记录（追加式，不改历史）
└── README.md           # 本文件
```

## 十、状态

> 当前阶段、证据等级和下一道硬门槛见
> [`docs/execution_status.md`](docs/execution_status.md)。

- [x] 仓库骨架
- [x] Transport 抽象 + loopback 后端（ACK / 超时 / 重试 / 丢包注入 / 广播语义）
- [x] 协议核心（Bid / Calibration / Allocation / Cross-check / Lock）
- [x] 任务数据集与 validators（6 类 × 5 = 30 个任务）
- [x] LLM 抽象 + 离线确定性 mock
- [x] G0 / G1 / G2 / G3 四组方法 + 两个消融
- [x] 实验 runner、指标采集、trace 日志
- [x] 通信开销优化（Bid/Result 广播、异议才回传、payload 精简）
- [x] 真实 LLM 接入（DeepSeek 官方 / 智谱官方 / 中转站均已实测）
- [x] 多 seed 运行与统计检验（**30 tasks × 5 seeds**，Bonferroni 校正）
- [x] 完整对照实验（G0 / G1 / G2 / G3 + 2 个消融，共 **900 runs**）
- [x] Debate 轮数曲线（1 / 2 / 3 轮，证明 G3 成本是常数、Debate 是线性的）
- [x] 异质性对照（`deepseek-chat` × 2 + `deepseek-reasoner`）
- [x] LLM-Bid 口径成本测量（量化"Bid 调 LLM"的代价）
- [x] 实验健壮性（限流退避 + 请求节流 + **连续失败 & 窗口失败率双闸**止损 + jsonl 断点恢复）
- [x] **发现并修复"冷启动死锁"**（校准与探索配额的门槛组合缺陷，含回归测试）
- [x] DSoftBus 桥接层（Python 侧 Transport + 桥接协议规格 + 8 项离线测试）
- [x] QEMU 11.1.0、官方 SP4 镜像、双节点启动与互 ping（L2 基础设施）
- [x] DSoftBus 3.1 服务在两端启动
- [x] **L3 设备信任**：hichain P2P 群组加入双端 `result=0`，互认对端 UDID
- [x] **L3 定向链路**：`JoinLNN result=0`、双端 session、定向消息完整到达
- [x] **L3 CoAP 发现**（双端 `DEVICE_FOUND` 互认对端；需 `fixbind.so` 垫片绕过上游 `0.0.0.0` 目的地址问题）
- [ ] Python 侧 `discover()` 接到该链路
- [x] **268 项离线测试**全通过（不触网、不依赖外部服务）
- [ ] **L4 最小端到端**跨设备运行验证
- [ ] OpenHarmony 设备侧 **ArkTS 网关上设备验证**（需 OpenHarmony 6.0.0.1 设备 + DevEco 工程）
- [x] 作品简介与项目文档草稿
- [ ] 项目完成后再集中制作 PPT / 视频等展示材料

## 许可证

本项目以 **Apache License 2.0** 发布，全文见仓库根目录 LICENSE。

许可声明与打包元数据一致：pyproject.toml 中 license = { text = "Apache-2.0" }。

