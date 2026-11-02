# 复现缺口（如实登记）

> 外部评审第 7 条指出三处复现缺口。我逐条核实，**全部属实**。本文登记，并说明各自的影响范围。

## 缺口一：900 次主实验结果没有 `experiment_meta`

**核实结果**：`results/real_5seeds_explore.json` 与 `real_5seeds_main.json` 的顶层键是

```
name / seeds / task_count / methods / runs / summary / calibration / network / metrics
```

**没有 `experiment_meta`**——也就是说这两份结果里**没有记录模型名、temperature、git commit、运行时间、prompt hash**。

而 `results/h20-*`（难题集那批）**有**：

```json
"experiment_meta": {"git_commit": "18588eb", "bridge_tag": "...", "bridge_build_id": "...", "transport": "loopback"}
```

**结论**：这两份 900 次的文件是**较早的代码路径产出的**，与现在的 runner 不一致。
**影响**：主表的 900 次结果**无法从文件本身确定对应的 commit 与模型参数**，只能靠文档记载。
**我们不补造元信息**——补写等于伪造运行记录。

## 缺口二：L4 正式实验中 `tokens ≈ 6`、`duration ≈ 0.06 ms`

**核实结果**：`results/l4-dsoftbus-formal-20261006.json` 里

```
G0_single: mean_total_tokens = 6,  mean_duration_ms = 0.057, mean_llm_calls = 1
G1_independent: mean_total_tokens = 18, mean_duration_ms = 0.107, mean_llm_calls = 3
```

单次调用 6 tokens、0.06 毫秒——**这不可能是真实模型调用**。
这一轮用的是**脚本替身**（decision 由脚本给出），README 里写了「跨设备决策是 mock」，
但在这里必须再强调一次：

> **L4 那一轮的结论只到"传输层在兼容栈上跑通"，不涉及真实模型的决策质量。**

**影响范围**：只有 L4 这个实验；900 次主实验与 hard-20 的 tokens（129~568）是真实模型数据。

## 缺口三：`git_dirty = true`

**核实结果**：`results/l4-dsoftbus-formal-20261006.json` 的 `reproducibility.git_dirty = True`。

意思是：**跑这一轮的时候工作区有未提交改动**，所以文件记录的 `git_commit: e670326` 不能完整代表实际运行的代码。

**我们不改这个字段**（改了就是伪造），只在本文登记：L4 那一轮的代码状态**不完全等于** `e670326`。
配合缺口二（脚本替身），这一轮的证据强度进一步降低——它的结论只到「传输层在兼容栈上能跑通」。

## 我们补了什么、没补什么

| 项 | 处理 |
| --- | --- |
| `h20-*` 批次的元信息 | 已完整（`git_commit` / `bridge_tag` / `transport`） |
| 900 次主实验的元信息 | **不补**（补写即伪造），在本文与 `REPRODUCE.md` 登记缺口 |
| L4 的 mock 性质 | 已在 README、本文、`PERFORMANCE-STABILITY.md` 三处写明 |
| 提示词版本号 | 不存在，只能靠 `git_commit` 定位（见 `REPRODUCE.md` 第六章） |

## 怎么读这两份 900 次文件才对

1. **可以**用它算「不同方法在同一批任务上的相对差异」（方法、任务、seed 都在记录里，可比）；
2. **不可以**声称它对应某个确定的 commit 或某个确定的模型参数——文件本身没说。

## 复算命令

```bash
python - <<'PY'
import json
for fn in ("real_5seeds_explore.json", "real_5seeds_main.json"):
    j = json.load(open(f"results/{fn}", encoding="utf-8"))
    print(fn, "| experiment_meta:", "有" if "experiment_meta" in j else "无（见 docs/process/REPRO-GAPS.md）")
PY
```
