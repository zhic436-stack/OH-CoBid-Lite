# 1-1 v2 方案设计：Stable Prefix / Dynamic Suffix

> 原名：`1-1-v2-方案设计.md`（2026-11-01 改名为 ASCII，内容未变）

> 状态：**D1–D4 已裁定（2026-09-25）；v2a 已取消；下一步 = 零成本仪器标定。**
> §11.0 = 对本报告一处论证的**更正**（一条结论降级为 UNVERIFIED）；§13 = L3 方向性约束；§14 = 记忆分层规则。
> 发令原文要点（2026-09-24）：只研究 Stable Prefix / Dynamic Suffix；不调 W/N、不改 Worker 行为目标、不修 unrelated bug；
> 固定轨迹 replay 负责测 token/缓存结构，真实 canary 负责测行为影响；⑤ 坚持 recency-first；
> 新增 stable_prefix_tokens / stable_prefix_ratio / first_dynamic_message_index / dynamic_suffix_tokens。

---

## 0. 本次边界

| 项 | 决定 |
|---|---|
| 研究对象 | 仅 ①②③ 与 ④⑤⑥ 的**分区与边界**（Stable Prefix / Dynamic Suffix） |
| 不做 | 不动 W/N（`context_policy.json`）；不改 Worker 探索权限与行为目标；不修 `locks.db` 默认落 workspace 的 bug；不删 v1 |
| 测量装置 | A = 固定轨迹离线 replay（0 次模型调用）；B = 真实 canary（2 次调用） |
| 硬约束 | 一个实验只回答一个问题；A 不得用来推断行为；B 不得用来判定成本 |

---

## 1. 先纠正一个计数口径：v1 的 `pstab=0.243` 不是"token 稳定率"

这一节是 v2 的起点，因为它决定了 v2 到底要改什么。

**代码证据**（`context_manager.py`）：

- L317-321：`prefix_hashes = [sha256(每条消息的 content)]`，逐条哈希。
- `token_account.py:24`：`estimated_prefix_stability ， 相邻调用的**最长公共前缀消息数** ÷ **本次消息数**`。

即 **pstab 是"消息条数"口径，不是 token 口径**。

**解析复算（可逐位核对）**：

legacy 第 k 次调用的消息数 = `2k`（system + brief + 2×(k−1) 对），与上一次调用的最长公共前缀 = `2(k−1)` 条，
所以 ratio(k) = (k−1)/k。

| 臂 | 调用数 | 逐对 ratio | 均值 | 实测记录 |
|---|---|---|---|---|
| a1 (legacy) | 8 | 0.500, 0.667, 0.750, 0.800, 0.833, 0.857, 0.875 | **0.7546** | **0.755** |
| a2/a3 (legacy) | 5 | 0.500, 0.667, 0.750, 0.800 | **0.6792** | **0.679** |

两处**逐位吻合**（0.7546 vs 0.755、0.6792 vs 0.679），口径确认无误。

**由此得到三条结论**：

1. **legacy 的 0.679/0.755 是"分母效应"，不是优点。** 它高，是因为历史越长分母越大、而分子（公共前缀）跟着长。
   这个指标**奖励"历史无界增长"**，恰好是我们要消灭的东西。
   → **不能用 pstab 比较两套不同布局**，分母本身就是要被布局改变的量。
2. **layered 的 0.243 也不是"只有 24% 的 token 稳定"。** 机制上它恒等于 `2 / m_k`：公共前缀被**钉死在 2 条消息**
   （① system + ③ brief），第 3 条 ④ Working State 每次必变。b1 七次调用 m_k 均值约 8.2 → 0.243，量级吻合。
   按 token 口径，①+③ 占首次 prompt（≈7xx）的绝大部分，**真实稳定比例远高于 0.243**。
3. **v1 报告里"前缀稳定性退化"的表述需要修正**：退化是真的（公共前缀绝对长度从 2(k−1) 掉到 2），
   但 0.243 vs 0.755 这组数字**不可直接对比**。v2 必须改用 token 口径，并把 v1 的数字标为 `pstab_msgcount` 另行归档。

> 这一条不改任何结论方向（v1 端到端 FAIL 的判定仍然成立，它由 calls 与 input 决定，与 pstab 无关），
> 但它改掉了 v2 的靶子：**要优化的不是"这个比值"，而是"公共前缀的绝对长度"与"声明边界是否被守住"。**

---

## 2. 破除"重排幻觉"：v1 的层序其实已经很接近 v2 的目标序

