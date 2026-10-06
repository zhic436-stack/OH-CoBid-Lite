# 2-1 Orchestration Gap Map（代码考古，只描述事实）

> 用户 2026-09-28 裁定 §一。**本文件只陈述事实，不含 orchestrator 设计**。
> 方法：只读检查现有 production path。0 次模型调用、0 次运行改动。

---

## 一、12 个问题的答案（全部有代码位置）

| # | 问题 | 事实 | 位置 |
|---|---|---|---|
| 1 | VDC 的最终 locked plan 在哪里 | VDC 跑完后把 `result.json` 写进 run 目录；其中含 `state` / `execution_allowed` / `final_scheme` / `ledger` / `team` | `vdc_resumable.py:239`；`planner_dispatch.py:314-323` 读这些字段 |
| 2 | `planner_dispatch.py` 接收什么输入 | `--run-dir`（含 `result.json`）+ 注册表 `doc` + `agents` + `chat_fn` + `planner_id`；`dispatch(lock_result, doc, agents, chat_fn, planner_id, worker_role)` | `planner_dispatch.py:311`、`:366-373` |
| 3 | DAG task 如何进入 Workboard | `workboard.load_dispatch(dispatch_result)`；**只接受 `status == DISPATCH_READY`**，否则抛 `NotDispatchable`；全部任务以 **`READY`** 入库，`deps` 存 JSON | `workboard.py:110-133`、`:73` |
| 4 | READY task 如何 claim | `Workboard.claim(task_id, agent_id, lease_seconds)`：`BEGIN IMMEDIATE` → 判依赖 → 判租约 → 条件 UPDATE，**`rowcount` 是唯一裁判** | `workboard.py:136-200` |
| 5 | resource lock 在哪 acquire / renew / release | Worker 路径在 `claim` 成功后、进入 `RUNNING` 之前 acquire；返修路径由 gate 再 acquire；`renew` / `release` / `expired` 都在 P1-B | `worker_runtime.py:620-631`；`review_gate.py:432`；`resource_locks.py` |
| 6 | WorkerRuntime 如何接收 task | **从 `--task` 指定的 JSON 文件读**（不是从 board 的 payload 直接读） | `worker_runtime.py:565`、`:576` |
| 7 | Worker submit 后如何进入 REVIEW | Worker 内部：契约过了 → `board.transition(task_id, REVIEW)`；契约不过 → `BLOCKED`。**绝不直接 DONE** | `worker_runtime.py:509-515` |
| 8 | Reviewer Gate 如何 accept / reject | `pre_accept`（程序预验收，0 调用）→ 异构 Reviewer 提 objection → Evidence Gate 判 → 有界 Repair（`MAX_REPAIR_ROUNDS=2`）→ 重验同一条 Evidence | `review_gate.py:80`、`:397`、`:422`、`:518-526` |
| 9 | accept 后谁标 DONE | **ReviewGate 自己**：`target = DONE if ok else BLOCKED` → `board.transition(task_id, target, agent_id=None)` | `review_gate.py:536-545` |
| 10 | dependency satisfied 后谁把下游变 READY | **没有"提升"这一步**。所有任务入库即 `READY`；依赖在 **claim 时**强制：非全部 DONE ⇒ `{"ok": False, "reason": "DEPS_NOT_DONE", "dependencies": [...]}`。`FORWARD[BLOCKED]={READY}` 只用于人工解阻 | `workboard.py:147-155`、`:38-45` |
| 11 | BLOCKED / lease 过期 / worker 失败 | BLOCKED：`transition(..., BLOCKED, reason=...)`，只能回 READY；lease 过期：`expired()` 列出 + `claim` 允许接管（`CLAIMABLE_FROM` 含 CLAIMED/RUNNING，但有活租约先拒 `LEASE_HELD`）；worker 失败：`worker_runtime` 返回 `MODEL_ERROR` / `UNRESOLVED` 等，board 走 **`BLOCKED`** | `workboard.py:47`、`:157-170`、`:296`；`worker_runtime.py:415`、`:511` |
| 12 | 哪些步骤仍靠 demo/test/manual glue | **整条链的驱动全是 glue**：`demo_p1b.py` 逐个起子进程调 CLI（`workboard.py load` → `worker_runtime.py run` → …）。`load_dispatch` 的调用点只有 **tests + demo + workboard 自身 CLI**，**没有任何 production 驱动器** | `demo_p1b.py:27-121`；`grep load_dispatch` 命中：tests / demo / `workboard.py:336` |

