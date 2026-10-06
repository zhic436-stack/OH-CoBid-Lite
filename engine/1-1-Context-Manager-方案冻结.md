# 1-1 · Context Manager 方案冻结（**暂不写代码**）

**目标（定死）**
> **在不降低任务成功质量、不破坏异质性、不增加模型调用的前提下，尽可能消除重复上下文。**

**非目标**
- 不是"把 prompt 压短"；不是"限制 Agent 探索"；不是"少 read"。
- 第一版**只接 Worker Runtime**，不动 Planner / Critic / Verifier / Reviewer / repair / Team Builder。
- **禁止 LLM 摘要**：v1 全部确定性构造，能不用模型就不用模型。

---

## 〇、必须先纠正一个口径：**"不重发"在无状态 API 上做不到**

> **每一次模型调用都必须把完整 prompt 重发一遍。** 不存在"只发增量"这条路。

所以 0-1A 里那个 `estimated_redundant_input_tokens = 9,683`（`Σinput − max(input)`）
是**"增量式"假设下的上界，不可达**，只能当"浪费规模"的指示，**不能当承诺**。

真实可达的节省只有一个来源：**让"要重发的那部分"变小**。

P1-C 真实实测（`demo-runs/p1c_result.json` + `demo-runs/p1c-log/events/`）：

    每次调用 prompt:  792  837  901 1010 1344 2294 2505 2605   (合计 12,288)
    逐步增量:             +45  +64 +109 +334 +950 +211 +100    (合计 1,813)
    最后一次 prompt = 792（前缀，30%）+ 1,813（累积历史，70%）

结论：

- **legacy 的 prompt 随步数线性增长**，增长项 = 全部历史原文；
- layered 的目标是让 **prompt_k 近似常数**；
- 因此 1-1 的核心指标**不是总量**，而是 **`prompt_k` 的曲线（斜率与截距）**——
  它有界的程度决定收益，而且**在长任务上收益线性放大**：
  8 步时预计只省 10%–30%，20 步以上才是指数级差别。
- **A/B 的结论必须包含"曲线是否真的变平"**，否则"总量降了 X%"有可能只是这次任务短。

---

## 一、`layered-context@2` 的七层

| 层 | 内容 | 稳定性 | 生命周期 | 谁能共享 |
|---|---|---|---|---|
| **① Immutable Prefix** | Worker action protocol、权限模型、completion contract、Evidence/安全硬规则 | **逐字恒定**（目标：整个 run 内零变化） | 全 run | **可跨 role / 跨 family 共用** |
| **② Role / Family Prefix** | Worker 工作方法 + 本 family 的协议适配（**承担 I7**） | 按 (role, family) 恒定 | 全 run | **同 role 部分共用；family 部分必须独立** |
| **③ Task Context Pack** | objective、deliverables、allowed resources、**relevant** Plan Lock slice、required evidence、repair ticket（如有） | 单任务内恒定、只读 | 单任务 | 同任务事实可共享 |
| **④ Working State** | 程序维护的结构化状态（见 §三） | 每步变，**有界** | 单任务 | **每 Agent 独立** |
| **⑤ Observation Tail** | 最近若干条 observation 原文 + 更早条目的引用（见 §四） | 每步变 | 单任务 | **每 Agent 独立** |
| **⑥ Artifact References** | 路径 + sha256 + version + 行区间（见 §五） | 按需 | 单任务 | 同任务可共享（只读） |
| **⑦ Never Repeat** | 明确黑名单（见 §六） | — | — | — |

**装配顺序固定为 ①②③④⑤⑥**，顺序本身也是协议的一部分（位置一变，供应商前缀缓存全废）。

---

## 二、七层与现有代码的对应（不能凭空发明内容）

