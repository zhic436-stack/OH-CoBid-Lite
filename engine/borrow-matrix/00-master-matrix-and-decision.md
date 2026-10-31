# CoBid-Desk 借鉴矩阵 · 总矩阵与 Build/Borrow/Adapt/Reject 决策图

> 原名：`00-总矩阵与决策图.md`（2026-11-01 改名为 ASCII，内容未变）

> 研究轮（2026-09-23）。**只研究不写代码**；未改动 `D:\CoBid-Desk` 现有任何文件，未触碰冻结的 `D:\OH-CoBid-Lite`。
> 单项目原文卡片在 `cards/`。证据强度定义：`SOURCE VERIFIED` = 真读到实现该机制的源码文件；`DOC VERIFIED` = 只读到官方文档；`README ONLY` = 只有 README；`UNVERIFIED` = 未能核实。
> **硬规定：`README ONLY` 及以下的条目，采用方式不得判为「直接再用」。**

---

## 一、总矩阵

| 项目 | 核心机制 | 我们已有 | 我们缺失 | 借什么 | 不借什么 | 落到哪个模块 | 采用方式 | 证据强度 | 优先级 |
|---|---|---|---|---|---|---|---|---|---|
| **LangGraph** MIT ★42.2k | StateGraph + Checkpointer + Pregel 循环 + interrupt + Send 扇出 | vdc_lite 状态机（纯内存）、gateway 简单重试 | 跨进程持久化、HITL 闸、并行扇出 | 每步快照 + thread_id 指针 + 可重放；interrupt/resume 语义；RetryPolicy 数据化 | Graph 抽象重写 vdc_lite；channel/reducer 隐式覆盖合并；langchain-core/pydantic/serde | `run_store.py`(新增)、`gateway.py`、`vdc_lite`(前置人工闸) | 借设计自实现 | SOURCE VERIFIED | **P0** |
| **MAF** MIT ★~14k | superstep + WorkflowCheckpoint + provider Protocol + 五种编排 + Magentic | gateway 的 provider 抽象、team_builder 组队 | 跨进程持久化、分解调度 | checkpoint 的「图指纹 + 前一检查点链」；superstep 边界落盘；speaker selection 与参与者解耦；Protocol 式最小 provider 契约 | Workflow/Executor/WorkflowContext 类型体系；**group chat / Magentic 的 manager 收敛语义**；pydantic+msgspec+asyncio | `run_store.py`、`scheduler`、`gateway.py` | 借设计自实现 | SOURCE VERIFIED（checkpoint）；编排总览为 DOC VERIFIED | **P0** |
| **CrewAI** MIT ★58.9k | Flow（确定性骨架）/ Crew（步骤内自治）两层 + FlowPersistence + guardrail + 委派即工具 | team_builder、vdc_run、vdc_lite | Plan Lock 后调度、持久化、任务粒度契约 | **Flow/Crew 分层**；持久化契约（每步落盘可 resume）；Task expected_output + guardrail 校验点；委派做受限工具（白名单 + 程序裁决） | **hierarchical manager 单点裁决**；用模型名字符串配置模型（无 family）；pydantic v2+chromadb+openai+instructor+otel | `planner_dispatch.py`(新增)、`team_builder`(白名单校验) | 借设计自实现 | SOURCE VERIFIED | **P1** |
| **MetaGPT** MIT ★70.6k | 角色流水线 + 共享消息总线 + Plan/Task DAG + Team.serialize + RunCode | team_builder、vdc_lite、gateway、registry、vdc_run | Lock 后分解调度、持久化、Worker 执行层、认领 | Plan/Task + dependent_task_ids + 拓扑排序；Team.serialize 存档；Message 三字段路由；RunCode subprocess | **全体共用无界 history 总线（破坏盲审）**；固定角色流水线（替换 VDC 裁决）；Review 类动作（乐观单人复核、无 blocking 门禁） | `planner_dispatch.py`、`run_store.py`、`workspace.py` | 借设计自实现 | SOURCE VERIFIED | **P1** |
| **Cumora** MIT ★3.9k | 原子认领（UPDATE+WHERE+rowCount）+ 只前进状态机 + 租约选举 + hold-token | registry、team_builder、vdc_lite、vdc_run；认领/看板=无 | 并行施工认领与防撞车、执行状态机 | **单 UPDATE + WHERE + rowCount 认领 + stale 抢占**；认领即改状态、状态只前进；认领行=持久化选举记录 + 租约；hold-token（bypass 必须是对已展示状态的确认） | 整套 Postgres+Redis+Express+K8s+FUSE；把 prompt 当协调机制（soft gates erode）；**通用非交付物 claim（Cumora 自己已删）** | `workboard.py`(新增) | 借设计自实现 | SOURCE VERIFIED | **P1** |
| **OpenHands** MIT ★89k | 事件流（一事件一文件+parent 链）+ 资源锁 + 池化终端 + Docker workspace | gateway、vdc_run；异构/异议/Lock 无对应 | Worker 执行层、持久化、防撞车、可回放日志 | **resource_lock_manager 的按资源 key FIFO 锁 + 排序获取防死锁 + 超时**（纯 Python，最贴我们栈）；EventLog 一事件一文件 + parent 链；池化终端会话；workspace 生命周期接口 | 整套 Agent Server+REST+前端；litellm/pydantic/fastmcp（Python≥3.12）；**用事件流回放决定执行许可** | `resource_locks.py`、`event_log.py`、`workspace.py`(均新增) | 借设计自实现 | SOURCE VERIFIED | **P1** |
| **CAMEL** Apache-2.0 ★17.7k | Workforce 编排 + TaskChannel/Packet 四态 + RecoveryStrategy 五策略 + Snapshot | team_builder、vdc_lite 盲审 Critic（强于 CriticAgent）、gateway 重试（弱于它） | Lock 后分解调度、认领防撞车、快照持久化、恢复策略枚举 | Packet 四态状态机；RecoveryStrategy 枚举；WorkforceSnapshot 结构；BaseNode+Worker 骨架 | **LLM 自主分派**（破坏 family 异构）；**CriticAgent「选一个」+ critic_in_the_loop**（投票/Judge 做法）；pydantic/httpx/openai + 全异步 | `planner_dispatch.py`、`workboard.py` | 借设计自实现 | SOURCE VERIFIED | P2 |
| **FreeLLMAPI** MIT ★28.3k | 四维配额账本 + 冷却阶梯 + least-remaining key + 并发 lease + Fusion | gateway 的统一调用与错误分类、registry 的 cooldown/DEGRADED | key rotation、per-key 四维配额、跨 provider failover、provider 级共享配额池 | 四维配额账本（RPM/RPD/TPM/TPD，滑动分钟 + UTC 日界，落 SQLite）；冷却阶梯 + 探测式提前恢复；least-remaining key 选择；acquireLease/releaseLease | **Fusion panel+judge 的 judge 合成**（裁判吞异议）；**Thompson bandit 自动挑"最优模型"**（破坏 family 异构）；自更新签名目录 + Premium | `gateway.py`（配额/key rotation/failover）、`registry.py`（冷却阶梯/余量信号） | 借设计自实现 | **DOC VERIFIED**（配额/冷却来自架构文档；fusion.ts 只读前 2.5KB） | P2 |
| **Ponytail** MIT ★~144.9k | 7 级阶梯 + 不可简化清单 + `ponytail:` 标注 + `--selftest` 仪器自检 | 无（最接近是 Evidence Gate 与 LOCK_DISPUTED，精神同源） | 执行阶段极简约束；「不许省」目前只是提示词期望、无可机检判据 | 7 级阶梯；`ponytail:` 简化标注（让刻意简化成为 Critic 可开异议的显式声明）；不可简化清单→Evidence Gate 机检项；--selftest 先验仪器 | 把 LOC/最短 diff 当硬判据（其自家数据显示会掉 path-traversal 守卫）；Node 生命周期钩子；LLM judge 当运行时判据 | `exec_policy.py`(新增) + Evidence Gate 机检项 | 借设计自实现（**借结构、自行重述、注明来源**） | SOURCE VERIFIED（SKILL.md 原文） | P3 |

