# 逐题矩阵与剔除后重算：我们的优势到底是多少

> 外部审查（GLM 5.3 第二轮）要求两件事：
> ① `resource` 类的 **per-task × seed 矩阵**（判断"2 道题"是否成立）
> ② **剔除这 2 题后重算 bootstrap**（判断显著性还剩多少）
> 两个要求都合理，本文全部给出。**结论比之前更不利，但也更准确。**

## 一、`resource` 类的逐题 × 逐种子矩阵

| 任务 | seed 0 | seed 1 | seed 2 | seed 3 | seed 4 |
|---|---|---|---|---|---|
| `resource_001` | G0✓ / G3✓ | G0✓ / G3✓ | G0✓ / G3✓ | G0✓ / G3✓ | G0✓ / G3✓ |
| **`resource_002`** | **G0✗ / G3✓** | **G0✗ / G3✓** | **G0✗ / G3✓** | **G0✗ / G3✓** | **G0✗ / G3✓** |
| **`resource_003`** | **G0✗ / G3✓** | **G0✗ / G3✓** | **G0✗ / G3✓** | **G0✗ / G3✓** | **G0✗ / G3✓** |
| `resource_004` | G0✓ / G3✓ | G0✓ / G3✓ | G0✓ / G3✓ | G0✓ / G3✓ | G0✓ / G3✓ |
| `resource_005` | G0✓ / G3✓ | G0✓ / G3✓ | G0✓ / G3✓ | G0✓ / G3✓ | G0✓ / G3✓ |

**回答审查的第一个问题：不是散点。**
`resource_002` 与 `resource_003` **在全部 5 个 seed 上都输**，其余 3 题在全部 5 个 seed 上都对。
所以「2 道题」这个说法**成立**——不是「4 题 × 2~3 个 seed」的散点。

## 二、剔除这 2 题后重算 bootstrap

用仓库自己的 `compare_to_baseline`（配对 bootstrap，Bonferroni α'=0.0167，N=30 task 级观测）：

| 范围 | 指标 | 差值 | 95% CI | 显著？ |
|---|---|---|---|---|
| **全量 900 条** | `correct` | **+0.0667** | [0.0000, 0.2000] | ❌ 不显著 |
| **剔除 `resource`（750 条）** | `correct` | **+0.0000** | **[0.0000, 0.0000]** | ❌ 不显著（**精确为 0**）|
| **全量 900 条** | `total_tokens` | **+40.83** | [1.82, 99.04] | ✅ 显著 |
| **剔除 `resource`（750 条）** | `total_tokens` | **+16.74** | **[−0.11, 48.61]** | ❌ **不显著** |

### 两个必须自己先说的结论

**结论 1：全部成功率优势 = 那 2 道题。**
剔除后差值**精确为 0**（不是"接近 0"，是所有 750 条配对完全相同）。
⇒ 换句话说：**在其余 25 道题上，G3 与单 Agent 一次都没分过胜负。**

**结论 2：连成本优势也依赖这 2 道题。**
`total_tokens` 全量时显著（+40.8），剔除后 CI 含 0（[−0.11, +48.6]）。
⇒ 我们之前说「G3 比单 Agent 贵 31%」这个显著结论，**也是那 2 道题撑起来的**。

## 三、对审查提到的过度推论的修正

### 3.1 「五类全 1.0 → 任务集无法区分方法」是过度推论

**审查说得对。** 准确表述应该是：

> 成功率维度上，**30 题里有 25 题所有方法都封顶**，区分力**全部集中在 `resource` 类的 2 题**；
> 以题为单位 **n = 2**，因此只能主张「**在本任务集内 G3 多对了这 2 题**」，
> **不能推广到类级，也不能推广为通用优势**。

不是「任务集无法区分方法」，而是「**区分力只来自 2 题**」。

### 3.2 `extraction` 类的 G1 0.96 是噪声，不是机制

0.96 = 25 次里输 1 次 —— 这个量级就是随机波动。
之前写「G1 在 extraction 掉到 0.96」是**给噪声安了机制**，撤回。

## 四、对审查第二个问题（阈值敏感性）的补充

### 4.1 236 条 severity 是**过滤前**还是**过滤后**

**是过滤前。** 来源是各实验 `verdict.json` 里 `record.objections[].severity`：
`objection_expressiveness.py:210` 把**每一次提出的异议**的 severity 原样写进记录，
**不经过 `BLOCKING_THRESHOLD` 过滤**。

⇒ 所以「236 条中 100% 被 τ=0.6 阻断」这个统计**不是被自己的过滤器筛过的幸存者样本**。
（这是审查问到的最关键的一个前提，我确认了。）

### 4.2 更准确的表述（按审查建议）

> severity 只取 **0.8 / 0.9 / 1.0** 三个值，**阈值只在 (0.8, 0.9] 区间内可辨识**；
> τ=0.6 恒阻断一切，**等价于阈值不存在**。
> 根因：severity 是**规则赋的三值标签，不是连续量测** —— 分级机制**从设计上就没有动态范围**。

### 4.3 审查问「τ=0.9 放行的那 33.9% 后来去哪了」

**我们没有跟踪。** 放行的 80 条异议在实验里没有被后续观察（没有"事后证明放行是对的/错的"的记录）。
⇒ **这个问题现在答不上来**，如实记在这里。

## 五、现在对外应该怎么说（更新版）

| 想说的 | 能说吗 |
|---|---|
| 「G3 成功率 1.0000，比单 Agent 高 0.0667」 | ✅ 能，但**必须同句说：这 0.0667 全部来自 2 道题** |
| 「剔除那 2 题后 G3 与 G0 并列」 | ✅ **必须主动说** |
| 「G3 比单 Agent 贵 31%，显著」 | ⚠️ 能说，但**必须补：剔除那 2 题后这个显著性也消失** |
| 「机制在多数任务类型上带来收益」 | ❌ **不能说** |
| 「任务集无法区分方法」 | ❌ 不能说（过度推论），应说「区分力只来自 2 题」 |

## 六、复算

```bash
python - <<'PY'
import json, sys
sys.path.insert(0, "src")
from ohcobid.evaluation.statistics import compare_to_baseline, TaskMetrics

ms = json.load(open("results/real_5seeds_explore.json", encoding="utf-8"))["metrics"]
allm = [TaskMetrics(**{k:v for k,v in x.items() if k in TaskMetrics.__dataclass_fields__}) for x in ms]
nonres = [m for m in allm if not str(m.task_id).startswith("resource_")]
for name, pool in (("全量", allm), ("剔除 resource", nonres)):
    for metric in ("correct", "total_tokens"):
        r = compare_to_baseline(pool, treatment="G3_ohcobid_full", baselines=["G0_single"],
                                metric=metric, alpha=0.05, n_boot=3000, seed=0, correction=3)[0]
        print(name, metric, f"{r.mean_diff:+.4f}", f"[{r.ci_low:+.4f},{r.ci_high:+.4f}]", r.significant)
PY
```
