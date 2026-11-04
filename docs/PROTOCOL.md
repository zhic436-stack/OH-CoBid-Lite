# 协议说明

> **关于「未被发现的错误率」的一条口径（必读）**
>
> 本项目的 checker 与评分器调用**同一个** `run_validator`、同一份 `task.expected`。
> 所以「评分器判错 ⇒ checker 必然反对」是**结构保证** —— **「0 漏检」是恒等式，不构成检测能力证据**。
> 它说明的是「**错误不会静默通过**」，不是「检出了多少」。
> 真正的检测能力只有 A3 实验能给出（人为削弱校验器，`gap = 0.667`）。
>
> 另外这一列的分母是**全部运行**；换成「错误中未检出」这个与字段名相符的定义，
> 单 Agent 是 **1.0000**（错误一个都没检出）、全机制是 **0.0000**。
> 两个口径见 `docs/results/ATTRIBUTION.md` 与 `docs/results/UNDETECTED-ERROR-TWO-DENOMINATORS.md`。

## 一、消息格式

所有 Agent 间消息都是同一个结构，经 JSON 序列化后在传输层上传递：

```json
{
  "kind": "bid",
  "sender": "agent_A",
  "receiver": "agent_B",
  "task_id": "math_001",
  "message_id": "8f3c1d2a9e04",
  "timestamp": 1757700000.123,
  "payload": { }
}
```

必填字段：`kind` / `sender` / `receiver` / `task_id` / `message_id` / `payload`。
缺字段或 `payload` 非对象时，`Message.decode` 抛 `MalformedMessage`，对应 F1 Schema Error。

`kind` 取值：`task` / `bid` / `cross_check` / `lock` / `result` / `ack`。

**ACK 也是消息**，同样计入通信成本。这一点是有意的：真实网络里确认帧同样占用带宽，
把它排除会让自己在"通信成本更低"这个核心指标上取得不该有的优势。

## 二、协商流程

```
任务输入
   ↓
各 Agent 生成 Bid + Confidence       （经 Transport 广播）
   ↓
Bid Calibration                      （按各节点本地 profile 修正）
   ↓
Rule-based Allocation                （确定性规则，选出负责 Agent）
   ↓
被选中者作答                          （本流程中唯一一次 LLM 调用）
   ↓
其他 Agent 各做一次 Cross-check       （经 Transport 回传结论）
   ↓
Lock（有异议则标记 disputed，仍然锁定）
```

## 三、数据结构

### Bid

```json
{
  "agent_id": "agent_B",
  "bid": 0.82,
  "confidence": 0.76,
  "estimated_cost": 1.0,
  "reason": "拥有与任务相关的本地信息"
}
```

综合评分：`Score = alpha × B + beta × C − gamma × Cost`。

权重与冻结纪律：方案要求 **W2 探索 / W3 冻结 / W4 不可改**，本项目按此执行
（默认 `alpha=1.0, beta=1.0, gamma=0.3`，见 `BidWeights`）。

**Bid 的两种来源（成本差异巨大，答辩必须交代）**：

| 来源 | 说明 | G3 单任务 LLM 调用数 |
| --- | --- | --- |
| **程序生成**（默认） | 由 Agent 本地 `capability` 直接生成，**不调用 LLM** | 1 |
| **LLM 生成**（`--llm-bid`） | 模型输出 `capability` / `confidence` / `cost` 三字段，系统按 `BidWeights` 合成 | 4 |

实测：程序 Bid 下 G3 每任务约 **170 tokens**（约为 G1 的 1/3）；
换成 LLM Bid 后升到 **744.6 tokens，反而比 G1 的 522.5 更贵**。
**成本优势依赖"Bid 不调 LLM"这个前提。**

### CrossCheckResult

```json
{
  "checker": "agent_C",
  "target": "agent_B",
  "status": "pass",
  "objection": null,
  "evidence": "符合验证规则"
}
```

`status` 三态：

| 状态 | 含义 | 触发条件 |
| --- | --- | --- |
| `pass` | 通过 | validator 判定正确 |
| `objection` | 异议 | 命中**可验证**错误（F1/F2/F4），异议必须能指回证据 |
| `disputed` | 存疑 | 无法用明确规则判定（如 validator 自身异常） |

