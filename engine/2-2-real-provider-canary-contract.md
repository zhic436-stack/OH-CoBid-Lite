# 2-2 Real-Provider Autonomous Execution Canary · 契约

> 用户 2026-09-28 裁定。**本阶段第一次允许 `real_provider_calls > 0`。**
> **一次冻结配置，一次正式 canary。** 不可为了 SUCCESS 反复调参/换模型/重跑。

## 0. 归因更正（对 2-1A 的修正）

2-1A 登记的 `ZERO_RESOURCE_TASK_CANNOT_BE_ACCEPTED_NO_CHANGE` **收窄为**：

> `ZERO_RESOURCE_NO_CHANGE_INTERACTION_OBSERVED` —— **仅**观察到我那个具体 zero-resource fixture
> 因 `NO_CHANGE` 未过预验收。

**不得**固化成"`resources=[]` ⇒ task 结构上不能产生文件变化"。两者是两个维度：

| 概念 | 回答的问题 |
|---|---|
| `affected_resources` | 这个任务需要对哪些**共享资源**做互斥保护？ |
| `deliverables` / material change | 这个任务最终产生什么**可验收结果**？ |

"不需要共享资源锁"与"产生一个 task-private output"完全可以并存；本轮不重开 ReviewGate、
不重构 task schema。2-2 **直接规避歧义**：正式 canary task 明确声明输出文件
（作为 `affected_resources` 与 `deliverables`），使现有 Worker + ReviewGate contract 天然成立。
`resources` 与 `deliverables` 是否应彻底解耦 → 以后单独研究。

## 1. 本轮证明什么

最多允许：**`REAL_PROVIDER_AUTONOMOUS_CONTROL_PATH_OBSERVED`**（`OBSERVED`，不是 `PROVEN_FOR_PRODUCTION`）。
含义：真实模型输出确实经过 **VDC authority → planner/dispatch authority → Workboard authority →
Worker execution → ReviewGate authority → deterministic terminal derivation** 形成一次完整真实轨迹。

**只把 Worker 换真实模型是不够的**（那只能叫 `REAL_WORKER_CALL_OBSERVED`）。原则：

> **凡现有生产路径本来由模型承担的认知角色，本轮全部真准；凡本来就是 deterministic program gate 的部分，继续保持程序化。**

## 2. 真实角色清单（ZERO-CALL 侦察所得）

| role | agent/provider | model / family | real/fake/programmatic |
|---|---|---|---|
| VDC proposer | deepseek / `deepseek-chat` | deepseek | **real** |
| VDC critic | lingyu / `gpt-5.5` | openai-gpt | **real** |
| VDC critic | zhipu / `glm-4-flash` | zhipu-glm | **real** |
| VDC verifier | 由 team_builder 按 LEVEL_RULES 产出 | — | **real** |
| planner | 由 `registry.eligible(doc,"planner",level)` 产出 | — | **real** |
| worker | deepseek / **唯一合法 worker** | deepseek | **real** |
| reviewer | 异构（family ≠ worker） | — | **real** |
| Evidence Gate / 预验收 / DAG 校验 / Workboard / 终态推导 | — | — | **programmatic** |

**可用模型（AVAILABLE）仅 3 个**：`gpt-5.5`(lingyu/openai-gpt, worker✗)、`glm-4-flash`(zhipu/zhipu-glm, worker✗)、
`deepseek-chat`(deepseek/deepseek, worker✓)。⇒ 3 个 family 可满足异构硬门；
**worker 唯一**。三家凭据在 `.env` 中**存在**（只检查 present/absent，绝不打印值）。

## 3. Provider 边界（不得绕过）

真实 provider 调用**必须**走现有 Gateway / Registry / Team Builder / 既有 chat adapter。
**禁止**在 runner 里直接 import provider SDK 或直接发 API 请求 —— 本轮测的就是我们自己的系统。
**禁止**设置 `COBID_FAKE_MODELS=1`。

## 4. 异构不得放宽

使用现有 Team Builder / Registry 的真实 hard gates。若无法组成合法 team：
**不得**写 `allow_same_family=True`、**不得** fallback ⇒ STOP **`REAL_TEAM_NOT_CONFIGURED`**，
并报告缺什么。**失败的 preflight 比伪造一次"真实多 Agent 成功"更有价值。**

