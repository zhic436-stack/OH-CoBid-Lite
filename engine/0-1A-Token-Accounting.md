# 0-1A · Token Accounting（只读计量层）

**状态**：已交付并通过 18 项离线验收测试（2026-09-24）。
**性质**：**只记录、只聚合、只报告**。这一步不做任何优化。

## 一、边界（这一刀明确不做什么）

本步**不**：优化上下文 / 截断 messages / 实现 Context Pack / 调整 Team Builder / 按成本换模型 /
改任何 prompt / 加 token 预算 / 加三道硬闸 / 做 UI / 研究供应商价格。

用户发令的拆分：

   0-1A Token Accounting   ← 本文件（先拿真实数据）
        ↓
   根据真实 run 登记基线
        ↓
   0-1B Token Budget Policy（三道硬闸）—— 预算数字必须来自 0-1A 的实测，不能拍脑袋

**未改动的模块**：`run_store.py`、`vdc_resumable.py`（P0 冻结，改动会改 workflow_fingerprint
导致旧 run 拒绝静默恢复）、`vdc_lite.py`、`worker_runtime.py`、`review_gate.py`、
`gateway.py` 一行未动。计量层是**纯读者**。

## 二、数据来源分级（不允许混用）

| 级别 | 含义 | 字段 |
|---|---|---|
| `fact` | 权威事实：Gateway/API 响应 + P0 调用台账 | input/output tokens、provider cached tokens、request_id、agent_id、role、family、model、step、memo_hit |
| `computed` | 我们自己能精确算 | calls、memo_replays、network_calls、prompt bytes、message count |
| `estimated` | 只能估算，**必须以 estimated_ 开头** | estimated_redundant_input_tokens、estimated_redundancy_ratio、estimated_prefix_stability |

## 三、三个必须分开报的字段（禁止合并成单一「缓存命中率」）

| 字段 | 是什么 | 现状 |
|---|---|---|
| `memo_hit_rate` | 我们自己的：**这次根本没出网**，命中即 0 token。最强 | 可算 |
| `provider_cache_read_rate` | 只有 provider 真返回 `cached_tokens` 才能算；**不返回就是 unknown，不得填 0** | 现有 15 次调用 **0 次**返回 → `unknown` |
| `estimated_prefix_stability` | 我们自己比较 prompt：相邻调用的最长公共前缀消息数 ÷ 本次消息数（按 agent 分层取均值）。描述「我们有没有给供应商创造良好的缓存条件」，**不是**「供应商到底给没给我们缓存」 | 现有台账不存 prompt → `unknown` |

另配一个纪律体检：`prefix_stability_append_only` = 上一次 prompt 是否整体仍是本次的前缀（=1.0 表示「只追加不改写」没被破坏）。

## 四、交付物

| 文件 | 内容 |
|---|---|
| `token_account.py` | 只读计量层：读 P0 journal / worker 事件日志 / 显式 jsonl，聚合 + 报告 + CLI |
| `test_token_account.py` | 18 项离线测试，覆盖下面 10 条预登记判据 |

CLI：

    python token_account.py --run-dir <run目录> --worker-result <result.json> --review-dir <review journal> [--json]

## 五、10 条预登记判据对照

| # | 判据 | 怎么验 | 结果 |
|---|---|---|---|
| 1 | 每次真实模型调用都有唯一 accounting record | 造 3 次调用 → 3 条记录且 `call_id` 唯一 | PASS |
| 2 | P0 memo replay 明确记为 replay，**不得重复计入 network token** | 用真实 run 的 `result.recovery.calls_replayed_from_journal=1` 对账；network 只算 6 条台账 | PASS |
| 3 | 能按 run / stage / agent / role / family / model 聚合 | 六维聚合断言 + stage 由 role 决定 | PASS |
| 4 | provider 返回 cache tokens 原样记；不返回写 `unknown` 不填 0 | 无 cached → `unknown`；有 cached=64 → 64 | PASS |
| 5 | memo hit 与 provider cache hit 分开 | 两字段独立；断言报告里**不存在** `cache_hit_rate` | PASS |
| 6 | prefix stability 明确标 estimated | 键名以 `estimated_` 开头；无 hash 链 → `unknown` | PASS |
| 7 | 输入/输出 token 与原 P0 ledger 可逐条对账 | 逐文件重算 `usage` 与报告逐条相等 | PASS |
| 8 | accounting 本身 0 新增模型调用 | `accounting_calls==0`；源码扫描确认无 socket/urllib/http/requests/gateway/subprocess | PASS |
| 9 | accounting 失败不影响 VDC 判定 | 不存在目录 / 坏 JSON / 形状异常 → 只出 warnings，不抛异常；且报告里**没有** `execution_allowed` 这类裁决字段的写入口 | PASS |
| 10 | 旧 run 没有新字段时兼容读取 | 削掉 family/request_id 的旧格式可读；缺失字段是 `None` 而不是 0；jsonl 里的未知字段被忽略 | PASS |