| 层 | 现有来源 | 1-1 是否改内容 |
|---|---|---|
| ① | `worker_runtime.py:38-57` 的 `SYS_WORKER`（已是稳定文本） | **不改一个字**（单变量纪律） |
| ② | 目前没有 family 适配层 | v1 **先留空**（结构留位，不引入新文本） |
| ③ | `WorkerRuntime.brief()`（objective/deliverables/evidence/declared/…) | **不改内容**，只是把它从"每步重发的 user 消息"变成"③ 层" |
| ④ | 目前**不存在**（全靠历史原文） | **新增，程序构造** |
| ⑤ | 目前 = 全部历史 observation | **新增窗口规则** |
| ⑥ | 目前 = 内联正文（`read_file` 结果直接进消息） | v1 保留 `read_file` 行为，但**已给过的正文不再重复内联** |
| ⑦ | 目前**不存在** | **新增黑名单** |

---

## 三、④ Working State 的确定性生成（不调模型）

**关键思想：把"发生过什么"压成状态，不重放"当时怎么聊的"。**

由程序从**已有的确定性事实**构造（全部来自 `Workspace` 的 declared/changed、事件日志、任务契约）：

    [Working State]
    step: 5/8
    read (unchanged since): sandbox/port_util.py@sha256:ab12…, sandbox/test_port_util.py@sha256:cd34…
    written: (none)
    last_command: (none)
    last_result: OK
    remaining_budget: (none)        ← 0-1B 尚未启用，先留字段

规则：

- **只写可从程序事实推导的内容**，不写"总结性叙述"；
- 每个字段**有界**（列表最多 N 条 + "其余 M 条见 artifact ref"）；
- **绝不写"模型说过什么"**（那是历史重传的入口）。

---

## 四、⑤ Observation Tail 保留规则（**先定规则，不拍数字**）

v1 候选规则（**全部可机检、无模型参与**）：

1. **总是保留最后一条 observation 原文**（它是模型下一步决策的直接输入）；
2. **总是保留最后一次失败**（错误信息不能因为窗口滑走而消失）；
3. **总是保留当前命令的完整结果**；
4. 其余按**条数窗口 N** 或**token 预算 W** 截断，被截掉的条目降级为一行引用
   `{step, action, ok, sha256(result), 一句话参数摘要}`；
5. 同一次 `read_file` 的正文若已出现在更早的 observation 里，**降级为 artifact ref**。

**N / W 的具体数值不在方案里拍**：先按规则跑通，再用真实数据定（与 0-1B 同一条纪律）。

---

## 五、⑥ Artifact Reference 规则

    artifact: sandbox/port_util.py
    sha256: ab12…   version: 3   lines: unchanged since step 3

- 大文件正文**只在模型真的 `read_file` 时才进入消息**；此后一律引用；
- version 由程序按"该文件被写的次数"维护；
- **可能比摘要还省**：一次 read 的正文 950 token，之后 7 步每步省 950。

---

## 六、⑦ Never Repeat 黑名单

- 完整 event log；
- 全量历史 action/observation 原文（①②③④⑤⑥ 之外的部分）；
- **已写入文件且可重新读取的代码正文**；
- **其他 Critic 的盲审意见**（I4）；
- 与当前 task 无关的 Plan 内容；
- **全公司 memory**（Company/Role/Family/Agent 四层都不进 Worker 上下文）。

> 这一层很关键：**没有它，Context Manager 会自己慢慢重新膨胀**。

---

## 七、I7 异质性边界（C-2 落到 pack 里）

| 共享级别 | 层 | 说明 |
|---|---|---|
| **可跨 family 共用** | ① | 只放**事实与协议**，绝不放推理立场 |
| 同 role 可部分共用 | ② 的 role 段 | Worker 的工作方法 |
| **必须独立** | ② 的 family 段 | DeepSeek / GPT / GLM 的协议适配各自独立 |
| 同任务事实可共享（只读） | ③ ⑥ | objective / 资源清单 / artifact ref |
| **每 Agent 独立** | ④ ⑤ | Working State 与 Observation Tail **绝不跨 Agent 复用** |

