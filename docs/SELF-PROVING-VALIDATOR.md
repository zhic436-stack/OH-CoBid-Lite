# 不依赖标准答案的在线校验器（评审 Gemini 第 7 条）

> **Gemini 的原话**：「真实运行时系统不可能预先知道任务的 `task.expected`（标准答案）。
> 依赖 `task.expected` 的在线 checker 在真实开放场景下无法工作。」

**这条批评是对的，而且它比「恒等式」那条更致命** —— 恒等式只影响一个指标的可信度，
这条影响的是**机制在真实场景下能不能跑**。

本文是解法与实测。

---

## 一、做法

新增 `src/ohcobid/validation/self_proving.py`：对每一类任务，
**只用任务自带的约束信息**（`metadata`）重新推导答案是否成立，**全程不读 `task.expected`**。

| 类别 | 自证依据 | 判定方式 |
|---|---|---|
| `math` | `metadata.operands` + `operator` | **重新算一遍**（不是查表）|
| `constraint` | `metadata.equations`（系数 + rhs）| **代入验算**每条方程 |
| `resource` | `metadata.capacity` + `items` | **DP 重算最优价值**，再比数字 |
| `extraction` | `metadata.source_text` | **检查答案里的每个值都出现在原文** |
| `planning` | `metadata.dependencies` | **检查顺序满足全部依赖** |
| `conflict` | `metadata.rules` | ⚠️ **只能查结构**（2 个合法编号）|

## 二、为什么 `resource` 用 DP 而不是查 `metadata.best_selection`

`metadata` 里确实有 `best_selection`，但**用它就等于另一种查表** ——
`best_selection` 是人算好写进题目的，和 `expected` 是同一类东西。

**DP 重算才是真自证**：最优值是从 `items` + `capacity` **推**出来的，
换一个容量或换一组物品，它照样能算。这才是开放场景里能用的东西。

## 三、怎么证明它真的没读 `expected`

`tests/test_self_proving.py::test_source_never_reads_expected` 用 **AST** 扫源码：

- 出现 `obj["expected"]`（下标）、`obj.get("expected")`（实参）、`obj.expected`（属性）
  ⇒ **任一命中即失败**；
- **不看 docstring / 注释 / 字符串字面量**（第一版用行匹配，被文档里「不读 `task.expected`」
  这句话误判，改成 AST 才对）。

## 四、实测结果

**20 项测试全过**，分三类：

| 测什么 | 结果 |
|---|---|
| **正确答案被放行**（6 类 × 全部 30 题）| ✅ 无一条误杀 |
| **错误答案被拒绝**（每类人工构造）| ✅ math 改数、constraint 改值/删变量、resource 超容量/无物品、extraction 编造值、planning 颠倒依赖/漏任务 —— **全部被拒** |
| **鲁棒性** | ✅ 乱码不崩、```json 围栏能解析、未知类别返回 `unprovable` 而不是静默通过 |

## 五、它解决了什么、没解决什么

### 解决

- ✅ **在线校验不再依赖标准答案** —— 这是 Gemini 第 7 条的架构问题；
- ✅ **可以在开放场景跑** —— 只要题目自带约束（数学式、依赖图、容量表），就能验；
- ✅ **`conflict` 的边界写死在返回值和文档里** —— 不假装能判断语义冲突。

### 没解决

- ❌ **`conflict` 类仍然只能查结构** —— 判断「哪两条规则真的冲突」需要语义理解；
- ❌ **主实验的 900 次仍然跑的是旧 validator** —— 换校验器要重跑，成本高；
  本文证明的是「**存在一种不依赖标准答案的在线校验方式**」，不是「主实验已经换了」；
- ⚠️ **`math` 的重算结果与 `expected` 相同** —— 但过程不同：一个查表，一个计算。
  差别在于**开放场景下前者没有表**。这一点不能含糊。

## 六、这对答辩意味着什么

如果评委问「**你的在线校验器是不是偷看了标准答案？**」：

> 「主实验那一版是（我们已在 `CORRECTION-UNDETECTED-RATE.md` 里承认），
> 但**我们也写了不偷看的那一版**：`self_proving.py`，对 5 类任务**只用题目自带约束重新推导**，
> 并且用 AST 测试钉住它源码里没有出现 `expected`。
> **主实验还没换成它 —— 换要重跑 900 次。**」

**这是我能给的最诚实也最有力的答案**：不是辩解，是**已经做出替代品**。

## 七、复算

```bash
python -m pytest tests/test_self_proving.py -v
```
