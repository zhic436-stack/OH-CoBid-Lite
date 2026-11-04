# 架构说明

## 一、三层结构

```
┌──────────────────────────────────────────────┐
│ Research Layer                               │
│ G0 / G1 / G2 / G3 + 消融                     │
│ Task Quality · Communication Cost · AI Cost  │
├──────────────────────────────────────────────┤
│ OH-CoBid Layer                               │
│ Bid → Calibration → Allocation               │
│     → Cross-check → Lock                     │
├──────────────────────────────────────────────┤
│ OpenHarmony Layer                            │
│ Device Discovery · Trusted Devices           │
│ DSoftBus · Cross-device Communication        │
└──────────────────────────────────────────────┘
```

三层各自回答一个问题：

| 层 | 回答的问题 |
| --- | --- |
| OpenHarmony Layer | 多个 Agent 如何真正在分布式设备上连接起来？ |
| OH-CoBid Layer | 多个 Agent 如何以低开销协商、分工并达成一致？ |
| Research Layer | 这种协作到底有没有价值？ |

## 二、传输层可插拔（本项目的结构性决定）

协商协议**只依赖 `Transport` 抽象接口**，不关心底层通道：

| 后端 | 用途 | 状态 |
| --- | --- | --- |
| `loopback` | 开发与实验：进程内多节点，离线、确定性、可注入延迟与丢包 | 已实现 |
| `dsoftbus` | 设备侧：设备发现 + 信任绑定 + 分布式软总线传输 | 桥接层已实现并离线测试；设备侧 ArkTS 网关待上设备验证 |

`Transport` 基类统一实现 ACK、超时、重试与统计，子类只需实现两个"线缆"原语：

- `_wire_put(message)`：把消息投递到对端；
- `_wire_get(timeout)`：从本端取一条消息。

**这个决定的意义**：协议与实验结论现在可以完全离线、确定性地产出，不被设备条件牵制；
DSoftBus 后端将来只是"再加一个文件"，协议层与实验层无需改动。

DSoftBus 侧的硬约束（已在调研中确认）也会被记录在这层，而不是渗透进协议：
必须同一局域网 / L2、组网前须完成设备绑定认证、不支持跨子网、需要
`ohos.permission.DISTRIBUTED_DATASYNC`。

## 三、模块职责

```
src/ohcobid/
├── transport/     通信原语：Message、Transport 抽象、loopback / dsoftbus 后端
├── agents/        Agent 实体（绑定 device_id）、Bid、CalibrationProfile、LLMBidAgent
├── protocol/      Allocation（含探索配额）、Cross-check（含 F1–F5 分类）、Lock
├── tasks/         6 类可验证任务模板、validator 注册表、数据集构建
├── llm/           LLMClient 抽象、离线确定性 mock、OpenAI 兼容客户端
├── baselines/     G0 / G1 / G2 / G3 与消融变体
├── evaluation/    指标、聚合、trace 日志、答案库、统计检验、功效分析
└── experiments/   runner、Agent 组装、命令行入口、断点恢复
```

依赖方向是单向的：`transport` / `llm` ← `agents` / `tasks` ← `protocol` ← `baselines` ← `evaluation` ← `experiments`。
没有任何反向依赖，因此协议层可以在没有 LLM、没有网络、没有设备的情况下被完整测试。

## 四、一次 G3 执行的完整数据流

```
runner
  │  ① 重置/冻结校准档案、清空 LLM 计量、建立 loopback 网络
  ▼
CoBidMethod.run
  │  ② 每个 Agent 生成 Bid → 经 Transport 广播给其他节点
  │  ③ 各节点收齐全网 Bid（消息真的过传输层）
  │  ④ Calibration（按各节点 profile 修正 RawBid）
  │  ⑤ Allocation（确定性规则，各节点独立算出同一结论）
  │  ⑥ 被选中者作答（唯一一次 LLM 调用）
  │  ⑦ 结果经 Transport 广播 → 其他节点各做一次 Cross-check → 回传结论
  │  ⑧ Lock（有异议则标记 lock_disputed，仍然锁定，不 rebid）
  ▼
evaluation
  │  ⑨ judge：用 validator 自动判定 Correct / Incorrect
  │  ⑩ collect_metrics：通信 / AI / 执行成本 + 协议痕迹
  ▼
results/<name>.json + logs/<name>.{log,jsonl}
```

## 五、确定性与可复现

| 环节 | 保证方式 |
| --- | --- |
| 任务集 | 单一线程 `random.Random(seed)` 顺序生成；同 seed 必得同数据集 |
| 分配 | 完全无随机；平局按 `agent_id` 字典序 |
| Bid | 由 `(seed, agent_id, task_id)` 唯一决定 |
| mock 模型 | 由 `(seed, skill, prompt)` 唯一决定 |
| 网络劣化 | `LoopbackNetwork(seed=...)` 固定随机源 |

目标很明确：**第三方拿着同一份配置与日志，应当能重放出同样的数字**。

## 六、实现状态与已知边界

**已实现（离线可验证）**：

- 传输层抽象 + `loopback` 后端（ACK / 超时 / 重试 / 统计 / 丢包与延迟注入）
- **`dsoftbus` 桥接层**（Python 侧 Transport + TCP 桥接协议，8 项离线测试）
- 协议全流程（Bid → Calibration → Allocation → Cross-check → Lock）
- 6 类可验证任务 + 全程序化 validator（30 个任务）
- G0 / G1 / **G2** / G3 四组方法 + 两个消融
- 指标采集、trace 日志、30-task E2E runner
- **真实 LLM 接入**（OpenAI 兼容接口；DeepSeek / 智谱 / 中转站均已实测）
- **多 seed 与统计检验**（task 层聚合 + 配对 bootstrap + Bonferroni 校正）
- 实验健壮性：限流退避、进程级请求节流、**连续失败 + 滚动窗口失败率双闸**提前止损、
  jsonl **断点恢复**
- 离线回归测试（数量以 CI / 本地验证输出为准）

**尚未实现 / 已知边界**：

- **「DSoftBus 端到端」在兼容评估环境已打通、硬件未验证**（见 `OPEN-ITEMS.md` §二十一更正）：
  Python 侧桥接层已实现并测试；设备侧 ArkTS 网关
  **已编译、已上机、真调到系统 API**（2026-10-25）。**但 DSoftBus 会话收发仍未跑通** ——
  双模拟器各自 NAT，`nStackX` 组播发现不通。**真实跨设备改走 TCP 桥**（设备发起的 A→B 连接，
  已与 Python 逐位一致）。详见 `docs/process/C14-C15-DUAL-EMULATOR-RESULT.md` 与 `docs/process/3B-DEVICE-INITIATED-P2P.md`；
- **样本量**：主实验 N = 30 个任务，检出小效应时功效不足。因此我们**只报告显著项**，
  不把"不显著"解释为"没有差异"；
- **Agent 同质性**：主实验三个 Agent 用同一模型；另有异质性对照
  （`deepseek-chat` × 2 + `deepseek-reasoner`，30 tasks × 2 seeds），两组互为补充。

**关于结论的边界**：实验结果见 [`EXPERIMENT-SPEC.md`](../results/EXPERIMENT-SPEC.md) 第八节，
其中包含对 **H2 不成立**、**AI 成本优势的前提**、以及
**一个我们自己造出来又修掉的死锁**（见 [`PROTOCOL.md`](../PROTOCOL.md) 第十节）等
**对自身不利**的如实报告。
