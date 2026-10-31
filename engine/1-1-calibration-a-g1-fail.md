# 1-1 仪器标定：A-G1 FAIL（按裁定立即停）

> 原名：`1-1-仪器标定-A-G1-FAIL.md`（2026-11-01 改名为 ASCII，内容未变）

> 2026-09-25。零成本、未调用任何模型。**未进入 structural readiness 基线** ， 因为 A-G1 未通过。
> 裁定原文：「如果 A-G1 不能逐字节复现历史 prompt_prefix_hashes，立即停。」
> 交付：`context_metrics.py`（只读仪器）、`context_manager.py`（增 layout + 角色感知哈希）、`worker_runtime.py`（抽 `build_brief` 纯函数）。

---

## 1. 判定

**A-G1 = FAIL。** 但失败点极其具体，且**不是仪器本身**：

| 组件 | 状态 | 证据 |
|---|---|---|
| ①②③ 的字节重建 | **PASS（逐字节）** | call 1 的 `prompt_prefix_hashes` / `estimated_prompt_tokens` / `canonical_digest` **三项全等**，legacy 与 layered 两套 pack 都是 |
| 输入反推（steps / scheme / deliverables） | **PASS（唯一解）** | 2 个 scheme 候选 × 24 个 steps 候选 = 48 组，**只有 1 组命中**：steps=12，scheme 969 字符，sha256 `613e6a308eff…` |
| layout 记账 + 角色感知哈希 | **PASS** | 首调 `first_dynamic_message_index` = 3（legacy 2 条消息：①③；layered 3 条：①③+④）⇒ **声明稳定区 = 2 条消息**，与 Claim A 的代码考古一致 |
| **⑤ 的 assistant 半边重建** | **FAIL** | 见 §2 |

---

## 2. 失败点：`replay_pairs` 丢掉了动作参数

**两处代码，对照即见**：

- 真实运行时存的是**完整 action 字典**：
  `worker_runtime.py:425` `self._push(assistant=json.dumps(action, ensure_ascii=False)[:1500], ...)`
  其中 `action` 是解析出的完整动作，例如 `{"action": "list_dir", "path": "."}`；
  `write_file` 时它带着**整个文件正文**（并被 1500 字符截断）。
- 重放时存的是**只有动作名**：
  `context_manager.py:390` `json.dumps({"action": action}, ensure_ascii=False)[:1500]`
  而 `action = payload["action"]` 是**种类字符串`"list_dir"`** ⇒ 重建出 `{"action": "list_dir"}`，
  **path / command / content 全部丢失**。

⇒ `replay_pairs` 的 docstring 自称「assistant 文本与当时的构造逐字节一致」，**该断言不成立**。

---

## 3. 量化（对 6 条真实日志里的 2 条互异轨迹）

```
=== a1-log pack=legacy   recovered steps=12 scheme_chars=969 pairs=7
   call | msgs_rec msgs_rep | est_rec est_rep |  d_est | first_bad_msg
      1 |        2        2 |     876     876 |      0 | None
      2 |        4        4 |     907     904 |     -3 | 2
      3 |        6        6 |     961     953 |     -8 | 2
      4 |        8        8 |    1048    1032 |    -16 | 2
      5 |       10       10 |    1328    1303 |    -25 | 2
      6 |       12       12 |    1480    1353 |   -127 | 2
      7 |       14       14 |    1567    1425 |   -142 | 2
      8 |       16       16 |    1644    1491 |   -153 | 2

=== b1-log pack=layered  recovered steps=12 scheme_chars=969 pairs=6
      1 |        3        3 |     892     892 |      0 | None
      2 |        5        5 |     923     920 |     -3 | 3
      3 |        7        7 |     977     969 |     -8 | 3
      4 |        9        9 |    1088    1072 |    -16 | 3
      5 |       11       11 |    1379    1354 |    -25 | 3
      6 |       12       14 |    1571    1475 |    -96 | 4
      7 |       10       16 |    1532    1562 |    +30 | 4
```

两条独立的失真：

1. **legacy：只有内容失真，条数一致。** 首个坏消息恒为 index 2（= 第一对的 assistant），
   估算 prompt 最多被少算 **−153 token（1644→1491，−9.3%）**；跳变出现在 `write_file` 那一步（正文被丢）。
