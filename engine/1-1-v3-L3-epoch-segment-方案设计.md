# 1-1 v3 方案设计：L3 / epoch-segment 上下文布局

> 状态：**设计稿，待裁定**。本文只设计，不含施工授权。
> 前提：**A 已裁决为 unrecoverable**（见 WORKLOG 2026-09-25），旧日志考古终结；
> v1 的 dry-run 一脉永久降级为 historical approximate analysis only；
> 精确 structural readiness baseline **只从 event schema v2 之后的新真实运行开始积累**。
> 主任务定义（用户 2026-09-25）：核心问题不是「怎样让 append_only 永远等于 1」，
> 而是「**怎样在「上下文有界 / 最新状态正确 / prefix reset 尽可能少」三者之间得到可验证的最优结构**」。

---

## 0. 目标函数：一个三角，不是一个最大值

              append-only
                  ▲
                 / \
                /   \
               /     \
      bounded ◄────────► recent correctness

- **有界**：段与上下文总体积不随步数无界增长；
- **最新状态正确**：任何时刻模型看到的 state 必须是当前真值，不得是过期快照；
- **append-only 尽可能长**：两次必要 reset 之间尽量不破前缀。

**正式目标（改写）**：不是 append_only = 1，而是
> **最大化两次必要 reset 之间的有效工作量**（actions / progress events / tokens per reset）。

理由：把 append_only 当 0/1 目标，唯一最优解是「永远追加」，而我们正是要消灭历史无限增长。

---

## 1. 结构（三层，两套窗口）

    Stable Prefix            ①②③          run 内恒定字节
    ────────── prefix boundary ──────────
    State Segment
        Snapshot(epoch N)                    确定性、可重建、带 canonical digest
        delta N.1 … delta N.k                append-only，只记录 state 变化
    Recent Observation Tail                  原始观察，recency-first

达到阈值 → 把当前 segment 压成新的确定性 Snapshot → epoch N+1 → **一次有意识的 prefix reset** → 再进入 append-only 一段。

**关键区分（v1 失败的核心教训）**：
- State Segment 与 Observation Tail 是**两个独立窗口**，各自有各自的预算与丢弃策略；
- v1 是「一条 Working State 消息每步原地重写 + 尾部 append」⇒ 前缀被就地打断（Claim C，已 VALIDATED）；
- v3 是「段首快照 + 段内追加 + 尾部独立」⇒ append-only 在**段内**成立。

---

## 2. Q1 Snapshot 放什么（只能来自程序事实，禁止 LLM 总结）

Snapshot 只允许包含**可由事件日志与 workspace 确定性重建**的字段。逐项：

| 字段 | 来源 | 语义 |
|---|---|---|
| written | write_file 的 observation.result.sha256 | 程序写出的每个文件当前版本 |
| seen | read_file 的 observation.result.content_sha256 | 模型看过、且**内容仍在上下文里**的文件版本 |
| stale | seen 与 written 冲突后的差集 | 读过之后被改过 ⇒ 旧内容作废 |
| commands / failed | observation.result.ok 计数 | 已成功执行的命令数、失败动作数 |
| last_command | 最近一次成功的 run_command | 供模型判断上一步做了什么 |
| changed_resources | write/delete 的实际差集 | 提交契约用的**程序事实** |
| evidence | 程序实跑验收命令的 PASS/FAIL/UNKNOWN | **不是模型声称**，与 v1 _verify_contract 同源 |
| unresolved | 最近一次 submit_rejected 的 problems 清单 | 程序生成的问题列表，未解决必须显式保留 |
| epoch | 段序号 | 只作序号，不参与语义 |

**明确不放**：模型的自然语言总结、模型的自我评价、「我认为已完成」之类主张、
任何未经程序验证的判断。**理由**：Snapshot 必须可重建（见 Q6），模型生成物不可重建。

---

## 3. Q2 Delta 放什么（真正改变 state 的最小结构化事实）