## 5. 正式 canary 任务：Controlled Requirements → Execution Plan

Immutable 输入（freeze 前固定）：`input/requirements.md`、`input/component_catalog.json`。
模型**不得**发明 catalog 外组件。产出两个明确文件：

- **Deliverable A** `workspace/analysis.json`：`requirements[]`(含 `requirement_id`) /
  `selected_component_ids` / `rationale` / `risks` / `unresolved_items`
- **Deliverable B** `workspace/execution_plan.json`：`plan_version` / `source_analysis` /
  `ordered_steps` / `requirement_traceability` / `component_ids` / `dependencies` / `verification_steps`

**预注册结构条件（不得事后放宽）**：objective 明确要求两个独立工作阶段
（requirements analysis → 基于已验收 analysis 的 execution planning），
因此合法 dispatch 应体现 **≥2 个 task** 且 **plan task depends_on analysis task**。
真实 planner 若无法产生该合法依赖 ⇒ **canary 允许失败**；不得跑完后改口"一 task 也算"。

**不得**在 harness 里手工伪造 DAG。真实 planner 必须自己产生 dispatch；它若产生另一种**合法** DAG，
只要满足 objective + dispatch contract 就**不算失败**（测的是"能否产生合法可执行计划"，不是背标准答案）。

## 6. VDC 必须真实进入链路

新增**极薄** runner `run_real_provider_canary.py`：`objective → 既有 ResumableRun → locked result
→ 既有 orchestrator → terminal`。**它不是新的 authority**，不复制 VDC 逻辑，只调用已有模块。
正式 one-command：`python run_real_provider_canary.py`。

VDC 遵守原 Constitution：critics 同 round 不互看；`evidence.kind=none` 绝不 VERIFIED；
存在 unresolved blocking objection ⇒ `execution_allowed=False` ⇒ **STOP before dispatch**，结果 `DISPUTED`。
**这是真实 VDC 正确阻止执行，不是 harness failure**。不得删 objection / 降 severity / 让 verifier 强过 / 重跑。

## 7. 调用预算

freeze 中写死 `max_real_provider_calls`，由
`expected happy-path calls + 既有协议允许的 repair/review calls + 极小安全余量` 算出（不拍脑袋给 100）。
统计：total / by role / by agent / by provider / by family / input / output / cached tokens / latency /
success-failure / memo hit-miss。provider 不返回的写 **`unknown`**，不得估算后伪装实测。

## 8. Memo 规则

**不全局关闭 memo**。用全新语义真实的 canary objective/input digest 使调用自然产生新 call key。
逐 call 记录 `memo_hit`。若某关键认知角色 100% 被旧 memo replay ⇒ 不计入 real-provider proof，
报告 **`CANARY_MEMO_REPLAYED_CRITICAL_ROLE`** 并 STOP。不得往 prompt 里塞随机垃圾绕过 memo。

## 9. Retry 纪律

保留 Gateway 既有的 transport retry / rate-limit retry（若本就是 production protocol），**不新增 retry**，
且必须计数。**禁止** semantic rerun（回答不好再问一次）。**禁止** whole-canary rerun（BLOCKED 后重跑）。

## 10. 只允许一次正式运行

第一笔真实请求发出前 freeze；发出之后本次 run 即 **immutable evidence**。
无论 SUCCESS / DISPUTED / INVALID / BLOCKED / RECOVERY_REQUIRED / provider failure 都保留。
不得删 run / 改 prompt / 换模型 / 调 reviewer / 改 checker 后把第二次称为"第一次 canary"。
后续修复另开 2-2A/2-2B。

**不人为制造 crash**（2-1 已证明 safe-boundary resume），不为省一次调用猜测 side effect 未发生而 replay。

## 11. Worker 的 side-effect surface（极小）

允许：读 canary input；写**预注册**的 canary 输出文件；运行 deterministic local checker（若既有 contract 允许）。
禁止：network fetch / git push / package install / 删仓库文件 / 改源码 / 改 tests / 改配置 /
碰 `D:\OH-CoBid-Lite` / 无限制 shell 外部副作用。
若既有 WorkerRuntime 无法把 side-effect 限制在 canary workspace ⇒ STOP **`REAL_WORKER_SANDBOX_NOT_PROVEN`**。

