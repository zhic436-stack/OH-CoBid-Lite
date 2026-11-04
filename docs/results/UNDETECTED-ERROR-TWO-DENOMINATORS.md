# 未检出错误的两个分母

## 一、问题：字段名与实现的分母不一致

`metrics.summarize` 里原本只有：

```python
"undetected_error_rate": mean(1.0 if item.error_detected is False else 0.0 for item in items)
```

**分母是「全部运行数」。** 而字段名（以及 Grading / 自查类论文的惯例）说的是
「**错误中**未被检出的比例」——**分母应该是错误数**。

| 字段 | 分母 | 含义 |
| --- | --- | --- |
| `undetected_error_rate` | 全部运行数 | 未检出错误占**全部运行**的比例 |
| `undetected_error_ratio`（新） | **错误数** | **错误中**未检出的比例 |

**在错误率低的时候两者差别很大。** 100 次运行、5 次错、其中 1 次没检出：

- `rate` = 1/100 = **0.01**
- `ratio` = 1/5 = **0.20**

**差 20 倍。**

## 二、这不是文字游戏 —— 它把结论从「6.7%」变成「100%」

用 `results/phase2A_baseline_v1/phase2A_baseline_v1.json`（**180 次运行**）重算：

| 方法 | success | error_rate | `undetected_error_rate`（旧） | **`undetected_error_ratio`（新）** | 分子/分母 |
| --- | --- | --- | --- | --- | --- |
| G0_single | 0.9333 | 0.0667 | 0.0667 | **1.0000** | 2/2 |
| G1_independent | 0.9333 | 0.0667 | 0.0667 | **1.0000** | 2/2 |
| G2_debate | 0.9667 | 0.033333 | 0.033333 | **1.0000** | 1/1 |
| **G3_ohcobid_full** | 0.9333 | 0.0667 | 0.0000 | **0.0000** | 0/2 |
| G3_ohcobid_no_calibration | 0.9333 | 0.0667 | 0.0000 | **0.0000** | 0/2 |
| **G3_ohcobid_no_cross_check** | 0.9333 | 0.0667 | 0.0667 | **1.0000** | 2/2 |

### 这张表真正说了什么

**旧的 `0.0667` 会被读成「6.7% 的错误没检出」，实际是「100% 的错误没检出」。**

- **G0 / G1 / G2：一次都没检出**（各自出错 100% 漏过）
- **G3：全部检出**（2 个错抓 2 个）
- **G3 去掉 cross-check：退回全漏**（2 个错漏 2 个）

**消融对照因此变得非常干净**：`cross_check` 是检出能力的唯一来源 ——
去掉它，未检出率从 `0/2` 立刻退到 `2/2`。
**去掉 calibration 不影响检出**（仍是 `0/2`），说明校准管的是另一件事。

## 三、为什么没有改旧字段

`results/phase2A_baseline_v1/summary.json` 的 `undetected_error_rate`
被 `tests/test_vdr_isolation.py` 的 **L3 护栏**钉住（那是「G3 基线未变」的论证之一）。

**改它会破坏冻结产物的一致性**，所以：

- **旧字段的值一个都没动**
- **新增** `undetected_error_ratio` / `error_count` / `undetected_error_count`
- 四个新字段是**纯增量**，L3 护栏继续通过

## 四、没有错误时返回 `None`，不是 `0.0`

```python
"undetected_error_ratio": (len(undetected) / len(errors) if errors else None)
```

**「0 个错误里有 0 个未检出」不是一个比例。** 报成 `0.0` 会让人误以为「检出力完美」。

**这与 `docs/results/CORRECTION-UNDETECTED-RATE.md` 里那条撤回口径一致**：
`0.0000` 在某些上下文里是**恒等式**（检测器与评分器同函数），不是「发现」。

## 五、测试

`tests/test_undetected_ratio.py`（4 个用例）：

| 用例 | 钉住什么 |
| --- | --- |
| 错 2 次全没检出 | `ratio == 1.0`，而旧 `rate == 2/10` |
| 错 2 次全检出 | `ratio == 0.0` |
| 没有错误 | `ratio is None`（不是 0.0），旧 `rate == 0.0` |
| 错 4 次漏 1 次 | `ratio == 0.25` |