一条 delta = **一次动作引起的 state 变化的最小差分**，且每个字段都必须**可判定**：

| 动作 | delta |
|---|---|
| write_file | op=write, path, sha256, bytes |
| read_file | op=read, path, sha256 |
| run_command | op=cmd, exit_code, ok |
| submit_rejected | op=reject, problems[] |
| （删除类动作，若未来引入） | op=delete, path |

**硬约束（防止「旧历史换个格式继续追加」）**：
1. delta **不得**包含已被后续 delta 取代且不再需要的内容 —— 例如某文件的旧 sha256：
   它只在被取代前有效，之后由 snapshot 的 stale 集表达；
2. delta 是**差分**，不是「当前完整状态的副本」；把完整状态写进每条 delta 等于把 v1 的
   原地重写换个名字，**附录 A 给出机检判据**；
3. delta 只描述**程序可判定的事实**，不含模型解释。

---

## 4. Q3 什么时候 reset（候选触发器；**先设计，不拍脑袋定阈值**）

候选触发器（全部为确定性可机检的布尔式）：

| 编号 | 触发器 | 依据 | 备注 |
|---|---|---|---|
| T1 | estimated_segment_tokens ≥ budget | 与 0-1B budget 层同源 | 主触发器 |
| T2 | delta 条数 ≥ N | 段长上限 | 兜底 |
| T3 | 出现**高价值边界**：一次 submit_rejected 或一次失败的 run_command | 天然信息断点 | 有语义理由，不是纯计数 |
| T4 | artifact churn：stale 集发生变化 | 旧内容作废 ⇒ 压缩收益变大 | 锦上添花 |
| T5 | 步数预算将尽（step 接近 max_steps） | 让最后一次调用的 state 尽量新 | 待评估 |

**纪律（沿用 0-1B）**：**不内置任何阈值**。所有阈值只能由人写进 context_policy.json；
缺省 null ⇒ 不触发；策略文件里必须带 _note 说明「禁止拍脑袋填写」，待真实数据积累后标定。

**形态要求**：reset 决策必须是**纯函数**
    should_reset(segment_stats, policy) -> (bool, reason)
且 reason 必须写进事件日志（可审计：每一次 reset 都能回答「为什么这次 reset」）。

---

## 5. Q4 reset 后什么必须留下（不可丢清单 + 机检）

Snapshot 的**必含集**（缺任一项即判 Snapshot 不合法，由程序机检，不靠人看）：

1. **当前文件版本**：written 的 path → sha256 全量；
2. **已完成动作事实**：read/write/cmd 的结果级事实（不含原文）；
3. **最后一次失败**：永不因窗口滑走而消失（与 v1 select_tail 的 mandatory 规则一致）；
4. **当前 evidence 状态**：程序实跑结论；
5. **unresolved issue**：未解决的契约问题清单。

`forbidden` 的反面：**不得**因为 reset 而丢失这五项中的任何一项 —— 这正是「有界但不撒谎」的分界线。

---

## 6. Q5 Recent Observation Tail 怎么配合

- 继续 **recency-first**：保留**最近** N 条原始观察，不是最早 N 条；
- **明确禁止**为了 prefix cache 把最早 observation 留在尾部（用户多次强调的原则）：
  优先级恒为 正确完成 > 有效认知 > 减少 token > cache affinity；
- 窗口丢弃规则沿用 v1 已验证的两条 mandatory：**总是保留最后一条 observation**、
  **总是保留最后一次失败** —— 这两条在 v1 已被独立验证过，v3 直接继承，不重新发明。

---

## 7. Q6 如何避免 Snapshot 撒谎（本节是 L3 的合法性根基）

三条硬约束：

1. **纯函数可重建**：snapshot 必须等于 snapshot_of(events[0..t], ws_state)；
   同输入必须同输出（确定性，无时间戳、无随机、无 run id）；