---

## 二、跨项目收敛信号（比任何单家 README 都强）

**收敛点 1：Per-step 持久化 + resume ， 四家独立做了同一件事**
MAF（superstep 边界 + WorkflowCheckpoint）、LangGraph（每步快照 + thread_id 指针）、CrewAI（每个 Flow 方法完成即 save_state）、MetaGPT（Team.serialize）。
→ 结论：**形状已被市场验证，不必再论证该不该做；我们只需用自己的 30 行 + sqlite3/json 实现。**

**收敛点 2：认领/防撞车的权威必须是程序，不是 Agent**
Cumora（rowCount 是唯一裁判）、OpenHands（锁管理器）、CrewAI（委派即受限工具，程序裁决执行）、CAMEL（TaskChannel 状态机）。
→ 与我们「模型只能提议证据、程序判合法性并执行」是同一权力结构，可近乎零翻译落地。

**收敛点 3：恢复/重试策略要数据化，不要硬编码**
CAMEL 的 RecoveryStrategy 枚举、LangGraph 的 RetryPolicy NamedTuple。

**收敛点 4（反面）：所有"看起来很聪明"的收敛机制，都是把结束权交给角色**

| 项目 | 旗舰机制 | 为什么不能进 |
|---|---|---|
| FreeLLMAPI | Fusion panel+judge | judge 合成 = 裁判吞异议 |
| CAMEL | CriticAgent「从候选选一个」+ critic_in_the_loop | 投票把「反对必须被解决」退化成打分 |
| MAF | group chat / Magentic manager | **manager 可自行宣布完成** |
| CrewAI | hierarchical manager 单点裁决 | manager 自行判定任务完成 |
| MetaGPT | Review 类动作 | 乐观单人复核、**无 blocking 门禁** |

