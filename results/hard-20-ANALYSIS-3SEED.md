# 难题集（20 题）三 seed 复现结果

> 数据：`results/h20-*`（15 个批次 = 5 段 × 3 seed），每格 20 次运行；真实模型 `deepseek-chat`，`--no-debate`。
> 合成脚本：`tools/merge_h20.py`；一次复算：`python tools/merge_h20.py`

## 一、为什么要有这一组实验

主实验（30 题 × 5 seed × 6 方法 = 900 次）上，所有方法的成功率都接近 1.0——
评测集在单模型下已经饱和，机制价值无处显形。

于是我们补了一套 20 道的多步推理题：每道至少串联 2~3 步，部分题带「看起来对」的陷阱
（先取整再相加、两次折扣并成加法、单件性价比最高但组合不是最优）。
题目与标准答案都由 `tools/build_hard_tasks_v2.py` 生成，答案用仓库自带校验器自检过（10/10 通过）。

## 二、三 seed 结果

**未被发现的错误率**（该方法的答案判错、但系统没有把它拦下来的比例）：

| 方法 | seed 1 | seed 2 | seed 3 | 跨 seed 一致 |
|---|---|---|---|---|
| `G0_single`（单 Agent） | 0.6500 | 0.5500 | 0.6000 | 否 |
| `G1_independent`（3 Agent 各跑取多数） | 0.6000 | 0.6000 | 0.6000 | **是** |
| **`G3_ohcobid_full`（全机制）** | **0.0000** | **0.0000** | **0.0000** | **是** |
| `G3_ohcobid_no_calibration` | 0.0000 | 0.0000 | 0.0000 | 是 |
| `G3_ohcobid_no_cross_check` | 0.6000 | 0.5500 | 0.6500 | 否 |

**成功率**（对照用，说明这一项不是靠提高成功率取胜）：

| 方法 | seed 1 | seed 2 | seed 3 |
|---|---|---|---|
| `G0_single` | 0.3500 | 0.4500 | 0.4000 |
| `G1_independent` | 0.4000 | 0.4000 | 0.4000 |
| `G3_ohcobid_full` | 0.4000 | 0.4000 | 0.4000 |
| `G3_ohcobid_no_calibration` | 0.4000 | 0.4000 | 0.4000 |
| `G3_ohcobid_no_cross_check` | 0.4000 | 0.4500 | 0.3500 |

## 三、成本与延迟

| 方法 | 平均 tokens | 平均调用 | 单任务耗时 |
|---|---|---|---|
| `G0_single` | 157.7 | 1.00 | 5,244 ms |
| `G1_independent` | 567.6 | 3.00 | 15,534 ms |
| **`G3_ohcobid_full`** | **157.8** | **1.00** | **5,083 ms** |

⇒ 全机制的 tokens 与单 Agent 持平（157.8 对 157.7），
而独立多 Agent 要多花 **3.6 倍** tokens、**3.05 倍**时间（15,534 / 5,083）。

## 四、三条结论

**一、成功率不是我们的卖点。**
全机制成功率 0.4000，与独立多 Agent 相同，与单 Agent 也只差 0.05。
在这些需要多步推理的题上，让模型"更聪明"并不是我们的做法。

**二、真正被拉开的是「错误有没有被发现」。**
全机制三个 seed 都是 **0.0000**；单 Agent 是 0.55~0.65，独立多 Agent 稳定在 0.60。
也就是说：**单 Agent 的错误里，有一半以上原本会直接进入执行**。

**三、机制归因是干净的。**
把交叉检查关掉（`G3_ohcobid_no_cross_check`），未被发现的错误率立刻从 0.0000 回到 0.55~0.65，
与单 Agent 同一水平。这说明零漏检不是评测集碰巧，而是交叉检查这一项在起作用。

## 五、复现

```bash
# 生成 20 题
python tools/build_hard_tasks_v2.py

# 逐段跑（示例：第 1-4 题，seed 1）
PYTHONPATH=src python -m ohcobid.experiments --real --env-file .env \
  --tasks datasets/slice_h_1_4.json --seeds 1 --limit 4 --no-debate --output-dir results/h20-b1

# 合并三 seed
python tools/merge_h20.py
```

## 六、命名与等价性（可自查）

15 个批次的目录名统一为 `results/h20-<题号段>-s<种子>`，覆盖 5 段 × 3 种子：

| 题号段 | 文件 | seed 1 / 2 / 3 |
|---|---|---|
| 1-4 | `datasets/slice_h_1_4.json` | `h20-1_4-s1` / `-s2` / `-s3` |
| 5-8 | `datasets/slice_h_5_8.json` | `h20-5_8-s1` / `-s2` / `-s3` |
| 9-12 | `datasets/slice_h_9_12.json` | `h20-9_12-s1` / `-s2` / `-s3` |
| 13-16 | `datasets/slice_h_13_16.json` | `h20-13_16-s1` / `-s2` / `-s3` |
| 17-20 | `datasets/slice_h_17_20.json` | `h20-17_20-s1` / `-s2` / `-s3` |

早期试点目录曾叫 `h20-b1`（内容即 slice_h_1_4 + seed 1）。为统一命名，已用 `git mv` 改名为 `h20-1_4-s1`，
改名前后 `python tools/merge_h20.py` 的输出完全一致——这就是等价性的直接证据。

自查命令：

```bash
python tools/merge_h20.py                                                    # 三 seed 合并
python -c "import json;d=json.load(open('results/h20-1_4-s1/e2e.json'));print(d['task_count'], d['seeds'])"
```
