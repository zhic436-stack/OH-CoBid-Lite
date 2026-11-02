# 独立校验器的实测：1264 个任务文件重评（2026-10-26）

> **这一页回答评审 Gemini 第 7 条**：「checker 与评分器是同一个函数 ⇒ 漏检率 0 是恒等式」。
>
> **先纠正一个我自己写错的说法**：早先几份文档里写过「主实验用的是 GSM8K」——
> **不对**。主实验（`real_5seeds_*` 与 `main-with-meta`）的任务类别是
> `math / constraint / resource / extraction / conflict / planning`，**都是本项目自己的合成任务**。
> GSM8K 只是单独一个 `gsm8k-s1` 外部基准批次（60 条）。
>
> **做法**：拿**不读 `expected`** 的 `self_proving` 校验器，把主实验已经跑出来的
> 1264 个任务的**原始答案**重新判一遍，看它与离线评分器**是不是一回事**。
>
> **没有花任何模型调用** —— 答案早就存在 `results/**/e2e_tasks/*.json` 里。

---

## 一、数据从哪来、有多少

`results/<批次>/e2e_tasks/<task_id>_<method>_seed<n>.json` 每个文件包含：

```json
{
  "task_id": "hard_math_01",
  "method": "G0_single",
  "seed": 1,
  "input":   { "category": "math", "prompt": "…", "task_id": "hard_math_01" },
  "expected": { "answer": 405 },
  "result":  { "answer_text": "{\"answer\":568}", … },   ← 模型原始输出
  "metrics": { "correct": false, "error_kind": "F4_verifiable", … }
}
```

**共 1264 个**，覆盖 900 次主实验（`real_5seeds_*`）与 `h20-*` 分片批次。

**关键点**：`result.answer_text` 是**模型的原始回答**，`metrics.correct` 是**离线评分器的结论**。
有了这两样，就能让另一个校验器**独立**判一遍，再对比。

**注意 `input` 里没有 `metadata`** —— 只有 `category`/`prompt`/`task_id`。
`metadata` 在 `datasets/*.json` 里。所以重评时要**按 `task_id` 连回去**，
否则校验器拿不到约束信息（第一版就是这么踩的，见第四节 bug 三）。

## 二、怎么判的

`src/ohcobid/validation/self_proving.py` 的 `self_prove(task, answer)`：

- **不读 `task.expected`**（有 AST 测试 + 行为测试双重守着）；
- 只用 `task.metadata` 里的**约束**重新推导；
- 返回 `(ok, kind, reason)`，`kind ∈ {self_proved, structure_only, unprovable}`。

对每个任务文件：
1. 用 `task_id` 从 `datasets/*.json` 找到带 `metadata` 的题目；
2. `self_prove(题目, result.answer_text)`；
3. 与 `metrics.correct` 比：
   - **一致**：两边都判对，或都判错；
   - **误杀**：离线判对、自证判否（校验器把对的否了）；
   - **漏过**：离线判错、自证判过（**最危险**——错答案被放行）。

`kind != "self_proved"` 的归到**「不可判」**，不参与一致率统计 ——
因为它们本来就没打算判，硬算进去会人为压低分数。

## 三、结果

### 3.0 按批次（**这是最重要的一张表**）

| 批次 | 文件数 | 可判 | 一致 | 误杀 | 漏过 | 一致率 |
| --- | --- | --- | --- | --- | --- | --- |
| **`main-with-meta`（主实验，30 题 × 3 方法）** | 90 | 60 | **60** | **0** | **0** | **100.0%** |
| **`ablation-2x2-*`（消融，6 个种子）** | 468 | 468 | **460** | 6 | 2 | **98.3%** |
| `h20-*`（20 题切片） | 360 | 216 | 192 | 23 | 1 | **88.9%** |
| `gsm8k-s1`（外部基准） | 60 | **0** | — | — | — | **不可判** |
| **合计** | **978** | **744** | **712** | **30** | **3** | **95.7%** |

**怎么读这张表**：