**代码证据**（`context_manager.py:255-269`，v1 实际装配顺序）：

```
① system_text                      (immutable_prefix)
② role_prefix + family_prefix      ← 仅当非空才 append；**v1 传的都是空串 ⇒ v1 根本没有这一层**
③ task_text                        (task_context_pack)
④ render_state(...)                (working_state)
⑥ render_artifacts(...)            (artifact_references)   ← 无 refs 时不发
⑤ kept pairs                       (observation_tail)
```

即 **v1 = ①③④⑥⑤**，④⑥⑤ 的相对次序**已经**是用户冻结的次序。

**所以"v2 = 换个层序"几乎是个空操作。** 真正会变的只有三件事，必须写清楚，否则 v2 会退化成"再跑一次"：

| # | 真实增量 | 机制后果 |
|---|---|---|
| L1 | ② 从空串变成**有内容** | 声明稳定区从 2 条消息变 3 条；跨 run（同 role+family）的公共前缀加长 |
| L2 | ③ 吸收**运行期内恒定**的字段（目标复述、允许资源白名单、硬约束） | 稳定区**token 数**变长；这些字段不再出现在动态区 |
| L3 | ④ 的**表示**从"整段重写"变成"只追加增量"（见 §2.2，需拍板） | 公共前缀不再被就地重写，得到 append-only 结构 |

**④⑥ 互换是低价值动作，建议不做。** 理由（可机检）：若把 ⑥ 提到 ④ 之前，公共前缀只能在"⑥ 本次字节不变"时前移；
而 ⑥ 在 `written`/`seen`/`stale` 任一变化时就变，观测到的轨迹里 read_file/write_file 步占多数，⑥ 多数步都在变。
**收益不确定且很小，却要拿"最高决策价值信息的位置"去换**（用户原则：进入动态区后优先给最新、最有决策价值的信息）。
→ 保持 ④⑥⑤，改用 L3 拿 append-only。

### 2.1 边界为什么被钉死在 index 2

`render_state`（L129-153）把 `step: k/max_steps` 写在 ④ 的第一行，**每次调用必变**。
只要动态区里**存在任何一个每步必变的块**，无论 ④⑥⑤ 怎么换序，公共前缀都不会越过稳定区边界。
→ **可预期的收益只可能来自 L1/L2（把稳定区做大）与 L3（不再就地重写）**，不可能来自动态区内部换序。

### 2.2 L3 的机制（v2 的真正候选，需拍板）

现状：④ 每步"整段重写" ⇒ 上一次的 prompt 的公共前缀止于 ③。实测 `prefix_stability_append_only`：
legacy = **1.0**（整体追加），layered = **0.0**（④ 就地重写）。

L3 把 ④ 改成**只追加状态增量**：

```
[稳定区 ①②③] [状态增量 Δ1 Δ2 … Δt（窗口内保留）] [⑤ 最近 observation]
```

- 窗口内：上一次 prompt **整体**是本次的前缀 ⇒ append_only → 1.0（这是 provider 前缀缓存真正需要的性质，比 ratio 更本质）；
- 滑窗截断处仍会打断 append-only，**这是有界性的固有代价，不承诺 1.0 全局成立**；
- ④ 的信息**不减少**（增量累积仍能推出完整 Working State），到期丢弃只发生在被截断的旧增量上。

**代价与风险**：④ 的内容表示变了，**不能与 v1 同框比较**（违反单变量），必须作为独立候选 v2b。

---

## 3. 布局冻结与逐层稳定性分类

### 3.1 目标序

```
Stable Prefix
  ① Immutable Contract        运行内恒字节；全项目恒字节
  ② Role / Family Prefix      同 (role, family) 恒字节
  ③ Task Context              task brief + 目标复述 + 允许资源白名单 + 硬约束；本 run 恒字节
──────────────── Prefix Boundary ────────────────
Dynamic Suffix
  ④ Working State             每步变（含 step）
  ⑥ Artifact References       sha256/version/seen 状态；文件相关动作时变
  ⑤ Recent Observation Tail   最近原始 observation，**recency-first**，不与 ⑥ 合并
```

### 3.2 稳定性作用域表（"稳定"必须说清对谁稳定）

| 层 | run 内 | 同 (role,family) 跨 run | 跨角色 |
|---|---|---|---|
| ① | 不变 | 不变 | 不变 |
| ② | 不变 | 不变 | 变 |
| ③ | 不变 | **变**（不同 task） | 同 task 则不变 |
| ④⑥⑤ | 每步变 | — | — |

