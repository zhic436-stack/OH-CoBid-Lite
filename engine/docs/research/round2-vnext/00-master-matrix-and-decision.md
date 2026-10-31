# 第二轮五题借鉴 · 总矩阵与决策图

> 原名：`00-总矩阵与决策图.md`（2026-11-01 改名为 ASCII，内容未变）

**性质**：研究文档。本轮只研究、只给架构结论，**未改动任何代码**。
**状态**：2026-09-24 经用户批准，正式作为 CoBid Team OS vNext 的**架构基线**落盘。
**目录**：`docs/research/round2-vnext/`（本文 + `cards/01..05`）

**证据等级定义**

| 等级 | 含义 |
|---|---|
| SOURCE VERIFIED | 读到实现或声明源码，能给出仓库路径 + 文件 + 类/函数名（本轮多数条目达到此级）|
| DOC VERIFIED | 只读到官方文档，未与源码交叉核对 |
| README ONLY | 只有 README / 目录结构，**不得冒充源码证据** |
| UNVERIFIED | 未读到；**不得作为结论依据** |

---

## 一、交付物 A：五题索引与证据等级

| 题 | 上游 | 最硬的一条（可引用） | 证据等级 | 必须降级 / 不得引用 |
|---|---|---|---|---|
| T1 | vLLM v1 + SGLang | prefix cache 是**从第 0 个 token 起递归链式的块哈希**（`hash_block_tokens` = 父块哈希 + 本块 token + extra_keys），早段一字节变动其后全 miss；SGLang 用 radix tree，段中命中可 `_split_node` | **SOURCE VERIFIED**（`kv_cache_utils` / `block_pool` / `scheduler` / `radix_cache` / `schedule_policy`）| 供应商真实块大小、命中折扣、是否按缓存读计价、`prefix_replay_tokens` 取值 = **UNVERIFIED**；`docs.vllm.ai` 被 Cloudflare 拦，只核到仓库内 md |
| T2 | DSPy + AFlow | ① 只有成功 trace 进样例，失败样本另立验证集；② 一次一处修改 + 拒绝重复尝试；③ **AFlow `evaluator.py:37` 返回 avg_cost，但 `data_utils._load_scores:171` 只按 score 排序，cost 被记录却从不参与选择** | 机制条目 **SOURCE VERIFIED** | 外部 `gepa` 包内部、AFlow 是否真用 MCTS、`objective_scores` 是否参与选择 = **UNVERIFIED** |
| T3 | Letta + Mem0 | ① 写入前先检索 + ADD/UPDATE/DELETE/NONE 四选一；② 硬字符预算**超限只报错不截断**；③ 记忆隔离无沙箱时 **fail closed** | mem0 `main.py`/`prompts.py` + letta-code 三个 ts = **SOURCE VERIFIED** | **Letta 主仓（memory blocks / archival / recall）＝ README ONLY**；Mem0「省 90% token」未核 arXiv 2504.19413 |
| T4 | AgentScope | **注册数 ≠ 调用数**：席位由 `TeamCreate`/`AgentCreate` 运行时现建、任务结束即散；`state/_task.py::Task` 的 `blocked_by` 是一等公民 | ①–⑥ **SOURCE VERIFIED** | `message_bus/*`、`_manager/_scheduler/*`、8 种 workspace 后端、`storage/*` = **UNVERIFIED**（GitHub 未认证 API 60 次/时打满），只见源码树路径 |
| T5 | OpenHarmony 官方源码 | **ArkTS 真通道 = `@ohos.distributedsched.abilityConnectionManager`（since 18）/ `@ohos.distributedsched.proxyChannelManager`（since 20），两者都是应用层字节通道**；控制面硬上限 `MAX_PUSH_MSG_SIZE=4096`；`SetNodeDataChangeFlag` 是 **u16** | `session.h`、`softbus_bus_center.h`、三个 `.d.ts`、官方 sample 的 `.ets` = **SOURCE VERIFIED** | `communication_dsoftbus`/`device_qemu`/`device_manager` 仓 = README ONLY；权限分级、能否装自签名 HAP、OH 6.0.0.1 ↔ API 20 映射 = **UNVERIFIED** |