## 12. ReviewGate 不改

不改 `NO_CHANGE` / program preacceptance / heterogeneous reviewer objection / Evidence Gate /
bounded repair / DONE authority。设计 `analysis.json` + `execution_plan.json` 正是为了天然满足 material change。
真实 Worker 没产生合法变化 ⇒ BLOCKED，**接受该结果**。

## 13. Deterministic checker（frozen digest，run 前写好）

`verify_real_canary.py` 只检查机械事实：文件存在且非空 / JSON 可解析 / schema /
requirement 全覆盖且无未知 requirement / component 全来自 catalog 且无未知 /
`mandatory_for` 指定的必需组件齐备 / dependency 引用合法 / DAG 无环 / analysis→plan 引用一致 /
forbidden 路径未变。**不判断"方案聪不聪明"**（那属于 reviewer）。

## 14. filesystem baseline 与未授权副作用

run 前建 baseline（frozen core / tests / OH-CoBid-Lite HEAD+status / canary input hashes），run 后比较。
**唯一允许变化**：预注册 canary run/log/evidence/workspace output，以及正式运行完成后的 WORKLOG append。
Worker 改了未授权路径 ⇒ **不是 SUCCESS**，立即 **`UNAUTHORIZED_SIDE_EFFECT`**（哪怕任务内容很好）。

## 15. 执行顺序

contract → inputs+checker → ZERO-CALL preflight → targeted controls → full regression →
freeze(`results/2-2-canary-freeze.json`) → 确认 `real_provider_calls == 0` →
**唯一一次** `run_real_provider_canary.py` → frozen checker → filesystem/authority/call audit →
verification artifact → WORKLOG append-only → **STOP**。

## 16. STOP 条件

`REAL_TEAM_NOT_CONFIGURED` / `SECRET_EXPOSURE_BLOCKER` / `REAL_WORKER_SANDBOX_NOT_PROVEN` /
`CANARY_PREFLIGHT_REGRESSION` / `CANARY_MEMO_REPLAYED_CRITICAL_ROLE` / `CALL_BUDGET_EXCEEDED` /
`UNAUTHORIZED_SIDE_EFFECT` / `RECOVERY_REQUIRED` / `WORKFLOW_FINGERPRINT_DRIFT_DURING_RUN` /
`CANARY_FREEZE_DRIFT`；以及 DISPUTED / INVALID / BLOCKED 都可作为正式结果。
**BLOCKED 不是"再跑一次"的许可。**

## 17. 分层失败命名

planner invalid → `REAL_PROVIDER_DISPATCH_REJECTED`；worker contract fail → `REAL_PROVIDER_WORKER_BLOCKED`；
review reject → `REAL_PROVIDER_REVIEW_BLOCKED`；provider transport exhausted → `REAL_PROVIDER_TRANSPORT_FAILURE`；
VDC 合法 DISPUTED → `REAL_PROVIDER_VDC_GATE_OBSERVED`（此时**不得**写 control-path observed，因为执行链没走完）。
不要把一切失败都写成"模型失败"。

## 18. 允许的最高结论

> `REAL_PROVIDER_AUTONOMOUS_CONTROL_PATH_OBSERVED`
> A frozen, single-run canary observed real-provider cognitive roles pass through the existing
> deterministic VDC, dispatch, execution, review, and terminal-control boundaries without
> human stage-by-stage intervention.

**只允许说 "observed in one controlled canary"。** 不允许：production ready /
real-provider reliability proven / exactly-once / parallel / multi-worker / OpenHarmony execution proven /
competition system complete。

## 19. 禁止事项

parallel workers / dynamic DAG / online learning / manager Agent / bidding / token optimization /
context optimization / reset tuning / cache tuning / threshold tuning after outcome / prompt tuning after
first real call / reviewer weakening / retry-until-success / OpenHarmony UI / real device / PPT /
competition packaging。**绝不写 `D:\OH-CoBid-Lite`。**

## 20. 科研纪律

> **第一次真实运行失败，也比"调到成功为止"的漂亮截图更有价值。**

要回答的不是"能不能跑绿"，而是：**在已冻结的系统规则下，真实模型第一次被接入后，这家公司会发生什么。**
完成一次正式 canary 后**立即停机**，不自行开启第二次真实 run。