⇒ v2 报告必须区分**run 内稳定前缀**（①②③）与**跨 run 可再用前缀**（①②）。二者数值不同，混报等于虚报。

### 3.3 稳定区的准入规则（硬门）

**稳定区只允许是 (role, family, task, pack_version) 的纯函数。** 以下内容一旦进入稳定区即为缺陷：

- run id / 时间戳 / 随机数 / nonce
- 工作区绝对路径
- step / 进度计数
- 任何"本次运行才开始存在"的标识

理由：这些字段会让稳定区**每次运行都变**，既毁掉跨 run 再用，又让"声明稳定"变成假声明。
→ 落地为 `forbidden_check` 的结构化扩展（**注意：这是新增检查项，不是新机制**）。

### 3.4 clearly-dynamic 的字段归属（冻结）

- 允许资源白名单：**属于 ③**（run 内恒定），不得出现在 ④；
- sha256 / version / seen / stale 状态：**属于 ⑥**（随动作变）；
- 目标复述与硬约束：**属于 ③**（run 内恒定），不属于 ④。

---

## 4. 指标定义（冻结）

四个用户指定指标 + 两个配套指标。所有 token 数值**除实测外一律是估算**（`estimate_tokens`：CJK=1，其余 /4）。
字段名沿用用户给定名称，另附 `tokens_basis` 说明来源（`estimated` | `anchored_estimate` | `measured`），避免伪精度。

| 指标 | 定义 | 口径 |
|---|---|---|
| `stable_prefix_tokens` | 稳定区（①②③）渲染后的估算 token 数 | **声明值**（由 pack 层清单决定，第 1 次调用即可得） |
| `dynamic_suffix_tokens` | `estimated_prompt_tokens − stable_prefix_tokens` | 派生 |
| `stable_prefix_ratio` | `stable_prefix_tokens ÷ estimated_prompt_tokens` | 派生；**token 口径，取代 v1 的 msgcount pstab** |
| `first_dynamic_message_index` | 第一条非稳定区消息的序号 | **1-based**；与用户示例一致（3 条稳定 ⇒ 4） |
| `stable_prefix_tokens_realized` | 与**上一次调用**的最长公共前缀消息的 token 合计 | **事实值**；第 1 次调用 = `unknown`（**不得写 0，也不得写满值**） |
| `first_dynamic_message_index_realized` | 同上，换算成序号 | 事实值；第 1 次调用 = `unknown` |
| `prefix_promise_kept` | `realized == declared`（逐字节） | 布尔；**唯一能证伪"边界在我说的地方"的指标** |
| `prefix_stability_append_only` | 上一次 prompt 整体是本次前缀的相邻对占比 | 已有指标（`token_account.py`），保留，用于 L3 对比 |

**两条命名/口径纪律**：

1. `realized` 与 `declared` **必须并列报告**。只报 declared 等于只报承诺。
2. 前缀哈希必须**角色感知**（`sha256(role + "\0" + content)`），否则 `system`/`user` 同内容会撞哈希，
   `first_dynamic_message_index` 会算错。v1 的 `prefix_hashes`（仅 content）**保持不动**用于历史复现，
   新指标走新字段 `prefix_hashes_role_aware`。

### 4.1 报告格式（每次调用一块）

```
call 4/7
  total prompt            1500   (estimated)
  stable prefix            820   (declared: ①②③)
  dynamic suffix           680   (= ④ 210 + ⑥ 90 + ⑤ 380)
  stable ratio          54.7%
  first dynamic msg          4   (declared)
  realized prefix          820   (== declared, promise kept)
```

另附**逐臂汇总**：`prompt_k` 序列、累计 input、`stable_prefix_tokens` 序列、
`dynamic_suffix_tokens` 序列、growth slope = `(prompt_n − prompt_1)/(n − 1)`。

> §1 已证明 v1 的 `pstab=0.243` 与这套 token 口径**不同尺子**。v2 报告里 v1 的数字一律标注 `(msgcount)`，
> 禁止与 token 口径并列比较。

---

## 5. 实验 A：Fixed-Trajectory Replay（离线，0 次模型调用）

**问题**：给定**同一条**真实 Worker 轨迹，稳定/动态分区能否让输入更短、公共前缀更长且更稳？

### 5.1 装置

