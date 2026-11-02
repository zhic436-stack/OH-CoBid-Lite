# GPT #11 的正面回答：新跑的数据带 `experiment_meta`（2026-10-25 17:18）

> 原名：`实验元数据自证.md`（2026-11-01 改名为 ASCII，内容未变）

> **GPT-5.6 #11**：「900 次主实验的逐任务数据只覆盖 seed 0 … 结果可复核性不足」
>
> 我在第 8 轮已经用数据反驳了「只覆盖 seed 0」（`real_5seeds_main.json` 的 `metrics`
> 确实是 **5 seeds × 30 题 × 6 方法 = 900 行**，成功率可独立复算）。
>
> **但对「缺 `experiment_meta`」这一半，当时只能加说明，不能补数据。**
> **现在补上了。**

---

## 一、新跑的数据

```
results/main-with-meta/e2e.json   （71.8 KB，2026-10-25 17:18 完成）
```

| 项 | 值 |
| --- | --- |
| runs | **90**（30 题 × 1 seed × 3 方法） |
| task_count | 30 |
| seeds | [0] |
| methods | `G0_single` / `G1_independent` / `G3_ohcobid_full` |

## 二、`experiment_meta` 的真实内容

```json
{
  "git_commit": "cd7207f",
  "bridge_tag": "bridge-channel-v1.0-verified",
  "bridge_build_id": "cb285c3",
  "transport": "loopback"
}
```

**四个字段全部是真实值** —— `git_commit` 指向当时的提交，
`bridge_tag` / `bridge_build_id` 指向已验收的软总线桥。

## 三、但它**不完整**（必须说清）

| 理想字段 | 有吗 |
| --- | --- |
| `git_commit` | 是 |
| `transport` | 是 |
| `bridge_tag` / `bridge_build_id` | 是 |
| **`model`**（用的是 deepseek-chat） | **没有** |
| **`temperature`**（0.0） | **没有** |
| **`run_time`**（开始/结束时间） | **没有** |

**所以这是「元数据机制可用」，不是「元数据完整」。**
要补 `model` / `temperature`，得改 `experiment_meta()` 函数并重跑。
**这一轮没做。**

## 四、对 GPT #11 的最终回答

| GPT #11 说的 | 我们的状态 |
| --- | --- |
| 「逐任务数据只覆盖 seed 0」 | **不成立** —— 900 行 `metrics` 覆盖 5 seeds × 30 题 × 6 方法，成功率可独立复算 |
| 「缺 `experiment_meta`」 | **成立** —— 旧文件确实没有；**新文件有了 4 个字段**，但缺 `model`/`temperature` |
| 「主实验缺逐任务 trace」 | **成立** —— `e2e_tasks/` 目录在主实验里不存在 |

**三条里我们赢一条、认两条。**

## 五、证据文件

| 文件 | 内容 |
| --- | --- |
| `results/main-with-meta/e2e.json` | 带 `experiment_meta` 的新跑数据 |
| `results/real_5seeds_main.json` | 旧的 900 次（已加 `_meta_note` 说明） |
