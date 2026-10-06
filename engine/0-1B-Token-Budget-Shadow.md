# 0-1B · Token Budget Policy（第一阶段：SHADOW / 影子预算）

**状态**：已交付并通过 17 项离线验收测试（2026-09-24）。
**性质**：**只计算，不拦截。** 任何情况下都不会中止、不会砍上下文、不参与裁决。

## 一、边界

- **未改动** `token_account.py` / `test_token_account.py`（0-1A 已冻结），也未改动
  `run_store.py` / `vdc_resumable.py` / `vdc_lite.py` / `worker_runtime.py` /
  `review_gate.py` / `gateway.py`。
- 本步**不做**：Context Pack、截断 messages、调整组队、按成本换模型、改 prompt、真拦截。
- 新增：`token_budget.py`、`test_token_budget.py`（17 项）、`budget_policy.json`。

## 二、三层语义（不同层防的是不同的病）

| 层 | 防什么 | scope |
|---|---|---|
| **reply** | 一次模型响应无限膨胀（模型突然长篇废话 / Worker 一步吐大量无用内容） | 每次调用一条 |
| **task** | 一个 Agent 做完一个任务最多能花多少（防卡住后反复重试） | 每个 (run, task) 一条 |
| **run** | 整个「AI 公司」为一个用户目标消耗多少（防十几个 AI 为小问题开董事会） | 每个 run 一条 |

## 三、为什么不内置阈值（红线）

> **没有足够数据前不拍脑袋定阈值。**

因此 `token_budget.py` 里**没有任何魔数**：`soft_limit` / `hard_limit` 只能来自人写的
`budget_policy.json`；文件里没有就是 `unknown`。随仓库提供的默认策略文件**故意留空**，并在
`_note` 里写明「禁止拍脑袋填写」。`budget_policy.json` 的 `soft`/`hard` 各留 `null` 不是占位符，
是**当前唯一的正确答案**。

**一处与发令稿的偏离，需要你确认**：你给的示例里写了 `would_warn = false`。实现里，当限额为
`unknown` 时我输出的是 **`would_warn=unknown` / `would_abort=unknown`**，而不是 `false` ——
因为 `false` 意味着「查过了，没问题」，而实际是「根本没有可比的线」。只有在策略文件里真的写了限额、
并且用量低于它时，才会输出 `false`。

另：策略文件就算写 `mode="enforce"`，也会被**降级为 shadow 并留痕**（`mode_requested` + warning），
因为第一阶段本来就没有实现真拦截。

## 四、新增：work_progress（花的钱有没有换来事）

只统计 token 会得出「花了 10k」，但答案不了「这 10k 有没有换来事」。所以本步同时统计**进展事件**：

- **进展**（会改变世界）：`write_file` / `run_command` / `submit@@`（且 ok=True）
- **侦察**（不算进展）：`list_dir` / `read_file`（且 ok=True）—— 你点名的「read read read 再 read」

干跑指标（**描述性，不设阈值**）：最长「连续无进展」调用数、该段烧掉的 token、全程用在无进展调用上的 token。

**P1-C 真实数据**：

    calls=8  progress_events=3  recon_events=5  failed_events=0  evidence_passed=1
    max_calls_without_progress    5
    tokens_in_longest_dry_streak  4,966
    tokens_spent_without_progress 4,966

即：**前 5 次调用全是侦察（list_dir×2 + read_file×3），0 生产，烧掉 4,966 token —— 占该 task 总量
12,605 的 39.4%。** 这正是你说的「只花 5k 却一直 read / read / 解释 / 再 read」的真实样本。

`tokens_per_*` 单位成本在 0-1A 的 `useful_token_efficiency` 里已经给出，本层只把它和预算进度并排看。

## 五、真实影子报告（节选）

    [task]  3 个 scope
      T1/T1
        calls 8   used_tokens 12,605 (in 12,288 / out 317)
        soft_limit_candidate unknown   [none]
        hard_limit_candidate unknown
        would_warn=unknown  would_abort=unknown  enforced=False  action=observe
      20260924-004529-6b4dee03/...
        calls 6   used_tokens 10,936 (in 9,308 / out 1,628)
      review-T1/review-T1
        calls 1   used_tokens  5,369 (in 5,324 / out 45)

    [reply] 15 个 scope：max=5,684  p50=1,029  min=802
      最大三条：Planner 5,684 / Reviewer 5,369 / Worker 第 8 步 2,684

结论：**这条影子报告已经能回答「哪一层、哪个 scope 最值得优先优化」**，但它**不构成任何硬阈值**——
一个样本足够找到瓶颈，不足以制定红线。

## 六、验收判据（10 条，全部 PASS）

| # | 判据 | 结果 |
|---|---|---|
| 1 | 三层预算都在：reply / task / run | PASS |
| 2 | enforcement 恒为 shadow，**任何情况下都不中止** | PASS（用量远超 hard 也仍是 `action=observe`） |
| 3 | 限额未知时 `would_warn`/`would_abort` 必须是 unknown 而非 false | PASS |
| 4 | 不内置魔数：限额只能来自策略文件 | PASS（源码+默认策略文件双查） |
| 5 | 策略写 enforce 要降级并留痕 | PASS |
| 6 | 进展统计的权威来源是 observation 事件 | PASS（含回归测试） |
| 7 | progress / recon 分类正确：read 类不算进展 | PASS |
| 8 | 干跑指标数值正确 | PASS |
| 9 | 基线只做分布，**不自动生成阈值**；样本不足显式说明 | PASS（`samples_sufficient` 门限 20） |
| 10 | 坏输入不抛异常；0 次模型调用、无出网能力 | PASS |

## 七、实现中修掉的两个真缺陷（都是先踩到才发现的）

1. **动作事件没有 `ok` 字段**：`summary` 里最初按动作事件统计，结果是
   `progress=0 / recon=0 / failed=8` —— 每次动作都被误判成失败。权威结果其实在
   **`observation`** 事件的 `payload.action` + `payload.result.ok`。已改并加回归测试。
2. **`load_policy` 的形状不一致**：策略文件不存在时提前返回，`limits` 是空字典，
   与「文件存在但留空」产出两种报告结构。已统一为三层齐全。

## 八、下一步（不额外花钱）

    0-1B SHADOW（本步）
        ↓
    正常开发自然积累真实 accounting（不跑付费 baseline）
        ↓
    0-2 pack_version + P0 memo 兼容
        ↓
    1-1 Context Manager
        ↓
    相同真实任务做一次 A/B（这是唯一值得付的对比）
        ↓
    依据数据启用 ENFORCE
