# 1-1-v3 · layered-context@3 renderer contract（冻结候选，待评审）

> 状态：**待评审**。评审通过前**不写** `context_manager.py`。
> 本文件只定义输入/输出与不变量，**不改变任何行为**（零代码改动）。
> 上游：`1-1-v3-L3-epoch-segment-方案设计.md`（§1–§15）；机制层实现 `epoch_state.py`（V1–V5 已全过）。

---

## 0. 为什么先冻结契约，而不是直接写 renderer

现状四步中前三步已完成，第四步未做：

    registry      -> @3 已注册（candidate）
    memo          -> @3 已隔离（不同 pack => 不同 call_key）
    fingerprint   -> @3 已进身份体系（含实现体 epoch_state.py）
    context_manager -> @3 尚未实现

**缺的不是一个函数，而是 @3 的语义边界尚未被证明。** 直接写 renderer 有三个具体的失败模式：

1. **机制层与表现层绑死**：V1–V5 证明的是「snapshot / delta / reset / digest 正确」，
   没有证明「这些状态应该如何进入模型消息」。边写边定义，等于把 L3 机制偷换成「某种具体 prompt 组织方式」。
2. **L3 退化成 L2 换名字**：只要 renderer 把 delta 累积成历史正文，@3 就只是 @2 的另一个写法，
   `segment_append_only` 的收益归零，而 pack 身份却已经隔离 —— 错误会被记账体系原样吞下。
3. **重演 V4 那一类静默错误**：V4 已经证明「把随窗口变化的可见性断言写进段首冻结的字节串」会让段内 append-only 塌掉。
   这类约束在 renderer 里**极其容易再次犯**，所以必须在接口层先关掉入口。

---

## 1. 接口（冻结项）

### 1.1 输入

```python
EpochContext = {
    "pack":     {"id": "layered-context", "version": 3},
    "stable":   {"system_text": str, "task_text": str},   # 稳定区唯一允许的两个来源
    "snapshot": dict,        # epoch_state.snapshot_of 的产物；段首冻结、段内不得变
    "deltas":   [dict, ...],  # 本 epoch 内、按时间序、只增不改
    "tail":     [dict, ...],  # Recent Observation Tail 窗口（recency-first，独立预算）
    "step":     int | None,   # **只允许渲染进动态区**
    "bounds":   {"max_steps": int | None},
}
```

**输入能力限制（硬）**：renderer **不得**接收完整历史 `pairs`。
它只能看见 `snapshot + deltas + tail` —— 这是 C2 能被机检的前提：
**看不见完整历史，就无法把它渲染成正文。**（能否接收 `pairs` 是本契约的第 1 个待裁定项，见 §4。）

### 1.2 输出

```python
(messages: list[dict], meta: dict)
```

`meta` 必含：

```json
{
  "pack": "layered-context@3",
  "renderer": "epoch-segment-v1",
  "layout": [{"i": 0, "layer": "immutable_prefix", "role": "system"}, ...],
  "epoch": 3,
  "reset_reason": "T1: ... | null"
}
```

- `layout` 沿用既有约定（装配器自己记录「第 i 条消息属于哪一层」），供 structural metrics 判定稳定区边界；
- `renderer` **必须声明**，不能只写 pack（C4）；
- renderer 必须是**纯函数**：无时钟、无随机、无 IO、无环境读取。

---

## 2. 不变量（C1–C4，按你的原表述冻结）

### C1 稳定区来源封闭
稳定区只允许来自：**immutable prefix + task context + epoch snapshot metadata**。
**禁止**来自：`tail` / `step` / 时间 / `run_id` / 任何「本次运行才存在」的标识。

> 机检形式：稳定区消息的字节串只依赖 `(pack_version, system_text, task_text, snapshot.id 等纯函数字段)`；
> 同一输入的两次装配必须逐字节相同。**V4 的教训直接适用：snapshot 之外任何「随 tail 滑动而变」的字节都不得进入段首冻结的文本。**
> `step` 因此只能出现在动态区（tail hint 一侧）。

### C2 delta 不得变成历史正文
**禁止**把 `delta1..deltaN` 累积成「历史正文」塞进 prompt。delta 只允许以**段内追加的最小差分**形式存在。

> 反例（判违约）：把每条 delta 展开成完整状态快照、或把 delta 拼接成叙事式历史。
> 这一条若失守：**L3 = L2 换名字**。