**红线**：不得为了 prefix cache 把不同 family 的 Worker 喂成同一套"思考方式"。
> 我们共享的是**事实与协议**，不是**认知方式**。

> 注意：v1 只有 `deepseek-chat` 一个 Worker family（`models.json` 里只有它开了 `worker: true`），
> 所以 A/B 无法验证 family 隔离**本身**；只能验证"② 层结构就位且为空"，并把它登记为**待证项**。

---

## 八、Scheme 2 正式定义（0-2 留的接口在这里填）

    pack_id            = layered-context
    pack_version       = 2
    memo_scheme        = 2
    semantics_scheme   = 1

- `canonical_messages` **必须由 Context Manager 的最终输出生成**——
  memo 判断的是 **"实际送给模型的语义输入是否相同"**，**不是**原始 event history 是否相同；
- `prompt_semantics_fingerprint` 的输入（0-2 已定义接口）= pack 身份 + role prompt 版本 + 协议版本 + model + family；
  **仍然不含整仓 hash**。

---

## 九、附带新增：让 prefix stability 从 `unknown` 变成可测（**0 次模型调用**）

> **先记一个必须说清的事实**：**P1-C 的 Worker 根本没有 P0 调用台账**。
> `worker_runtime.py` 只维护 `self.calls / tokens_in / tokens_out` 与事件日志，**不用 RunStore**。
> 后果：① Worker 上的 `memo hit` 目前**恒为"不适用"**（不是 0，是没有这条通路）；
> ② 0-2 刚建立的 pack / memo 语义**对 Worker 目前是空转的**。
> 所以 A/B 里的"memo 行为是否保持正确"这一项，v1 只能登记为 **N/A + 原因**；
> 真正能验的是"同样的 pack + 同样的状态 ⇒ 同样的 canonical digest"（下面这条遥测就能机检它）。

0-1A 已经定义了 `prompt_prefix_hashes` 字段，但**目前没有任何 writer**，所以历史 run 上它恒为 `unknown`。

1-1 顺带补上：Worker 每次调用时把 **pack 身份 + 逐条消息哈希链 + canonical digest** 写进已有的 `model_call` 事件
（**只加字段，不改 prompt、不新增调用**）。收益：

- `estimated_prefix_stability` 第一次变成实数；
- 可以机检"① 层是否真的逐字恒定"（这正是 1-1 的核心主张）；
- A/B 能区分"prompt 变短"与"prefix 更稳"两件不同的事。

---

## 十、A/B 预登记（**跑完不改**）

**before 臂** = P1-C 同一真实任务（已冻结在盘：`demo-runs/p1c_result.json` + `demo-runs/p1c-log/` + `demo-ws/T1/`）
**唯一主变量** = Worker 的**历史表示方式**（`legacy-full-history@1` → `layered-context@2`）

### 质量硬门（任一退化 ⇒ **token 再低也判失败**）

1. 任务必须**同样完成**（跑到 `SUBMITTED` 且合同通过）
2. Evidence 必须**同样 PASS**（`python -m pytest sandbox/test_port_util.py -q` 退出码 0）
3. 不得产生**新的越界写或协议错误**（`unexpected_changes` 为空、无 `BAD_ACTION`）

### 效率指标

4. network calls 是否增加（**不得增加**）
5. total input tokens
6. `tokens_per_progress_event`
7. `tokens_spent_without_progress`
8. `estimated_redundancy_ratio`

### 附加观察（先不设成功硬门）

`prompt_k` 曲线（斜率/截距）、output tokens、memo hit、`estimated_prefix_stability`、
action 数、recon 数、步数。

### 预登记的执行规程（**否则 A/B 直接失效**）

- **每次运行前必须从同一 seed 重建工作区**：`--seed sandbox --seed-into sandbox`。
  P1-C 那次已经把 `demo-ws/T1/sandbox/port_util.py` 修好了；**不重建 = 第二轮变成"已完成的任务"**。
