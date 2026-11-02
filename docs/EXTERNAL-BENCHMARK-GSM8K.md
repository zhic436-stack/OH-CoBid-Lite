# 外部基准：GSM8K 前 20 题（评审 07）

> **这是本项目第一份「不是自己造」的评测证据。**
> 题目来自 GSM8K（OpenAI 公开数据集），答案来自数据集的 `#### N` 字段，
> 按原顺序取前 20 题、**未筛选**，判分为 `numeric_exact`。

---

## 一、数据集

| 项 | 值 |
| --- | --- |
| 文件 | `datasets/gsm8k-20.json` |
| 来源 | GSM8K test（`openai/grade-school-math`） |
| 题数 | 20（共 1319 题里取前 20） |
| sha256 | `421137b7edfe41e4283b2841c8c4d6775e34ac38393ba0fb63bca4cc0c74186c` |
| 判分 | `numeric_exact`（取最终数字精确比较） |
| 下载方式 | `curl -C -` 断点续传 5 次累积到 732 KB（直连/镜像/CDN 均失败） |

## 二、结果（真模型 deepseek-chat，seed=1，20 题）

| 方法 | 成功率 | tokens | 调用 |
| --- | --- | --- | --- |
| `G0_single` | **0.7000**（14/20） | 126.8 | 1 |
| **`G1_independent`（投票）** | **0.8000**（16/20） | 384.9 | 3 |
| `G3_ohcobid_full` | **0.7500**（15/20） | **126.8** | **1** |

## 三、三条结论

### 1. GSM8K 确实比我们自建的任务集难

自建 30 题上 G0/G3 都是 **0.9333**；GSM8K 上前 20 题只有 **0.70 / 0.75**。

⇒ **评审的怀疑「30 题上的 100% 不能推导普遍可靠」部分成立** ——
两套任务集的难度分布不同：自建任务集偏基础，外部基准（GSM8K 前 20 题）上同样的系统是 3/4 正确率。

### 2. G3 比单 Agent 多对 1 题，但投票（G1）更准

- `G3` 0.7500 vs `G0` 0.7000 ⇒ **+1 题**
- **`G1` 0.8000 vs `G3` 0.7500 ⇒ 投票多对 1 题**

⇒ **与异构实验的发现一致**：在这个场景里，**三个模型投票确实比「选一个」更准**。
⇒ 这与 [`HETERO-DEFENSE-AMMO.md`](process/prep/HETERO-DEFENSE-AMMO.md) 是同一个故事的两种数据。

### 3. G3 的 5 个错答**全部被 `lock_disputed`**

| 题 | G3 答 | decision |
| --- | --- | --- |
| `gsm8k_08` | 140 | **lock_disputed** |
| `gsm8k_11` | 294 | **lock_disputed** |
| `gsm8k_12` | 594 | **lock_disputed** |
| `gsm8k_14` | 24 | **lock_disputed** |
| `gsm8k_19` | 84 | **lock_disputed** |

⇒ **在外部基准上，「错不上路」依然成立** —— 5 个错答没有一个进入执行。

> **但这个「全被拦下」是恒等式，不是检测能力**：本项目的 checker 与评分器
> 调用**同一个** `run_validator`、同一份 `task.expected`。所以「评分器判错 ⇒ checker 反对」
> 是结构保证。它说明的是「**错误不会静默通过**」，不是「检出了多少」。
> 真正的检测能力只有 A3 实验能给出（人为削弱校验器，`gap = 0.667`）。
> 见 `docs/CORRECTION-UNDETECTED-RATE.md`。

## 四、必须说清的边界（GLM 提的四条我全接受）

1. **必须跑真实模型** 本表是真模型（deepseek-chat），不是 mock；
2. **能说什么**：任务与答案均来自 GSM8K 公开集、判分为数值精确匹配、非本项目自建；
3. **不能说什么**：「在外部基准上验证了机制优势」—— n=20、单 seed，只到方向性强度；
   「G3 在外部基准上最准」—— **投票比它准**；
4. **限定范围**：这是「外部基准（**数学类**）」，不是无上限定的「外部基准」——
   我们的 6 类任务集只覆盖了 **1 类**的外部对照。

## 五、一条我没想到的发现

**GSM8K 上 G1（投票）是唯一比 G3 更准的方法，而且它贵 3 倍**（384.9 vs 126.8 tokens）。

⇒ 这给 [`HETERO-DEFENSE-AMMO.md`](process/prep/HETERO-DEFENSE-AMMO.md) 的 break-even 补了一个**独立数据点**：
**「更准」和「更省」在外部基准上同样不可兼得。**

## 六、复算

```bash
# 数据集（需先有 gsm8k_raw.jsonl，见 tools/build_external_benchmark.py）
python tools/build_external_benchmark.py --verify     # 校验 sha256

# 实验
PYTHONPATH=src python -m ohcobid.experiments --real --env-file .env \
  --tasks datasets/gsm8k-20.json --seeds 1 --no-debate --no-ablation \
  --output-dir results/gsm8k-s1
```
