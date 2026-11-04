# 术语表

这个仓库有几组自造的词，读文档时会反复遇到。每条给一句白话，并指向**定义在哪**。

## 核心概念

| 词 | 一句话 | 深入定义 |
|---|---|---|
| **Bid** | 一个 Agent 对某个任务的报价：`bid`（它认为自己的答案有多好）、`confidence`（有多确定）、`estimated_cost`、`reason`。多个 Bid 按 `Score = αB + βC − γCost` 排序，选出执行者 | [`PROTOCOL.md`](../PROTOCOL.md) 三、数据结构 |
| **异议（Objection）** | 对某个结论的正式反对，**必须带可重算的证据**才能进入门控。没有证据的反对只是意见，不改任何状态 | [`PROTOCOL.md`](../PROTOCOL.md) |
| **VDR** | Verifiable Disagreement Resolution，异议的完整生命周期状态机。它不是「多讨论几轮」，是让异议**能约束最终执行** | [`FIVE-LAYER-STACK.md`](../FIVE-LAYER-STACK.md) 第 4 层 |
| **`lock_disputed`** | 一个具体的决策值：**有异议没走完验证，所以这个结论锁不上、不许执行**。它不是错误码，是正常出口 | [`PROTOCOL.md`](../PROTOCOL.md) |
| **交叉检查** | 每个 Agent 的答案由别的 Agent 按同一套规则重算一遍；对不上就产出异议。**这是异议的来源** | [`ATTRIBUTION-SPLIT.md`](../results/ATTRIBUTION-SPLIT.md) |
| **一行依赖** | 另一个包名的应用只写一句 `file:` 依赖，就接入整套协议与门控，自己一行协议实现都不写。仓库里的复现工程是 `ohos-app-reuse-fixture/` | [`REPO-LAYOUT.md`](../REPO-LAYOUT.md) |

## 异议的状态

`OPEN → VERIFYING → VALIDATED / REJECTED / SUSPENDED → ARCHIVED`，
只有走到 `RESOLVED` 才解除阻断。

| 状态 | 含义 |
|---|---|
| `OPEN` | 刚提出，还没开始验证 |
| `VERIFYING` | 正在用证据核对 |
| `VALIDATED` | 证据成立 —— 这条异议有效，继续挡锁 |
| `REJECTED` | 证据不成立 —— 这条异议无效 |
| `SUSPENDED` | 严重度高但**说不清**（证据不足以判定）—— 锁不上，等人补证据 |
| `RESOLVED` | 真的解决了 —— **唯一能解除阻断的出口** |
| `ARCHIVED` | 归档 —— **不解除阻断**，因为放弃不等于解决 |

## 统计口径

| 词 | 一句话 | 出处 |
|---|---|---|
| **错答进入执行的比率** | 分母是**全部运行**；分子是「答案错、且决策仍允许执行」的次数。`0.0000` 表示没有一次错答案被执行 | [`RESULT-SCOPES.md`](../results/RESULT-SCOPES.md) |
| **口径** | 一个数字的「分母是什么、统计对象是谁、怎么聚合」。同一个值换口径就不是同一个东西，所以文档里凡给数字都标口径 | [`RESULT-SCOPES.md`](../results/RESULT-SCOPES.md) |
| **假杀 / 误拦** | 校验器把**正确答案判成错**。比漏检致命 —— 漏检让错误通过，假杀让正确的东西被否掉 | [`NO-EXPECTED-VALIDATION.md`](../safety/NO-EXPECTED-VALIDATION.md) |
| **可执行覆盖** | 校验器能给出判定（而不是「判不了」）的比例。判不了就标 `unprovable`，不硬判 | [`NO-EXPECTED-VALIDATION.md`](../safety/NO-EXPECTED-VALIDATION.md) |
| **历史校准** | 按各节点**过去的表现**修正它的 Bid 分值 | [`ATTRIBUTION-SPLIT.md`](../results/ATTRIBUTION-SPLIT.md) |
| **探索配额** | 留一部分调度机会给非最优的 Agent，避免永远只选同一个。默认开启 | `src/ohcobid/baselines/cobid.py` |
| **单核当量** | `cpu_times` 差值 ÷ 墙钟 × 100。100% = 占满一个核。92~97% 说明框架本体是**单线程 CPU 密集**，没靠并行 | [`RESOURCE-BENCHMARK-2026-10-30.md`](../evidence/RESOURCE-BENCHMARK-2026-10-30.md) |

## 故障分类（F1–F5）

| 类 | 名称 | 严重度 | 是否阻断 |
|---|---|---:|---|
| F1 | Schema Error（缺字段、类型错） | 0.9 | 阻断 |
| F2 | Empty（空答案） | 1.0 | 阻断 |
| F3 | Execution Error（对端在但执行失败） | 0.3 | 不阻断 |
| F4 | Semantic（语义不成立） | 0.9 | 阻断 |
| F5 | Unreachable（对端不可达） | 1.0 | 阻断 |

**F3 与 F5 分开是这套设计的关键**：把「他没做」和「他没收到」混在一起，一次网络卡顿就会被当成对方失职。

## 工程用语

| 词 | 一句话 |
|---|---|
| **闸门** | `tools/` 下的自动检查。49 项，零 API，约 190 秒。`python tools/presubmit.py` |
| **预登记** | 实验跑之前先把判据写死，跑完不改。防止事后挑好看的口径 |
| **闭包审计** | 一次完整跑之后，用只读方式逐项复核 R1–R11 是否真的都成立（`engine/EVIDENCE-RUNS/r191/`）|
| **`unprovable`** | 校验器明确表示「这个我判不了」。**不是失败，是诚实的第三态** |