**收敛点 5（反面）：全局可见的共享会话流会摧毁盲审**
MetaGPT 的无界 history 总线（保序、可追溯，但第二个 Critic 会读到第一个的结论）；LangGraph 的 channel/reducer 隐式覆盖（与「未解决必须显式保留 disputed」冲突）。

**收敛点 6：九个项目里没有任何一个区分「模型」和「模型族」**
CrewAI 用模型名字符串、MAF 用 provider 包、CAMEL 靠 LLM 自主分派。
→ 硬约束①（异构按 **family** 算）**在这批成熟项目里没有对应物可借**，它是我们自己造的，没人能用"某框架已经做了"来质疑它。

---

## 三、Build / Borrow / Adapt / Reject 决策图

### BUILD（自己造 ， 我们的差异化，外部无可借）
- **B1** Objection Ledger 六状态 + TERMINAL / NEEDS_ATTENTION 分离 ， `vdc_lite.py`（已有）
- **B2** Evidence Gate：模型只提议、程序判合法性并执行 ， `vdc_lite.py`（已有）
- **B3** 按 family 判异构 + 档位化组队（不足就降级并标记，绝不假装有异构） ， `registry.py`/`team_builder.py`（已有）
- **B4** LOCK_RESOLVED / LOCK_DISPUTED：**结束条件由程序判** ， `vdc_lite.py`（已有）
- **B5** Plan Lock 后的「任务 → 能力 → 模型」分派规则：**硬约束先筛选，历史表现只能做软排序，绝不能覆盖硬约束** ， 新增
  - 第一层 capability 满足？ → 第二层 family 异构满足？ → 第三层 role_eligibility 满足？ → 第四层 provider AVAILABLE？
  - 只在**剩余候选**里，用 历史成功率 / 有效异议率 / 成本 / 延迟 做 tie-breaker
  - 禁止出现：「GPT 历史分高，所以无视 family 要求继续选 GPT」
  - 说明：不禁止历史分数（否则会把「历史校准」能力堵死），禁止的是**它越过硬约束**。
- **B6** 异议跨轮/跨 Critic 合并去重（**必须显式，不得用 reducer 隐式覆盖**） ， `vdc_lite` 扩展

### BORROW（借设计自实现 ， 纯标准库，零新依赖）