2. **canonical digest**：Snapshot 落盘带 canonical digest（复用 run_store.canonical 的规范序列化），
   **digest 进事件日志**（新事件 snapshot_used）；
3. **机检对账**：每一步都能用「事件日志重建出的 snapshot digest」与「当时实际使用的 digest」比对 ——
   **这就是 A-G1 在 snapshot 层的对应物**。不等即判装置失效，停止实验。

**推论（重要）**：正因如此，Snapshot **不得**包含任何模型生成的自然语言 —— 否则不可重建，
上述对账立刻失效。这条把「用 LLM 摘要做压缩」永久排除在 L3 之外（与产品宪法一致）。

---

## 8. Q7 如何衡量 reset 好坏（指标；**不给综合分**）

用户指定的七个：

    prefix_resets                    一段期间内的 reset 次数
    actions_per_prefix_reset         每次 reset 之间完成了多少动作
    progress_events_per_prefix_reset 每次 reset 之间的进展事件数（write/run/submit ok）
    tokens_per_prefix_reset          每次 reset 之间的 token 吞吐
    max_segment_tokens               段内峰值（有界性的直接证据）
    dynamic_suffix_tokens            动态区大小
    prefix_promise_kept              声明稳定区是否被守住（沿用 1-1 已有指标）

**建议补充（都指向"能不能相信这套结构"）**：

    segment_append_only_ratio   段内 append-only 成立的调用占比（与全局 append_only 分开报）
    snapshot_rederive_match     重建 digest == 使用时 digest（布尔/占比）—— Q6 的可观测化
    dropped_facts_after_reset   reset 后不可再查的旧事实条数（证明"没丢关键事实"）
    state_grounding_errors      模型声称与程序事实矛盾的次数（把"snapshot 撒谎"变成可观测）

纪律：**不产出任何综合 cache 分数**；物理含义不同的量分开报（沿用 D4）。

---

## 9. Q7b 如何版本化

- 新 pack：**layered-context@3**，独立 pack version；
- **独立 memo semantics**：与 @1/@2 的 call_key 方案分开，需 golden vector 测试
  「同输入 + 不同 pack version ⇒ 不同 call_key」（已登记为硬约束）；
- **不覆盖 layered@2 failed-baseline**：@2 永久可解析，用于历史 replay 与失败基线对照；
- 老 run 永远用自己的 pack 重放（C-1 规则）；
- @3 命名建议：layered-context@3（epoch-segment），registry 里 status=candidate，
  **未过 canary 硬门前不得设为默认**。

---

## 10. Step 3：先免费验证，再决定是否付费

**在调用任何真实模型之前**，必须用离线手段验证以下五条（全部基于 schema v2 精确 replay /
fake trajectory / 离线事件流，**0 API 成本**）：

| 编号 | 待验证 | 手段 | 判据 |
|---|---|---|---|
| V1 | segment 是否有界 | 离线重放 + 段统计 | max_segment_tokens 收敛，不随步数线性增长 |
| V2 | reset 是否按设计发生 | 喂入构造好的触发条件 | should_reset 的 reason 与预期一致，次数可预测 |
| V3 | snapshot 是否确定性 | 同事件前缀重建两次 | digest 完全相同（且与使用时记录的一致） |
| V4 | 段内 append-only 是否成立 | 逐调用前缀哈希 | segment_append_only_ratio = 1.0（段内） |
| V5 | reset 后最新事实是否完整 | 不可丢清单机检 | 五项必含集全在，dropped_facts 只含非关键项 |

**这五条没过之前不调用真实模型。** 真实 canary 仍然最后才跑（1 legacy + 1 v3，不比 3×3）。

**装置校验必须先于一切**：V3 的对账就是本层的 A-G1 —— 过不了就不准产出任何 structural 结论（I9）。

---

## 11. 待裁定（D1–D4）