- 轨迹来源：真实 event/observation 日志（`demo-runs/<tag>-log/events`），由 `replay_pairs` 重建。
- 臂：`legacy@1` / `layered-v1@2` / `layered-v2@3`（三臂，**同一段轨迹**）。
- 主轨迹：**一条指定主臂**做headline（建议 `a1-log`，最长的 8 次调用）；**全部 6 条日志做稳健性重放**（免费）。
  - 注意：6 条里实际只有 **3 条互异**（legacy 2 条轨迹 + layered 1 条），余下为逐字重复样本，须在报告里标明。

### 5.2 预登记判据

| 编号 | 判据 | 性质 |
|---|---|---|
| **A-G1** | **装置校验（逐字节）**：`legacy@1` 重放 `a1-log` 复现 a1 记录的 `prompt_prefix_hashes`；`layered@2` 重放 `b1-log` 复现 b1 的。任一处不等 ⇒ **装置错，停，不比较** | 门 |
| **A-G0** | **单变量门**：v2a 与 v1 的同层渲染内容**多重集相等**（仅顺序/分区变）；稳定区差异只允许是新增的 ②。违反 ⇒ 不是单变量对照 | 门 |
| **A-P1** | v2 的 `first_dynamic_message_index` 在一次运行内恒定，且 `prefix_promise_kept = True` 每一步 | 结构 |
| **A-P2** | `stable_prefix_tokens`(v2) > `stable_prefix_tokens`(v1)，增量 ≈ ② 的大小 | 结构 |
| **A-P3** | 末次调用 `dynamic_suffix_tokens`(v2) ≤ v1（**压缩不得回退**） | 成本 |
| **A-P4** | 全程累计估算 input：v2 ≤ v1，且 v2 ≤ legacy | 成本 |
| **A-P5** | growth slope：v2 ≤ v1 | 成本 |
| **A-P6** | 若采用 L3：`prefix_stability_append_only` 在窗口内 0.0 → 1.0 | 机制（仅 v2b） |
| **A-N1** | 稳定区内不含 run id / 时间戳 / 绝对路径 / step 计数（结构化检查） | 负向 |

**A-P1/A-P2 是机制的直接后果，几乎必然通过**，它们的作用是**证伪**：若不过，说明装配没按设计走。
实验 A 的真实内容是 **A-P3/A-P4/A-P5**（压缩是否被保住）与 **A-P6**（append-only 是否拿到）。

### 5.3 已知限制（必须写进报告）

1. 轨迹被**钉死**：A 只测"给定这条路要花多少"，**不能**说明模型会不会走同一条路（这一点由 B 回答）。
2. 现有 `dry_run_curves`（L366-387）用 `system_text="X"*1, task_text=""` 占位，
   且只认一个整数 `prefix_tokens` 锚点、只跑两支（L377 硬编码 legacy/layered@2）。
   **v2 需要**：接受"稳定区锚点规格"（①②③ 的真实渲染或实测尺寸），臂从 registry 取，不硬编码。
3. 锚定（`prefix_tokens`）是外部输入，属**估算校正**；报告不得把它写成实测。

---

## 6. 实验 B：Behavioral Canary（在线，2 次真实调用）

**问题**：换历史表示后，Worker 的探索路径 / 调用数 / 最终质量会不会变？

### 6.1 设计

- 臂：`legacy` × 1 + `v2` × 1（用户指定，不预先扩 3×3）。
- 配置沿用 v1 的 A/B：同 task、同模型 `deepseek-chat`、同 `--steps 12`、同 `--seed sandbox --seed-into sandbox`、
  **全新** workspace 每臂一个、**显式 `--locks-db demo-runs/<tag>-locks.db`（workspace 外）**。
- 新跑一次 legacy 的**用途是"同臂重跑校准"**（证明装置处于可比状态），**不是**用来做统计的样本。

### 6.2 预登记判据

| 编号 | 判据 | 性质 |
|---|---|---|
| **B-G1** | 运行结束后 workspace 内**不存在**运行时控制文件（`locks.db*` 等）；否则该次结果作废 | 装置 |
| **B-P1** | **硬门**：`SUBMITTED` + Evidence `PASS` + `unexpected == []`。不过 ⇒ v2 直接拒，不论 token | 质量 |
| **B-P2** | 终态类别与 legacy canary 相同（B 是**筛选**，不是判定） | 质量 |
| **B-P3** | 行为漂移信号 = 动作多重集 + `calls`。"行为相近" = 与既有 legacy 家族相比只是"少一次侦察"或次序不同，且 `calls ∈ [5, 8]`（legacy 已观测范围）；否则标 **DRIFT** | 行为 |
| **B-P4** | 成本（input / out / calls）**只报告，不判定**，n=1/臂 不足以裁决成本（那是 A 的职责） | 说明 |