2. **layered：条数本身也失真。** call 1–5 一致，**call 6 起不一致**（记录 12 / 重放 14；记录 10 / 重放 16），
   因为 `select_tail` 是按**估算 token 代价**挑窗口的，重放把 assistant 半边算小了，
   ⇒ **重放保留了比真实运行更多的对**。旧 dry-run 测的不是"同一条轨迹的同一套窗口"。

---

## 4. 影响面（必须与 v1 结论分开看）

1. **v1 的 dry-run 曲线不可信**：−20.7%、「有界在 1081 / 1611」、「W 是主要旋钮」等结论全部建立在重放轨迹上；
   而 **W 恰恰作用在尾部 token 代价上**，那正是重放算错的量。叠加 §3.2 的窗口条数失真，
   旧 dry-run 与真实运行**不是同一个对象**。
2. **v1 的真实 A/B 不受影响**：那 6 次是真实 API 运行，权威有效。
   **因此 v1「端到端 FAIL」的裁决不变**，v1 作为失败基线的地位不变。
3. 此前登记的「v2 前不修」清单新增第 3 条：**重放装置本身不逐字节**。

---

## 5. 已潜伏的同类缺口（本次 6 条日志未触发）

- `submit_rejected`（`worker_runtime.py:416`）与 `BAD_JSON`（`:398`）的 push **没有对应的 observation 事件**，
  且 BAD_JSON 的模型原文在日志里只留 `raw[:400]` ⇒ 这两类对**完全无法重建**。
- 本次 6 条日志（a1–a3 / b1–b3）的事件清单里都没有出现它们，故**本次不受影响**；
  但只要未来某次出现，那条轨迹就**永久不可逐字节重放**。

---

## 6. 处置建议（待裁定；本轮按裁定停在此处）

| 选项 | 内容 | 代价 / 风险 |
|---|---|---|
| **A** | 从**动作事件**（如 `0003-list_dir.json`）读回参数重建 assistant 文本 | **不是干净拷贝**：其 payload 是 `{"items": [...], "path": "."}`（含执行结果、**缺 `"action"` 键**），键序也未必与当时一致 ⇒ 只能拿哈希当 oracle 去**搜索**重建方案。旧日志救得回来，但这是"拟合到哈希"，不是"记录在案"，**只可用于历史复现** |
| **B** | 改运行时：在 `observation` 的 payload 里**增记** `request`（完整 action 字典）；让 `submit_rejected` / `BAD_JSON` 也产生可重放事件 | 纯增量、不改 prompt、`worker_runtime` 不在 `MODULES` 里 ⇒ 不动旧 run 指纹。**只救未来** |
| **C** | A + B | 历史用 A 复现，未来用 B 保证 |

**建议 C**，但按裁定先停。


> **凡是用重放 / dry-run 得出的数字，必须先在能逐字节复现 `prompt_prefix_hashes` 的日志上标定过；
> 标定不过，该数字只能叫"估算"，不得用于候选取舍。**

A-G1 这次立功的方式，不是"证明装置可信"，而是**在付任何钱之前证明装置不可信**，
并且顺带发现：v1 报告里那句"成本结构确实变成有界"，其 dry-run 依据（1081/1611）同样出自这条不可靠的重放。
**真实 A/B 的结论仍然成立，但 dry-run 一脉的表述必须撤回。**

---

## 8. 本次新增/改动的代码（均已全量测试通过：197 passed）

| 文件 | 改动 | 性质 |
|---|---|---|
| `context_metrics.py` | 新仪器：declared/realized 双轨四指标 + `tokens_basis` + `prefix_promise_kept` + `append_only` + 五个分开报的量 + A-G1 比对 + 输入反推 | 纯只读，不写文件、不调模型 |
| `context_manager.py` | `build_messages` 增 `meta["layout"]`（装配器自记的分层），`_finish` 增 `prefix_hashes_role_aware` 与 layout 长度自检；新增 `_sha_role` | **只加字段、不改 messages** ⇒ 旧 run 的 `prompt_prefix_hashes` 仍可复现（已由 A-G1 的 call 1 证明） |
| `worker_runtime.py` | `brief()` 抽出为模块级纯函数 `build_brief(task, declared, scheme, max_steps)`，输出字节不变 | 供仪器用哈希 oracle 反推输入 |

---

## 9. 追加：B 已实施完成（2026-09-25），附一处对裁定的**细化**

