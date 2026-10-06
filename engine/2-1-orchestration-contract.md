# 2-1 Orchestration Contract（最小控制平面契约）

> 用户 2026-09-28 裁定 §二。**只做加法**：不改 VDC 决策、不改 dispatch 校验、不改 Workboard 转移协议、
> 不改 ResourceLocks 归属协议、不改 Worker/ReviewGate 权限、不改 memo/Context Manager/token accounting/reset policy。

---

## 0. 恢复原则（写进代码常量，不只是文档）

```
EXACTLY_ONCE_CLAIM = False
RECOVERY_PRINCIPLE = safe_boundary_resume + ambiguous_side_effect_fail_closed
```

> **2-1 guarantees deterministic ownership and safe resume at proven phase boundaries;
> it does not claim exactly-once execution for arbitrary Worker side effects.**

`CLAIM` / `lease` / `resource lock` 解决的是 **ownership / concurrency / takeover / stale-owner recovery**，
**不解决**"副作用已发生但尚未持久化就崩溃"。因此 `lease expiry != exactly-once`。
对 arbitrary `run_command` 尤其如此。要做 exactly-once 需要 idempotency key / effect journal /
事务化副作用协议 —— **不属于 2-1**。

---

## 1. Inputs

参数名服从现有接口（不为匹配本文改成熟 API）：

| 输入 | 说明 |
|---|---|
| `run_dir` | VDC 已完成的 run 目录（含 `result.json`） |
| `workspace` | 被测工作区（真实产物所在） |
| `doc` / `agents` | 注册表文档与 agents 表（复用 `planner_dispatch` 既有入参） |
| `planner_id` | locked plan 的 planner（`result.json.team.planner`） |
| `planner_chat_fn` | 只给 Decomposer 用；**只调用一次** |
| `worker_model` / `reviewer_model` | 传给现有 Worker/ReviewGate CLI（异构由既有 registry 规则保证） |
| `pack` / `steps` | Worker 的上下文包与步数预算 |
| `owner` | orchestrator run identity |
| `now_fn` | 可注入时钟（确定性测试用） |

## 2. Authoritative sources（不得互相冒充）

| 事实 | 权威 |
|---|---|
| 执行许可 | `run_dir/result.json` 的 **`execution_allowed`**（orchestrator 不重新判 objection） |
| DAG 合法性 | `planner_dispatch` 输出；只有 **`DISPATCH_READY`** 允许 admission（orchestrator 不修 DAG） |
| **task 状态 / 归属 / 依赖满足** | **Workboard DB**（RunStore **不得**复制第二套 task state） |
| task 验收 | **ReviewGate**（Worker 不得 DONE；orchestrator 不得 DONE task） |
| run 终态 | **`derive_run_status(...)`**（纯程序函数；LLM 无权决定） |
| 真实产物 | 文件系统 |
| 动作/证据记录 | event / evidence logs |

**两个 source 对同一事实说不同话 ⇒ fail closed，不得"挑一个看起来合理的"。**

## 3. G-1..G-6 裁定

| id | 裁定 |
|---|---|
| G-1 无 driver | **2-1 必修**：新增 orchestrator（本阶段主体） |
| G-2 无 run 终态推导 | **必修**：新增纯函数 `derive_run_status()`，不塞进 Worker/ReviewGate |
| G-3 payload → task JSON | **必修**：deterministic / atomic / digest-checked materialization（见 §6） |
| G-4 失败后 lease 残留 | **先机械区分 + characterization**：task claim lease 还是 resource lock lease？只有后者且挡住其他合法 task 才算 liveness bug。**不改 frozen core** |
| G-5 路径靠人保持一致 | **必修但只做 additive glue**：单一 immutable `OrchestrationPaths`，启动时一致性校验 |
| G-6 无 phase-level resume | **必修且最小**：复用 `RunStore` + `Workboard`；**禁止**造 `orchestrator_state.db` |

## 4. `READY != runnable`（防止错误实现依赖提升）

代码考古已证明：**所有 task 入库即 `READY`**。依赖在 **claim 时**才强制。
因此 orchestrator：

- **不得**实现 READY promotion queue，**不得**改 Workboard；
- 按确定性顺序扫描 `READY`，对候选调用可运行性判定；
- 返回 `DEPS_NOT_DONE` ⇒ **"当前这个 task 不能运行"，不是 run failed** ⇒ `skip` → 继续扫描。

## 5. Deterministic scheduler

`max_active_workers = 1`（2-1 只做 sequential）。
候选排序只用既有稳定字段：**`(seq, task_id)`**（`Workboard.all_tasks()` 已按此排序）。
**禁止** random / time / LLM choice。模型决定任务内容；**程序决定合法调度**。

## 6. Task materialization contract（G-3）