补充测试：传错目录层级必须**报警**而不是静默返回 0 条记录（静默 0 会让「记账为 0」看起来像「没花钱」）。

## 六、第一个真实基线

    RUN TOKEN ACCOUNT

    Planner    calls 1   input  4,759   output  925
    Critic     calls 1   input    870   output  524
    Verifier   calls 4   input  3,679   output  179
    Worker     calls 8   input 12,288   output  317
    Reviewer   calls 1   input  5,324   output   45
    --------------------------------------------------
    network calls 15    memo replays 1
    total input  26,920   total output 1,990

    memo_hit_rate                    0.0625
    provider_cache_read_rate         unknown  (0/15 次调用返回 cached_tokens)
    estimated_prefix_stability       unknown
    estimated_redundant_input_tokens 9,683
    estimated_redundancy_ratio       0.788   scope: T1/deepseek-chat

**读法与口径（重要）**：

- 上表把三个不同 run 的账合在一起看（P0 L1 协商 6 次 + P1-D 复审 1 次 + P1-C Worker 8 次），
  所以 `total input` 是三个场景之和，**不是**单个任务的成本。
- 真正值得优先优化的位置由 `per source` 给出：**Worker 12,288 input / 8 次调用**，其中
  `estimated_redundancy_ratio = 0.788`（仅对 `T1/deepseek-chat` 这个可判定的累积追加组）。
- Verifier 的 4 次调用（918/911/923/927）**不递增**，是一次性独立调用，因此**不进**冗余估算 ——
  强行套用会把「逐条验证 4 条异议」误判成浪费。

## 七、方法学陷阱（都已用证据确认，实现里已处理）

1. **`step_id` 不是调用者的角色标识**：planner 的调用落在 `step_id="bootstrap"`、
   verifier 的调用落在 `step_id="critics_done"`。因此 stage 必须以 **role** 为主键
   （role 来自 `team_built` 步骤里的权威 team 记录），否则会把 verifier 误报成 critique。
2. **steps 里的 `calls`/`replayed` 是进程内累计计数器，不是每步增量**：直接求和得 3，
   与权威值 1 不符。必须取最大值，并优先采用 `result.recovery`。
3. **不同 run 的同名 agent 不能混组**：P1-C 的 worker 与 P0 的 critic 都叫 `deepseek-chat`，
   混在一起会让递增序列被单次调用打断，冗余估算静默失效。分组必须带 scope（源路径 + run_id）。
4. **传错目录层级不得静默返回 0**：否则「记账 0」看起来像「没花钱」。现会报警。

## 八、已知不覆盖（诚实缺口）

- `provider cached_tokens`：现有 15 次调用**一次都没返回**，因此第三方缓存折扣目前**完全不可知**，
  一律 `unknown`。这不是我们的实现缺陷，是数据源没有。
- `estimated_prefix_stability`：需要 prompt 前缀哈希链；**现有台账不存 prompt**，
  所以历史 run 一律 `unknown`。允许用 usage 数字反推前缀稳定性是错的，本层拒绝这么做。
- `successful_tool_action` 只在 worker 路径可算（来自事件日志）；VDC 路径为 `unknown`。

## 九、测试与健康检查

- 0-1A 验收：`python -m pytest test_token_account.py -q` → **18 passed**
- 项目根测试（排除演示夹具与演示工作区）：`python -m pytest -q --ignore=sandbox --ignore=demo-ws` → **140 passed**
  （其中 18 项是本次新增，即原有根测试 122 项未受影响）

**两个先存在的问题（与本次改动无关，已定位，未擅自修）**：

1. 直接跑 `python -m pytest -q` 会**收集报错**：`sandbox/test_port_util.py` 与
   `demo-ws/T1/sandbox/test_port_util.py` 同名冲突（"import file mismatch"）。根因是 P1-C 演示把夹具复制进了
   演示工作区，`demo-ws/` 是**数据**不是测试。建议修法（未执行）：加 `pytest.ini` 限定
   `norecursedirs = demo-ws demo-runs real-runs`。
2. `sandbox/test_port_util.py::test_zero_is_a_legal_port@@ 失败是**设计如此**——它是 P1-C 演示任务的
   待修夹具（Worker 修的是 `demo-ws/T1/sandbox/` 里的副本，没有动原件）。它不该被默认收集。