### C3 reset 语义
reset 后：旧 epoch **不可继续追加**；新 epoch **重新建立 segment**。

> 机检形式（renderer 层的 V4）：令 `seg(k)` = 第 k 次调用里 state segment 的消息序列，
> 则 `seg(k)` 是 `seg(k+1)` 的前缀 **当且仅当 epoch 未变**；epoch 变化处必须恰好是断点，且断点数 == reset 次数（两个独立计数器）。

### C4 身份声明
renderer 必须声明 `pack` + `renderer` 两项，不能只写 pack。

---

## 3. 违约清单（评审时逐条对照）

| # | 违约形态 | 对应条款 |
|---|---|---|
| 1 | renderer 接收完整 `pairs` 并自行重建状态 | 输入能力限制 / C2 |
| 2 | 段首文本里包含「哪些内容还在上下文里」（随 tail 变化） | C1（V4 已实测会塌） |
| 3 | 每条 delta 展开成完整状态 | C2 |
| 4 | 把 tail 内容并入稳定区以「看起来更长」 | C1 |
| 5 | reset 后在旧段继续追加 | C3 |
| 6 | meta 只写 pack、不写 renderer | C4 |
| 7 | renderer 内部读时间/随机/环境/绝对路径 | C1 + 纯函数 |
| 8 | 用 LLM 生成任何摘要类文本 | 上游 §4（Snapshot 只允许程序事实） |

---

## 4. 我建议追加的条款（**待你裁定，未冻结**）

**追加项 A：`renderer` 身份必须影响 memo 语义。**
若 `@3 + renderer=epoch-segment-v1` 与 `@3 + renderer=epoch-segment-v2` 共用 call_key，
换 renderer 会**静默复用旧结果**（与「不同 pack 共用 key」同类，且更隐蔽，因为 pack 身份看起来没变）。
建议：把 `renderer` 并入 `prompt_semantics_fingerprint`（或规定换 renderer 必须 bump pack version）。
**未做，等你裁。**

**追加项 B：契约/实现文件的指纹归属。**
`epoch_state.py` 已进 MODULES。`context_manager.py` 也已在 MODULES 里（renderer 会写在里面，自动被覆盖）。
但**契约本身**（本文件若落成机器可读形式）是否也进指纹 —— 进 = 改契约即换指纹；不进 = 契约可被静默改。
建议：**随 renderer 实现一次性进**，避免本阶段再触发一次全库指纹变化（每次变化都让旧 run 需要 `allow_fingerprint_change`）。

**追加项 C：段内 delta 上限的表达位置。**
阈值只能来自 `context_policy.json`（D1），renderer 不得内置任何数值。建议在契约里写死这条禁令。

---

## 5. 实现顺序（你的改定版，已采纳）

    1. freeze @3 renderer contract        <-- 本文件（待评审）
              |
    2. implement renderer                 <-- context_manager.py 新增 @3 分支，声明即装配
              |
    3. V1-V5 integration                  <-- 同一轨迹再跑一遍，这次验装配层而非仅机制层
              |
    4. structural metrics                 <-- 11 项分开报，不给综合分
              |
    5. canary                             <-- legacy@1 vs layered-context@3（只这一步，见预登记）

**步骤 2 的准入条件（评审通过的标准）**：
① §1 接口与 §2 不变量被确认；
② §4 追加项 A/B/C 给出裁定；
③ 步骤 2 完成后必须能**逐条**机检 §3 的 8 条违约清单（不能机检的条款等于没冻）。

---


---

## 7. 评审裁定生效（2026-09-25，用户逐项裁定 → 契约冻结 → 已实现）

### 7.1 A：renderer 身份进入 memo 语义 —— **同意，必须进入**

- 字段名固定 **`context_renderer_id`**（**不叫 renderer_hash**：hash 是实现细节，语义版本必须是人写的稳定标识）；
- 指纹组成变为：`prompt_semantics_fingerprint(pack, renderer, role_prompt_version, protocol_version, model, family)`；
- **实现上的一个必要偏离（必须记录）**：`@2` 在历史上**没有** renderer 概念，若给它补一个，@2 的既有台账 key 会**全部失配**（旧 run resume = 重新付钱）。
  因此实现采用「**可选字段 + 每 pack 声明是否必需**」：
  - `layered-context@3`：`renderer_required=True`，缺 renderer ⇒ `RendererIdentityRequired`（fail closed，**不允许退化成旧 body**）；
  - `layered-context@2` / `legacy@1`：`renderer_required=False`，且**不传 renderer 时 body 与以前逐字节相同** —— 已用黄金向量钉住：@2 的指纹仍是 `97853907…`、key 仍是 `6e4a5d8b…`。
