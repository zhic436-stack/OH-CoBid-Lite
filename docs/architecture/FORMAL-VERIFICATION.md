# 异议闭环的形式化验证（TLA+ / TLC）

> 对应第四轮评审 GPT 第 8 条：
>
> > 状态机代码、单元测试和形式化证明不是同一回事。…至少选一个具有代表性的协商流程（原话）
> > 进行形式化建模，例如使用 TLA+、PlusCal 或 CSP。
>
> （以上是评审原话。）
>
> 本文是那件事的结果：**一个可复现的 TLA+ 模型 + TLC 穷尽检查 + 四条性质**。

---

> ## 先说清这个模型**有多大**（2026-10-29 补）

> 评审第 5 条：「TLA+ 只建模了 6 状态 VDR，不含节点、消息、故障；1,713 个状态是玩具规模。
> 搞过形式化的评委看到『穷尽 1,713 状态』第一反应是『这么点？』，反而扣印象分。」

**说得对，而且我们原来把这两个数说混了。**

| 数字 | 值 | 是什么 |
| --- | --- | --- |
| 状态**生成**次数 | 1,713 | TLC 展开过程中一共生成了多少状态 |
| **可达状态**（去重后） | **440** | 真正不同的状态数 |
| 覆盖的性质 | **4 条** | 有在途异议就锁不上 / 许可不重复 / 归档不可复活 / 预算耗尽必收敛 |

**⇒ 准确说法是「穷尽 440 个可达状态」，不是「1,713 个状态」** ——
1,713 是生成次数，含重复。两个数混着说，会让人以为可达空间有 1,713 那么大。

### 模型**不**覆盖什么（这才是真正的边界）

`docs/formal/ohcobid_vdr.tla` 共 **201 行**，只建模**一条异议的状态生命周期**：

- **不建模节点**（没有多台设备、没有身份）
- **不建模消息传输**（没有发送、接收、丢包、乱序）
- **不建模证据内容**（严重度、证据链是抽象符号）
- **不建模多任务并发**（一次只有一条异议在走）

**⇒ 它就是一个小模型。小模型 + 穷尽 = 对一个**窄**性质是**完整**的检查，
不是「对系统做了形式化验证」。**

### 但它是真的在检查，不是走过场

**TLC 抓到了建模时的两个真错误**：

1. 把「预算轮」写成了可以让**已归档的异议复活** —— 违反性质「归档不可复活」；
2. 没给推进动作**公平性**，于是活性根本不成立（TLC 报不出反例，但性质为假）。

**⇒ 「如果模型第一版就通过，那它大概什么也没验。」**

### 复现

```bash
cd docs/formal
java -XX:+UseParallelGC -cp tla2tools.jar tlc2.TLC -config ohcobid_vdr.cfg ohcobid_vdr.tla
# -> 1,713 states generated, 440 distinct states found
# -> Model checking completed. No error has been found.
```

`tla2tools.jar`（2.27 MB）在 `docs/formal/` 里，**不需要下载就能跑** —— 2026-10-29 实测。

## 一、为什么需要它（测试做不到的那部分）

仓库里已经有：`src/ohcobid/protocol/vdr.py` 的状态机、它的单元测试、
以及 C 里的第二份实现（`vdr_state.c`，设备上跑通）。

**但这三样加起来仍然不等于「性质成立」。** 原因是：

- **单元测试只覆盖你想到的路径**。没人会去写「在预算轮里把已归档的异议改回 OPEN」这种用例；
- **多份实现只保证行为一致，不保证行为正确**——三份都错的话，它们一致地错；
- **形式化验证回答的是另一个问题**：在**所有可能的迁移序列**里，某条性质是否始终成立。

所以这不是「再写一份文档」，是补一类**不同种类的证据**。

---

## 二、模型做了什么

文件：[`ohcobid_vdr.tla`](../formal/ohcobid_vdr.tla) · 配置：[`ohcobid_vdr.cfg`](../formal/ohcobid_vdr.cfg)

### 抽象与本体的对应

| 模型里 | 本体里 |
| --- | --- |
| `Objections` | 一次协商里的若干条异议（各自独立状态机） |
| `state[o]` | `ObjectionStatus`（6 个状态，与 `vdr.py` 同名） |
| `Blocking` | 权重 `>= BLOCKING_THRESHOLD(0.6)` 的那些 |
| `locked` | 任务被锁定、进入可执行 |
| `rounds` / `MaxRounds` | 已消耗 / 允许的解决轮次（`RESOLUTION_BUDGET = 1`） |

### 迁移表逐条对着代码抄

```
OPEN      → VERIFYING
VERIFYING → VALIDATED | REJECTED
VALIDATED → RESOLVED  | ARCHIVED
REJECTED  → ARCHIVED
RESOLVED  → ARCHIVED
ARCHIVED  → （无出边）
```

与 `vdr.py:95 LEGAL_TRANSITIONS` 一字不差。

### 刻意抽象掉的

不建模证据内容、不建模消息传输、不建模多任务并发。
**这让模型能在 0 秒内穷尽，而不是变成另一个仿真器。**

---

## 三、四条性质：前三条其实都是同一个

### P1（Safety）—— 本项目最核心的那句话

```tla
SafetyNoBlockingInFlightWhenLocked ==
    locked => \A o \in Blocking : state[o] \notin InFlight
```

**「只要锁上了，就没有任何在途的阻塞异议」** ——
也就是「有未解决的有效异议，就锁不上」。

### P2（Mutual Exclusion）

```tla
MutualExclusion == [][locked => UNCHANGED locked]_vars
```

「执行许可只置位一次，不会重复给出」。
本模型里许可只有一个变量，所以这条等价于「锁一旦 TRUE 就不再变」。

### P3（No Resurrection）