| # | 分岔 | 我的建议与理由 |
|---|---|---|
| D1 | 阈值初值：留空（全 null）还是给一组「待标定」候选？ | **留空**。沿用 0-1B 纪律：真实的 W/N 只能由人写进策略文件；离线重放可以用来**观察**阈值敏感性（免费），但不得自动写回 |
| D2 | 是否允许在 snapshot 之外再做「delta 折叠」（把 k 条 delta 压成 1 条等价事实）？ | **不允许**。折叠引入了新的表达层 ⇒ 新的可撒谎面；要压缩就 reset 出新 snapshot，路径唯一 |
| D3 | reset 粒度：整段一次 reset，还是只 reset 最旧一段（增量式 epoch）？ | **先做整段一次 reset**（简单、可验证）；增量式 epoch 属于 v3.1，除非离线验证显示整段 reset 的代价不可接受 |
| D4 | 是否需要为 L3 单独做一次仪器标定？ | **需要，且它就是 V3**：snapshot_rederive_match 必须先在离线轨迹上全通过 |

---

## 12. 与 v1 / v2 的关系（不覆盖、不续命）

| pack | 状态 | 用途 |
|---|---|---|
| legacy-full-history@1 | reference | 无界增长参照 |
| layered-context@2 | **failed-baseline（永久保留）** | 有界成立但前缀稳定性差；端到端 FAIL；历史 replay 基线 |
| layered-context@3（本方案） | candidate | epoch-segment；未过 canary 硬门前不得设为默认 |

**同一问题不同时改两个变量**：v3 相对 @2 的改变是「④ 的表示方式」（整段重写 → 快照+增量），
**不含** ①②③ 的内容变化、不含 W/N 调整。若将来要动 ②/③ 内容，另立单变量。

---

## 13. 裁定生效（2026-09-25）：D1–D4 全部通过 + 两条新增内部不变式 + 固定门序

### 13.1 D1–D4 裁定（全部按建议通过）

| # | 分岔 | 裁定 | 理由 |
|---|---|---|---|
| D1 | 阈值初值 | **留空（全 null）** | 离线只做 sensitivity scan，产出**候选区间**，绝不自动写回生产策略——在单条轨迹上拟合阈值就是过拟合 |
| D2 | delta 折叠 | **禁止** | 折叠引入新的表达层 = 新的可撒谎面；要压缩就 reset 出新 snapshot，路径唯一 |
| D3 | reset 粒度 | **先做整段一次 reset** | 增量式 epoch 留 v3.1——不要提前优化一个还没被证明存在的问题 |
| D4 | 独立仪器标定 | **需要，且它就是 V3** | snapshot_rederive_match 必须先在全离线轨迹上通过 |

### 13.2 两条新增内部不变式（用户补充，与 §4 / §5 同级）

**I-A「只有 Snapshot 有权压缩历史状态」**
- 段内 delta 只准追加**最小差分**；任何「把 k 条 delta 折成 1 条等价事实」的动作一律禁止；
- 压缩历史状态的**唯一**合法入口 = 新建 epoch 时由 snapshot_of() 重建，因此压缩点唯一、可审计、可复算；
- 推论：段内不存在任何「改写历史」的代码路径 ⇒ V4 的段内 append-only 是结构保证，不是纪律要求。

**I-B「Snapshot 是 state，不是 compressed log」**
- snapshot 只回答**当前是什么样**，不回答**这期间都发生过什么**：
  - last_command = 最后一次命令（含 exit_code），**不是**命令历史；
  - command_count = 计数，**不是**命令列表；
  - written = 当前相关 artifact 的**有效版本**，被后续版本取代的条目必须移入 stale；
  - seen / stale 同样只保留**当前有效**的版本，失效版本必须被丢弃；
- **完整审计历史继续留在 Event Log**，snapshot 不为审计负责；
- 把「审计要求」读成「snapshot 必须记住一切」是错误推理，会重新造出无界增长（正是 L3 要消灭的东西）。

