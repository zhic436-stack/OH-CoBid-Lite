# 对 GLM 独立审查的逐条回应

> 外部审查（GLM 5.3）对 `README` 的难题集结论段提出 5 条矛盾、3 个会被问倒的点、3 项缺失证据。
> 我逐条核实代码，**4 条成立、1 条不成立**。下面是核实结果与我做的改动。

## 一、逐条核实

### 1. 「首句仍拿恒等式当卖点，第三行才承认」

**成立。** README 第 229 行仍写「被拉开的是『错误有没有被发现』：三个种子都是 0.0000」，
第 230 行才说「这是恒等式」。**评委只读首句就会被误导。**

**已改**（见第三节）。

### 2. 「与是否异构无关」是没测出来的否定结论

**成立，而且这是最严重的一条。**

我们的实验**全程单一模型**（`build_real_agents(model=...)`，三个 Agent 同一个 `deepseek-chat`），
「异构」这个变量**从未被开关过**。所以「检测能力与是否异构无关」**不是实验结果，是没测**。

这跟「把不显著写成显著」是同一类毛病——**把没做过的事写成结论**。

**已改**：改为「我们没有异质性对照实验，因此对异构是否有增益不作主张」。

### 3. A3 的 truth 臂也是恒等式

**成立。** `truth` 臂 = 在原 validator 之上加「真值复校」，
所以 `truth` 的 `validator_pass_rate = 0.333` **就等于**真值正确率——同一种恒等式。

**这意味着 A3 只有一半有信息量**：
- `base` 臂：`validator_pass_rate 1.0` vs 真值 `0.333` ⇒ **gap 0.667 是真的**（弱校验器放行了 2/3 错误）
- `truth` 臂：**只是把校验器换成了评分器本身**，通过率自然等于真值正确率 ⇒ **没有新信息**

**已改**：只说 `base` 臂的 gap，`truth` 臂标注为「等价于评分器，不构成独立证据」。

### 4. 数字悬空：ill_posed 与难题集什么关系

**成立。** `ill_posed` 是 A3 的实验任务集（不是 30 题主集、也不是 hard-20），
`0.333` 与难题集 G0 的 `0.40` 是**两组不同数据**，我之前并排放却没交代。

**已改**：明确标注任务集来源与样本量。

### 5. 「README 其他段落若还写防同源同错，就是两套说法」

**成立。** README 有「异质认知：让它们『不同』，而不是让它们『都同意』」一节，
与「与异构无关」并存 ⇒ **两套说法**。

**已改**：该节加一句边界声明。

---

## 二、GLM 说错的一条：success rate 不是循环

GLM 问：「success 若也是 run_validator 口径，那 1.000 与 0.0000 同样循环——需要一句全局声明。」

**核实结果：不成立。** `success` 与 `undetected` 的区别在**传入的参数**：

```python
# 评分（correct / success）
judge()          -> run_validator(task.validator, answer_text, task.expected, task.metadata)
run_validator()  -> get_validator(name)(answer, expected, metadata)
numeric_exact()  -> target = _as_float(expected)      # 与 expected 比较
```

**`expected` 就是任务的正确答案（真值）**，它是 `datasets/*.json` 里人工定义的字段。
所以 `correct` 是**真值判定**，不循环。

而 `undetected_error_rate` 循环的原因**不在判定口径**，在**它的定义**：

```python
# metrics.py:156
error_detected = None if outcome.ok else objections > 0
```

它问的是「**评分器判错时，checker 有没有反对**」。checker 用同一个 `validator` + 同一份 `expected`
⇒ **评分器判错时 checker 必然反对** ⇒ `error_detected` 恒真。

**一句话**：`success` 是「答案对不对真值」，**不循环**；`undetected` 是「判分器和检查器是不是同一个」，**循环**。

**已写入 `docs/CORRECTION-UNDETECTED-RATE.md` 第八节**（这次新增）。

---

## 三、GLM 提的三项缺失证据，我们的回答

### 3.1 主任务集/难题集用的校验器是哪一档？对真值的 gap 是多少？

**难题集 hard-20**：20 道题，校验器按题目类型分配——`linear_system`（方程组，代回三个等式核）、
`numeric_exact`（数值精确）、`knapsack_selection`（背包，验最优值）、`json_object_match`（结构匹配）、
`set_match`、`topological_order`。

**这些校验器对真值的 gap = 0**（因为它们**直接与 `expected` 比较**，而 `expected` 就是真值）。

**这正是问题所在**：难题集用的校验器**就是评分器**，所以它的 gap 必然是 0，
**无法用来估计「检测能力」**。

**能给出非零 gap 的，只有人为削弱校验器的 A3 实验**（`ill_posed` 配 `base` 弱校验器，gap = 0.667）。

⇒ **诚实结论**：**主实验与难题集上「检测能力」的上限是未知的**，因为我们从未在那两组任务上跑过弱校验器。

### 3.2 有一句全局声明吗？

**原来没有，现在有。** 在 [`CLAIM-EVIDENCE-MATRIX.md`](CLAIM-EVIDENCE-MATRIX.md) 的「**零、口径声明**」一节（共 6 条）：

> **`correct` / `success_rate` = 答案与 `expected`（真值）比较的结果，不循环。**
> **`undetected_error_rate` = 评分器判错时 checker 是否反对，因两者同函数而恒为 0，不构成检测能力证据。**

> ⚠️ **如实更正**：这段在写下的当时（2026-10-24）**其实并没有真的加入那个文件** ——
> `CLAIM-EVIDENCE-MATRIX.md` 里原本没有这一节，是 2026-10-25 才补上的。
> 「声称做了但没做」比「没做」更糟，所以这里留一条记录。
> 现在那一节已扩成 6 条，还包括：两个分母不同的「未检出」口径、「零错误 ≠ 零漏检」、
> `error_rate` 的可加分解、以及「对端不可达必须阻断（F5）」。

### 3.3 真值口径下 G3 vs G0 的端到端对比

GLM 猜「0.50 vs 0.40 级别」。核实结果：

| 方法 | 难题集 hard-20 成功率（真值口径）|
|---|---|
| `G0_single` | **0.4000** |
| `G1_independent` | **0.4000** |
| `G3_ohcobid_full` | **0.4000** |

**三者完全相同，没有 0.50 vs 0.40 的落差。** 所以「更正后叙事落差有多大」的答案是：
**在真值口径下，难题集上 G3 与单 Agent 的成功率持平，没有落差可讲。**

（主实验 30 题上是 0.9333 vs 1.0000，差 2 道题，已写在 `docs/ATTRIBUTION-SPLIT.md`。）

---

## 四、已做的改动清单

| 文件 | 改动 |
|---|---|
| `README.md` | 难题集段：首句不再拿 0.0000 当卖点；「与异构无关」改为「未测」 |
| `README.md` | 「异质认知」一节加边界声明 |
| `docs/CORRECTION-UNDETECTED-RATE.md` | 新增第八节：`success` 为何不循环、`undetected` 为何循环 |
| `docs/CLAIM-EVIDENCE-MATRIX.md` | 新增全局口径声明 |
| `docs/HETEROGENEITY.md` | 已有（承认单模型、无异构实验）|

## 五、这次审查暴露的方法论问题

GLM 抓到的核心是同一件事：**我们把「没测」写成了「无关」，把「定义」写成了「发现」。**

这两类错误的共同点是：**读起来像结论，实际上是同义反复**。
以后写任何数字前，先问一句：**「这个数是算出来的，还是定义出来的？」**