**关键原则**：对开放式问题，校验方不允许凭主观意见推翻答案；只有可复核的错误才能变成
`objection`。这样每一条异议都是可审计的。

### LockDecision

```json
{
  "task_id": "math_001",
  "selected_agent": "agent_B",
  "decision": "lock",
  "statuses": { "agent_A": "pass", "agent_C": "objection" },
  "objections": [["agent_C", "constraint_03 violated"]]
}
```

`decision` 只有两个取值：`lock` 与 `lock_disputed`。**两者都意味着"锁定"**，
发现异议不会触发新一轮协商，只是在结论上留下可追溯的标记。

## 四、Fatal Error 分类（F1–F5）

| 类别 | 名称 | 例子 | 严重度 |
| --- | --- | --- | --- |
| F1 | Schema Error | 缺 `agent_id`、`bid` 不是数字、JSON 无法解析 | 0.9 |
| F2 | Empty / Invalid | 空回答、placeholder、明显未完成 | 1.0 |
| F3 | Execution Error | timeout、程序异常、**对端在但执行失败** | 0.3 |
| F4 | Verifiable Error | 数学答案错、约束违反、排序错、资源超限 | 0.8 |
| **F5** | **Unreachable** | **连接被拒、探测重试耗尽（对端完全联系不上）** | **1.0，无条件阻断** |

### F3 与 F5 是两件事，不能合并

原本「通信失败」写在 F3 里，而 F3 严重度 0.3 低于阻断阈值 0.6 ⇒ **不阻断**。

**但「没收到反对」有两种原因**：

1. 对端**真的没意见** ⇒ 可以锁；
2. 对端**根本联系不上** ⇒ **我们不知道它有没有异议**。

把 2 当成 1，就是让**一次网络故障伪造出「一致同意」**。

所以拆出 F5，并且它的 `is_blocking()` **无条件返回 True** ——
不用「严重度 × 可靠性 × 领域匹配」的乘积，因为三项里任何一项为 0 都会把它算没。
对端探测失败时返回哨兵 `peerBid = -1`（不是 `0`），决策为 `unverifiable`。

详见 `docs/process/F5-UNREACHABLE-VS-F3.md`。

### 执行层失败的归属

- **对端在、只是这次执行失败**（LLM 报错、程序异常）⇒ **F3，不阻断**：
  那时我们知道它没给出有用答案，答案文本不具备可比性，不交给 validator 打分。
- **对端不可达** ⇒ **F5，无条件阻断**（见上）。

## 五、Lite 的定义性约束

以下三条不是"建议"，而是由**测试**守住的硬约束：

1. 不允许无限讨论；
2. 不允许无限 rebid；
3. 不允许因为结果不好而临时增加协商轮数。

对应的测试是 `test_g3_never_runs_more_than_one_round`：断言每个 Agent 恰好竞价一次、
Allocation 恰好一次、Lock 恰好一次。任何让轮数随结果变化的改动都会让它失败。

## 六、确定性设计

| 环节 | 保证 |
| --- | --- |
| Allocation | 无随机；分数相同则按 `agent_id` 字典序 |
| Bid | 由 `(seed, agent_id, task_id)` 唯一决定 |
| 分配 | 各节点用同一份规则**本地独立**计算，无需中心协调者，结论必然一致 |

不设中心协调者是有意的：既符合分布式语义，也避免"协调者故障即全网瘫痪"这一额外复杂度。

## 七、与 Contract Net Protocol 的关系（答辩要点）

Bid → Allocation 在形式上与 1980 年 Reid Smith 的 **Contract Net Protocol（合同网）**
同源：都是"招标 — 投标 — 授予"。

1. **校准机制**：合同网默认投标者自评可信，本项目用历史成功率归一化 LLM 自报的置信度
   （`CalibratedBid = RawBid * (SuccessRate + eps) / (MeanBid + eps)`）；