```tla
NoResurrection ==
    [][ \A o \in Objections : state[o] = "ARCHIVED" => state'[o] = "ARCHIVED" ]_vars
```

**归档是终态，不能被改回任何其它状态。**

### P4（Termination）

```tla
Termination ==
    (rounds = MaxRounds) ~> (\A o \in Objections : state[o] \in Decided)
```

预算耗尽之后，最终所有异议都**有结论**（`REJECTED` / `RESOLVED` / `ARCHIVED`）。

**注意这里用 `Decided` 而不是 `Terminal`**：
本体里 `REJECTED → ARCHIVED` 只是记账，**不影响任何人能不能执行**。
要求「全部归档」会把「已经定了但还没记账」误报成不收敛。这是我第一版踩的坑之一。

---

## 四、结果

```
TLC2 Version 2.19 of 08 August 2024
Running breadth-first search Model-Checking ...
Model checking completed. No error has been found.
1713 states generated, 440 distinct states found, 0 states left on queue.
The depth of the complete state graph search is 11.
```

**四条性质在穷尽的状态空间里全部成立。**
（配置：3 条异议、2 条阻塞、预算 1 轮 —— 够小到穷尽，又够大到有交错。）

复现：

```bash
cd docs/formal
java -XX:+UseParallelGC -cp tla2tools.jar tlc2.TLC -config ohcobid_vdr.cfg ohcobid_vdr.tla
```

`tla2tools.jar` 需自行下载（约 2.2 MB，已 gitignore）：
`https://github.com/tlaplus/tlaplus/releases/latest/download/tla2tools.jar`

---

## 五、过程中 TLC 抓到我的两个错（这才是这条证据的价值）

**如果模型第一版就通过，那它大概什么也没验。** 实际过程是：

### 错误一：预算轮里允许「复活已归档的异议」

第一版 `SpendRound`：

```tla
/\ \A o \in Objections :
     (state[o] \in InFlight => Legal(state[o], f[o]))
                              \/ (state[o] \in Terminal => f[o] = state[o])
```

**问题**：对「既不在途也不归档」的状态（`REJECTED` / `RESOLVED`），
**两个分支都是假** —— 整个析取式假 —— 于是 `f[o]` **完全不受约束**。

TLC 立刻给出反例：

```
State 4: o1=ARCHIVED, o2=OPEN, o3=OPEN
State 5: <SpendRound>  →  o1=OPEN    ← 归档的被改回 OPEN
```

**改成 `IF/THEN/ELSE`** 之后才正确。

**这正是形式化验证不可替代的地方**：没有哪个人会想到去写
「预算轮里把已归档的异议改回 OPEN」这个测试用例，但模型检查会穷尽它。

### 错误二：只给了一个动作公平性，活性就不可能成立

第一版 `Spec` 只有 `WF_vars(SpendRound)`。
TLC 立刻找到：预算用完时某条异议停在 `VALIDATED`，之后再无 `Advance`。

**没有公平性假设，模型允许「永远不再推进」** —— 那么任何 leads-to 性质都不成立。

改成对**每条异议**的 `Advance` 都给弱公平性：

```tla
Spec == Init /\ [][Next]_vars
             /\ WF_vars(SpendRound)
             /\ \A o \in Objections : WF_vars(Advance(o))
```

**这条公平性本身是一个可讨论的系统假设**：
「协商循环不会永远不给某条异议处理机会」。
真实系统里这由调度保证，但它是一条假设，不是定理 —— **所以它被显式写出来**。

### 还有一个假警报值得记

第一次跑到 `Deadlock reached`，我以为是模型坏了。
实际是**协商成功终止**（全部归档、预算用完、已锁）时确实没有任何动作可执行 ——
TLC 把「合法终止」和「真卡死」都叫 deadlock。

修法不是删掉检查，而是**显式加一个 `Done` 自反动作**，
把两者区分开。**这比关掉 deadlock 检查更诚实。**

---

## 六、这个模型证明什么、不证明什么

### 它能说明什么（**不等于「代码已被验证正确」**）

- 在上述抽象下，**「有在途的阻塞异议就锁不上」在所有可达状态里都成立**；
- **归档不可复活**（在任何迁移序列里）；
- **有界收敛**：预算耗尽后不会永远卡在在途状态（**在公平性假设下**）。

### 不证明

- **不证明代码实现了这个模型**。模型与 `vdr.py` / `vdr_state.c` 的一致性
  靠人对着抄迁移表 —— 这是本做法最大的软肋，**必须承认**；
- **不证明证据判定是对的**。模型里「哪条异议阻塞」是一个常量集合 `Blocking`，
  而真实系统里那是权重算出来的（`effective_weight >= 0.6`）；
- **不覆盖多任务并发与网络分区**。本模型是一次协商、无消息丢失。

**如果要做完整的分布式验证**，需要把传输、时钟、节点失效都建模进去 ——
那是另一个量级的工作，本项目没做。

---

## 七、对答辩意味着什么

如果评委问「**你怎么保证有未解决的异议就一定能拦住？**」

> 我们做了形式化验证。用 TLA+ 把异议状态机建模，用 TLC 穷尽检查了 440 个可达状态、
> 440 个不同状态、深度 11 的完整状态图。四条性质——安全性、互斥、不可复活、
> 有界收敛——全部成立。
>
> 而且过程中 TLC 抓到了我建模时的两个真错误（预算轮允许复活、缺少公平性假设），
> 这恰好说明它不是一个走过场的检查。
>
> 要说明的是：**这证明的是模型的性质，不是代码的性质**。
> 模型与 `vdr.py` 的一致性靠逐条对迁移表，这一点我们在文档里写明了。

**「模型通过检查」** 不能 **等同于「代码被验证正确」** —— 这句要主动说，不说反而会被问出来。