**B-P5 升级规则（用户明令）**：若 B-P3 = DRIFT，**下一步是定位调查**（找出第一次分歧的步号，说明该步 ④/⑥/⑤ 里"
哪些内容与 legacy 不同"），**不自动补 3×3**。多跑重复只是重复付钱。

---

## 7. Registry：v1 保留为失败基线（不删）

| pack | version | memo_scheme | 状态 | 说明 |
|---|---|---|---|---|
| `legacy-full-history` | 1 | 1 | reference | 无界增长参照；pstab 1.0 append-only |
| `layered-context` | 2 | 2 | **failed-baseline** | 有界成立、前缀稳定性差、端到端 +41.8%；**永久可解析**，用于历史 replay |
| `layered-context` | 3 | 2 | candidate | v2（v2a/v2b 二选一）；**未过 B-P1 前不得设为默认** |

**两条必须机检的约束**：

1. **老 run 永远用自己的 pack 重放**（C-1）：v2 的落地不得让 `20260924-*` 与 `demo-runs/*-log` 的复现改变结果。
2. **不同 pack version 不得共用 memo key**。方案：pack version 进入 `prompt_semantics_fingerprint`；
   同时 messages 本身参与 key 哈希 ⇒ 双重保护。**落地前必须有 golden vector 测试**：同输入、不同 pack version ⇒ 不同 `call_key`。
   （理由：若两版共用 key 且 prompt 不同，resume 会静默再用**错误**结果，这是比多付钱严重得多的故障。）

---

## 8. 前置依赖与施工顺序

```
[now] v2 方案设计（本文）           ← 只设计
   ↓ 用户裁定 §9
[1] locks.db 卫生补丁（独立、单独可验证，**不与 v2 捆绑**）
   ↓
[2] v2 施工 + A-G1 装置校验
   ↓
[3] 实验 A（离线，0 调用）
   ↓
[4] 实验 B canary（2 次调用）
   ↓
[5] 冻结裁决
```

**为什么 [1] 必须独立且先于 [2]**：v1 的 A1 臂曾因 `worker_runtime.py:467` 把锁库默认写进 workspace 而判越界失败、被迫整臂重跑。
若把该修复与 v2 捆绑，一旦 v2 出问题就无法回答"是布局变的还是 DB 路径变的"，**违反单变量**。
卫生补丁的正确方向是**让 harness/runtime 控制文件默认落在 workspace 之外**，**不是**把 `locks.db*` 加进噪声名单
（后者只掩盖这一类缺陷，下一个控制文件还会复发）。

---

## 9. 需用户拍板的四个分岔

| # | 分岔 | 我的建议 + 理由 |
|---|---|---|
| **D1** | v2 只做 v2a（最小变量：分区 + ② 填入 + ③ 吸收恒定字段），还是把 **v2b（④ 改追加式增量）** 一起做？ | **先 A 跑 v2a，v2b 作为第二候选**。v2a 干净、可过 A-G0 单变量门；v2b 内容变、不能与 v1 同框，且它是唯一能把 `append_only` 0→1 的机制。两者不可混跑。 |
| **D2** | ④⑥ 是否互换（⑥ 提前）？ | **不换**。仅"文件无关动作"的步能前移边界，收益小且不确定，却要牺牲动态区首位的决策价值。 |
| **D3** | 指标命名与精度：是否接受"字段名沿用用户给定 + `tokens_basis` 标注来源"（而非给每个字段加 `estimated_` 前缀）？ | 建议接受。项目既有纪律是"估算字段带 `estimated_`"，此处用 `tokens_basis` 达成同一目的且不破坏用户指定名。 |
| **D4** | 缓存收益的表述口径 | **建议明确写死**：provider 至今 **0/15 次**返回非零 `cached_tokens`，故 `stable_prefix_*` 与 `append_only` 目前是**结构性指标**，**不得**表述为"节省 X% 费用"。v2 的近期价值只能主张"有界 + 稳定 + 行为不变"，缓存收益是**待验证的期权**。 |

---

## 10. 施工清单（**冻结后才做**，此处仅登记）

1. `context_pack.py`：新增 `layered-context@3`（层序 + 稳定区准入规则 + 角色感知哈希）；v2 不得改动 @1/@2 的行为。
2. `context_manager.py`：`build_messages` 支持 ② 非空与 ③ 吸收恒定字段；`_finish` 增四个新指标 + `_realized`；
   新增稳定区准入检查（§3.3）；`dry_run_curves` 改为接受"稳定区锚点规格"与臂列表（§5.3-2）。