### 13.3 V1–V5 门序（固定，不许并行抢跑、不许跳级）

```
V1 Boundedness       -> V2 Reset Determinism -> V3 Snapshot Fidelity (HARD) -> V4 Segment Append-Only -> V5 Fact Preservation
```

- **V3 是 Snapshot 的资格证**：snapshot_used_digest != snapshot_rederived_digest ⇒ SNAPSHOT_FIDELITY_FAIL
  ⇒ **该 snapshot 不得进入任何 structural metric**（与 I9 同源）；
- A-G1 保护的是 **replay（输入侧逐字节）**，V3 保护的是 **state compression（状态侧可重建）**——
  同一个 I9 在两个面上的实例化，**两者不许互相顶替**；
- **任一失败 ⇒ 停，不调用真实模型**；全过之后才决定 canary（1 legacy + 1 v3，仍不比 3×3）。

---

## 15. `layered-context@3` 接线完成（2026-09-25，只接线，未跑 canary）

**改动面（3 个文件，全部属版本语义层，无 prompt 行为改动）**：

| 文件 | 改动 |
|---|---|
| `context_pack.py` | 新增 `LAYERED_ID/V2/V3` 与状态常量；REGISTRY 注册 `layered-context@3`（candidate）；每条补 `status` / `default_eligible`；新增 `status()` / `is_default_eligible()` / `registry_components()` |
| `vdc_resumable.py` | MODULES 增加 `epoch_state.py`（@3 的实现体必须进指纹） |
| `test_pack_v3_wiring.py`（新，16 例） | P0–P4 门 + G1–G4 黄金向量 |

**禁止项确认**：未改 `worker_runtime.py`；未改 SYS_WORKER / brief / state render / tail render / observation；未调任何阈值；未调用真实 API。

### 15.1 三套并存与默认解释（G4 / P0）

```
registry_components() = [layered-context@2, layered-context@3, legacy-full-history@1]
legacy-full-history@1  status=reference        default_eligible=True    memo_scheme=1
layered-context@2      status=failed-baseline  default_eligible=False   memo_scheme=2
layered-context@3      status=candidate        default_eligible=False   memo_scheme=2
```

- `legacy()` 仍指向 `legacy-full-history@1` —— **新增 @3 没有改变任何默认解释**；
- 缺 `context_pack` 字段 ⇒ `legacy@1, inferred=True`（G4 通过）；
- 未知版本（`@999` / `@1` / `@4` / 未知 id）⇒ `PackVersionUnavailable`，**fail closed、无 fallback**，
  且**不被 `allow_fingerprint_change` 放行**（P3 通过）。

### 15.2 memo 隔离（P1 / G1–G3，全部为钉住值）

```
legacy（无 pack / 显式 @1）  call_key(step,a,m,f,MSGS) = 586377a178b6e118e5bcf959c4930a6f
layered-context@2            call_key(...)             = 6e4a5d8b027c42fa5ba402475a77a849
layered-context@3            call_key(...)             = 33a31fb3e5dc15784b85597c13c86c0d
```

同 messages / model / role / family，**不同 pack ⇒ 不同 key**（三把互不相同）；
@3 的 `prompt_semantics_fingerprint` = `5cf57c45…`，@2 = `97853907…`（pack 身份进指纹）；
legacy 的 `prompt_semantics_fingerprint` 恒为 `None`（scheme 1 不用它）；
@3（scheme 2）缺 `semantics_fingerprint` ⇒ 直接 `RunStoreError`（**拒绝静默复用**）。

### 15.3 fingerprint 边界（P4，0-2 的核心）

- `epoch_state.py` 进 MODULES；**从指纹输入里去掉它，指纹就变**（`57f2c1d4…` ≠ `d622c692…`）
  ⇒ 它真的参与计算，而不只是出现在列表里；
