# 2-2A Real-Provider Canary / Harness Wiring Closure · 契约与结果

> 用户 2026-09-28 裁定（`CoBid-Desk_2-2A_DeepSeek_Command.txt`）。
> **2-2 不作废、不覆盖、不重写、不"修好后当作第一次成功"。**
> 本轮：**新的 freeze / 新的 run_id / 唯一一次新的真实 canary。**

## 0. 与 2-2 的关系

| | 2-2 | 2-2A |
|---|---|---|
| run_id | `2-2-real-canary-20260928` | `2-2A-real-canary-20260928` |
| freeze_digest | `170a18bfbdb93dcf33515a698262760c0843c5d947b85382599bd89c07d59185` | **`918a42534c65e74b39f423b412ae9d1fb6d77b8477c66cc20737e2e8c60d9661`** |
| terminal | `RUN_ERROR` | **`INVALID`** |
| failure layer | `HARNESS_RUNNER_LAYER`（`KeyError('agent_id')`） | **`REAL_PROVIDER_DISPATCH_REJECTED`** |

**两个 digest 不同**（2-2A 的只能作为 parent reference，绝不冒称与 2-2 相同）。

`pre_registered_differences`（freeze 内显式列出）：
1. runner agent 构造改用 canonical `vdc_run.prepare` / `build_agents`；
2. 仅批准**纯观测**增量：provider 返回值里的 usage / latency / request-response digest /
   `transport_retry=unknown` / `memo_hit=unknown` / `logical_call_id` 原样记录；
   **不改请求、不改 retry、不改 memo key、不改 prompt、不改 context assembly**；
3. 新 runner 模块 `run_real_provider_canary_2_2A.py`（2-2 runner 原样保留）。

保持不变：objective / requirements / catalog bytes、checker 逻辑、role policy、
heterogeneity policy、model-provider assignment policy、`max_active_workers=1`、
ReviewGate policy、bounded repair policy、task acceptance criteria、workspace side-effect policy。

## 1. 唯一批准的功能性修复（code archaeology 确认，非按指令猜）

- canonical builder 真实位置：**`vdc_run.build_agents(doc, env, team)`**（`vdc_run.py:56`），
  它显式写入 `agent_id` / `base` / `key` / `participation`；
- 其真实调用点：**`planner_dispatch.py:396`**（生产 planner 路径自身）与 `vdc_run.prepare()`；
- consumer 契约来自 `vdc_run.make_chat` 的 `_chat`：读 `agent["agent_id"] / ["model"] / ["base"] / ["key"]`
  —— 2-2 手工 map 缺 `agent_id`，**这就是断点**；
- 修复：runner 改用 `vdc_run.prepare(objective, forced_level=1)`（一次给出同一份 `team/agents/cfg`），
  **不复制 schema、不手工补字段、不改任何 frozen core**。
  原则：**Harness adapts to the production contract; the production contract does not adapt to the harness.**

## 2. ZERO-REAL-CALL wiring proof（WP-1..WP-8，全 PASS）

| gate | 内容 | 结果 |
|---|---|---|
| WP-1 | runner 只用 canonical builder；不含 `registry.enrich(` 组装、不含 `["agent_id"] =` patch | PASS |
| WP-2 | canonical agents 含 consumer 实际读取的全部字段；consumer 契约由 `make_chat` 源码实测 | PASS |
| WP-3 | team mapping 一致；critic 与 planner 异构；worker 唯一合法；provider/family 未被改写；`heterogeneity_degraded=false` | PASS |
| WP-4 | agents map JSON round-trip 后字段仍在且等值 | PASS |
| WP-5 | orchestrator 实际收到 canonical doc/agents/chat（非"完美 dict"） | PASS |
| WP-6 | canonical map + fake chat **穿过 2-2 的 KeyError 位置** ⇒ `DISPATCH_READY` / ≥2 tasks / analysis→plan dependency / Workboard admission 成功 | PASS |
| WP-7 | 缺 `agent_id` 的非 canonical map **仍然 fail closed**（未把 consumer 改成自动补字段） | PASS |
| WP-8 | 整个 proof 期间真实 provider 调用**严格为 0** | PASS |