| ID | 内容 | 形状来源 | 证据强度 | 落点 | 额外 LLM 调用 |
|---|---|---|---|---|---|
| C1 | 每步落盘 + run_id 指针 + resume（含「已完成 step 跳过」防重放重计费） | MAF / LangGraph / CrewAI / MetaGPT 收敛 | SOURCE VERIFIED | 新增 `run_store.py` | 0 |
| C2 | 按资源 key 的 FIFO 锁 + 排序获取防死锁 + 超时 | OpenHands | SOURCE VERIFIED | 新增 `resource_locks.py` | 0 |
| C3 | 原子认领（UPDATE+WHERE+rowCount）+ 状态只前进 + stale 抢占 + 租约 | Cumora | SOURCE VERIFIED | 新增 `workboard.py` | 0 |
| C4 | Packet 四态状态机 + RecoveryStrategy 枚举 | CAMEL | SOURCE VERIFIED | `workboard.py` / `run_store.py` | 0 |
| C5 | 配额账本（四维）+ 冷却阶梯 + least-remaining key + 并发 lease | FreeLLMAPI | DOC VERIFIED（**如需升到 SOURCE 需补读 ratelimit.ts / cooldown-probe.ts**） | `gateway.py` / `registry.py` | 0 |
| C6 | Plan Lock 后 DAG 分解 + 拓扑排序 | MetaGPT | SOURCE VERIFIED | 新增 `planner_dispatch.py` | **1 次 Planner 调用** |
| C7 | 7 级阶梯 + 不可简化清单（**必须插「证据与校验不许省」例外**） | Ponytail | SOURCE VERIFIED | 新增 `exec_policy.py` | 0 |
| C8 | 事件日志：一事件一文件 + parent 链 + 长度标记重同步 | OpenHands | SOURCE VERIFIED | 新增 `event_log.py` | 0 |
| C9 | RetryPolicy 数据化（backoff / max_attempts 参数化） | LangGraph | SOURCE VERIFIED | `gateway.py` | 0 |
| C10 | workspace 生命周期接口（start/health/pause/resume/cleanup），照接口自实现，**不引 Docker** | OpenHands | SOURCE VERIFIED | 新增 `workspace.py` | 0 |

### ADAPT（薄适配 ， 经 2026-09-23 修正后仅剩 A2）
- **A1（按用户 2026-09-23 修正）** **不直接复制 Ponytail 的文本**。改为：**借它的规则结构（7 级阶梯的次序与"何时不许简化"的分类），用我们自己的话重述成 CoBid 的 `exec_policy.py`，并在文件头注明设计来源（Ponytail, MIT）**。
  - 理由：① 直接复制要连带承担许可证/版权声明义务；② 自己重述才能名正言顺地加入我们的条目，**测试不可精简 / Evidence 不可精简 / 安全检查不可精简 / blocking objection 的修复不可精简**。
  - 因此 ADAPT 一栏里不再保留「直接再用文本」，**全表统一为「借设计自实现」**。
- **A2** MAF 的 Protocol 式最小 provider 契约 → `gateway.py` 现有 envelope 已接近，只需把契约**显式化**（为将来 failover 留接缝）。

### REJECT（明确不要）
- **R1 一切 judge / consensus / manager 收敛语义**：FreeLLMAPI Fusion、CAMEL CriticAgent、MAF group chat & Magentic、CrewAI hierarchical、MetaGPT Review 动作。理由：**它们会让"谁宣布这件事结束了"从程序漏到提示词。**
- **R2 全局共享会话总线**：MetaGPT 的 history。理由：破坏「同一轮 Critic 互不可见」的盲审不变量（有单测钉住）。
- **R3 隐式 channel / reducer 覆盖合并状态**：LangGraph。理由：与「未解决异议必须显式保留为 disputed」直接冲突。
- **R4 把 prompt 当协调 / 门控机制**：Cumora 的 GLANCE_YIELD_RULES（作者自述 soft gates erode）。理由：`execution_allowed` 必须是程序判定。
- **R5 任何全框架依赖**：pydantic / asyncio / litellm / fastmcp / chromadb / otel ， **九个项目无一值得引**。全部走「借设计自实现」。
- **R6 用分数或模型名选 Critic**：FreeLLMAPI 的 Thompson bandit、CrewAI 的模型名字符串。理由：破坏硬约束①。
- **R7 用外部事件流回放决定执行许可**：OpenHands。理由：动摇硬约束③。
- **R8 非交付物的通用 claim**：Cumora 自己已删除（`cli.ts:5528-5543`）。理由：会变成抢回合/插队。

---

## 四、下一阶段架构建议（只设计，不实现）