- 在**副本**上改一行内容 ⇒ 指纹变化（不动真实源码）；
- pack 版本进指纹：`wf(legacy) ≠ wf(@3)`；`wf(无参) == wf(legacy)`（零参语义不变）；
- **legacy 的 memo key 结构上不含任何代码哈希**：其 scheme 1 的 body 恰为
  `{step, agent, model, family, messages}` 五项，独立重算 `sha256(body)[:32]` 逐位等于黄金值
  ⇒ 「改注释 = 打穿全库历史 memo」在结构上不成立。

**已登记的后果（不是缺陷，是设计属性的代价）**：`MODULES` 是**扁平列表**，不分 pack ——
加入 `epoch_state.py` 会让**所有旧 run**（含只用 legacy 的）的 `wf_fingerprint` 一起变化，
旧 run 再 resume 时必须显式 `allow_fingerprint_change`。这是「包实现进指纹」这条既有约定的直接后果；
「按 pack 分表算指纹」属设计改动，**未做**，登记待裁定。

### 15.4 接线时发现的两处缺陷（均已附证据，均未擅自修）

**① `build_messages` 没有 @3 的装配分支 ⇒ 声明 @3 会静默套用 @2 的装配（canary 前必须解决）**

证据：`context_manager.py:251` 只判 `cp.is_legacy(decl)`，**其余一律落入同一个分层分支**（`:283-305`）。
后果：现在把 run 声明为 `layered-context@3`，装配出来的是 **@2 的布局**，而 `meta["pack"]` 与事件日志都会写 `@3`
——**标签是 @3、装配却是 @2**，正是本阶段要消灭的那类静默错误。
因此：**@3 目前只是「可被声明、可被解析、可进指纹」，还没有装配实现**；
canary 的准入条件因此是「@3 装配分支 + 声明即装配」，而不是「注册表里有 @3」。

**② `test_context_pack.py::test_04` 存在执行顺序依赖（pre-existing，与本次接线无关）**

证据：单独运行该用例 —— `python -m pytest "test_context_pack.py::test_04_missing_pack_implementation_is_unavailable" -q`
⇒ `FAILED … AssertionError: 找不到 pack 实现必须拒绝`；整个文件一起跑 ⇒ `17 passed`。
根因：该用例把 manifest 写成 `layered-context@2` 并注明「未注册」，但 @2 自 1-1 起**已永久注册**
（`context_pack.py:73`）；它能通过只是因为同文件里更早的用例用 `_drop_v2()` 把 @2 从进程级 REGISTRY 里弹掉了。
**未修**（改测试不在本阶段授权范围）；已在新测试文件里用 `importlib.reload(cp)` 的 autouse fixture 保证
自己的用例与执行顺序无关，并用 `@999` 独立钉住「未注册 pack 必须拒绝」。

### 15.5 验收

- 新测试 `test_pack_v3_wiring.py`：**16 passed**（P0 ×3 / P1 ×3 / G1 ×1 / G2 ×1 / G3 ×1 / G4 ×1 / P3 ×2 / P4 ×4）；
- **全量回归 247 passed**（此前 231）；
- 本阶段**没有**产出任何 token / 收益结论 —— 接线只证明「这套 pack 是可识别、可隔离、可追溯的」。

### 15.6 canary 准入清单（完成前不跑真实模型）

1. @3 装配分支（`context_manager.py`）—— 声明 @3 必须真的装配 @3；
2. 装配完成后再过一遍 V1–V5（同一根轨迹，验证装配层而非仅机制层）；
3. canary 只允许 `legacy@1 vs layered-context@3`（**不比 3×3、不带 @2**）。

---

## 14. V1–V5 免费离线验证：**全部 PASS**（2026-09-25，0 次模型调用）

| 项 | 文件 |
|---|---|
| 机制实现 | `epoch_state.py` |
| 离线夹具（测试专用，**永不写回策略文件**） | `l3_fixtures.py` |
| 单元测试（19 例） | `test_l3_epoch_segment.py` |
| 一键验证入口 | `verify_l3_v1_v5.py` → `results/l3_v1_v5_verdict.json` |