- **pack identity 必须与实际 renderer identity 一致**：注册表声明 `renderer="epoch-segment-v1"`，实现在 `meta` 里自报同一字符串；
  两者不一致 ⇒ `RendererContractError`，**拒绝装配**（有测试：把注册值改成 ghost-renderer 必须抛）。

### 7.2 B：契约文件是否进 MODULES —— **部分同意**

| 内容 | MODULES | 落地 |
|---|---|---|
| renderer code（`context_manager.py`） | ✅ | 已在（1-1 起） |
| epoch implementation（`epoch_state.py`） | ✅ | 已在（本次接线加入） |
| schema definitions | 看是否运行时依赖 | `context_pack.py` 在 |
| **contract markdown（本文件）** | ❌ | **不进**：文档改动不得让历史 run 失效 |

### 7.3 C：delta 上限表达位置 —— **同意**

阈值只能来自 `context_policy.json`；renderer **不内置任何数值**（否则「改阈值 = 改代码 = 全库指纹变化」，违反 0-1B）。
实现上 reset 决策全部走 `epoch_state.should_reset(stats, policy)`，renderer 只渲染已决定好的段。

### 7.4 **C5（新增）：Renderer 不拥有裁决权**

`epoch_state` 决定事实；renderer **只负责呈现事实**。形式化：

- 不存在 `message -> 修改 EpochContext`；不存在 `renderer -> 删除事实`；**renderer 是只读视图**。
- 机检：① 传入 `EpochContext` 前后 deepcopy 相等；② 返回的 `messages` 与入参**不共享可变对象**；
  ③ 事实保全 —— snapshot 里每个 `written` 路径 / `unresolved` 条目 / `last_failure` 都必须出现在渲染文本里。

### 7.5 C3 补充：旧段 **frozen**、新段 active（不是删除）

旧 epoch 的 delta **不删除、只是不再追加**；renderer 只渲染**当前 epoch** 的 deltas。
审计链因此不断——完整历史始终在 Event Log 里。

### 7.6 C1 / C2 / C4 复核结论（用户评审原文要点）

- **C1 通过**，尤其「step 只能出现在动态区」被点名重要：每步变化 + 稳定区 = append-only 死亡；
- **C2 通过**（「这是最硬的一条」）：若接 `pairs`，就会从 deterministic state machine 变成 LLM summarizer memory；
- **C4 通过**。

### 7.7 canary 预登记的一条项目原则（用户要求升格）

> **canary 用于发现灾难，不用于证明收益。**

依据：v1 已经证明「单次 token ↓ ≠ 架构成功」。

---


---


---


---

## 12. canary readiness review：已实现并自证（2026-09-25，0 次模型调用）

实现 `canary_readiness.py`；入口 `verify_canary_readiness.py --selftest` → `results/canary_readiness.json`；守护测试 `test_canary_readiness.py`（16 例）。
**三项全 PASS，且三条反向对照全部 FAIL**（说明检查器有牙齿）；**台账侧另有两条对照**（见 §12.7）：
改 `renderer_id` ⇒ FAIL；删掉该字段 ⇒ 必须变成 `audit_complete=False`（**核不了 ≠ 通过**）。

### 12.1 R1 pack identity —— 四个字段 × 三处（不是字符串比对）

逐一核对 `pack_id` / `renderer_id` / `semantics_fingerprint` / `memo_scheme` 在 ① run manifest、② model_call 台账、③ memo key 的位置。
结论：**PASS**；`memo_key_filename`（台账文件名 == key 本身，key 为 32 位 hex）与 `memo_scheme==2` 均已核对。

