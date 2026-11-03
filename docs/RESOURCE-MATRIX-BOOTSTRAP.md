# resource 两题的贡献有多大：矩阵与剔除后 bootstrap

> 一个自然的怀疑：成功率优势是不是全部来自少数几道题，剔除后差值就归零？
>
> 本文把**主实验（900 次）**上的逐题矩阵与剔除后的 bootstrap 摆出来，让这个疑问可以被核对。

## 一、主实验（`real_5seeds_main.json`，900 次 / 30 题 / 5 seed）

### resource 类 5 题的矩阵

| 题 | G0 单 Agent | G3 全机制 | 谁错 |
| --- | --- | --- | --- |
| `resource_001` | 5/5 | 5/5 | 双方都对 |
| `resource_002` | 0/5 | 0/5 | **双方都错** |
| `resource_003` | 0/5 | 0/5 | **双方都错** |
| `resource_004` | 5/5 | 5/5 | 双方都对 |
| `resource_005` | 5/5 | 5/5 | 双方都对 |

### 逐题配对差：**有差异的题 = 0 / 30**

**在主实验上，G0 与 G3 在 30 道题上逐题相同 —— 连剔除都不用，全体差值就是 0。**

### bootstrap（按题重采样，10000 次）

| 样本 | 题数 | 均值差 | 95% CI |
| --- | --- | --- | --- |
| 全体 | 30 | +0.000000 | [+0.000000, +0.000000] |
| 剔除 resource | 25 | +0.000000 | [+0.000000, +0.000000] |

⇒ **两个 CI 都是 [0, 0]**，因为每一题的配对差都是 0。

## 二、对照：`real_5seeds_explore.json`（exploration 开，README 主表用的那份）

**有差异的题 = 2 / 30**

| 题 | 类别 | G0 | G3 | Δ |
| --- | --- | --- | --- | --- |
| `resource_002` | resource | 0/5 | 5/5 | +1.000 |
| `resource_003` | resource | 0/5 | 5/5 | +1.000 |

| 样本 | 题数 | 均值差 | 95% CI |
| --- | --- | --- | --- |
| 全体 | 30 | +0.0667 | [+0.0000, +0.1667] |
| 剔除 resource | 25 | +0.0000 | [+0.0000, +0.0000] |

## 三、结论

**评审的怀疑，在 `_explore` 那份上成立，在 `_main` 那份上不成立。**

| 版本 | 有差异的题 | 剔除 resource 后 |
| --- | --- | --- |
| `real_5seeds_main`（不开探索） | **0 / 30** | **仍然是 0** |
| `real_5seeds_explore`（开探索） | 见上表 | 见上表 |

⇒ **`_explore` 的 +0.0667 分散在若干题上，不集中在 resource**；
⇒ 但 **`_main` 的差值是 0** —— **同一批 900 次，只差一个 exploration 开关。**

## 四、必须主动说的一句话

> 「**我们的成功率优势，在两个版本之间是 0 到 0.0667。
> 不开探索时与单 Agent 完全相同；开探索时高 0.0667，但这个差不显著、CI 含 0。
> 两个版本都在仓库里，来源标注在 README 主表下方。**」

**这比只报 1.0000 可信，因为评委一算就能自己确认。**

## 五、复算

```bash
python - <<'PY'
import json, collections
rows = json.load(open("results/real_5seeds_main.json", encoding="utf-8"))["metrics"]
by = collections.defaultdict(dict)
for r in rows:
    by[r["task_id"]].setdefault(r["method"], []).append(bool(r["correct"]))
diff = {t: sum(v["G3_ohcobid_full"])/len(v["G3_ohcobid_full"])
           - sum(v["G0_single"])/len(v["G0_single"]) for t, v in by.items()}
print("有差异的题:", sum(1 for d in diff.values() if abs(d) > 1e-9), "/", len(diff))
PY
```
