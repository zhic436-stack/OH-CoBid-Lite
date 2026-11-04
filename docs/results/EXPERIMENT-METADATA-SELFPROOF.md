# 实验元数据

`results/main-with-meta/e2e.json` 里的每份运行都带一段 `experiment_meta`，
用来回答「这个结果是什么条件下跑出来的」。

## 一、`experiment_meta` 的真实内容

```json
{
  "git_commit": "cd7207f",
  "bridge_tag": "bridge-channel-v1.0-verified",
  "bridge_build_id": "cb285c3",
  "transport": "loopback"
}
```

四个字段都是真实值：`git_commit` 指向当时的提交，
`bridge_tag` / `bridge_build_id` 指向已验收的软总线桥。

## 二、它不完整

| 理想字段 | 有吗 |
|---|---|
| `git_commit` | 是 |
| `transport` | 是 |
| `bridge_tag` / `bridge_build_id` | 是 |
| `model`（用的是 `deepseek-chat`）| 没有 |
| `temperature`（0.0）| 没有 |
| `run_time`（开始 / 结束时间）| 没有 |

**这是「元数据机制可用」，不是「元数据完整」。**
要补 `model` / `temperature`，得改 `experiment_meta()` 并重跑。

## 三、逐任务数据的覆盖范围

| 文件 | runs | seeds | 方法 |
|---|---:|---|---|
| `results/main-with-meta/e2e.json` | 90 | [0] | `G0_single` / `G1_independent` / `G3_ohcobid_full` |
| `results/real_5seeds_main.json` | 900 | [0,1,2,3,4] | 6 种 |

`real_5seeds_main.json` 的 `metrics` 是 **5 seeds × 30 题 × 6 方法 = 900 行**，
成功率可独立复算。

## 四、还缺什么

| 项 | 状态 |
|---|---|
| 逐任务数据覆盖多 seed | 有（900 行 `metrics`）|
| `experiment_meta` 存在 | 有（4 个字段）|
| `experiment_meta` 含 `model` / `temperature` | 没有 |
| 主实验的逐任务 trace（`e2e_tasks/`）| 没有 |

## 五、证据文件

| 文件 | 内容 |
|---|---|
| `results/main-with-meta/e2e.json` | 带 `experiment_meta` 的新跑数据（71.8 KB）|
| `results/real_5seeds_main.json` | 900 次主实验（已加 `_meta_note` 说明）|
