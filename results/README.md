# 实验结果索引

本目录共 **37 个 JSON**。外人不该需要逐个打开才知道哪个数字可用，
所以这份索引明确标注：哪几份是**最终结论**、哪几份是**它们的前置对照**、
哪几份只是过程产物。

> 所有结果都由 `PYTHONPATH=src python -m ohcobid.experiments --real ...` 产生。
> **文件名即 `--name` 参数**；同一名字的过程 trace 在 `logs/<name>.log`（可读）
> 与 `logs/<name>.jsonl`（结构化，每行一次运行）。

---

## 一、最终结论（对外引用这几份）

统一配置：**`--explore-cold-start`**（修复冷启动死锁后）、Debate 1 轮（轮数曲线除外）、
DeepSeek 官方 `deepseek-chat`、`temperature = 0.0`、`reset_profiles=False`（冻结档案）。

| 文件 | runs | seeds | 方法 | 用途 |
|---|---|---|---|---|
| **`real_5seeds_explore.json`** | 900 | 0–4 | 6 | **主实验**：G0 / G1 / G2 / G3 + 2 个消融 |
| `real_rounds2_explore.json` | 540 | 0–2 | 6 | Debate 轮数曲线 · **2 轮** |
| `real_rounds3_explore.json` | 540 | 0–2 | 6 | Debate 轮数曲线 · **3 轮** |
| `real_hetero_explore.json` | 360 | 0–1 | 6 | 异质模型对照（`chat`×2 + `reasoner`） |
| `real_homog_explore.json` | 360 | 0–1 | 6 | 同质模型对照 |
| `real_llmbid_deepseek.json` | 90 | 0 | 3 | LLM-Bid 口径的真实成本 |

**各实验的 G3 Agent 选中分布**（死锁修复是否生效，看这一列最直接）：

| 文件 | G3 选中分布 | 说明 |
|---|---|---|
| `real_5seeds_explore` | `{A: 109, B: 40, C: 1}` | 三个 Agent 都参与 |
| `real_rounds2_explore` | `{A: 65, B: 24, C: 1}` | 同上 |
| `real_rounds3_explore` | `{A: 65, B: 24, C: 1}` | 同上 |
| `real_hetero_explore` | `{A: 43, B: 16, C: 1}` | 含 `reasoner` |
| `real_homog_explore` | `{A: 43, B: 16, C: 1}` | 与异质**同分布** → 分配只由 bid 决定 |
| `real_llmbid_deepseek` | **`{B: 27, C: 3}`** | LLM-Bid 下 A **一次没中**——自评撞上界后格局完全颠倒 |

**主实验的关键数字**（详见 [`../README.md`](../README.md) 第七节）：

```
G3_full          成功率 1.000   undetected 0.000   4.00 消息   170.0 tokens
G0_single        成功率 0.933                       0.00 消息   129.1 tokens
G2_debate(1轮)   成功率 1.000                       3.00 消息  1413.4 tokens
G3 选中分布      {agent_A: 109, agent_B: 40, agent_C: 1}
```

> ⚠️ **`robustness_drop*.json` 不在这张表里**：它们是 **mock 模型**跑出来的
> （`input_tokens=5 / output_tokens=1`，且 `G2 calls=9` 说明用的是 **2 轮** Debate 的旧配置），
> 只能用来验证"链路劣化可被观测"，**不能作为性能或质量结论**。见第三节。

## 二、修复前的对照 —— **死锁的直接证据**

**这些数字不要作为结论引用**：它们记录的是"机制被自己的门槛锁死"（或刻意关掉探索）
这一状态，存在的意义正是作为修复前后的证据。详见
[`../docs/protocol.md`](../docs/protocol.md) 第十节。

> ⚠️ **两类要分清**：`real_hetero` / `real_5seeds_main` 等是**开着探索但被门槛挡住**
> （真正的死锁）；`real_no_exploration` 是**刻意关闭**探索配额的对照
> （`--no-exploration`）。**成因不同、表现一致**，放一起看才完整。

| 文件 | runs | G3 成功率 | G3 选中分布 | 说明 |
|---|---|---|---|---|
| `real_5seeds_main.json` | 900 | 0.933 | **`{agent_A: 150}`** | 修复前主实验：**150/150 次全选 A** |
| `real_rounds2.json` | 540 | 0.933 | `{A: 86, C: 4}` | 修复前轮数曲线 · 2 轮 |
| `real_rounds3.json` | 540 | 0.933 | `{A: 90}` | 修复前轮数曲线 · 3 轮 |
| **`real_hetero.json`** | 360 | 0.933 | **`{agent_A: 60}`** | **最干净的证据**：最强模型（reasoner）一次没上场 |
| `real_no_exploration.json` | 540 | 0.933 | `{A: 90}` | 关掉探索配额的对照 |
| `real_deepseek_r1.json` | 540 | — | — | 早期 1 轮对照（3 seeds） |
| `real_deepseek_full.json` | 540 | — | — | 早期 2 轮对照（3 seeds） |