**★ 两个字段当时核不了（2026-09-25 登记 → 同日裁定后已闭合，见 §12.7）**：`renderer_id` 与 `semantics_fingerprint`
**既没写进 manifest，也没写进 call 台账**（`run_store.record_call` 只记 `context_pack` + `memo_scheme`），
所以「四字段三处一致」当时只能验两处。用户裁定：**给 `record_call` 增补这两个字段，只允许加法**。
在此之前 renderer 一致性只能靠装配层的注册表/实现一致性门保证（那一道已经在）。
**本文件这一节的其余结论不受影响**：R1 当时产出的 PASS 指的是「已记录的值没有错」，而 `unverifiable_fields`
如实列出了「核不了」的部分 —— 这正是把「没错」与「够不够核」分开报的用处。

### 12.2 R2 freeze —— 只冻结任务环境，不要求动作序列相同

冻结字段：`workspace_initial_digest` / `seed` / `model` / `temperature` / `policy_digest` / `tool_availability`；
**两臂之间唯一允许不同的是 `pack` + `renderer`**。按用户口径：**动作序列允许不同**
（prompt 变了行为就可能变，那正是实验对象）—— 有专门测试钉住「动作列表不同不算违规」。
反向对照：seed / temperature / model / policy / workspace / tool availability 任一不同 ⇒ FAIL；字段缺失 ⇒ FAIL。

### 12.3 R3 policy digest 进事件日志 + **顺带抓到并修掉一个静默缺陷**

按用户要求：`policy_digest_at_run_start` / `_at_run_end` 写进**事件日志**（审计不依赖外部文件是否还在）；不一致 ⇒ 该次 canary 判 INVALID。

**★ 实装时发现：事件日志的头文件读取是坏的，且完全静默。**
`EventLog._write_head()` 写 `head.json` 时**没有写 checksum**，而 `_load_head()` 用 `run_store.read_checked_json()` 读它 ⇒ 必然抛错 ⇒ 被 `except` 吞掉 ⇒ `seq` 归零。
后果：**第二个 `EventLog` 实例会从 `seq=1` 重新开始，并覆盖已存在的第一个事件**（`0001-*.json` 被静默重写，事件链 `prev` 指针一起断）。
实测证据：同目录连续 append 两个事件后，`events/` 里只剩 `0001-policy_digest.json` 一个文件。

**为什么这是 R3 的前置**：start 与 end 天然由**不同进程/实例**写入同一份日志 —— 不修这个，canary 的审计链第一环就会丢，而且不会报错。
**修法（最小）**：① `_write_head` 写入时自带 `checksum`；② `_load_head` 对**历史无 checksum 的 head** 退回普通 JSON 读取、只取 `seq`，绝不因为读不动就把 seq 归零。
守卫测试：`test_event_log_second_instance_does_not_overwrite_first_event`（两个实例 ⇒ 必须得到 `0001-first.json` + `0002-second.json`，读回 2 条、0 corrupt）。
**指纹影响**：`event_log.py` **不在 MODULES 里** ⇒ 本次修复**不改变任何 workflow fingerprint**。

### 12.4 解释门（用户评审补充）

成本必须拆开报告，否则会重演 v1 的错误（把行为变化误判成上下文优化失败）：

```
input tokens:  stable context cost / dynamic tail cost / observation cost
behavior:      calls / recon / progress / evidence
```

`canary_readiness.interpret()` 实现该分层；缺失项一律 `unknown`（**不写 0**）。规则写死：**先看 behavior 再看 overhead**。

### 12.5 用户裁定的 canary 目标（预先声明，防止事后拔高）

跑 `legacy-full-history@1` vs `layered-context@3 + epoch-segment-v1` **各一次**。要达到的是：
**① 没有能力退化 ② 没有状态丢失 ③ 没有协议错误 ④ 记录链完整**。
**不是**证明 token 降低 / 成本下降 / cache 提升。canary 的用途是**发现灾难**。

### 12.6 当前状态标记（用户给定）

```
Token Accounting / Budget Shadow / Pack Versioning / Replay Fidelity /
Epoch Mechanism / Renderer Contract / Structural Metrics   -> 完成
Real Agent Validation / Cost Benefit / Provider Cache Benefit -> 未开始（pending）
```

**并且：暂停新增指标**（用户裁定：继续加指标的收益已低于跑一次真实闭环）。

### 12.7 model_call 台账增补审计字段（2026-09-25，用户裁定「这不是优化，是审计闭环」）