**方法论备注**：T4 的证据缺口是**平台限流造成的获取受限**（GitHub 未认证 API 60 次/时），不等于「上游没有」，因此它的 `delivery_bus` 只能判「方向可借」，不能判「实现可抄」。

---

## 二、交付物 B：Build / Borrow / Adapt / Reject

### 2.1 Build ， 上游都没有，必须自造

- **B1 硬门层本体**：`Objection Ledger → Evidence Gate → RESOLVED / DISPUTED`。五题没有一个提供替代品；且 T2/T4/T5 **不约而同**地把「分数 / 共识 / 同步状态」排除在裁决之外。
- **B2 离线 benchmark 的历史校准指标集**：T2 §10 明说成功/异议/返修/协议合规/token 效率这些指标**在 DSPy 与 AFlow 源码里都没有现成实现**。
- **B3 token 计量进入「选择函数」**（见第五节 I8）。
- **B4 family 与「分歧度」的定义与度量**：五题**全部没有 family 概念**，这是我们的原创轴。

### 2.2 Borrow ， 借设计自实现，零依赖

| # | 机制 | 来源 | 落点 |
|---|---|---|---|
| Br1 | **7 层 Context Pack 布局**（①Immutable ②Role/Family ③Task Pack ④Working State ⑤Observation Tail ⑥Artifact Ref ⑦禁项）| T1 | 新增 `context_pack.py` |
| Br2 | 成功 trace / 失败验证集二分 | T2① | `retrospective.py` |
| Br3 | 一次一处修改 + 拒绝重复尝试 | T2② | `offline_optimizer.py` |
| Br4 | 预算先声明，无预算即拒跑 | T2③ | `offline_optimizer.py` |
| Br5 | reply 级加权预算 + 超限**强制禁工具** | T4③ | `gateway.py` / `worker_runtime.py` |
| Br6 | 16-bit dirty flag → 拉取式切片 | T5① | `node_sync.py` + `workboard.py(board_epoch)` |
| Br7 | ≤4096 控制帧白名单 | T5② | 新增 `node_contract.py` |
| Br8 | 不透明 `bypassInfo` 式节点卡 | T5③ | `node_contract.py::node_card` |
| Br9 | 写入前先检索 + 四选一判定 | T3① | `memory_store.py` |
| Br10 | UUID→整数映射反幻觉 | T3② | `vdc_lite.py` evidence 提议解析 |
| Br11 | 记忆隔离 fail-closed | T3④ | 新增 `memory_scope.py` |
| Br12 | 逐 session 拉取式 inbox | T4②（**证据最弱 → 只做最小版**）| 新增 `delivery_bus.py` |
| Br13 | 「回调注册即长期持有」写入规范 | T5④（**0 token**）| `resource_locks.py` / `worker_runtime.py` |

### 2.3 Adapt ， 原样会伤我们，改造后才借

| # | 改造点 | 为什么必须改 |
|---|---|---|
| Ad1 | 前缀亲和调度**只在同 role、同 family 的候选内部**发挥作用 | T1 自己就把「按缓存亲和选人/配对」判为不可借，那样「便宜」会变成选哪个认知阵营的理由，侵蚀 I1/I4 |
| Ad2 | 硬字符预算 → **token 预算，且由程序算**；保留「超限只报错不截断」的失败语义 | 让模型参与算预算 = 把边界漏给模型 |
| Ad3 | 自适应席位，**组队权留在 Team Builder 程序侧** | 只借「注册≠调用」这个事实，不借 leader 中心编排（会让「谁组队/谁宣布结束」漏给模型，冲突 I3/I5）|
| Ad4 | 四层记忆：**分层规则是我们自定的**，只借隔离子系统与预算的执行手段 | Letta 主仓证据只有 README，不能把四层结构记到 Letta 名下 |
| Ad5 | 优化器用独立 family，但**禁止改 Agent Role 与 family 适配器正文** | 借 T2④ 的形状，同时守宪法第一硬约束（学习只能离线）|

### 2.4 Reject ， 明确不借