3. `worker_runtime.py`：`model_call` 事件带上新指标（只加字段，不改 prompt、不新增调用）。
4. `token_account.py`：报告里 v1 数字标注 `(msgcount)`，新增 token 口径并列输出。
5. 测试：`test_context_pack.py` / `test_context_manager.py` 增 v2 用例；新增    (a) 黄金向量「不同 pack version ⇒ 不同 call_key」、(b) 稳定区准入负向用例、(c) `_realized = unknown` on first call。

---


1. **口径修正**：`pstab` 是消息条数口径；v1 的 "0.243 vs 0.755" 不可直接比较（§1）。
   v1 端到端 FAIL 的结论**不变**（由 calls/input 决定）。
2. **靶子修正**：v1 报告把 v2 的靶子暗示为"改层序"；实际 **v1 的层序已接近目标序**，
   真正的杠杆是 ② 填入、③ 吸收恒定字段、④ 追加式表示（§2）。

---

## 11. 追加：v2a 的可为性判定（2026-09-25，代码证据；**已裁定：取消 v2a**）

### 11.0 更正（2026-09-25，用户裁定）：本节的结论 3 说得过头了

本节原结论 3 写的是：

> 把常量消息拆成两条（①→①+②）在拼接后字节序完全相同 ⇒ **同一串 token** ⇒ 四个 token 指标全不变。

**这条不成立，降级为 UNVERIFIED。** 理由：Chat API 里模型吃到的不是 `content_A + content_B`，
而是带 role 与**消息边界**的序列化结果，其形态由 **provider 的 chat template** 决定。
一条 system 拆成 system + user：**正文多重集相等，但消息条数与边界位置都变了**，
序列化后的 token 流是否相同**我们无法证明** ， 既没有该 provider 的可靠 tokenizer，也没有 serialization 证据；
且 provider 至今 **0/15** 次返回非零 `cached_tokens`（§D4），连间接观测手段都没有。

⇒ 唯一**可证**的不变量只能定义在**我们自己的 (role, content) 消息序列**上，
**不能**定义在"拼接后的正文"上。这条更正同时成为 §4 指标定义的一条硬约束：
**所有前缀指标测的是"我们的装配"；从装配映射到 provider token 流的那一步是 `unknown`。**

**但本节结论与建议不变，因为真正的依据是 Claim A，与结论 3 无关。** 争议按可验证命题拆开逐条裁决：

| 编号 | 命题 | 裁决 | 依据 |
|---|---|---|---|
| **Claim A** | 当前稳定内容之后，还有可前移的恒定内容吗？ | **没有** → 原方案的一部分被推翻 | ① / ③ 恒定的代码证据；② 从未渲染；④⑥⑤ 全易变 |
| **Claim B1**（Serialization Equivalence） | 消息布局变化后，provider 实际 token stream 是否相同？ | **UNVERIFIED**（本报告曾误记为已证） | 需要 **同 provider 的真实 chat template + 匹配的 tokenizer / serialization**，或 provider 暴露序列化级信息。三样都没有 |
| **Claim B2**（Provider Cache Realization） | 我们构造出的稳定前缀是否真被供应商缓存再用？ | **UNVERIFIED** | 需要 `cached_tokens` 观测；至今 **0/15** 次非零 |

> **B1 与 B2 是两个独立缺口，不许互相顶替**（2026-09-25 用户裁定）：`cached_tokens > 0` 只能证明"**缓存确实发生了再用**"
> （⇒ 它能关闭 B2，且只关闭 B2），**不能**推出"两种 message layout 序列化后的 token 流完全相同"（B1）。
> 反过来，拿到 tokenizer / chat template 能关 B1，也不能证明供应商真的在这条流程上启用了缓存（B2）。
> ⇒ tokenizer / chat template → 解决 **B1**；`cached_tokens` → 开始解决 **B2**。**两条都不许当已证事实引用。**
| **Claim C** | 真正让 `append_only = 0` 的原因是什么？ | **VALIDATED** | ④ `render_state` 每步**原地重写**（含 `step: k/max_steps`），公共前缀止于 ③ |

