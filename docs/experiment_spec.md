# 实验规范

## 一、方法与对照

| 组别 | 方法 | 说明 |
|---|---|---|
| **G0** | Single Agent | 一个 Agent 独立作答，完全不协作的下界 |
| **G1** | Independent Multi-Agent | 每个 Agent 独立作答 + 多数投票汇总 |
| **G2** | Debate | 固定轮数讨论（`rounds` 可配，默认 1；轮数影响 H2 是否成立） |
| **G3** | OH-CoBid Lite | Bid → Calibration → Allocation → Cross-check → Lock |

消融实验（方案第十二节，主实验只保留两个）：

| 变体 | 组成 |
|---|---|
| `Full` | Bid + Calibration + Cross-check + Lock |
| `-Cross-check` | Bid + Calibration + Lock |
| `-Calibration` | Raw Bid + Cross-check + Lock |

`-Bid` 属可选扩展，不作为主逻辑。

所有方法共用同一套传输层计量口径：**单播要求 ACK、广播只算一条且不要 ACK**。
口径不一致的对照没有意义，所以 G2 的答案交换也使用 broadcast。

## 二、任务集

6 类**可自动验证**的任务模板，全部由程序判定对错，不使用另一个 LLM 做主观评价：

| 编号 | 模板 | validator | 判定方式 |
|---|---|---|---|
| T1 | 数学推理 | `numeric_exact` | 数值匹配 |
| T2 | 约束满足 | `linear_system` | 代入约束逐条检查 |
| T3 | 资源分配 | `knapsack_selection` | 容量合法性 + 最优性 |
| T4 | 结构化抽取 | `json_object_match` | 字段级比对 |
| T5 | 冲突检测 | `set_match` | 无序集合相等 |
| T6 | 任务规划 | `topological_order` | 偏序检查（多解均算对） |

**规模**：当前为 6 类 × 5 实例 = **30 个任务**，对齐方案设定的 30-Task E2E Gate。
原方案的 120 个实例在"1 人 + 剩余工期"条件下不可达，故收敛；最终样本量 N 由 W3 的
power analysis 决定。

T2 / T3 / T6 采用"**验算**"而非"比对标准答案"：即便 Agent 给出与参考解不同但同样合法的结果，
也会被判正确。这避免了"只认单一答案"带来的假阴性。

## 三、指标口径

| 类别 | 指标 |
|---|---|
| Task Quality | `task_success_rate`（由 validator 自动判定）、`error_rate` |
| 错误可见性 | `undetected_error_rate`、`objection_rate` |
| Communication Cost | `messages_sent` / `messages_received` / `bytes_sent` / `mean_latency_ms` / `retries` / `transport_failures` |
| AI Cost | `llm_calls` / `input_tokens` / `output_tokens` / `total_tokens` |
| Execution Cost | `duration_ms` |

三条口径纪律：

1. `messages_sent` 与 `messages_received` **分别报告、绝不相加**（全网视角下是同一批消息的两次计数）；
2. **ACK 计入通信成本**（真实网络中确认帧同样占带宽）；
3. **广播只算一条消息**（DSoftBus 的 `PublishLNN` 语义），且广播不产生 ACK——
   若按接收者个数记成 `n-1` 条，带广播语义的协议会在对比中系统性吃亏。

### 关于 H4 的表述修正（2026-09-13）

原假设：*"Cross-check 能够降低可验证错误率"*。

这与机制设计冲突——本项目发现异议后**仍然 Lock（不重做）**，准确率本就不会因 Cross-check 改变。
改为：**"Cross-check 能够降低*未被发现*的错误率"**，即提高错误的可见性。

对应指标 `undetected_error_rate`：错误结果中"没有任何 checker 提出异议"的比例。
无校验机制的方法（G0 / G1 / `-Cross-check`）该指标等于其 `error_rate`；G3 Full 应当接近 0。

### 关于 H2 的限定表述（2026-09-13）

原假设：*"OH-CoBid 的通信开销低于 Debate"*。经实测必须限定：

| Debate 轮数 | G2 消息 | G2 字节 | G3 消息 | G3 字节 |
|---|---|---|---|---|
| 1 轮 | 3.0 | 607 | 5.6 | 1245 |
| 2 轮 | 6.0 | 1214 | **5.6** | 1245 |

- **消息条数**：Debate ≥2 轮时 G3 更低（5.6 < 6.0）——**边缘成立**，仅领先 0.4 条；
- **字节数**：即使 Debate 跑 2 轮，G3 仍略多——**不成立**；
- 结构原因：G3 有 3 个通信阶段（bid / result / cross-check），Debate 只有 `rounds` 个。
  这不是调参能绕过的。

**修正后的 H2**：