| # | 不借 |
|---|---|
| R1 | vLLM `BlockPool`/`FreeKVCacheBlockQueue`/块表/逐出（我们不做推理）|
| R2 | SGLang `page_size`/`page_aligned`/bigram view（与供应商分块耦合、不可观测，照它统一是猜）|
| R3 | 一切第三方依赖：`gepa` / `optuna` / 向量库 / embedding / 图记忆栈（纯标准库红线；Mem0 的实体合并还会抹平 family 差异）|
| R4 | AFlow 用 LLM 改写 `graph.py` 再 import 执行（生成可执行代码且无 invariant 门 → 破坏 I3/I6）|
| R5 | 一切 judge / consensus / manager / reducer 收敛语义（T1/T3/T4/T5 四张卡同向）|
| R6 | **跨节点共享可写状态**：DDS / distributedKVStore 自动同步 + `on('dataChange')`（所有节点看到同一份最新结论 → 直接消灭盲审 I4，且「谁是真相」含糊 → I6 风险）|
| R7 | `startAbility(deviceId)` 远端拉起（对端失去执行控制权 → 冲突 I3）|
| R8 | 提示级门控（AgentScope PlanNotebook 靠 hint message 驱动，弱于九条机械校验）|
| R9 | `asyncio.gather` 无背压并发（10 席同打网关，与 cooldown、资源锁冲突）|
| R10 | 拿 `objective_scores` / 成功率当最终裁决（分数只能排序）|
| **R11** | **拒绝「为了便宜而改变 family / role / 盲审结构」；允许成本、token 效率、缓存亲和在硬约束之后的同等级候选中参与排序。** |
| R12 | AFlow `format_experience` 把 success 与 failure 都写成 "Absolutely prohibit" 的含混经验表述 |
| R13 | Letta **unattended memory subagent 自动改写记忆**（AI 干完活当场改自己 → 违反学习只能离线）|
| R14 | 模型驱动的 UPDATE/DELETE 合并作用于 Company Memory（低置信会覆盖高置信；CM 只由程序追加/标 `superseded`，**永不 delete**）|

> **R11 修正说明（2026-09-24 用户裁定）**：R11 初稿曾写作「成本信号不得进入选人与配对」，与 I8 正面冲突，一边要求「token 计量必须进入选择函数」，一边禁止成本参与选择，会把「强能力 + 省钱」堵死。现按层次规则修正：**成本永远不能突破硬门，但可以在已经满足硬门的候选集合内做软排序。**

### 2.5 硬门分层与软排序（R11 的正确表述）

    能力 capability
        ↓ 硬门
    family diversity
        ↓ 硬门
    role eligibility
        ↓ 硬门
    provider AVAILABLE
        ↓ 硬门
    ────────────────────
    剩余候选中：
      历史可靠度
      token 成本
      延迟
      memo / prefix affinity
            ↓
      仅作 soft tie-break

---

## 三、交付物 C：vNext 架构图

    ╔══════════ 离线层（只读 Run History，生产路径永不连接） ══════════╗
    ║  run_store 台账 ──► retrospective.py ──► offline_optimizer.py ──► workflow_registry.py
    ║    (事实记录)       (成功trace/失败验证集)   (预算+一次一处修改+去重)   (版本+checksum+rollback)
    ║                          │
    ║                          └──► 候选 artifact：仅 intake 规则 / DAG 模板 /
    ║                               Context Pack 组成 / Repair Ticket 模板
    ║                               硬门①：benchmark 通过
    ║                               硬门②：family 分歧度非回归（分歧降即拒）
    ╚═══════════════════════════════════════════════════════════════════╝
                                       ▼ 只换 artifact 文本，不换调用结构
    ╔════════════════════ 在线层（生产） ════════════════════════════════╗
    ║  Team Builder ── Adaptive Team Sizing
    ║     active_set = f(risk_tier, ready_nodes, objection_state)
    ║     注册数 ≠ 调用数；L1 不启 Worker
    ║        │
    ║        ├── Context Manager（context_pack.py）7 层布局 + prefix_diag
    ║        │     ①Immutable ②Role/Family ③Task Pack ④Working State
    ║        │     ⑤Observation Tail ⑥Artifact Ref ⑦禁项
    ║        │     ※ ①只放协议/合同；②承载 family 立场；盲审期 ③④⑤ 逐 Agent 独立
    ║        │
    ║        ├── VDC-Lite（I1..I8 的唯一裁决者，权力不下放）
    ║        │     Planner → 异构 Critic 盲审 → Objection Ledger → Evidence
    ║        │     → Verifier → 定向修订 → LOCK_RESOLVED / LOCK_DISPUTED
    ║        │
    ║        ├── Memory Layers（memory_store.py）+ 隔离（memory_scope.py）
    ║        │     CM / RM / FM / AM；升 CM 需过 P1..P5
    ║        │     单模型犯错只进 FM；CM 永不 delete；AM 有 maxCharacters
    ║        │
    ║        ├── Execution：planner_dispatch → workboard → resource_locks
    ║        │      → workspace → worker_runtime → review_gate
    ║        │      + delivery_bus.py（拉取式 inbox，最小版）
    ║        │      + Token 硬闸：reply 预算 / task 预算 / run 预算（读 P0 台账）
    ║        │
    ║        └── OpenHarmony Node（不持裁决权）
    ║              node_contract.py：≤4096 控制帧白名单 + kind 枚举 + node_card
    ║              node_sync.py：u16 dirty flag → 拉取式 board 切片
    ║              角色：Human Interaction Terminal + Evidence Executor
    ║                    + Artifact Receiver（只读镜像）
    ║              不承担：不持 Ledger、不判 LOCK、不跑模型、不持 API key
    ╚═══════════════════════════════════════════════════════════════════╝

