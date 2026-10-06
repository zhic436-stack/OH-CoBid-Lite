# 卡 04 · AgentScope —— 十几个甚至几十个 Agent 怎么扩而不乱

**证据等级**：**SOURCE VERIFIED**（机制 ①–⑥、pydantic / asyncio 依赖）／**DOC VERIFIED**（Agent Team 概念、Routing / Handoffs / Plan / State 文档）／**UNVERIFIED**（见第 10 条）

## 1. 真正解决什么问题

**注册了多少 Agent ≠ 这次任务用几个。** 团队**按任务现建**，协作只由四个内置工具表达，没有独立编排框架。

## 2. 核心机制

1. `app/_tool/_team_create.py::TeamCreate`（"Create a new team and become its leader"）、`_agent_create.py::AgentCreate`（"Spawn a new worker member into the team you lead"）—— 席位**运行时按需生成**。
2. `app/middleware/_inbox_middleware.py::InboxMiddleware.on_reasoning`（"Drain the session's inbox and inject HintBlocks **before each** reasoning"）—— 逐 session **拉取式**投递，无全局共享总线；`_team_say.py::TeamSay` 走 storage + message bus 定向 / 广播。
3. `middleware/_budget.py::ReplyBudgetControlMiddleware`：`cost = w_in·in + w_out·out`，`ModelCallEndEvent` 累加，超 `token_budget` → 注入收尾提示并**强制 `tool_choice="none"`**；状态存 `agent.state.middle_context`，实例可跨 Agent 复用。
4. `app/middleware/_team_member_middleware.py::TeamMemberLoopMiddleware(leader_name, max_nudges=3)`：`on_reply` "Discard normal ReplyEndEvents until TeamSay reports success" —— **没上报就不许结束回合**，最多催 3 次。
5. `_agent_create.py::_merge_leader_permissions` —— Worker 权限上下文从模板**分层派生**（layered），**只缩不扩**。
6. `state/_task.py::Task(BaseModel)`：`owner` / `blocks` / `blocked_by` / `state ∈ {pending, in_progress, completed}`，DAG 阻塞是一等公民。

## 3. 实际访问过的 URL + 文件

- github.com/agentscope-ai/agentscope（源码树 `src/agentscope/**`）
- `.../blob/main/src/agentscope/middleware/_budget.py`、`state/_task.py`、`app/_tool/{_team_create,_team_say,_agent_create}.py`、`app/middleware/{_inbox_middleware,_team_member_middleware}.py`
- docs.agentscope.io/en/versions/2.0.8/deploy/agent-team
- doc.agentscope.io/tutorial/{workflow_handoffs, workflow_routing, workflow_concurrent_agents, task_plan, task_state}.html
- arxiv.org/abs/2402.14034

## 4. 可借机制

1. **Reply 级加权预算 + 超限禁工具** → 补「P1-C 一轮 12288 input 无闸」→ `worker_runtime.py` + `gateway.py`。
2. **逐 session 拉取式 inbox + `from` 标签** → 补「缺投递层，事件文件身兼记录与投递」→ 新增 `delivery_bus.py`。
3. **完成契约 + 有界催办 max_nudges=3** → 补「Worker 何时算交差」→ `worker_runtime.py`。**注意：本条我们 P1-C 已做且更强**（完成事实类字段由程序推导、成功只到 REVIEW），**只算部分覆盖，不计新增收益**。
4. **权限模板分层、只缩不扩** → `resource_locks.py`。
5. **`blocked_by` 就绪判定** → `planner_dispatch.py`；但认领裁判仍是 `workboard` 条件 UPDATE 的 `rowCount`。

## 5. 不借机制

1. **Team 默认「所有 worker 共享同一 system prompt 模板与权限设置」**（agent-team 文档原文）→ 破坏 I1 与家族异质性。
2. **Leader 中心编排（模型当队长）** →「谁组队 / 谁宣布结束」漏给模型，冲突 I3 / I5；只借「按需生成席位」，**组队权留 Team Builder**。
3. **PlanNotebook 的 hint-message 驱动**（自述靠 "inserting hint messages" 引导，子任务仅能顺序执行）→ 提示级门控，弱于九条机械校验。
4. `asyncio.gather` 并发 → 无队列 / 背压，10 席同打网关，与 cooldown、资源锁冲突。

## 6. 与 CoBid 当前状态的差距

它有完整 app 层（message_bus / router / scheduler / storage / channel / access / hub）+ 8 种 workspace 后端 + `StateModule.register_state` / `JSONSession`；CoBid 缺**投递层**与**逐 Agent 状态注册**。但 CoBid 的 checksum + 幂等键更严（它没有）；它**无 family 概念**，不做异构。

## 7. token 影响

**中 → 高收益，不增加 LLM 调用次数**：预算闸纯记账（0 调用）；ATS 让 L1 不启 Worker，直接省掉整条 P1-C。

## 8. 异构性影响

照搬 Team 会收敛。ATS 三条防腐：席位增多时 family 配额同比扩；每席位 inbox 只装 Task Relevant Context Pack；升降级只用**程序量**（DAG 节点数 / 异议状态），**禁用模型自评分数**。

## 9. 落到 CoBid：Adaptive Team Sizing

`active_set = f(risk_tier, ready_nodes, objection_state)`；**注册数 ≠ 调用数**。

- **L1**：Planner + 1 异构 Critic，Verifier 走程序 0 模型，**不启 Worker**。
- **L2**：+ Worker(k)，k = **就绪并行节点数**（非 DAG 总数）。
- **L3**：+ 第 3 判定者（仅 blocking 双判定相左、一次性）+ 定向修订者（仅受影响异议）。

**升级（程序判）**：U1 OPEN 异议且 `evidence.kind ≠ none` → L2；U2 blocking 相左 → L3；U3 同一异议复现 ≥ 2 轮 → LOCK_DISPUTED，**不升级、不找人背书**；U4 关键路径高风险节点 → **局部**升 L3。
**回退**：R1 异议全收敛 → 立即释放席位；R2 席位不跨 task 继承；R3 连续 N task 零 blocking → risk_tier 降档（不动 family 配额）。
**token 硬闸**：T1 每 reply 加权预算（超限禁工具收尾）；T2 每 task 预算 = base + k×异议数，超限 BLOCKED；T3 每 run 超限停派新 task，Run 落 PARTIAL，**不伪装 DONE**；T4 预算**读 P0 台账，不读模型自报**。

**模块**：`team_builder.py`（新增 `adaptive_team_sizing()`）/ `worker_runtime.py` / `gateway.py` / `run_store.py` / `planner_dispatch.py` / `review_gate.py` / `resource_locks.py` / 新增 `delivery_bus.py`。

## 10. UNVERIFIED

`app/message_bus/*`、`_manager/_scheduler/*`、`workspace/*` 与 `app/workspace_manager/*` 八个后端、`storage/*`、`channel/worker` 的**实现正文未读到**（GitHub 未认证 API 60 次/时耗尽），仅见源码树文件路径；`deploy/agent-service` 架构页返回 JS 外壳；`pyproject.toml` 未读 —— 但 `state/_task.py` 与 routing 文档均 `from pydantic import BaseModel`，**pydantic / asyncio 依赖为 SOURCE VERIFIED**。