2. **质量–成本联合评价**：不比较"谁更聪明"，而是比较在相同质量下的通信与推理开销；
3. **OpenHarmony 分布式实证**：协作消息真实跨设备传递，通信成本是被计量的真实量。

**与主要基线的差异定位**：

| 对照 | 差异 |
| --- | --- |
| **合同网（Contract Net）** | 合同网默认投标者自评可信；本项目用历史成功率**校准**自评 |
| **Voting（G1）** | 投票只汇总答案、不做分配，也没有能力评估环节 |
| **Debate（G2）** | Debate 交换完整推理并多轮迭代；本项目只交换结构化结论且**一轮定案** |

> 后续工作：补正式 related work 对比表（需文献支撑，不以主张替代证据）。

## 八、指标口径上的一个坑

`messages_sent` 与 `messages_received` 在全网视角下是**同一批消息的两次计数**
（A 发出的 = B 收到的）。因此两者**分别报告、绝不相加**，否则通信成本会被放大一倍。

## 九、Debate 轮数：一个会改变结论的参数

G2 Debate 的轮数**不是无关紧要的实现细节**，它直接决定 H2（通信开销）是否成立：

| Debate 配置 | 调用数/task | G2 消息数 | G3 消息数 | H2 |
| --- | --- | --- | --- | --- |
| **1 轮**（= 方案第十九节的 6 calls） | 6 | 3.00 | 4.00 | **不成立**（+1.00） |
| 2 轮 | 9 | 6.00 | 4.00 | 成立（−2.00） |
| 3 轮 | 12 | 9.00 | 4.00 | 成立（−5.00） |

**G3 的消息数几乎恒定在 4 条，与 Debate 轮数无关；Debate 随轮数线性增长。**

`rounds=1` 时每个 Agent 各一次初始作答 + 一次讨论，共 `3 × 2 = 6` 次调用，
**这才是方案第十九节 profile 的统一值**。所以对方案而言 H2 不成立，
原因是结构性的：G3 有 3 个通信阶段（bid / result / cross-check），而 1 轮 Debate 只有 1 个。

> **教训**：统一配置前**必须回到代码或方案确认参数值**。
> 用错配置去**否定**方案假设是无效的，用错配置去**肯定**它**同样无效**。

G3 稳固的贡献与此无关：**AI 成本**（1 轮约 1/8、2 轮约 1/13、3 轮约 1/18，均显著）
与**错误可见性**（`undetected_error_rate = 0.000`）。

## 十、校准与探索配额的"冷启动死锁"（已知陷阱，已修复）

校准与探索配额是**两个独立正确**的机制，但**它们的门槛条件会互相咬合**，
在真实数据上形成死锁：

| 机制 | 门槛 | 后果 |
| --- | --- | --- |
| 校准 | `history_size >= min_history(5)` 才生效 | 历史不足者**完全不校准** |
| 探索配额 | 默认只探索 `history_size == 0` 的 Agent | 有 1 次历史者**也不被探索选中** |

只要某个 Agent 被**热身**刷出 1 次历史，它就同时落在两个门槛之外：

```
自评低 → 不被选中 → 历史停在 1（仅来自热身）→ 永远 cold start
      → 永远不校准 → 永远不被选中
```

**实测表现**：真实模型实验中，被锁死的 Agent 在 **60/60 次机会中一次都没上场**，
G3 因此退化成"几乎总是同一个 Agent 作答"，多 Agent 协作的质量收益完全消失。

**修复**：让探索配额覆盖所有 cold start 的 Agent
（`zero_history_only=False`，CLI 开关 `--explore-cold-start`）。
修复后同一实验的选中分布由 `{A: 60}` 变为 `{A: 43, B: 16, C: 1}`，
成功率由 **0.933 提升到 1.000**，校准消融也从"与 Full 逐项完全相同"
变为 `correct +0.0667`。

> **教训**：**机制"实现了"不等于机制"生效了"。**
> 两个模块各自都有单元测试、都按设计工作，
> 但门槛的**组合**只有在端到端真实数据上才暴露问题。
> mock 实验的刻意错位恰好掩盖了这一环，它让强势 Agent 一开始就积累了大量历史。
