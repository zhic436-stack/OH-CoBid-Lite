# 更正：『未被发现的错误率 = 0』是恒等式，不是实验发现

> 本文更正一处表述：之前写「未被发现的错误率 = 0」当成实验发现，
> 它其实是恒等式 —— checker 与评分器同源，必然如此。
> 涉及文件：`README.md` 首屏与难题集段、`docs/results/ATTRIBUTION.md`、`docs/architecture/WHY-THIS-WORKS.md`、`docs/evidence/CLAIM-EVIDENCE-MATRIX.md`。

## 一、问题是什么

代码事实（可逐行核对）：

```
src/ohcobid/baselines/cobid.py:236-241   交叉检查的 checker 调用
    validate = partial(run_validator, task.validator, expected=task.expected, metadata=task.metadata)

src/ohcobid/evaluation/metrics.py:108    评分器 judge() 调用
    return run_validator(task.validator, answer_text, task.expected, task.metadata)

src/ohcobid/evaluation/metrics.py:156    漏检的定义
    error_detected = None if outcome.ok else objections > 0
```

**checker 和 scorer 调的是同一个 `run_validator`，同一份 `task.expected`。**

⇒ 于是：模型答错 → 评分器判错 → checker（同一函数）必然给出 OBJECTION → `error_detected = True`。
**只要开着 cross-check，`undetected_error_rate` 恒等于 0；关掉 cross-check 就等于关掉判分，自然回到基线。**

**这个 0.0000 不是「机制把错误拦住了」，是「检测器与评分器是同一个函数」的必然结果。**

### 我们之前错在哪

- 把它当成「机制产生的收益」写进了首屏、归因文档、创新点案例；
- 关掉 cross-check 得到 0.60 这个"对照"，其实是"把检测器一起关了"——不是消融，是自证。

## 二、这条主张应该怎么表述

**能主张的**：交叉检查在环时，系统不会让「评分器判错」的结论进入 `lock`——
这是**流程保证**（有错就 `lock_disputed`），是有价值的工程性质，但它**不是检测能力**。

**不能主张的**：我们的机制让「未被发现的错误率」从 0.60 降到 0.00。
因为在这套实现里**根本不存在"评分器判错但 checker 没发现"的情形**。

**正确的指标名**：「**评分器在环检出率**」——它衡量的是一致性，不是能力。

## 三、真正有信息量的实验（仓库里已有）

`results/validator_strength_v1/verdict.json`（A3 实验，预注册判据，2×2 设计）做的正是「**在环校验器严格弱于评分器**」：

| 单元 | validator 通过率 | 真值正确率 | validator_gap | 结果 |
| --- | --- | --- | --- | --- |
| `ill_posed` / `base`（在环用弱校验器） | **1.0** | **0.333** | **0.667** | **2/3 的错误直接进入 `lock`** |
| `ill_posed` / `truth`（在环加真值复校） | **0.333** | — | — | 弱校验器放行的错误被拦住 |

**这才是能支持「检测能力取决于校验器强度」的证据**：
- 检测能力 = 校验器能力，与 Agent 数量、是否异构、是否辩论**无关**；
- 把在环校验器换成"真值复校"后，`validator_pass_rate` 从 1.0 掉到 0.333——掉下来的那部分就是原先被放行的错误。

## 四、对已有文档的更正要求（已执行）

| 文件 | 原表述 | 更正后 |
| --- | --- | --- |
| `README.md` 首屏 | 「漏检率 0.60 → 0.00」作为机制收益 | 改为「有错即 `lock_disputed` 的流程保证」+ 明确指向本文 |
| `docs/results/ATTRIBUTION.md` | 「被拉开的是错误有没有被发现」 | 加一节「这条是恒等式」，并把 A3 提到主位 |
| `docs/architecture/WHY-THIS-WORKS.md` | 用案例说明"机制抓住错误" | 保留案例（流程成立），补一句：检测能力来自校验器，不是来自多 Agent |
| `docs/evidence/CLAIM-EVIDENCE-MATRIX.md` | 主张 2 写"漏检率 0.60→0.00" | 改为「评分器在环检出率」+ 指向 A3 |

## 五、这件事本身的教训

我们在文档里反复强调「每条断言都挂证据」，但这一处**证据链是循环的**：
用评分器去验证检查器，再用检查器的结果去证明机制有效。

**正确的做法**：验证器（在环，可以弱）与评分器（离线，要求严）必须**是两个不同的东西**，
二者的差距（`validator_gap`）才是可测量的量——这正是 A3 的设计。

## 六、复现本文结论

```bash
# 看两个函数是不是同一个（代码事实）
grep -n "run_validator" src/ohcobid/baselines/cobid.py src/ohcobid/evaluation/metrics.py

# 看 A3 的 2×2 结果
cat results/validator_strength_v1/verdict.json | head -40
```