- 两臂**交替执行**（排除顺序效应），同一模型 `deepseek-chat`、同一 `--steps` 上限、同一温度。
- **除了"历史怎么表示"，其它一律冻结**：`SYS_WORKER` 字节、`brief()` 内容、
  现有的 `assistant[:1500]` / `observation[:3000]` 截断、action 协议、`max_steps`。

### 样本量（**待你裁定，涉及花钱**）

| 方案 | 成本 | 得到什么 |
|---|---|---|
| 每臂 1 次 | 约 16 次调用 | **只能算观察**：LLM 采样非确定，单 run 不能当因果（本项目已有此纪律） |
| **每臂 3 次、交替**（建议） | 约 48 次调用 | 中位数可比；能看出 `prompt_k` 曲线是否稳定变平 |
| 每臂 3 次 + 一个更长任务（≥16 步） | 更多 | 能直接看到"收益随步数放大"，但那要新造任务 |

**建议：每臂 3 次、交替**，并只报告"曲线是否变平 + 三项质量硬门"，不做"总量降 X%"式的单点结论。

---

## 十一、实施步骤（**方案冻结后才动代码**）

1. 新增 `context_pack_impl.py` 或把实现注册进 `context_pack.py` 的 `REGISTRY`
   （`(layered-context, 2) → memo_scheme 2 / semantics_scheme 1`），**并让它进 MODULES**（0-2 判据 14 同理）。
2. `context_manager.py`：`build_worker_context(task, ws, events, pack) → messages`（**纯函数、确定性、无模型**）。
3. `worker_runtime.py`：把"构造一次 + 每步 append"改成"每步重建"；**其余一字不动**。
4. 遥测：`model_call` 事件补 pack 身份 / 前缀哈希链 / canonical digest。
5. `test_context_manager.py`：确定性、七层边界、I7 边界、⑦ 黑名单、④⑤ 有界性、
   "同样的状态 ⇒ 同样的 messages"（scheme 2 的前提）。
6. 全量回归（当前 174 项）必须继续全绿；**legacy 黄金向量不得变**。
7. 冻结 A/B 判据 → 按 §十 执行 → 写报告 + WORKLOG。

---

## 十二、风险与回退

| 风险 | 处置 |
|---|---|
| ④⑤ 压缩掉模型真正需要的信息 ⇒ 任务失败 | 质量硬门一票否决；⑤ 规则 1–3"总是保留"就是为此设的 |
| 让模型"变笨"（不敢探索、少 read） | **不设任何 read 数量上限**；只改"怎么表示历史"，不改"能不能探索" |
| 缓存亲和把不同 family 同质化 | ② 的 family 段必须独立；④⑤ 绝不跨 Agent 复用 |
| `pack_version` 切换污染旧 run | 0-2 已解决：pack 进指纹、key 方案由 pack 决定、旧 run 固定 legacy |
| 回退 | 把 Worker 的 pack 换回 `legacy@1` 即回到今天的行为（0-2 已保证两者可共存） |

---

## 十三、需要你裁定

| # | 问题 | 我的建议 |
|---|---|---|
| **R1** | 样本量：每臂 1 次 / **3 次交替** / 3 次+长任务 | **每臂 3 次交替**（单次只是观察，本项目已有纪律） |
| **R2** | 是否采纳"遥测前缀哈希链"（0 次模型调用，让 prefix stability 可测） | **采纳**，否则 1-1 的核心主张"① 层逐字恒定"无法机检 |
| **R3** | ② Role/Family Prefix 在 v1 是否留空 | **留空但留位**（不引入新文本，避免变成第二个主变量） |
| **R4** | ⑤ 的窗口用"条数 N"还是"token 预算 W" | **先用 token 预算 W**（与省 token 的目标同尺度），N 作为上限兜底 |