## 六、证据

| 文件 | 内容 |
| --- | --- |
| `src/ohcobid/evaluation/metrics.py` | 新增三个字段 + 长注释说明分母差异 |
| `results/phase2A_baseline_v1/phase2A_baseline_v1.json` | 180 行原始 metrics（本表由它重算） |
| `tests/test_undetected_ratio.py` | 4 个用例 |
| `docs/results/CORRECTION-UNDETECTED-RATE.md` | 已有的 `0.0000` 撤回口径 |

---

## 七、补记（18:41）：顺手把 `error_rate` 拆开了

### `error_rate` 原来的两个毛病

```python
"error_rate": mean(0.0 if item.correct else 1.0 for item in items)
```

**① 它是 `1 - task_success_rate` 的恒等式** —— 不提供任何独立信息。
列两个指标，其实只有一个是新的。

**② 它把两件不同的事混成一件**：

| 失败类型 | 含义 | 是不是模型能力问题 |
| --- | --- | --- |
| `F3_execution` | 跑是跑了，执行失败（LLM 报错 / validator 崩） | 不是 |
| `F5_unreachable` | **根本没跑成**（对端不可达） | 不是 |
| `F1/F2/F4` | 跑成了，但**答案错** | 是 |

**都算进 `error_rate` 的后果**：一次网络故障会推高「模型错误率」。

### 拆成两个可加的项

```python
"answer_error_rate": len(answer_errors) / count,        # 跑成了但答错
"execution_failure_rate": len(exec_failures) / count,   # 根本没跑成
"answer_error_count": ..., "execution_failure_count": ...,
```

**`answer_error_rate + execution_failure_rate == error_rate`**（恒成立，有测试钉住）。

### 一个例子

10 次运行：**5 对 / 3 答错 / 2 执行失败**

| 指标 | 值 |
| --- | --- |
| `task_success_rate` | 0.5 |
| `error_rate`（旧） | 0.5 ← **看起来模型一半都错** |
| `answer_error_rate`（新） | **0.3** ← 真实答错率 |
| `execution_failure_rate`（新） | **0.2** ← 环境健康度 |

**旧的 0.5 会让人把「2 次没跑成」算成模型能力问题。**

### 向后兼容已验证

用 `phase2A_baseline_v1` 的 180 行重算：**所有方法的 `execution_failure_rate` 都是 0.0000**
（因为那些实验里 F3/F5 从未触发），所以：

```
answer_error_rate == error_rate    （每个方法都对）
```

**已发表数字一个都没变。** 新增字段是纯增量。

### 测试

`tests/test_undetected_ratio.py` 新增 3 个用例：

| 用例 | 钉住什么 |
| --- | --- |
| 5 对 / 3 错 / 2 执行失败 | `error_rate=0.5` 但 `answer_error_rate=0.3`、`execution_failure_rate=0.2` |
| 三种分布 | 可加性恒成立 |
| 无执行失败 | 向后兼容（`answer_error_rate == error_rate`） |

---

## 八、补记（18:45）：同样的分母问题，在**最显眼的指标**上也有

### `task_success_rate` 的分母是「全部运行」

```python
"task_success_rate": sum(1 for item in items if item.correct) / count
```

**`count` 包含执行失败的运行。** 后果：

> 一次网络故障让 5 次跑不成，成功率从 0.93 掉到 0.80 ——
> **看起来像方法变差了，其实只是环境没起来。**

**这与上一节 `error_rate` 的问题是同一个**：把「基础设施」和「方法能力」混在一个数里。

### 补一组「只算跑成了的」口径

| 新字段 | 分母 | 回答什么问题 |
| --- | --- | --- |
| `executed_runs` | — | 真的跑成了几次 |
| `task_success_rate_executed` | **executed_runs** | **在跑成了的那些里，方法有多准** |
| `mean_llm_calls_executed` | executed_runs | 有效样本的平均调用数 |
| `mean_total_tokens_executed` | executed_runs | **有效样本的平均 token** |
| `mean_duration_ms_executed` | executed_runs | 有效样本的平均耗时 |

### token 那个尤其容易错