`@
用户目标
  │
[1] 模型人才层   gateway.py + registry.py          (已有 · 嫁接 C5 配额/冷却/key rotation)
  │
[2] 动态组队层   team_builder.py                     (已有 · 自造 · 加委派白名单校验)
  │
[3] 方案协商层   vdc_lite.py  ── Objection Ledger     (自造 · 不可动 · 只加 Evidence Gate 前置人工闸)
  │                            └─ Evidence Gate
  │                            └─ LOCK_RESOLVED / LOCK_DISPUTED
  ├── Plan Lock ────────────────────────────────┐
  │                                             │
[4] 状态/流程层   run_store.py                      (新增 · C1：每步快照 + run_id 指针 + resume)
  │
[5] 分解调度层   planner_dispatch.py                (新增 · C6：DAG 分解 + 拓扑排序)
  │
[6] 认领/防撞车   workboard.py + resource_locks.py   (新增 · C3 + C2 + C4)
  │
[7] Worker 执行层 workspace.py + event_log.py        (新增 · C10 + C8)
  │              exec_policy.py                      (新增 · C7 极简实现策略)
  │
[8] 交叉验收     回到 [3] 的 Evidence Gate 复校       (自造 · 再用已有)
`@

**层次归属与自造/嫁接对照**

| 层 | 模块 | 自造 / 嫁接 |
|---|---|---|
| 模型人才层 | gateway.py + registry.py | 已有；嫁接 C5（FreeLLMAPI 形状） |
| 动态组队层 | team_builder.py | **自造**（B3）；嫁接委派白名单（CrewAI） |
| 方案协商层 | vdc_lite.py | **自造**（B1/B2/B4/B6）；嫁接 interrupt 语义（LangGraph） |
| 状态/流程层 | run_store.py | 嫁接（C1，四家收敛形状） |
| 任务分解与调度层 | planner_dispatch.py | 嫁接（C6 + C4，MetaGPT/CAMEL 形状） |
| Worker 执行层 | workspace.py / event_log.py | 嫁接（C10/C8，OpenHands 形状） |
| 认领与防撞车 | workboard.py / resource_locks.py | 嫁接（C3/C2，Cumora/OpenHands 形状） |
| 极简实现策略 | exec_policy.py | 薄适配（A1，Ponytail MIT 文本） |
| Provider 聚合/failover | gateway.py | 嫁接（C5/C9，FreeLLMAPI/LangGraph 形状） |

**优先级（按「1 人 1 机 + 答辩不能现场崩」排序）**
- **P0** C1 每步持久化与恢复 ， 当前最痛的洞：**进程死 = 整轮 run 丢**，且答辩现场最不能崩；四家收敛形状，实现成本最低。
- **P1** C3 认领 + C2 资源锁 + C4 状态机 ， 并行施工的前提；Cumora 与 OpenHands 两种实现可合流（用 OpenHands 的锁语义 + Cumora 的"状态只前进"）。
- **P1** C6 Plan Lock 后分解与调度 ， 现在 Lock 之后没有下一步，链条是断的。
- **P2** C5 配额/key rotation/failover ， 目前只有 3 个 family 可用，failover 是对稀缺性的对冲。
- **P3** C7 极简策略 + A1 文本适配 ， 影响执行质量，但不阻塞流程。

**每层都要带的不变式（回归测试逐条钉住）**
- **I1** 异构按 family 算，不按模型名算
- **I2** `evidence.kind = none` 的异议永远不能让结果成为 VERIFIED，最高 REVIEWED
- **I3** 存在 blocking 级未解决异议 → `execution_allowed = False`，且**只能由程序判**
- **I4** 同一轮 Critic 互不可见（盲审）
- **I5** 未解决的异议必须**显式保留为 disputed**，不得被 judge / manager / reducer 吞掉
- **I6** **任何外部框架只能成为 VDC 的下层能力或旁路能力，不能取得最终裁决权**

---

## 五、最终问题的一句话回答

> **自己造的**：Objection Ledger、Evidence Gate、family 异构判定、LOCK_RESOLVED/LOCK_DISPUTED、Plan Lock 后的分派规则、异议合并 ， 这六样在九个成熟项目里**没有对应物**，是我们的差异化本身。
> **直接借设计的**：每步持久化与恢复、资源锁与认领、Packet 状态机与恢复策略枚举、DAG 分解与拓扑排序、配额账本与 failover、极简实现阶梯、事件日志 ， 形状都被市场验证过，我们自己写，**不引一个依赖**。
> **直接再用文本的**：只有 Ponytail 的 MIT 规则集（纯 Markdown、零运行时依赖）。
> **明确不要的**：一切 judge / consensus / manager 收敛语义、全局共享会话总线、隐式 reducer 覆盖、prompt 级门控、任何全框架依赖、按分数选 Critic、用事件流决定执行许可、非交付物的通用 claim。