**B 落地内容**（纯增量；`worker_runtime` 不在 `MODULES` 里 ⇒ 不动旧 run 指纹）：

| 改动 | 内容 |
|---|---|
| `event_log.SCHEMA_VERSION` | 1 → **2**。语义：**v1 无 `pair_pushed` ⇒ 只允许 historical recovery；v2 完整 ⇒ 允许精确 replay**。版本语义靠这个字段判定，不靠"有没有 request 字段"猜 |
| `worker_runtime.serialize_assistant()` | assistant 文本的**唯一**序列化路径（`json.dumps(request)[:1500]`），三个 push 站点全部改走它 |
| `worker_runtime._push()` | 新增 `request` 参数，并**把 assistant/user 原文原样写进 `pair_pushed` 事件**；同时记 `serialized_matches`（写入时判定） |
| **BAD_JSON** | 记的是 `txt[:2000]` ， **当时真正进入上下文的那段文本**（诊断用 `raw[:400]` 仍留在 observation 里）。原来这一条完全不可重放 |
| **submit_rejected** | 现在与普通对同等可重放 |
| `context_manager` | 新增 `ReplayFidelityError` / `event_schema_versions()` / `read_recorded_pairs()`（规范路径）/ `historical_recovery_pairs()`（A，标 `reconstruction=inferred` + `confidence=assistant_text_lossy`）；`replay_pairs()` 保留为**门**：v2 走规范路径，**v1 直接拒绝**，不许再静默走错路径 |

**★ 一处对裁定的细化（测试实测发现，值得单独立条）**

裁定要求的原则是「**从已记录的 request 确定性重新执行同一个 serialization path**，而不是从执行结果反推请求」。
实测发现：**这条单独不够**。因为事件日志写入走 `run_store.atomic_write_json`，而它是 `sort_keys=True`（`run_store.py:98`）
⇒ **request 字典在落盘往返后键序被规范化**。于是"request → 文本"的重序列化**不能**保证复现原文：

```
写入时（进程内）  serialized_matches = True          ← 这条不变式成立
落盘往返之后      json.dumps(request) != assistant    ← 键序被排序，字节不等
能保证的只有      json.loads(assistant) == request     ← 语义相等
```

⇒ 结论：**承载保真度的是"记录的原文"，不是"记录的 request"**；
`serialized_matches` 只有在**写入时（进程内）**判定才是有意义的不变式。
若按"只记 request、replay 时重新序列化"实现，会得到一个**静默的字节错误**，正是这次要消灭的那类缺陷。
（该陷阱已用一条 characterization 测试钉住：`test_replay_fidelity.py::test_v2_log_replays_exactly_...`。）

**已验证**：新增 `test_replay_fidelity.py` 6 例全过，其中最强的一条是
**离线 A-G1**，从 v2 日志取回原文后重放，**每一个调用的 `prompt_prefix_hashes` 都与当时记录的一致**（零 API）。
**全量回归 210 passed。**

**下一步（按裁定顺序）**：实施 A（仅作旧日志 recovery）→ 用 A 抢救 a1/b1 → 重跑 A-G1。
若历史仍不能精确恢复，则**停止抢救**，精确 structural baseline 从 schema v2 之后的新真实运行开始积累。

---

## 10. 规范定稿 + A 的**预先登记**（2026-09-25，跑之前写死，跑完不改）

### 10.1 一句话规范

> **`request` 是结构化语义证据；`assistant_raw` / `user_raw` 才是 replay 的字节级事实源。**

`serialized_matches = True` 只证明「**运行时当场**序列化路径与 request 一致」，
**不能**证明「落盘后重新 `json.dumps(request)` 还能还原原字节」（`sort_keys=True` 已经把这个坑证出来了）。

### 10.2 三层证据（schema v2 起长期固定，三者不得互相替代）

| 层 | 载体 | 用途 |
|---|---|---|
| **raw text** | `pair_pushed.assistant_raw` / `user_raw` | 精确 replay 的 **canonical source** |
| **structured request** | `pair_pushed.request`（`request_role="semantic_evidence_only"`） | 审计、分析、未来迁移 |
| **hash / digest** | 事件 `checksum`、`model_call.prompt_prefix_hashes`、`canonical_digest` | 快速一致性校验 |