**取消 v2a 的依据只是 Claim A**（外加"层是逻辑概念，不是 message 越多越高级"）：
既然最长稳定前缀就是 ①+③，为了架构图好看硬塞一个 ② 进 registry 没有工程意义。
**Claim B 不参与这个裁定** ， 它现在是一条悬而未决的**测量学**问题，登记为未决项，
在拿到 tokenizer / serialization 证据前**不许当已证事实引用**。

**一个更强的、可证的表述（替代原结论 3）**：把 ① 拆成 ①+② 是**已知**会改变消息序列的
（2 条 → 3 条，边界位置变化），而它**已知不会**延长稳定前缀的正文；
因此 v2a 的唯一可能效应是**一个符号未知的边界变化** ， 那不是优化，是抛硬币。

---

D1 的附加条件（②/③ 只能由 v1 原文**逐字迁移**、禁止新增语义文本）落地之后，必须先回答一个问题：

> **v1 的 prompt 里还有没有"运行期恒定、却排在易变内容之后"的字节？**

逐一核对（全部代码证据，非推测）：

| 层 | 位置 | 运行期是否恒定 | 证据 |
|---|---|---|---|
| ① `SYS_WORKER` | `worker_runtime.py:41-60` | **恒定** | 纯字面量：角色句 + 动作 schema + 硬规则①-⑥。**无 run id / 时间戳 / 路径 / step** |
| ③ `brief()` | `worker_runtime.py:125-137` | **恒定** | objective / deliverables / evidence / declared / 工作目录 / scheme / max_steps 本 run 全不变；`ws.declared` 在 `workspace.py:51` 构造时定一次，此后全库只读（grep 无再赋值） |
| ② | ， | **从未渲染** | `_build_messages`（`worker_runtime.py:141-143`）**根本没传** role_prefix / family_prefix |
| ④ `render_state` | `context_manager.py:129-153` | **每一行都易变** | step / visible_paths / written / stale / last_command / 计数器 |
| ⑥ `render_artifacts` | `context_manager.py:156-176` | 易变 | sha / seen / stale 随动作变 |
| ⑤ pairs | ， | 易变 | ， |

**结论三条**：

1. **稳定区边界已经在最优位置。** 全部运行期恒定的字节已经在 `messages[0]`（①）与 `messages[1]`（③），
   严格排在每一个易变字节之前。**没有内容可前移。**
2. **② 没有可迁移的来源。** ① 是纯字面量，内部没有可切分的"角色/家族"段落，也不与任何其他角色的提示词共享字节；
   ③ 内部唯一跨任务恒定的片段只有「【工作目录】workspace 根」与「【步数预算】」（后者仍随任务配置变）。
   把这两句前移，代价是把「【任务】」从第一位挤下去 ， **用决策价值换 0.5% 的理论前缀，且违反同一条原则。**
3. **仅靠搬运无法改变 token 流。** 把常量消息**拆成两条**（①→①+②）在拼接后字节序完全相同
   ⇒ `stable_prefix_tokens` / `stable_prefix_ratio` / `dynamic_suffix_tokens` / `append_only` **全部不变**；
   唯一会变的是**序号** `first_dynamic_message_index`（3→4）。而 D4 已裁定该序号对应的 provider 缓存收益**不可宣称**。

⇒ **v2a（repartition / relocation only）在结构上是零收益的，且这个结论不需要跑任何实验** ，
由字节序不变量直接推出。A-G1 与固定轨迹 replay 都无法给出比这更强的结论
（它们最多测出"两臂曲线逐点相同"，那是同一件事的观测版本）。

> 换句话说：D1 的"零新增语义文本"约束，既是保证单变量干净的手段，
> **同时也正是 v2a 为空的证明** ， 因为唯一能让稳定区变长的方式是引入新文本。

### 11.1 建议的替换方案（待裁定）

| 原计划 | 建议 | 理由 |
|---|---|---|
| 新建 `layered-context@3` 作为 v2a | **不建** | v2a 与 @2 内容逐字相同；建版只会让 registry 多一个**无区分度**的版本。有区分度的是机制，不是名字 |
| 先跑 v2a 的固定轨迹 replay | **保留 replay，但定位改为"仪器标定 + 结构基线"**：对**已有**的 legacy@1 与 layered@2 跑四指标 + A-G1 逐字节校验 | 零 API 成本；A-G1 本来就是 v2b 的前置；同时产出 D4 第 2 层（structural readiness）的**第一批真实数字** |
| v2b 排在 v2a 之后 | **v2b / L3 成为第一个真正的新候选版本（`layered-context@3`）**，自带 pack version、memo 语义、golden vectors | 只有 L3 能把 `append_only` 0→1；它是"内容表示"变化，本来就该独立候选 |