**背景**：R1 要求 `pack_id` / `renderer_id` / `semantics_fingerprint` / `memo_scheme` 在 ① manifest / ② model_call 台账 /
③ memo key 三处一致，但台账里只有 `context_pack` + `memo_scheme` ⇒ **renderer 与 prompt 语义无法从日志事后核对**。
用户裁定：**同意增加 `renderer_id` 和 `semantics_fingerprint` 到 model_call 台账**；约束是**只允许新增字段**——
不改 key 算法、不改 memo body、不改 legacy 的 key 结构、不顺便重构 `record_call`。

**落地（全部是加法）**：

| 位置 | 变化 |
|---|---|
| `run_store.record_call` | 新增两个可选参数 `renderer_id` / `semantics_fingerprint`，写进记录；`memo_scheme` 取值改为同一处算一次 |
| `run_store.RunStore.call_identity` | **新增**静态方法：一次返回算 key 与写台账**必须用的同一对** `(sf, renderer_id)`（legacy ⇒ `(None, None)`） |
| `canary_readiness.check_pack_identity` | 真的去核这两个字段；新增 `applicable` / `audit_complete` / `records` |
| `SCHEMA_VERSION` | **不变（=1）** —— 改它会让所有旧 manifest 无法加载 |

**三条纪律（都有测试钉住）**：

1. `renderer_id` 记的是**调用方实际喂给 `prompt_semantics_fingerprint(renderer=…)` 的那个值**，
   **不由本函数从注册表派生**：注册值可能与 key 里的值不一致（调用方可以给 sf 传别的 renderer），
   派生会把它变成一句**未被验证的声明**。@3 这类 `renderer_required` 的 pack 缺它 ⇒ **拒绝写入**。
2. scheme 2 缺 `semantics_fingerprint` ⇒ **拒绝写入**（否则台账里会出现一条无法追溯语义的记录）。
3. scheme 1（legacy）的 key **不含**语义指纹 ⇒ 此时给非空 sf ⇒ **拒绝写入** ——
   记一个没参与 key 的指纹比不记更糟（它看起来像「key 已绑定语义」）。

**「缺席」与「不适用」必须可区分**：legacy / @2 写 **`None`（不是省略）** ——
「记录诞生时该字段已存在，而该 pack 确实没有 renderer」是一个**结论**；旧台账里的「字段不存在」
只说明记录早于该字段。R1 因此把 `unverifiable_fields` 与 `applicable` 分开报：
legacy 臂 `applicable=False`（R1 的 renderer/sf 两栏对它**不适用**，不是「已核对」）。

**可机检的不变量**：sf 的 body 含 model 与 family ⇒ 不同 `(model, family)` **必须**得到不同 sf，
检查器据此抓「把同一个 sf 抄给所有人 / 写死占位值」。
**反向不检查**（同一组允许多个 sf）：台账看不到 `role_prompt_version` / `protocol_version`，
按角色区分 prompt 版本时会合法地产生多个 sf —— **校验器不许自己发明规则**（沿用 §9 的不变量）。

**兼容性与代价**：旧台账记录照常读出（`calls()` / `lookup_call()` 行为不变）；新字段进 checksum（防事后改值）。
**`run_store.py` 在 MODULES 里 ⇒ 所有既有 run 的 workflow fingerprint 会变**，旧 run resume 需显式
`allow_fingerprint_change`（与加入 `epoch_state.py` 时同一后果）。

**验收**：`test_call_ledger_audit_fields.py`（11 例）全过；**全量回归 302 passed**；
readiness selftest 重跑 R1/R2/R3 = PASS、`audit_complete=True`、`unverifiable=[]`，
五条反向对照 = FAIL / FAIL / FAIL / FAIL / UNVERIFIABLE。

---


## 10. structural metrics（2026-09-25，13 项，**分开报不给综合分**）

实现 `structural_metrics.py`；入口 `verify_structural_metrics.py` → `results/l3_structural_metrics.json`；守护测试 `test_structural_metrics.py`（7 例）。
**全部数字 evidence_class=offline_fixture（合成轨迹、0 API），不构成任何收益结论。**

### 10.1 13 项（用户指定 7 + 补 4 + **新增 2**）

