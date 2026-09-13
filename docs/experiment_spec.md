# 实验规范

## 一、方法与对照

| 组别 | 方法 | 说明 |
|---|---|---|
| **G0** | Single Agent | 一个 Agent 独立作答，完全不协作的下界 |
| **G1** | Independent Multi-Agent | 每个 Agent 独立作答 + 多数投票汇总 |
| **G2** | Debate | 固定轮数讨论（`rounds` 可配；**方案对齐值为 2 轮**，H2 成立与否取决于此） |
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

### 关于 H2 的成立条件（2026-09-13 修正）

原假设：*"OH-CoBid 的通信开销低于 Debate"*。

**曾一度撤回，撤回本身是错的。** 当时那组实验里 G2 只跑了 **1 轮**（3 条消息），
而方案第十九节的 profile 对应的是 **2 轮**（`G2 = 6 calls / task`）。
**用与方案假设不符的配置去验证方案的假设，得出的"否定"无效。**

在正确对齐（`--debate-rounds 2`）后，**H2 成立**（30 tasks × 3 seeds，Bonferroni α' = 0.01）：

| 指标 | G3 vs G2 | 判定 |
|---|---|---|
| `messages_sent` | **−1.73**，CI[−2.00, −1.20] | **显著** ✓ |
| `total_tokens` | **−2112**，CI[−2757, −1570] | **显著** ✓ |

原始值对照：

| Debate 轮数 | G2 消息 | G2 字节 | G3 消息 | G3 字节 |
|---|---|---|---|---|
| 1 轮 | 3.0 | 607 | 4.27 | 927 |
| **2 轮**（方案对齐值） | **6.0** | **1915** | **4.27** | **927** |

在 2 轮设定下，G3 在**消息条数与字节数上双双更低**。

> 教训：**配置对齐比结论本身更重要。** 用错配置去否定方案假设，比不做实验更糟。

G3 另外两条硬优势：**AI 成本**（1/17）与**错误可见性**（`undetected_error_rate = 0.000`），见第八节。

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

## 五、统计方法（已实施）

- 主要比较：G3 vs G0、G3 vs G1、G3 vs G2，以及两个消融变体（G3 vs `-Cross-check` / `-Calibration`）
- 多重比较控制：**Bonferroni，α' = 0.05 / 5 = 0.01**（比较数由 3 增至 5，因两个消融也纳入检验）
- 检验方法：**task 层配对 bootstrap**（`evaluation/statistics.py::paired_bootstrap_ci`，10000 次重采）
- 样本结构：**先在 task 层聚合（同一 task 的多个 seed 取均值），再做配对比较**——
  不能把多个 seed 当成独立样本
- 当前状态：**30 tasks × 3 seeds 已完成**（540 runs），可以给显著性判断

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

## 八、实验结果（真实 LLM）

**配置**：30 tasks × 3 seeds × 6 方法 = **540 runs**；DeepSeek 官方 `deepseek-chat`；
`temperature = 0.0`；两阶段校准（热身每类 5 实例 → 冻结）；执行顺序**交错**；
请求节流 + 限流退避已启用。

| 方法 | 成功率 | undetected_err | 消息数 | 字节 | LLM 调用 | tokens |
|---|---|---|---|---|---|---|
| G0_single | 0.922 | 0.067 | 0 | 0 | 1 | 129.5 |
| G1_independent | 0.922 | 0.067 | 0 | 0 | 3 | 520.6 |
| G2_debate（2 轮） | **0.989** | 0.011 | 6.0 | 1915 | **9** | **2241** |
| **G3_full** | 0.933 | **0.000** | 4.27 | 927 | **1** | **128.8** |
| G3_no_calibration | 0.922 | 0.000 | 4.31 | 938 | 1 | 129.3 |
| G3_no_cross_check | 0.933 | 0.067 | 3.0 | 666 | 1 | 128.7 |

统计检验（Bonferroni α' = 0.01，N = 30 个 task 级观测）：

| 指标 | G3 vs G2 | 结论 |
|---|---|---|
| `messages_sent` | −1.73，CI[−2.00, −1.20] | **H2 成立** ✓ |
| `total_tokens` | −2112，CI[−2757, −1570] | **成本优势 1/17** ✓ |
| `correct` | −0.056，CI[−0.200, +0.033] | 不显著 |
| `undetected_error` | −0.011 | 不显著 |

四条结论：

1. **H2 成立**：G3 的消息数显著低于 2 轮 Debate（−1.73）；
2. **AI 成本 1/17**：128.8 vs 2241.2 tokens（显著，CI 全负）；
3. **G2 质量最高但不显著**：0.989 vs 0.933（CI 跨 0）。为这 5.6 个百分点
   （统计上站不住）付出的是 **17 倍 token + 1.4 倍消息**；
4. **消融方向正确**：`-Cross-check` 的 `undetected_error` 由 0.000 升到 **0.067**；
   `-Calibration` 成功率由 0.933 降到 0.922。

### AI 成本优势的前提（已量化，两种口径都实测）

G3 的低 AI 成本建立在"**Bid 阶段不调用 LLM**"之上（Bid 由程序按 `capability` 生成）。

| 口径 | G3 调用 | G3 tokens | 相对 G1（524.9） |
|---|---|---|---|
| 程序 Bid（默认） | **1** | **128.8** | 省约 4 倍 |
| **LLM Bid**（`--llm-bid`） | **4** | **744.6** | **贵约 1.4 倍** |

**若 Bid 也调模型，成本优势消失甚至反超。答辩时必须主动交代该前提，
不能把它当作无条件结论。**

### 结论的边界（诚实声明）

- 本组 Agent **同质**（都用 `deepseek-chat`）。异质性实验在智谱三档模型上另行完成，
  两组互为补充；
- G2 的质量优势在 N = 30 下**不显著**，因此**不能宣称"G2 更好"**，
  只能说"没测出质量差异，但代价显著更高"；
- 校准与 Cross-check 对**成功率**的贡献不显著（受样本量限制），
  但方向与设计预期一致，且在 `undetected_error` 上有可见效果。