- 路径：`<run_dir>/orchestration/tasks/<safe_task_id>.json`；`task_id` 必须 path-safe
  （拒绝 `..`、绝对路径、路径分隔符、空、非法字符）⇒ 任何逃逸尝试都是 hard error。
- 方向**永远** `board payload → task file`（**禁止**从旧 task file 反推 board payload）。
- 单一 deterministic serializer；**atomic write**：同目录 temp → write → flush → **fsync** → `os.replace`。
- 对**实际落盘字节**算 SHA-256，记录 `task_id / digest / path`。
- Resume：文件不存在 ⇒ materialize；存在且 digest 一致 ⇒ reuse；
  **存在但 digest 不一致 ⇒ 禁止静默覆盖，报 `TASK_MATERIALIZATION_DRIFT` 并 fail closed**
  （board truth ≠ Worker 将读到的 task = authority violation）。

## 7. Phase journal（G-6）

复用 `RunStore`，只记 **intent / completion 证据**，**永不复制 task state**：

```
vdc_checked / dispatch_intent / dispatch_committed / admission_intent / admission_committed
worker_intent(task_id, task_digest) / worker_returned(task_id, status)
review_intent(task_id) / review_returned(task_id, status)
run_terminal_committed(status)
```

`Workboard = DONE` **永远比** RunStore 最后一条 `worker_intent` 更有 task-state authority。

## 8. Run terminal semantics（§十）

| outcome | 机械条件 |
|---|---|
| `SUCCESS` | 所有 task `DONE` |
| `DISPUTED` | `execution_allowed != True` ⇒ 执行链未开始（0 dispatch / 0 worker / 0 review） |
| `INVALID` | dispatch/DAG hard validation 不成立；或不可能的 protocol invariant 违反。**普通 Worker failure 不得叫 INVALID** |
| `RECOVERY_REQUIRED` | 存在 **dangling intent**（`worker_intent` 无 `worker_returned`，或 `review_intent` 无 `review_returned`）⇒ 副作用是否已发生**无法从 durable evidence 判定** ⇒ **禁止自动重放**。不是 BLOCKED、不是 INVALID |
| `BLOCKED` | 存在 required unfinished task，且经完整依赖/阻塞分析证明**不存在合法前进路径**（root blocker + causally blocked） |
| `WAITING` | 唯一阻碍是 live lease / resource lease 未过期等 **transient ownership** 条件。**不是 terminal**：本次 invocation 返回 WAITING，**不得** `RunStore.finish(BLOCKED)` |

**禁止**写"没有 runnable task ⇒ BLOCKED"。

## 9. Crash windows（C1–C9，逐个测试）

| # | 窗口 | 处理 |
|---|---|---|
| C1 | dispatch 已生成，phase commit 前崩 | durable artifact 存在 ⇒ validate + digest ⇒ **adopt**；不因缺 marker 重花 planner call |
| C2 | 已 load 到 board，admission commit 前崩 | 检查 board：task set/payload 与 dispatch **完全一致** ⇒ `already_admitted`；partial/mismatch ⇒ `BOARD_DISPATCH_DRIFT` fail closed。**不得"补几个缺行"** |
| C3 | load 完未 claim | 安全，重扫 |
| C4 | claim 完未进 Worker | 等 lease expiry，用现有 takeover（未进 RUNNING ⇒ 可安全恢复） |
| C5 | resource acquired，side effect 未开始 | 有 durable 证据证明无 action ⇒ 可恢复；否则按 ambiguous |
| C6 | **side effect 已发生，未 transition REVIEW** | **禁止自动 rerun** ⇒ `RECOVERY_REQUIRED` |
| C7 | 已 REVIEW，ReviewGate 未开始 | 有 durable marker 证明从未 invocation ⇒ 可以开始 |
| C8 | ReviewGate 已开始，无 durable DONE/BLOCKED | dangling `review_intent` ⇒ `RECOVERY_REQUIRED`（ReviewGate 内部含 review call + repair + 重验，不可假定可重放） |
| C9 | task 已 DONE，run terminal 未 commit | 安全：看到 DONE ⇒ 不重执行 ⇒ 继续下游/终态推导 |

## 10. 禁止事项（本轮）

parallel workers / dynamic DAG mutation / manager Agent / auction / online learning / new consensus /
token optimization / reset tuning / cache optimization / real provider canary / OpenHarmony UI /
real-device deployment。**`D:\OH-CoBid-Lite` 全程只读。**

## 11. 允许的结论

`AUTONOMOUS_EXECUTION_CONTROL_PATH_PROVEN`，以及：

> The existing VDC → Dispatch → Workboard → Worker → ReviewGate components can be driven by one
> deterministic sequential orchestrator through a complete fake-provider execution loop, with safe
> resume at proven boundaries and fail-closed handling of ambiguous side-effect recovery.

**不允许**：`exactly-once proven` / `real multi-agent provider orchestration proven` /
`parallel orchestration proven` / `OpenHarmony execution proven` / `competition system complete`。
