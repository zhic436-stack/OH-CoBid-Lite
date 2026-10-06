# canary orchestration contract（冻结候选，2026-09-27）

> 缘起：2026-09-27 裁定 **`R2/R3_CHECKER_EXISTS_BUT_PRODUCTION_WIRING_MISSING`**。
> 检查器一直是对的，但**真实 runner 从不产生它们要的证据**，于是
> *checker self-test PASS* 被误读成 *production path integrated PASS*。
> 本文档把"生产路径必须产生什么证据"写成契约。
>
> 实现：`canary_orchestration.py`（**不在** `vdc_resumable.MODULES` 里）
> 审计：`audit_run_evidence.py`　验收：`test_canary_orchestration.py`

---

## 1. 证据层级（三词，禁止混用）

| 词 | 含义 | 由什么证明 |
|---|---|---|
| `checker_verified` | 检查器**自己**有效 | `verify_canary_readiness.py --selftest` 的负向对照全 FAIL |
| `production_wired` | **真实 runner** 确实产生检查所需证据 | 本契约第 2–5 节的机检 |
| `run_verified` | **某一次正式 run** 真正通过检查 | 尚未发生（formal canary = NOT YET RUN） |

**禁止**再把「R1/R2/R3 PASS」当作笼统结论使用——必须指明是哪一层。

---

## 2. 事件顺序（不可换序）

    freeze_recorded
      → policy_digest(start)
        → 【worker 执行】
          → policy_digest(end)
            → canary_finalized

机检：`test_production_path_writes_freeze_and_policy_into_the_event_chain`
（按 `seq` 断言首尾、断言恰好两条 `policy_digest` 且 `start` 早于 `end` 早于 finalize）。

---

## 3. freeze bundle（pre-run 生成，写入事件链后**不得修改**）

必填字段：

| 字段 | 说明 |
|---|---|
| `freeze_id` | **两臂必须相同**（common freeze identity）；为空即拒绝运行 |
| `task_id` / `steps_budget` | 任务与步数预算（日志本身不记 `max_steps`，见 §8） |
| `workspace_initial_digest` | **相对路径 + 内容**；**不含绝对路径**；排除 `__pycache__` / `*.pyc` / `.tmp-*` |
| `seed` | **实验种子标签**，两臂共享。**不是** provider 采样种子 |
| `model` / `provider` / `family` | 身份 |
| `temperature` | 生成参数（在 `generation.sent` 里同时留痕） |
| `policy_digest` | `context_policy.json` 的 sha256 |
| `tool_availability` | 动作类型 + 命令允许前缀 + 命令拒绝子串（**从 `worker_runtime` 常量派生**） |
| `tool_contract_digest` | 上述契约的 canonical 摘要（工具名/布尔值不足以覆盖 contract） |
| `pack` / `renderer` | **两臂唯一允许不同的两项** |
| `generation` | 见 §4 |

---

## 4. 生成参数：只报告**实际发送**的

状态词表（**只允许这四种**）：`sent` / `not_sent` / `unsupported` / `ineffective`。

- `gateway.call` 的请求体**只有** `{model, messages, temperature, max_tokens}`；
- 因此 `seed`、`top_p`、`top_k`、`reasoning_effort`、`response_format` … 一律 **`not_sent`**；
- 调用方声明了某参数（如 `seed=0`）但线上没发 ⇒ 保留声明值留痕，**状态仍为 `not_sent`**，
  并出现在 `generation.declared_but_not_sent` 里。

**机检**：`test_wire_keys_match_the_bytes_gateway_actually_sends` 捕获 gateway 真正发出的
body 并要求 `WIRE_KEYS` 与之逐字相等 ⇒ **改 gateway 不改本层即测试红**。

> **「配置了 seed」≠「provider 使用了 seed」。** 本项目不获得确定性，也不得声称获得。

---

## 5. R2（freeze）与 R3（policy）

- **R2**：两臂 6 个必需字段逐项相等（`canary_readiness.check_freeze`），
  且本层额外要求 `freeze_id` 相同、除 `pack`/`renderer` 外无任何顶层字段差异
  （`verify_pair`）。**动作序列允许不同**——行为变化正是实验对象。
- **R3**：机械验证 **`frozen == start == end`**。任一不等 ⇒ **`CANARY_INVALID`**，
  写进裁决，**不重跑掩盖**。
- **fail closed**：policy 文件不存在 / digest 算不出 / `freeze_id` 为空 ⇒ 拒绝生成、拒绝开跑。

---

## 6. journal 终态（消除 RUNNING 歧义）

运行结束必须落 **terminal state**，且 `step_count` 来自**真实可审计来源**（事件链）。

worker-only 这个 runner mode **不使用** `steps/` 与 `side_effects/`
⇒ 在 manifest 的 `finish_extra` 里**显式声明语义**：

    runner_mode            = "worker-only"
    step_count_source      = "event_log:model_call"
    step_count_crosscheck  = {model_call_events, action_events}
    steps_semantics        = "not_applicable: worker-only runner 不 commit journal steps"
    side_effects_semantics = "event-derived: 副作用事实在事件链里，不在 side_effects/"

**禁止**为了让目录"好看"而制造假的 step 文件。

---

## 7. 边界（本轮明确不碰）

- 不修改 `vdc_resumable.MODULES` 中的任何文件 ⇒ **workflow fingerprint 不变**
  （当前 `wf_fingerprint(legacy) = ad9eb4b07d8d154513933d3c01f6f95c85764d777d3ef93b06c00ada127af202`）；
- 不改 memo key / memo body / legacy 与 @2 语义；
- 不改 `context_policy.json`；
- 不改 `run_store` 语义（只调用其既有 API）。

若将来**必须**改 MODULES 文件：记录 old/new fingerprint、说明变化来自协议接线、
验证 memo 语义/key 未变，且不顺手做 pack-scoped 指纹重构。

---

## 8. 已登记的装置缺口（不掩盖）

- ~~**`CACHE_USAGE_NORMALIZATION_AUDIT`**~~ **已于 2026-09-27 修复**（`gateway.cache_usage`）：
  precedence = `prompt_tokens_details.cached_tokens` → 否则 `prompt_cache_hit_tokens` → 否则 **None**；
  两源冲突记 `CACHE_INCONSISTENT` 且**不静默择一**；`prompt_cache_miss_tokens` 只做
  `prompt_tokens == hit + miss` 一致性检查。**explicit 0 保持 0；缺失一律 unknown。**
  信封新增 `usage_detail`（provenance / presence / consistency）。
  验收见 `test_gateway_cache_usage.py`（11 例）。
  **残留（未修，待裁定）**：worker 的 `chat_fn` 只把 `input`/`output` 写进调用台账，
  `cached` 仍未落进 `calls/` ⇒ 正式 canary 的 Provider Cache Realization 观测拿不到读数。
  这是一行的 carry-through，被本轮"不扩 cache analytics"的边界挡在外面。
- **run 日志不记录构造 prompt 的输入**：`max_steps` / `scheme` / `policy` 都不在
  `task_started` 里。离线 replay 时必须由调用方提供，并在审计输出里标 `inputs_source`；
  **禁止**现场搜索候选空间。
- **同类观察（未改，待裁定）**：`normalize` 对 `prompt_tokens` / `completion_tokens`
  仍是 `int(u.get(...) or 0)` —— 与 cache 修复前**同一类**的"缺失压成 0"。
  本轮只改被评审过的 cache 字段，不顺手扩大改动面。