事件载荷中的字段名已改为 `*_raw`，并显式标注 `request_role`，**字段名字面就阻止"顺手拿 request 当原文用"**。
装配层仍用 `assistant` / `user`（`build_messages` 读的是这两个），但 `read_recorded_pairs()` 返回时同时带
`evidence_class="recorded_raw"`。

### 10.3 新长期规则（与 I9 配套）

> **任何未来为了"方便分析"而重新序列化模型输入的代码，都不得用于 replay fidelity。
> 分析表示与执行原文必须分离。**

今天暴露的是 `sort_keys=True`；以后可能是换 JSON 库、换换行符、Unicode 转义策略、字段顺序、role wrapper，
**本质是同一个坑**：把"便于人看的表示"当成"当初发出去的字节"。

### 10.4 A 的判定顺序（**跑之前登记**）

`context_metrics.classify_recovery()` 已落地，三态语义写死在代码里：

1. 能否构造候选；
2. 是否匹配历史 hash（oracle = 该调用的 `prompt_prefix_hashes`，逐条消息 content 哈希）；
3. **匹配解有几个**；
4. 只有**唯一解**才叫 `recovered_unique`；
5. 多解必须叫 `ambiguous`，**不能挑一个当历史真相**；
6. 无解叫 `unrecoverable`，不得声称恢复成功；
7. **即使唯一，也仍标 `historical_recovery`**，绝不允许冒充 schema v2 的精确 replay。

**候选空间（登记）**：对每个 pair，从动作事件的 payload 中取出**请求参数**（`path` / `command` 等），
与 `{"action": <事件 kind>}` 组合；变量只有 **键序** 与 **是否按 1500 字符截断**。
逐 pair 分类；**整体 verdict = unique 当且仅当所有 pair 都唯一**；任一对 ambiguous ⇒ 整体 ambiguous。

**★ 预判（先写在这里，明天跑完不改）**：a1 含 **1 次 `write_file`**，而该动作事件的 payload 只有
`path / bytes / sha256 / created`，**没有 content**；observation 的 result 同样没有 content。
若如此，该 pair 的候选集为空 ⇒ 整体判 **`unrecoverable`** ⇒ 按裁定**停止考古**。
写成预判而不是"明天再看"，就是为了防止事后把"搜不到"包装成"差不多能对上"。

---

## 11. 收口：禁止临时扩张候选空间 + 失败后的降级名（2026-09-25，**明天不再加任何新变量**）

**纪律（写进代码，就在分类器旁边）**：A 若跑出 `unrecoverable` / `ambiguous`，**不得**为了救 a1/b1 在现场扩大候选空间：

```python
FORBIDDEN_RECOVERY_EXPANSIONS = (
    "猜 content",
    "从 sha256 反推内容",
    "从最终文件状态倒推当时的 content",
    "用模型猜测原始 action 文本",
)
RECOVERY_FORBIDDEN_NOTE = (
    "越过这条线就不再是 historical_recovery，而是 historical reconstruction fiction ， "
    "没有证据就不制造精确结论（I9）。"
)
RECOVERY_FAILURE_DOWNGRADE = "historical approximate analysis only"
```

登记过的候选空间只有两个自由度：**键序** 与 **是否应用 1500 字符截断**。明天按当前代码跑，**不改搜索空间**。
（已用测试钉住这四个禁止项、降级名与"fiction"措辞，规则不能被静默删除。）

**A 的三种结局都事先接受了**：

| 结局 | 含义 | 下一步 |
|---|---|---|
| `recovered_unique` | 旧 a1/b1 还能救 | 继续 A-G1；**全过**才产 structural baseline |
| `ambiguous` | 不挑答案 | **停止考古** |
| `unrecoverable` | 与 §10.4 预判一致 | **停止考古** |

**若 A 失败**：v1 的 dry-run 一脉永久降级为 **`historical approximate analysis only`**，
未来的 structural readiness **只从 event schema v2 之后的新真实运行开始积累**。

**这一层的真正价值（超出 Context Manager 本身）**：
系统从今以后不仅知道自己"算出了什么"，还知道自己给出的每个数字**属于哪一类**，
**事实（recorded_raw）/ 推导（declared）/ 恢复（historical_recovery, inferred）/ 估算（estimated）**。
后面所有的 token 优化都站在这个分类之上，而不是站在一个不知道自己来源的数字上。