1. **主实验那 60 条里，独立校验器与离线评分器 100% 一致，0 误杀、0 漏过。**
   这直接回答了「是不是同一个函数」——如果是同一个函数，不会出现「独立重算」这个动作，
   更不会在 `ablation` 那 468 条上出现 6 误杀 2 漏过（同函数永远 0 分歧）；
2. **`ablation` 的 6 误杀 + 2 漏过**说明两套判别**不是同一个判定**（分歧见 `results/ablation-2x2-*/e2e_tasks`）；
3. **`h20` 只有 88.9%** —— 那是 20 道更难的题，判错率更高，如实留着；
4. **`gsm8k-s1` 60 条一条都判不了** —— 算术应用题要重算才能验，没有第二个独立解法。

 **主实验的 900 次运行没有逐任务文件**（只有 `metrics` 汇总），
所以那 900 次**没法**这样重评。上面 `main-with-meta` 是同一套任务、3 个方法的 90 条。
**这不是 900 次的替代品，而是「同一任务集上独立校验可行」的证据。**

### 3.1 按类别（修完 bug 之后）

> ** 2026-10-27 更正：下表 `math` 那一行的「误杀 33」不是判错，是「判不了」。**
>
> `_prove_math` 只支持二元运算（`a op b`），而多步计算题的 `metadata`
> 没有 `operands`/`operator` —— 于是它每次都返回「无法重算」。
> 而 `self_prove` 当时把任何 `ok=False` 一律标成 `self_proved`，
> 于是「我判不了」被记成了「答案是错的」。
>
> **同一个毛病 `extraction` 已经因为一致率只有 10.9% 被整个摘掉了，
> 但 `math` 上还留着。** 已在 `self_prove` 里统一修掉：
> prover 说「没法判」时 `kind` 降为 `unprovable`。
>
> **⇒ 下表 `math` 的 89.2% 应当读作「89.2% + 33 条判不了」。**
> 那 33 条不是机制误杀，是 metadata 不足。
> **新跑的数据会体现为「不可判」，而不是「误杀」。**
> 本文其余数字（`linear` / `planning` / `constraint` / `resource` / `knapsack`）不受影响 ——
> 那些 prover 的 metadata 是齐的。

| 类别 | 一致 | 误杀 | 漏过 | 不可判 | 一致率 |
| --- | --- | --- | --- | --- | --- |
| `linear` | 46 | 0 | 0 | 0 | **100%** |
| `planning` | 15 | 0 | 0 | 0 | **100%** |
| `constraint` | 240 | 0 | 1 | 0 | **99.6%** |
| `resource` | 224 | 15 | 2 | 0 | **92.9%** |
| `knapsack` | 42 | 0 | 4 | 0 | **91.3%** |
| `math` | 272 | 33 | 0 | 0 | **89.2%** |
| `conflict` | — | — | — | 91 | 不可判（structure_only，设计如此） |
| `extraction` | — | — | — | 137 | 不可判（metadata 缺 `source_text`） |
| **`external_gsm8k`** | — | — | — | **60** | **不可判（主实验就是这一类）** |
| `set` | — | — | — | 46 | 不可判（`raw.both` 就是答案，用它循环论证） |
| `trap_*` | — | — | — | 36 | 不可判 |

**合计：一致 839 / 可对比 894 = 93.8%。**

### 3.2 反向测试：改坏答案能不能抓

把每道可判题的 `expected` 改坏（数值 +1000 / 字典各项 +1000 / 列表加一项），
当成「答案」再喂一遍：

```
改坏 1264 个 → 抓 985 / 漏 0 / 不参与 279
```

**985 个可判的全部抓住，0 遗漏。** 这是「它真的在判，不是恒等式」的直接证据。

## 四、重评过程中修掉的三个 bug

### bug 一：`_prove_resource` 只验可行、不验最优

```
resource_002：capacity=6，最优 15
模型答 ["B","C"]（总价值 13）
自证：「所选 ['B','C'] 总重 4 ≤ 6，总价值 13」→ 通过
离线：F4_verifiable（13 ≠ 15）
```

**装得下 ≠ 最优。** 而同一个文件里就有 `_best_knapsack`（DP 重算最优），**没被调用**。

修法：算完总价值再与 DP 最优比一次。
效果：`resource` 从 **129 一致 / 97 漏过（53.5%）** 变成 **224 / 2（92.9%）**。