**一并看这两行，就是完整的修复论证**：

| 实验 | G3 成功率 | 选中分布 |
|---|---|---|
| `real_hetero`（修复前） | 0.933 | `{agent_A: 60}` |
| `real_hetero_explore`（修复后） | **1.000** | `{A: 43, B: 16, C: 1}` |

## 三、过程与冒烟产物（不建议引用）

规模小、用于验证链路可跑通：

| 文件 | runs | 说明 |
|---|---|---|
| `real_smoke.json` | 18 | 真实 LLM 首次跑通（6 任务 × 3 方法） |
| `real_mid.json` | 90 | 30 任务单 seed |
| `real_agnes_smoke.json` / `real_agnes_mid.json` | 18 / 36 | agnes-ai 平台（30–50 s/次，已弃用） |
| `real_hetero_gpt.json` | 18 | GPT 中转站异质冒烟 |
| `real_glm_30x3.json` | 270 | 智谱三档模型的异质对照 |
| `e2e_smoke.json` / `e2e_warmup.json` / `e2e_warmup2.json` | 150 | 管线端到端验证（mock） |
| `e2e_g2.json` / `e2e_opt.json` | 180 | G2 与通信优化版本验证（mock） |
| `debate_r2.json` | 120 | Debate 2 轮早期版本 |
| `multiseed_r2.json` | 360 | 多 seed 早期版本 |
| `mock_expl_on.json` / `mock_expl_on2.json` | 180 | 探索配额 **mock** 对照（开） |
| `mock_expl_off.json` / `mock_expl_off2.json` | 180 | 探索配额 **mock** 对照（关） |
| `real_llmbid_30.json` | 90 | ⚠️ **一次失败的 LLM-Bid 尝试**：成功率全 `0.000`、tokens 全 `0.0`（调用发生了却没拿到用量）。**成功的同口径实验是 `real_llmbid_deepseek.json`**，引用请用后者 |

**网络劣化实验（mock，仅用于验证劣化可观测）**：

| 文件 | runs | 丢包率 | G3 成功率 | G3 的 `broadcast_drops` |
|---|---|---|---|---|
| `robustness_drop00.json` | 240 | 0% | 0.600 | 0.00 |
| `robustness_drop10.json` | 240 | 10% | 0.600 | 0.00 |
| `robustness_drop30.json` | 240 | 30% | 0.600 | **1.50** |
| `robustness_drop50.json` | 240 | 50% | 0.600 | **4.00** |

它证明的是**机制的观测能力**，而不是性能：

- 丢包率升高时 `broadcast_drops` 从 0 单调升到 4.00 —— 说明**广播丢失没有静默**，
  这正是当初把 `_wire_put` 的返回值设计成 `bool | None` 的目的；
- G3 的成功率在 0→50% 丢包下**恒定 0.600**，说明协议对链路劣化不敏感。

> 但**绝对数值不可引用**：这组用的是 mock 模型（tokens 仅 28.6）与 2 轮 Debate 旧配置，
> 与第一节的最终结论不是同一套设置。

| 文件 | runs | 说明 |
|---|---|---|
| `robustness.json` | — | 鲁棒性汇总（小文件，非 RunReport） |
| `power_multiseed_r2.json` | — | 功效分析产物（小文件，非 RunReport） |

## 四、这些文件怎么读

每个都是 `RunReport.to_dict()` 的结果：

| 字段 | 含义 |
|---|---|
| `runs` / `seeds` / `task_count` / `methods` | 实验规模与覆盖 |
| `summary` | 按方法聚合的指标（成功率、undetected、消息数、字节数、tokens…） |
| `metrics` | **逐条**运行记录（含每条选中的 Agent、决策、异议数） |
| `calibration` | 实验结束时的校准档案快照（`history_size` / `success_rate` / `mean_bid`） |
| `network` | 本次的网络条件（延迟 / 丢包），用于鲁棒性实验的可追溯性 |

- `summary` 各指标的定义见 [`../docs/experiment_spec.md`](../docs/experiment_spec.md) 第三节。
- 想要**过程**而非结果，看同名 `logs/<name>.log` 与 `.jsonl`。
- **实验被中断时** `results/<name>.json` 不会落盘（它是整轮结束时才写的），
  但 `logs/<name>.jsonl` 是逐条追加的 —— 可以救回来：

  ```bash
  PYTHONPATH=src python -m ohcobid.experiments.recover logs/<name>.jsonl --name restored
  ```

  这条路径实际用过（本项目经历过一次断网中断），所以有 9 项单元测试守着它。