用户指定七个：`prefix_resets` / `actions_per_prefix_reset` / `progress_events_per_prefix_reset` /
`tokens_per_prefix_reset` / `max_segment_tokens` / `dynamic_suffix_tokens` / `prefix_promise_kept`；
补四个：`segment_append_only_ratio` / `snapshot_rederive_match` / `dropped_facts_after_reset` / `state_grounding_errors`；
**新增两个**：`renderer_state_fact_ratio`、`state_reconstruction_cost`。

### 10.2 两个尾窗臂（**同一个 ratio 会随尾窗策略大幅变化**）

| 指标 | mandatory_only（尾部只剩 mandatory 两条） | realistic_tail（max_items=8 / 2000 token） |
|---|---|---|
| `max_segment_tokens` | 302（budget 320） | 302 |
| `dynamic_suffix_tokens` | 216 | 272 |
| `renderer_state_fact_ratio` | **0.9074** | **0.7206** |
| `tail_tokens_share_of_total` | 0.0917 | 0.2774 |
| `state_reconstruction_cost` | 1132 | 1132 |
| `prefix_promise_kept` / `snapshot_rederive_match` / `dropped` / `grounding` | True / True / 0 / 0 | 同左 |

> **读法（写进模块，有测试钉住）**：ratio 从 0.9074 掉到 0.7206 只是因为尾窗变宽 ⇒ **它不能单独读**。
> 先看 `tail_burden`（历史是否仍压在 tail 上），再看 ratio；且 ratio 高**不等于**好 ——
> 压缩过度会让模型大量重新读文件。这正是它必须与 `recon_rate` / `progress` / `calls` / `evidence` **一起读**的原因。

### 10.3 两项的精确口径（防止被当成「收益」）

- **`renderer_state_fact_ratio`**：**token 占比** = `epoch_state tokens / (epoch_state tokens + tail tokens)`，
  分子分母都显式给出；**不是事实条数**；只是归因工具。
- **`state_reconstruction_cost`** = `legacy_state_rebuild_tokens − epoch_state_tokens`（1328 − 196 = 1132，200 步夹具）。
  `legacy_state_rebuild_tokens` = **全历史**里与状态相关的 observation token 总量。
  **它不是收益**，只回答「L3 到底替代了多少历史负担」；若 tail 仍背着大部分历史，说明结构没变。

### 10.4 三条硬约束（写进模块，防「单指标优化」）

1. `NO_COMBINED_SCORE = True`，任何层级都不许出现 score 类字段（有测试）；
2. 真实收益四联 `recon_rate` / `progress_events` / `calls` / `evidence` 离线一律 `unknown`，**不写 0**；
3. 模块自带警告：**事实完整 ≠ 决策充分** —— 文本里出现 written/last_failure，不代表模型下一步不需要重新读文件；
   **不要据此推断「事实越多越好」**。

---

## 11. 登记：canary readiness review（下一步，开工前逐项过）

用户评审指定三项，**在跑 canary 之前逐项核对**：

1. **@3 fingerprint 三处一致**：`pack=layered-context@3` + `renderer=epoch-segment-v1` 必须同时正确出现在
   ① run manifest、② model_call 事件、③ memo key（= 台账文件名）。三处不一致 ⇒ **不许跑**。
2. **固定 seed / 不做统计实验**：canary 只做 `legacy task` + `v3 task` 各一次，**不比 3×3**；
   不允许再出现「同臂两次运行 5 步 vs 8 步」那种噪声被当成效应。
3. **不允许中途调 policy**：canary 期间 `context_policy.json` 不得改动；
   落地方式＝两臂前后各取一次 policy 内容哈希，不一致 ⇒ 该次 canary 判 INVALID（**不重跑掩盖**）。

**后果预先声明**：canary 的用途是**发现灾难**，不是测量收益；单 run 每臂只能算观察，不能算因果。
## 9. 装配层 V1–V5：**全 PASS**（2026-09-25，0 次模型调用）

分工（用户评审确认）：**机制层**（`epoch_state` + `verify_l3_v1_v5.py`）验「状态算得对不对」；
**装配层**（`assembly_checks.py` + `verify_assembly_v1_v5.py`）验「算出来的状态**真的进入了 messages**，且未被篡改/截断/漏放」。
入口产出 `results/l3_assembly_v1_v5_verdict.json`；守护测试 `test_assembly_v1_v5.py`（7 例）。