失败样本通常 `total_tokens = 0`。如果全量均值把 0 也算进去：

| 10 次运行 | 全量均值 | executed 均值 |
| --- | --- | --- |
| 8 次各 100 token + 2 次 0 token | **80** | **100** |

**「平均 80 token」会让方法看起来更便宜，但那是失败样本没花 token 造成的假象。**
用 `mean_total_tokens_executed` 才是「真跑一次要多少」。

### 向后兼容已验证

用 `phase2A_baseline_v1` 的 180 行重算：

```
方法                        runs  exec    succ  succ_exec      tok  tok_exec
G0_single                     30    30  0.9333     0.9333    127.0     127.0
G1_independent                30    30  0.9333     0.9333    536.3     536.3
G2_debate                     30    30  0.9667     0.9667   1410.1    1410.1
G3_ohcobid_full               30    30  0.9333     0.9333    126.6     126.6
G3_ohcobid_no_calibration     30    30  0.9333     0.9333    127.0     127.0
G3_ohcobid_no_cross_check     30    30  0.9333     0.9333    126.9     126.9
```

**`runs == executed_runs`，所有新字段与旧字段完全相等** —— 因为这些实验里没有执行失败。
**已发表数字一个都没变。**

### 测试

`tests/test_undetected_ratio.py` 新增 3 个用例：

| 用例 | 钉住什么 |
| --- | --- |
| 5 对 / 3 错 / 2 执行失败 | `succ=0.5` 但 `succ_executed=5/8`；`tok=80` 但 `tok_executed=100` |
| 全部跑成 | 两套口径完全相等（向后兼容） |
| **全部执行失败** | 返回 `None`，**不除零崩溃** |

---

## 九、**最重要的一条边界**：`ratio` 不是「检测能力」

### 先看 900 次主实验（150 runs/方法）的数据

| 方法 | runs | 答案错 | `undetected_error_rate`（旧） | **`undetected_error_ratio`（新）** | 分子/分母 |
| --- | --- | --- | --- | --- | --- |
| G0_single | 150 | 0.0667 | 0.0667 | **1.0000** | 10/10 |
| G1_independent | 150 | 0.0667 | 0.0667 | **1.0000** | 10/10 |
| G2_debate | 150 | 0.0133 | 0.0133 | **1.0000** | 2/2 |
| **G3_ohcobid_full** | 150 | 0.0667 | 0.0000 | **0.0000** | 0/10 |
| G3_no_calibration | 150 | 0.0667 | 0.0000 | **0.0000** | 0/10 |
| **G3_no_cross_check** | 150 | 0.0667 | 0.0667 | **1.0000** | 10/10 |

### 数字很好看，但**不能这么读**

`G0 = 1.0` 看起来像「单 Agent 的检测能力是 0」，`G3 = 0.0` 像「检测能力满格」。

**这个读法是错的。** 原因在 README「机制归因」那节的 里已经写过：

> 「未被发现的错误率」在本项目里是**恒等式**（checker 与评分器同函数），
> 「13.33% → 0%」**不能归因给交叉检查的检测能力**。

**同样的警告适用于新指标** —— 它之所以在 G0 恒为 1.0、在 G3 恒为 0.0，
**是因为 G0/G1/G2 根本没有 cross-check 环节**（没人给错误打标记），
**不是因为「它们的 Agent 更笨」**。

### 所以它真正测的是

**「错误答案在进入执行之前，有没有一个环节会把它标记出来」** —— 这是**流程结构**，不是**判断能力**。

| 读法 | 对不对 |
| --- | --- |
| 「G0 的 10 个错误全部没有被任何环节拦截」 | 对 |
| 「G0 的检测能力是 0」 | 不对（它压根没有检测环节） |
| 「G3 的检测能力强于 G0」 | 不能这么说（同源函数，测不出来） |
| 「G3 有 cross-check 环节，G0 没有，所以 G3 的错误会被标记」 | 对 |

### README 里怎么写的

核心表那一行用的是 **「错误答案进入执行前**被标记**」**，不是「漏检率」，并且紧跟一条 说明
「**被标记 ≠ 检测能力**」。

**这个措辞是刻意的** —— 它把能说的说满，把不能说的留白。
