# 2-2C Capability Contract Closure + Final Real-Provider Canary

> 用户 2026-09-28 裁定（role-scoped execution capability contract + explicit infeasibility）。
> **Canary #3 已发出（唯一一次）：17 次真实 provider 调用。**
> 本阶段同时是 **CoBid-Desk 当前架构主线的收口点**。

## 1. 契约（已落地）

`CAPABILITY_CONTRACT_VERSION = role-scoped-execution-capabilities@1`

> `required_capabilities(task)` = 执行该 task 的 **assignee role** 所需的最小 execution capabilities。
> 它不表示 Planner 自己的认知能力、分解行为、标题里的词、或全 registry 其他 role 的能力。

- `role_capability_domain(doc, role)` = 所有**允许承担该 role**的 registry Agent 的 capabilities 并集，
  **不按 AVAILABLE 过滤**（availability 是运行时状态，不得改变 taxonomy 语义）。
- `worker_capability_domain(doc)` = `role_capability_domain(doc, "worker")`
  = **`[coding, critique, logic, reasoning, verify]`**；**`planning` 在其外**
  （同样在外：`architecture / cheap / zh_writing`）。
- producer（Planner prompt 词表）已换成 worker domain；consumer（`validate_capabilities_known`）
  改为 role-scoped，并区分 `UNKNOWN_CAPABILITY` 与 `ROLE_DOMAIN_CAPABILITY`。
  **dispatch hard gate 未放松**；`capability_universe` 保留供其他用途。
- **explicit infeasibility**：`{"capability_infeasible":{task_intent, assignee_role,
  required_capability_concept, reason}}` ⇒ `DISPATCH_INVALID` +
  `PLANNER_CAPABILITY_INFEASIBLE` 早退，不生成 task、不进 Workboard、不调 Worker/Reviewer。
- **未**给 deepseek-chat 加 planning；**未**改 registry；**未**删 planning；**未** hardcode T3/planning。

## 2. ZERO-CALL 门（全 PASS）

CC **16 passed**｜targeted **78 passed**｜**全量回归 446 passed**（无旧测试破坏）｜
historical：扫描 1 dispatch / 6 tasks，**1 个不兼容实例 = 2-2A 的 T3**，其 status 为
`DISPATCH_INVALID`（**从未 accepted**）⇒ 不触发 `HISTORICAL_CAPABILITY_CONTRACT_CONFLICT`｜
goldens 未变｜2-2/2-2A/2-2B 证据 byte-identical｜OH 仓库未写｜`real_provider_calls = 0`。

## 3. Canary #3（唯一一次，immutable）

freeze digest **`1dada1fde80112a075f70c0f2b52af7e2b93c468bf90a8b6408fee05cb1a94b6`**
（parent 2-2A `918a4253…d9661`，两者不同）；budget **53** =
`vdc(12)+planner(1)+worker(2×6)+repair(2×2×6)+reviewer(2×2)`；实用 **17/53**。

| 层 | 真实结果 |
|---|---|
| VDC | `LOCK_RESOLVED` / `execution_allowed=true` / ledger 8 / scheme 588 字符 |
| **Planner** | **`DISPATCH_READY`，3 tasks**；`T1=[reasoning]`、`T2=[coding,reasoning]`、`T3=[verify,logic]`，**全部落在 worker domain 内，`planning` 消失**（prompt 未指定任何答案） |
| Workboard | **admission 成功**（3 tasks，`T2 deps T1`、`T3 deps T2`） |
| Worker | **authoritative claim + ResourceLocks + 真实执行 6 步**（deepseek-chat） |
| Review | **未到达**（Worker 提交被契约打回：`deliverables 为空` ⇒ `BLOCKED`） |

**最强允许结论：`REAL_PROVIDER_WORKER_EXECUTION_PATH_OBSERVED`**
（真实 Worker 已执行，未通过 ReviewGate ⇒ **不得**写 full autonomous control path）。

## 4. 本轮登记的缺陷（均未修、未重跑）

1. **`CANARY3_WORKSPACE_NOT_SEEDED`（high）**：2-2C freeze 脚本未把 fixtures 拷进
   `workspace/input/`（2-2 preflight 做过）⇒ 真实 Worker **没有输入可读** ⇒ `changed=[]`、
   提交被契约打回。硬证据 `workspace_entries = []`。**归因：harness/preflight 缺陷**，
   不是模型失败、不是 capability contract、不是 Worker 逻辑。
2. **`DERIVE_RUN_STATUS_BLOCKAGE_NOT_TRANSITIVE`（medium）**：causal blocking 非传递闭包
   （T3→T2→T1(BLOCKED) 只标到 T2）⇒ 误判非终态 `WAITING`，而正确终态应为 `BLOCKED`。
3. `RUNNER_TREATS_NONTERMINAL_AS_TERMINAL`（low）。
4. `PLANNER_RAW_RESPONSE_NOT_PERSISTED`（low，2-2B 已登记）。

## 5. 结论与停机

**CoBid-Desk 当前架构主线在此收口。** 无论结果如何都 STOP：不创建 2-2D、不进入 2-3、
不扩 Agent、不换模型、不重跑 canary、不修下一个问题。

`NEXT_MAINLINE = COMPETITION_EVIDENCE_CLOSURE`
（L4 Evidence Audit + Submission Version Binding + Platform Positioning +
OpenHarmony 6.0.0.1 Evidence Gap Decision）—— **仅登记，未执行。**

**不得**写：production ready / reliability proven / exactly-once / at-least-once / parallel /
multi-worker / dynamic DAG / online learning / token optimal / OpenHarmony execution proven /
real-device proven / competition complete。