| 门 | 判据（200 步合成轨迹） | 裁决 |
|---|---|---|
| V1 有界性 | **snapshot 真的进入**（每个检查点都含 `written:`/`commands run:`）+ **delta 逐条进入**（条数 == `current_segment.deltas`）+ 状态段 ≤ budget；**对照臂**（阈值缺省）必须超预算 | PASS |
| V2 确定性 | 同前缀两次装配逐字节相同；`epoch > 0` 必须带 `reset_reason` | PASS |
| V3 保真（硬门） | **从 messages 文本反解** written / stale / commands / failed / last_failure / unresolved == 独立重算；delta 逐条一致 | PASS |
| V4 append-only + recency-first | 段内前缀延长、reset 处切换；`kept_pairs` 升序且含最后一条、含最后一次失败 | PASS |
| V5 事实保全 | snapshot 文本里的 `written` 集合不得回退；失败发生后跨 reset 仍能看到 last failure | PASS |

### 9.1 V3 第一次跑是 FAIL —— 根因、修法、以及它证明了什么

第一次 V3 报 1 处 mismatch（k=25，`stale` 少一项）。**根因不是装配漏事实，而是校验器的基准写错了**：
渲染规则是「只列**当前不在 seen 里**的 stale」——已经重读过的路径不该再被标成 stale，
否则同一份文本会同时说「内容就在下面」和「内容已失效」，自相矛盾。

**修法（重要）**：把这个**隐式展示规则提升为具名函数** `epoch_state.visible_stale(snapshot)`，
由 **renderer 与校验器共用**；**不是**放宽校验器。
> 推论（并入 §4 追加项 C 的同族）：**展示规则必须是具名的单一事实源，校验器不许自己发明规则。**
> 这条同时是「renderer 不得私自生成解释性事实」的第一条执行条款 —— 见 §9.2 登记项。

反向对照已钉住：删掉一条**应当显示**的 stale 路径 ⇒ 校验器必须报不一致（`test_v3_checker_has_teeth_on_the_stale_rule`）。

### 9.2 登记项（用户评审提出，**本轮只登记、不改**）

**登记 A：`grounding_source`（事实来源标记）。**
未来 snapshot 的每条事实都应带来源：`recorded_fact` / `derived_state` / `renderer_text`，
形如 `{value: "port validation failed", source: "snapshot.unresolved"}`，
用途是防止 renderer 生成「解释性事实」。§9.1 的 `visible_stale` 是它的第一条执行条款（展示规则具名化）。

**登记 B：structural metrics 新增 `renderer_state_fact_ratio`。**
=> **当前 prompt 中有多少状态来自 `epoch_state`，而不是历史 observation**。
**不是评价好坏**，只用于归因：未来若出现「token 没降」，需要能回答「是 epoch 设计失败，还是 tail 太重」。
将在下一步（structural metrics）与既有 11 项一起分开报，**不给综合分**。

### 9.3 本层不做的事

不看 token、不评价好坏、不产出任何收益结论；canary 仍未开始（准入顺序见 §5）。

---

## 8. 实现状态（2026-09-25）

- 实现：`context_manager.render_epoch_segment(ctx)`（`RENDERER_ID_V3 = "epoch-segment-v1"`）+ `build_messages` 的 `@3` 分支；
- 状态来源：`epoch_state.current_segment(pairs, policy)` → `{epoch, snapshot, deltas, reset_reason}`（**只暴露这三样**，不暴露折叠后的完整状态）；
- 符合性测试：`test_renderer_v3.py`（15 例：C1×3 / C2×2 / C3×2 / C4×2 / C5×2 / 违约探针×1 / 装配层有界性×2 / 无阈值语义×1）；
- **全量回归 262 passed**；
- 装配顺序：`①system ｜ (②若给) ｜ ③task ｜ [State Segment] snapshot ｜ +Δ… ｜ tail_hint(含 step) ｜ ⑤观察对(recency-first)`；
- 段首冻结的 snapshot **不含任何随 tail 滑动的字节**（V4 约束在装配层被测试钉住）。

---

## 6. 本契约不做的事（防止范围膨胀）

- 不选具体文案、不决定 token 预算数值、不决定 tail 条数（这些是 `context_policy.json` 与后续标定的事）；
- 不改 @2 / legacy 的任何行为；
- 不引入任何 LLM 生成的摘要；
- 不调整 `epoch_state.py`（V1–V5 已过，改它必须 bump pack version）。