修正后的四步：**方案冻结 → 卫生补丁（已完成，见 §12）→ 全量测试 → 仪器标定（原 step 4-5 合并）**。
第 7 条的止损原则不变：**免费手段先筛候选，不值得就不付 canary 的钱。**

---

## 12. 已完成的独立前置（2026-09-25，本回合，与 v2a 裁定无关）

`locks.db / event log 落进 workspace` 的卫生补丁**已落地并全量测试通过（197 passed）**。
补丁内容与不变式：

> **event log 与 locks db 是运行期控制文件，不是被测产物，一律落在 workspace 之外；
> 推导不出安全位置就拒绝运行（返回码 5），绝不静默落进 workspace。**

- `worker_runtime.py` 新增 `_inside_workspace()` / `default_log_dir()` / `resolve_control_paths()`；
- 修掉**两处**就地默认：`log_dir` 默认 `<ws>/_log`（`worker_runtime.py:430`）、
  `locks.db` 默认 `<ws>/locks.db`（`:467`）→ 新默认 `<ws 父目录>/_log/<ws 名>/`，两类控制文件集中一处；
- **没有**把 `locks.db*` 加进噪音名单（明令禁止）；`NOISE_PARTS` 里的 `"_log"` 已就地注释为**历史遗留**条目，
  保留只为让旧 run 判定语义不变；
- 新增 `test_control_paths.py`（8 例）：兄弟目录前缀陷阱、默认位置、显式路径拒绝、CLI 拒绝发生在落盘**之前**、
  以及集成级"真建一次锁库后 workspace 必须干净"。
- 登记**未修**事项（不趁机修）：`--db`（workboard）若被显式指到 workspace 内仍会污染测量，本轮只做默认值治理。

---

## 13. L3 / v2b 的方向性约束（2026-09-25 用户裁定；详细设计排在仪器标定之后）

**警告：`追加式 Working State` 不是天然正确的。**
一直追加确实能拿回 `append_only`，却可能重新制造我们本来要消灭的东西，**历史无限增长**。
要解的是一个三角：

```
              append-only
                  ▲
                 / \
                /   \
               /     \
      bounded ◄────────► recent correctness
```

- 尽可能 append-only；
- 又不能无限长；
- 还必须保留**最新真实状态**。

⇒ L3 的形态不是"永远追加"，而是 **epoch / segment 模式**：

```
[稳定前缀 ①②③]
[State Snapshot epoch N]      ← 一次有意识的快照
[append-only deltas]          ← 这一段内不破前缀
[最近 observation 尾部]
── 达到阈值 ──
新建 epoch N+1：旧 delta 被压掉，**prefix cache 发生一次有意识的 reset**，随后再次进入 append-only 段
```

**目标函数因此被改写为：不是"永远不破缓存"，而是"减少破缓存的频率"。**
这是此前没讲清的一点：把 `append_only` 当成 0/1 目标会诱导出无限增长；
把它当成**单位步数内的破缓存次数**才与有界性相容。

**L3 必须独立成候选**：④ 的表示方式变了，模型看到的历史表达方式随之改变 ⇒ 不能与 v1 / v2a 同框；
自带 pack version / memo 语义 / golden vectors。**详细设计在仪器标定确认可信之后再做。**

---

## 14. 记忆分层规则（2026-09-25 用户裁定；防同质化的具体执行条款）

一次成功的发现**不得**被写成"让所有 Agent 都这样想"的规则。分层：

| 内容 | 去处 | 例子 |
|---|---|---|
| **被验证的客观工程事实** | **Company Memory** | "Working State 原地重写会破坏 append-only" |
| **"应该怎么做"的启发式 / 方法论** | **Role Memory / retrospective** | "应该先做代码考古再提架构变更" |
| **"以后所有 AI 都先用某视角思考"** | **禁止写入任何全员 prompt** | ， |

理由：把成功经验广播进所有 Agent 的 system prompt，半年后所有模型都学会同一套思路，
**那就是 I7 要防的同质化，只是换了入口。** 本条与 I7 的三条代码级禁令同源，是其执行细则。

**本轮的实际例子（自我适用）**：DeepSeek 这次"先做代码考古、再判架构变更"的做法，
只能进 Role Memory / retrospective；**不得**写成"所有 Agent 提方案前先做代码考古"的全员规则。
而"① / ③ 恒定、② 从未渲染、④⑥⑤ 全易变"这一组**客观事实**，进 Company Memory。