> 在 Debate 讨论 ≥2 轮的设定下，OH-CoBid 的**消息条数**低于 Debate；两者在序列化字节数上相当。

G3 真正成立的优势是 **AI 成本**与**错误可见性**，见第八节。

## 四、两阶段校准（重要）

**早期版本踩过的坑**：每个任务前把校准档案清零（僵化的 "task-isolated"），
导致校准永远处于 cold start，`-Calibration` 消融与 `Full` 数字完全相同——消融等于没做。

正确做法分两阶段：

1. **热身**：在**独立于测试集**的训练任务上跑协作，用 validator 的判定更新各 Agent 的
   `CalibrationProfile`（只有被选中并实际产出结果的 Agent 才更新）；
2. **冻结**：主实验期间不再 `observe`、也不再 `reset`——档案固定，
   测试样本之间不会通过"学习"互相污染。

这与方案目录中 `datasets/train` 与 `datasets/frozen_test` 的分工一致。

另外两个必须满足的前提（都踩过）：

- **答案库必须覆盖热身集与测试集**。曾因遗漏，训练题查不到答案被一律判错，
  档案全是 `success_rate = 0`；
- **Agent 的自评必须与真实能力不一致**，否则 `SuccessRate / MeanBid ≈ 1`，校准恒无效果。
  默认配置刻意做成：agent_A（自评 0.95 / 真实 0.50，过度自信）、
  agent_B（0.60 / 0.90，谦逊可靠）、agent_C（0.75 / 0.70，基本自知）。

## 五、统计方法（待 W3 冻结）

- 主要比较：G3 vs G0、G3 vs G1、G3 vs G2
- 多重比较控制：方案建议 Bonferroni，`alpha' = 0.05 / 3 ≈ 0.0167`，**是否采用待 W3 冻结**
- 样本结构：**先在 task 层聚合，再做配对比较**——不能把 5 个 seed 当成 5 个独立样本
- 当前状态：**仅跑过单 seed**，尚不能做任何显著性判断

## 六、冻结清单（W3 必须锁定）

1. Prompt　2. 模型版本　3. Temperature　4. Bid 规则　5. Calibration 参数
6. `alpha/beta/gamma` 权重　7. Cross-check 规则　8. 任务数据集
9. 样本量 N　10. Seed 集合　11. 预算　12. 统计检验方法
13. **Debate 轮数**（H2 是否成立取决于它，必须在 W3 前定下来）

## 七、实验纪律（W4 禁令）

W4 只运行、不设计。以下行为一律禁止：

- "G3 结果不好" → 改 Prompt
- "Debate 太强" → 减少 Debate 轮数
- "显著性不够" → 偷偷增加样本
- "OH-CoBid 没有优势" → 重新调参

如果结果不如预期，**如实报告**。一个诚实的负面结论比一个调出来的正面结论更可信。

## 八、当前结果（⚠️ 全部来自离线 mock，仅作框架示意）

30 tasks × 1 seed：

| 方法 | 成功率 | undetected_err | 消息数 | 字节 | LLM 调用 | tokens |
|---|---|---|---|---|---|---|
| G0_single | 0.467 | 0.533 | 0 | 0 | 1 | 28.9 |
| G1_independent | 0.733 | 0.267 | 0 | 0 | 3 | 85.5 |
| G2_debate（1 轮） | 0.700 | 0.300 | 3.0 | 607 | 6 | 255 |
| G2_debate（2 轮） | 0.733 | 0.267 | 6.0 | 1214 | 9 | 425 |
| **G3_full** | 0.600 | **0.000** | 5.6 | 1245 | **1** | **28.6** |
| G3_no_calibration | 0.467 | 0.000 | 6.1 | 1377 | 1 | 28.9 |
| G3_no_cross_check | 0.600 | 0.400 | 3.0 | 665 | 1 | 28.6 |

三条可读出的结论：

1. **校准有效**：Full 0.600 > `-Calibration` 0.467（+13.3 个百分点）；
2. **Cross-check 有效**：Full 的 `undetected_error_rate = 0.000`，`-Cross-check` 为 0.400；
3. **G3 与 G0 同成本**（1 次调用 / 28.6 tokens）但成功率更高。

### AI 成本优势的前提（必须交代）

G3 的低 AI 成本建立在"**Bid 阶段不调用 LLM**"之上（Bid 由程序按 `capability` 生成）。
方案第十九节曾假设 G3 = 5 calls/task，隐含 Bid 也要调模型。**若真实实现如此，
1/15 的优势会显著缩小。** 答辩时必须主动说明，不能当作无条件结论。

> ⚠️ **以上全部来自离线 mock 模型，只能证明框架与机制实现正确，不能作为任何性能结论。**
> 真实结论必须换成真实模型后重跑；且当前仅 1 个 seed，尚不足以做显著性判断。