## 二、关键结论

1. **不缺零件，缺驱动器。** 状态机（`READY→CLAIMED→RUNNING→REVIEW→DONE` + `BLOCKED→READY`）、
   依赖强制、租约接管、资源锁、预验收、有界返修、DONE 判定**全部已实现且有测试**。
2. **权威边界已经天然正确**：Worker 只能到 `REVIEW`；`DONE/BLOCKED` 只能由 ReviewGate 的
   `_decide()` 产生；程序负责状态推进。**没有任何 LLM 有终审权** —— orchestrator 只需**调用**，不得新增判断权。
3. **依赖是"claim 时拒绝"而非"显式提升"**：编排器必须把 `DEPS_NOT_DONE` 当作
   **"此刻不可运行、去挑下一个"**，而不是错误。这一点如果理解错，会写出错误的调度循环。
4. **返修不需要第二套循环**：§七要的"有界 retry + 上限后 BLOCKED"**已经存在于 ReviewGate 内部**
   （`max_repair_rounds=2`，耗尽即 `BLOCKED`）。编排器**再加一层 retry 就是重复实现**。
5. **Worker 的输入是任务 JSON 文件**，而 board 里存的是 payload —— 编排器需要做这一步
   payload → 任务文件 的**取出**（这是真实 glue，属编排器职责）。

## 三、编排器必须自己拥有的东西（且只能是这些）

- **run 级终态推导**：board 只有 task 级状态，**没有 run 概念** ⇒
  `SUCCESS / BLOCKED / DISPUTED / INVALID` 必须由编排器**从程序状态推导**（不得由模型输出决定）。
- **确定性调度顺序**：board 已有 `seq`（来自 `topo_order`）⇒ 顺序可由程序定，
  **不需要 LLM 决定"下一个派谁"**。
- **eligibility 复用**：`planner_dispatch.candidate_agents(task, doc)` /
  `validate_candidates(...)` 已实现硬门（capability → family → role_eligibility → availability）
  与 `NO_ELIGIBLE_AGENT` 判定 ⇒ 编排器**必须复用**，不得自己猜能力。
- **串行**：`max_active_workers = 1`（2-1 范围）。

## 四、Contract blocker 判定

**`ORCHESTRATION_CONTRACT_BLOCKER`：未发现。** 逐条核对：

| 担心点 | 结论 |
|---|---|
| run 级终态需要新协议？ | **不需要**：从 board + VDC `result.json` 纯程序推导，additive |
| 依赖传播需要改 workboard？ | **不需要**：claim 时的 `DEPS_NOT_DONE` 已足够；编排器查询 `all_tasks()` 自己筛即可 |
| 返修需要改 review_gate？ | **不需要**：内部已有界 |
| resume 需要新协议？ | **不需要**：board 自身就是 task 级 checkpoint；run 级可复用 `RunStore.commit_step/finish`（**待实现时确认签名**，属 additive） |
| 需要给 board 加"可运行任务"查询？ | **不需要**：`all_tasks()` + 程序过滤即可，additive |

⇒ 现有 frozen 核心协议**无需改动**。2-1 可以只做加法。

## 五、已知的、真实的缺口清单（供实现阶段逐条闭合）

| id | 缺口 | 性质 |
|---|---|---|
| G-1 | 没有任何 production 驱动器把 VDC→dispatch→board→worker→review 串起来 | 2-1 要修的 |
| G-2 | 没有 run 级终态推导 | 2-1 要加的（program-only） |
| G-3 | board payload → worker 任务文件的"取出"无人负责 | 2-1 要加的 |
| G-4 | `worker_runtime --db` 失败时 board 走 `BLOCKED`，但 **lease 未显式释放**（依赖租约过期接管） | 观察项；2-1 不改协议，编排器需显式 `release` 或说明依赖过期 |
| G-5 | `worker_runtime` 与 `review_gate` 都需要 `--workspace` / `--log-dir` / `--db` 三处路径一致，今天靠人记住 | 编排器负责 |
| G-6 | 任务级 resume 有（board），**阶段级**（"locked plan 已完成 / DAG 已生成"）无记录 | 2-1 用 `RunStore` 记录 phase（additive） |

## 六、本轮未做

**未写 orchestrator**（按 §一 要求）；未改任何模块；未跑任何 run。`D:\OH-CoBid-Lite` 只读。
下一步（§16 第 2 步）：最小 orchestration contract。