`test_canary_wiring.py` **12 passed**；期间真实请求 = 0（tripwire 全程生效）。

> 重要副产物：WP-6 暴露出 `test_orchestration.make_env` 用的是**非 canonical** agents map
> （`registry.enrich` 手工拼、缺 `agent_id`），只因那里的 fake chat **忽略 agent** 才一直没暴露。
> 属 fake-harness 隐患（非产品缺陷），已在 WP-6 改用 canonical binding 覆盖。

## 3. Call budget（机械推导，禁止复制 46）

```
vdc(6) + planner(1) + worker(2x6) + repair(2x2x6) + reviewer(2x2) = 47
```

- `vdc_logical_max = max(team.max_calls_estimate=5, 2-2 实测 VDC=6) = 6`
  （估计值已被实测超过 ⇒ 以实测为下限，**不加虚假余量**）；
- `protocol_max_physical_requests = unknown`（既有 `gateway.call(retries=1)` ⇒ ≤2× logical，
  但逐 call 实际重试数 provider 未返回 ⇒ 记 unknown，不估算）；
- `happy_path_logical_calls_lower_bound = 6+1+2+2 = 11`（worker 实际步数未知，只给下界）；
- **safety margin = 0**（各项已按协议上界取）。

## 4. 正式运行结果（唯一一次，immutable）

| 项 | 值 |
|---|---|
| terminal | **`INVALID`** |
| real provider calls | **13 / 47**（未超） |
| 分布 | gpt-5.5 ×4、deepseek-chat ×1、glm-4-flash ×8 |
| tokens | input **32014** / output **6107**；cached = unknown |
| VDC | **`LOCK_RESOLVED`**，`execution_allowed=true`，ledger 5 条，scheme 3216 字符 |
| VDC 返修 | 真实触发 **2 轮定向修订**（O-0004 第 1 轮 RESOLVED；O-0005 第 1 轮 VALIDATED → 第 2 轮 RESOLVED） |
| Planner | **真实调用 1 次**（gpt-5.5，211.4s，1752 output tokens）⇒ 分解出 **6 个 task**，topo `T1..T6` |
| Dispatch | **`DISPATCH_INVALID`**，**只有一条**机械失败 |
| admission / Worker / Review | **0 / 0 / 0**，board 为空 |
| checker | **FAIL**（无 deliverables；未改 checker） |

失败原因（精确）：

```
NO_ELIGIBLE_AGENT  T3：没有 AVAILABLE + role(worker) 合格
                   + capability(planning,coding,reasoning) 满足的候选 Agent
```

唯一 AVAILABLE 且 `role(worker)` 合格的模型是 `deepseek-chat`，其 capabilities 为
`reasoning, coding, critique, verify, logic` —— **不含 `planning`**。
⇒ 真实 Planner 合法地提出了一个 worker 阵容无法承担的 capability 要求，
**既有 deterministic validator 正确地拒绝开工**（fail closed）。
**不得**为此修改 registry / Team Builder / capability gate / task contract（本阶段明令禁止）。

## 5. 允许的结论（分层，附未覆盖层）

**`REAL_PROVIDER_PLANNER_PATH_OBSERVED`**
—— dispatch **was rejected / invalid**；**不得**写 `REAL_PROVIDER_AUTONOMOUS_CONTROL_PATH_OBSERVED`。

未证明（明确）：dispatch admission、Workboard execution、Worker execution、
ReviewGate acceptance、terminal SUCCESS、real-provider reliability、exactly-once、
parallel/multi-worker、dynamic DAG、OpenHarmony execution、competition complete。
`G-4 LEASE_LIVENESS_DEBT` 继续登记，本轮不修。