**全量回归 231 passed**（此前 212，新增 19）。全部数字标 `evidence_class = offline_fixture`：
它们来自确定性合成轨迹，**只支撑机制裁决，不构成对任何真实运行的结论**（I9）。

| 门 | 判据 | 观测 | 裁决 |
|---|---|---|---|
| V1 有界性 | 有界臂 `max_segment_tokens ≤ budget` 且不随步数增长；**对照臂必须线性增长** | 40 步 295 / 240 步 296（budget=320）；对照臂 401 → 2371；reset storm 0 | PASS |
| V2 reset 确定性 | `should_reset(stats, policy)` 纯函数；T1–T5 各自可触发且 reason 指明触发器；阈值未知 ⇒ `threshold_unknown` | 五触发器全 True；重复调用逐字相同；未知态与 disabled 态如实报出 | PASS |
| V3 snapshot 保真（**硬门**） | 每一步 增量链(snapshot+deltas) digest == 全量重算 digest；digest 落盘往返不变；必含集齐；无自由文本 | 120/120 步匹配；往返不变；必含集 []；grounding 0 | PASS |
| V4 段内 append-only | 段内每次连续调用都必须是前缀延长；断点**恰好**等于换段次数（两个独立计数器一致） | 119 次比较、9 次断点 = 9 次换段；段内 100%；`segment_append_only_ratio = 0.9244` | PASS |
| V5 事实保全 | reset 前后必含事实差集为空；最后一次失败跨 reset 仍在；**窗口式实现对照片必须被抓到** | dropped = 0；失败跨 reset 存活；对照片丢掉 `last_failure` + `unresolved` | PASS |

### 14.1 门抓到的两条真问题（说明它不是走过场）

**① V3 抓到二次 fold（静默数值错误）。** 首版实现里封段时写成 `state = fold_state(state, deltas)`，
而 `state` 早已在逐步累积中包含这些 delta ⇒ `commands / failed` 被**重复计数**。
单看渲染文本完全看不出来；是「增量链 vs 全量重算」的逐步对账把它逼出来的。
修复：封段只做「抄写 + epoch+1」，**不重新 fold**。

**② V4 抓到一条结构性约束（写进设计，不只是一处 bug）。**
v1 把「content already in the context, no need to re-read」写在 ④ 里；
在 L3 中 ④ 是**段首冻结的字节串**，而尾部窗口每步滑动 ⇒ 该行每步都变
⇒ 实测 180 步里出现 **56 次断点 vs 只有 9 次换段**，段内 append-only 直接塌掉。

> **新增设计约束（硬）：State Segment 内的任何字节都不允许依赖尾部窗口的当前内容。**
> 可见性断言属于**动态区**，移出 snapshot，改由 `render_tail_hint()` 承担，
> 并由 `grounding_errors()` 机检（声称「就在下面」的路径必须真的在窗口里；
> 反向对照：v1 的默认做法「把 seen 全当可见」会被这条机检抓住）。

### 14.2 未闭合项（诚实登记，不臆造数字）

- `dynamic_suffix_tokens` 与 `prefix_promise_kept` 在 `summarize()` 中仍为 `unknown`：
  它们需要**完整装配**（稳定前缀 + 段 + 尾），属 canary 侧；在拿到真实装配前不给数。
- 一律不给综合分；`*_per_prefix_reset` 在 `prefix_resets == 0` 时报 `unknown` 而不是 0。
- 本层的五条门验证的是**机制**，不是**收益**；收益只能在 canary 上谈。

### 14.3 下一步（需另行裁定，不在本文档自动执行）

1. 把 @3 pack 接线进 `context_pack.REGISTRY`（含独立 memo semantics + golden vectors）；
2. 接线后才谈 **1 legacy + 1 v3 的真实 canary**（仍不比 3×3，硬门不变）。

