# P1-A · Plan Lock -> DAG Task（只分解与验证，不执行）

> 2026-09-23 实施。**范围**：只分解与验证；**不**分配最终 Agent、**不**启动 Worker、**不**写资源锁、
> **不** claim、**不**并行、**不**做历史评分、**不**顺便加 UI。零新增第三方依赖。

## 一、交付物

| 文件 | 作用 |
|---|---|
| `planner_dispatch.py` | 分解器（最多 1 次模型调用）+ 机械校验器 + 硬门 |
| `test_planner_dispatch.py` | 17 项离线验收（硬门、结构、环、范围锚点、候选资格、约束继承、解析） |
| `p1a_dispatch.json` | 真实运行的裁决记录 |

## 二、链路与硬门

`@
LOCK_RESOLVED / execution_allowed=True
        │  （未锁定或不允许执行 -> ABORTED，且 0 次模型调用）
        v
  Decomposer（最多 1 次模型调用，复用该轮的 Planner）
        v
      Task DAG
        v
  Deterministic Validator（纯程序，机械判定）
        v
  DISPATCH_READY  /  DISPATCH_INVALID（任何一条不过 -> 不允许开工）
`@

每个 Task 的字段：`task_id / objective / deliverables / dependencies / required_capabilities /
required_tools / evidence / affected_resources / plan_refs`。

## 三、机械校验的九条

1. **schema**：字段齐全、类型正确、objective 非空、必须有 deliverables；
2. **evidence 必须可机检**：空 -> `NO_EVIDENCE`；"人工确认/人工检查"这类 -> `UNMACHINEABLE_EVIDENCE`；
3. **task_id 唯一**；
4. **dependencies 必须存在**（含自依赖检测）；
5. **DAG 无环**（Kahn 拓扑排序，成环时给出涉事节点）；
6. **capability 必须来自能力词表**（词表 = 注册表里全部模型 capabilities 的并集，当前 9 个词）；
7. **任务不得越出已锁定方案范围**：每个任务必须给出 `plan_refs`，至少一段是**方案原文**且 >= 12 字；
8. **候选 Agent 硬门**：`AVAILABLE` + `role_eligibility[worker]` 为真 + `required_capabilities` 全被覆盖
   + （若要求 tools）`supports.tools` 为真；**缺一不可**；
9. **约束不得丢失**：ledger 里状态为 `RESOLVED` 的异议（=真发生过且被修好的缺陷）必须被
   `constraint_coverage` 指派到至少一个存在的任务。

## 四、真实运行（run-dir = `real-runs/20260924-004529-6b4dee03`）

`@
[gate] run=20260924-004529-6b4dee03  planner=gpt-5.5  critics=['deepseek-chat']  verifiers=['glm-4-flash']
== P1-A 1. Decomposer（最多 1 次模型调用）==
   分解出 2 个任务
== P1-A 2. Deterministic Validator ==
   [问题] NO_ELIGIBLE_AGENT T1 没有 AVAILABLE + role(worker) 合格 + capability(coding,logic) 满足的候选 Agent
   [问题] NO_ELIGIBLE_AGENT T2 没有 AVAILABLE + role(worker) 合格 + capability(verify,reasoning) 满足的候选 Agent
P1-A 裁决 = DISPATCH_INVALID   允许开工 = False
拓扑序：T1 -> T2
`@

模型开销：1 次调用（prompt 5211 / completion 641）。

分解出来的两个任务（关键字段）：

| 任务 | 目标 | 依赖 | caps | tools | 机检证据 | 范围锚点 |
|---|---|---|---|---|---|---|
| T1 | 修正端口解析逻辑，缺键/None 用默认端口，其余转 int 并校验 0-65535 | — | coding, logic | tools | 跑 `python sandbox/check_port_fix.py`，退出码 0 且覆盖 port=0/越界/空串 | 1 段命中（74 字） |
| T2 | 验证修复覆盖 port=0、非法范围、空字符串三类缺陷 | T1 | verify, reasoning | tools | 执行 `check_port_fix.py`，返回码 0 且输出全部通过 | 1 段命中（81 字） |

除 `NO_ELIGIBLE_AGENT` 之外的**八条校验全部通过**：id 唯一、无环、拓扑序 T1->T2 成立、
capability 全在词表内、范围锚点命中、约束继承无遗留（本轮 ledger 里 4 条异议全为 REJECTED，
按定义不构成必须继承的约束，故 `constraints = []`）。

## 五、为什么是 INVALID —— 两个真实的人才库缺口（**数据决定，不是代码**）

1. **8 个模型全部 `worker: false`** —— 注册表里根本没有人被声明为能接活；
2. **8 个模型全部 `supports.tools: false`**，而分解出的两个任务都要求 `tools`。

**这正是要的行为。** 用户原话是「没有合格 Agent -> DISPATCH_INVALID -> 不允许开工，
而不是让模型说'应该有人能做'」。这一刀第一次真跑就撞上硬门，且**撞得对**：
我们确实还没有 Worker 运行时，也还没有任何模型声明工具能力。

## 六、诚实边界（这套校验挡得住什么、挡不住什么）

- **`plan_refs` 只要求「至少一段是方案原文 >= 12 字」。** T1/T2 各提交 2 段锚点、各命中 1 段（另一段是模型的转述）。
  所以它能挡住"完全无锚点的新目标"，**挡不住"锚点对但目标跑偏"**。
- **任务质量本身**（这两个任务是否真把方案拆好了）**程序不做评价** —— 那是 P1-D 交叉验收该干的事。
- 分解只跑了一次、没有做多模型对照；单次观测只能算观察。

## 七、待拍板（我不替用户决定）

是否在 `models.json` 给 gpt-5.5 / deepseek-chat 开 `worker: true`、以及是否声明 `supports.tools`。

**我的建议：先不改。** 理由是即使开了 `worker`，T1 的 `tools` 要求仍会拦住它 ——
因为**确实还没有 Worker 运行时**。让 `DISPATCH_INVALID` 保持为真话，
等 P1-C 的 workspace/executor 真能做工具调用时，再把 `worker` 与 `tools` 两个声明一起打开，
那时的 READY 才是真的 READY。