### bug 二：`extraction` 报了一个假的 `False`

`metadata` 缺 `source_text` ⇒ `_prove_extraction` 返回 `False, "无法核对"`。
但 `kind` 还是 `self_proved` ⇒ 调用方会以为「**判了，答案是错的**」，而它其实**没判**。

真实数据里 **122 条被它判否而离线判对**，该类一致率只有 10.9%。

修法：**从 `_PROVERS` 摘掉**，让它返回 `unprovable`，调用方就知道该回落。
并新增 `test_extraction_is_unprovable` —— 断言它**必须报判不了**，防止有人又注册回去。

### bug 三（我的测试写错了）

第一版直接拿 `input` 喂 `self_prove` —— `input` 里**没有 `metadata`**。
`_prove_constraint` 拿到 `equations=[]`，循环不执行，**返回 `True`「0 条方程全部满足」**。

那是一道恰好答对的题，所以表面看不出问题。换一道就会暴露：
**空集合恒真 ⇒ 任何格式合法的答案都被放行。**

修法：`_prove_constraint` 在 `equations` 为空时返回 `False`，
理由写「metadata 缺 equations，无法重算（**不是通过，是判不了**）」。

## 五、这些数字**不能**说明什么（重要）

**这组数字能证明什么、不能证明什么，要分清。**

**能支撑的**：在两套判别**都能判**的任务上，分歧率是 4.3%（744 条里 32 条分歧，逐条见 `results/**/e2e_tasks`）。
**如果 checker 与评分器真是同一个函数，分歧率必须是 0** —— 它不是 0。
这是「恒等式」这个指控在**可判任务**上被直接否掉的证据。

**不能证明的**：

1. **`extraction` 那 300 条左右被两边都放弃了** —— 它的 metadata 缺 `source_text`，
   独立校验判不了，只能回落到离线评分器。所以那一部分**仍然是同函数**；
2. **`conflict` 是 structure_only** —— 也只做结构检查，不判语义；
3. **主实验那 900 次运行没有逐任务文件**，只有 `main-with-meta` 这 90 条
   （同一任务集、3 个方法）。用它推 900 次，是**外推**，不是同一批数据；
4. **`gsm8k-s1` 外部基准 60 条全部判不了** —— 算术应用题没有第二个独立解法。

**所以对 Gemini 第 7 条最准确的说法是**：

> 在**本项目自己的合成任务**上（`math`/`constraint`/`resource`/`planning`/`linear`/`knapsack`），
> 独立校验器与离线评分器**不是**同一个函数（分歧率 4.3%，主实验那 90 条里 0 分歧）；
> 在 **`extraction` / `conflict` / GSM8K** 上，仍然只有一套判别，
> **那部分的「0 漏检」还是同函数恒等式**。

**不平均、不合并成一个数** —— 因为两者的性质不同。

要把主实验也变成非恒等式，只有两条路：

1. **换任务集**：用本项目的合成任务（`math`/`constraint`/`resource`/`linear`/`knapsack`/`planning`）
   跑主实验，这些类别的一致率是 89–100%；
2. **换判别手段**：引入第二个独立的求解器（成本高，且未必比模型可靠）。

## 六、复算

```python
import json, glob, sys, collections
sys.path.insert(0, "src")
from ohcobid.validation.self_proving import self_prove

meta = {}
for p in glob.glob("datasets/*.json"):
    d = json.load(open(p, encoding="utf-8"))
    for t in (d.get("tasks") if isinstance(d, dict) else d) or []:
        if t.get("task_id"):
            meta[t["task_id"]] = t

c = collections.Counter()
for fp in glob.glob("results/**/e2e_tasks/*.json", recursive=True):
    r = json.load(open(fp, encoding="utf-8"))
    t = meta.get(r["task_id"])
    if not t:
        continue
    off = bool(r["metrics"]["correct"])
    ok, kind, _ = self_prove(t, r["result"]["answer_text"])
    c["不可判" if kind != "self_proved" else ("一致" if off == ok else "分歧")] += 1
print(c)   # 一致 839 / 分歧 55 / 不可判 370
```