**新增组件清单**：`context_pack.py`、`memory_store.py`、`memory_scope.py`、`retrospective.py`、`offline_optimizer.py`、`workflow_registry.py`、`delivery_bus.py`、`node_contract.py`、`node_sync.py`。

---

## 四、交付物 D：下一阶段施工排序

> **顺序已按 2026-09-24 用户裁定修订**：Token Accounting → 解决 C-1 → Context Manager → 多 Task 项目跑通。
> 理由：省 token 已经不是后期优化，而是架构要求。Worker 实测 12,288 input 且历史重发占大头；若先做多 Task 并行再优化 Context Pack，会拿着目前最贵的 Worker 协议放大到多个任务。研究结论本身已把 Context Manager 判为「最高收益、0 新增调用」的项。

| 序 | 工作项 | 收益 | token 成本 | 复杂度 | 对主链 | OH 价值 |
|---|---|---|---|---|---|---|
| **0-1** | **Token Accounting**（token / 调用数 / memo hit / prefix stability 成为显式指标；读 P0 台账，**不读模型自报**）| 高（它是后面所有省 token 工作的**裁判**）| 0 新增调用 | 低 | 高 | 无 |
| **0-2** | **解决 C-1**：`context_pack` 显式 `pack_version`，进入 workflow fingerprint 与 model-call memo 语义；老 run 固定用老 pack | 高（前置条件）| 0 | 低 | 高 | 无 |
| **1-1** | **Context Manager**：7 层布局 + `prefix_diag.py` | **最高**（实测每步输入 792→2605、3.29×、历史重发 ≈79%）| 0 新增调用（纯重排）| 中 | 高 | 无 |
| **1-2** | **多 Task 并行整合 + 项目级最终验收**（主链最后一截）| 高 | 中 | 中 | **关键** | 无 |
| **2-1** | Adaptive Team Sizing（L1 不启 Worker）| 高（直接省掉整条 P1-C）| 0 | 中 | 高 | 无 |
| **2-2** | 反幻觉引用映射（UUID→int 等价物）| 中（堵模型伪造 evidence / 异议编号）| 0 | **极低** | 中 | 无 |
| **2-3** | Delivery Bus 最小版 | 中 | 0 | 中 | 中 | 无 |
| **3-1** | `retrospective.py` 抽取器 | 中 | 离线中 | 中 | 低 | 无 |
| **3-2** | `offline_optimizer.py`（预算 + 一次一处修改 + 去重 + 独立 family）| 中 | 离线高 | 中 | 低 | 无 |
| **3-3** | `workflow_registry.py` + benchmark 硬门（分歧度非回归）| 中 | 离线高 | 中 | 低 | 无 |
| **3-4** | 四层记忆（`memory_store` + `memory_scope`）| 中（CM 第一批来源 = Ledger 积累）| 每批 +1 次调用 | 高 | 中 | 无 |
| **4-1** | `node_contract.py`（帧白名单 + kind + ≤4096 + node_card）| 中 | 0 | 低 | 无 | **高**（纯程序、纯离线可测，**立刻固化 T5 的发现**）|
| **4-2** | `node_sync.py`（u16 dirty flag → 拉取式切片）| 中 | 0 | 中 | 无 | 中 |
| **4-3** | `transports@@ 加 `mode="oh-arkts"`（只做接缝与判据）| 中 | 0 | 低 | 低 | 高 |
| **4-4** | P1 dsoftbus 臂实际运行 3 任务 × 1 seed | 高（现在 `l4_cross_device.json` 是 loopback，**不得当跨设备引用**）| 真实调用 | 低 | 低 | **高** |


---

## 五、正式立约：I7 / I8（2026-09-24 用户批准）

### I7 — Diversity Preservation

> 多模型认知差异是系统资产。任何组队、记忆、学习、上下文和成本优化，都不得让不同 family 被系统性收敛成相同立场；同轮独立意见形成前不得读取其他 Critic 结论。

**判据载体（不是口号，是可检查的三条代码级禁令）**

1. 学习循环的候选空间只含 intake 规则 / DAG 模板 / Context Pack 组成 / Repair Ticket 模板，**不含 Agent Role 与 family 适配器正文**；
2. benchmark 把 **family 分歧度设为硬非回归约束**：分数涨而分歧降 → **拒收**；
3. 优化器自身使用**独立 family**（opt 模型 ≠ exec 模型）。

**同向禁止**：成本信号不得进入选人与配对（保护 I1/I4）；禁止跨节点共享可写状态（DDS 自动同步会消灭盲审）；首轮独立意见前禁注入他方记忆。

### I8 — Token Efficiency

> 每个进入高频路径的 token 都必须能说明用途；token、调用数、memo hit 与 prefix stability 必须成为调度和优化的**显式指标**，但只能在**硬约束之后**参与优化。

**强制分离**：`memo hit rate`（我们自己能做到的 **0 token replay**）与 `provider prefix-cache stability`（第三方供应商可能提供的缓存折扣）**必须分开报**，禁止合并成单一「缓存命中率」，不得因看到高命中率就推断一定便宜。

**软信号纪律**：历史校准指标（success rate / validated objection rate / false objection rate / 返修成功率 / 协议合规 / token 效率）只许进**候选排序与 intake 提示**，**永不进入** `registry.availability` / `role_eligibility`、`planner_dispatch` 硬门、Evidence Gate。分数只能排序，不能裁决。

---

## 六、必须先解决的冲突

### C-1（会碰冻结模块边界）

Context Pack 改变 `messages` → P0 备忘录键 `sha256(step+agent+model+family+messages)` 的语义随之改变，**resume 会误判**。
**规则**：`context_pack` 有显式 `pack_version`，进入 workflow fingerprint 和 model-call memo 语义；**老 run 固定使用老 pack，不允许新 layout 污染旧 run 的确定性重放**。

### C-2（省 token 与异质性的正面冲突）

若为提命中率让所有 family 共用同一 Context Pack，等于把 ③④⑤ 同质化。
**规则**：① 只放协议/合同，绝不放推理立场；② 承载角色 + family 立场；盲审期间 ③④⑤ 逐 Agent 独立。

---

## 七、外部条件阻塞项（不计入欠债）

- P2/P3 OpenHarmony 实机：需要 DevEco Studio + OH 真机（华为 MatePad 11 是 HarmonyOS 商用鸿蒙，**不构成 OH 真机证据**）。
- 供应商 prefix cache 的真实折扣与计价口径：属第三方能力，我们无法在本地证实。

## 八、不变量清单（当前）

| 编号 | 内容 |
|---|---|
| I1 | 异构按 family 计算，不按模型名 |
| I2 | `evidence.kind=none` 永不能让结果成为 VERIFIED |
| I3 | blocking 未解决 → `execution_allowed=False`，且只能由程序判定 |
| I4 | 同一轮 Critic 互不可见 |
| I5 | 未解决异议必须显式保留 disputed |
| I6 | 外部框架只能是下层/旁路能力，不能取得最终裁决权 |
| **I7** | **Diversity Preservation**（本轮新立）|
| **I8** | **Token Efficiency**（本轮新立）|
