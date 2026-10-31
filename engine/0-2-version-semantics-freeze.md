# 0-2 · Context Pack 版本语义（**方案冻结**）

> 原名：`0-2-版本语义方案冻结.md`（2026-11-01 改名为 ASCII，内容未变）

**状态**：方案已写死，**未改任何代码**。按"先方案冻结、再碰 P0"执行，改 P0 前等裁决。

**目标（你给的原文）**：让 Context Pack 的版本成为恢复语义的一部分，确保以后改 prompt 布局不会污染旧 run，也不会错误命中旧 memo。

---

## 一、非目标

- **不改 prompt 内容**：legacy pack 就是**恒等函数**，messages 一字节不动。
- 不实现 Context Manager、不做分层布局、不摘要化观察。
- **不做自动 migration**：旧 run 永远按旧语义完成。
- 不动 P0 已有的 checksum / atomic commit / 崩溃恢复 / 台账备忘语义。

---

## 二、冻结不变式（你的 10 条 → 实现口径）

| # | 你的不变式 | 本方案的实现口径 |
|---|---|---|
| 1 | `pack_version` 进入 workflow fingerprint | 扩展为 `workflow_fingerprint(..., context_pack=...)`：pack 作为**额外输入**参与哈希；旧调用形式（不传）保持旧结果 |
| 2 | `pack_version` 进入 model-call memo key | **改为：由 pack 决定 key 方案**（见冲突 C）。pack=legacy ⇒ 沿用现有公式；pack≠legacy ⇒ 用 `prompt_semantics_fingerprint` 版本 |
| 3 | 老 run 保存自己的 pack，resume 固定用它 | manifest 权威保存；steps / calls 也自描述；续跑时**一律以 run 记录的 pack 为准**，不用代码默认值 |
| 4 | 找得到旧 pack ⇒ 正常 replay；找不到 ⇒ 明确拒绝 | 见**冲突 B**：pack 门是比指纹门更硬的门；找不到就 `PACK_VERSION_UNAVAILABLE`，**无 fallback 分支** |
| 5 | 同 messages、不同 pack **绝不命中** | pack 不同 ⇒ key 方案/前缀不同 ⇒ 必 miss（有专门测试） |
| 6 | 同 pack + 同 messages，P0 replay 行为不变 | **由黄金向量钉死**（见 §七），legacy 下逐字节等同今天 |
| 7 | 0-2 不改 prompt 内容 | legacy pack = 恒等；另加"prompt 字节不变"回归项 |
| 8 | 旧 checkpoint / ledger 向后兼容**读取** | 缺 `context_pack` 字段 ⇒ 视为 `legacy-full-history@1`；读者不抛异常 |
| 9 | 不做自动 migration | 不实现任何"自动升级 pack"的路径 |
| 10 | 现有 P0 恢复 / checksum / atomic / 台账测试继续通过 | 全量回归（当前 157 项）+ 黄金向量 |

---

## 三、必须先裁定的三个冲突（方案冻结的核心产出）

### 冲突 A：memo key 公式与"分离 fingerprint"自相矛盾

你在同一段里给了两套说法：

- 公式版：`sha256(workflow_fingerprint + pack_id + pack_version + step + agent + model + family + canonical_messages)`
- 分离版：把"大 workflow fingerprint"和"调用语义 fingerprint"分开，后者负责 memo，前者负责 resume

**事实证据**：`vdc_resumable.py:31-36` 的 `MODULES` 是 **7 个整文件**
（`gateway.py / registry.py / team_builder.py / vdc_lite.py / vdc_run.py / run_store.py / vdc_resumable.py`），
`run_store.py:126-137 workflow_fingerprint` 对它们做**整文件 sha256**。

因此若把 `workflow_fingerprint` 放进 memo key：**改这 7 个文件里任何一行（哪怕只是注释或一条日志文案），全库历史 memo 一次性全部失效**，
这正是你说的"不要把整个当前代码版本无脑塞进 memo key"。

**建议裁定**：memo key **不含** `workflow_fingerprint`，只用 `prompt_semantics_fingerprint`；
`workflow_fingerprint` 只回答"能不能 resume"。

### 冲突 B（最硬的一条）：criterion 4 与现有指纹门直接冲突

你写的第 4 条：新版本代码遇到旧 run，**能找到旧 pack 实现 → 正常 deterministic replay**。

**事实证据**：`run_store.py:200-229` ， `RunStore.open()` 里 `_guard_fingerprint()` 一发现
`want != got` 就抛 `WorkflowFingerprintMismatch`。而 0-2 **必然**修改 `run_store.py` 与
`vdc_resumable.py`，两者都在 `MODULES` 里 ⇒ **任何旧 run 在新代码下都会在 `open()` 阶段被拒，与 pack 毫无关系**。

所以 criterion 4 里那个"正常"在字面上**不可达成**，除非放弃 P0 的指纹纪律（不可接受）。

**建议裁定**：把两个门分开，且 **pack 门更硬**：

    代码指纹门（保持现状）：改了代码就拒绝静默 resume；要 resume 必须显式 allow_fingerprint_change
    pack 门（新增，更硬）：**即使用户已显式允许指纹变更**，只要 run 声明的 pack 在本代码里找不到实现
                          ⇒ 抛 PACK_VERSION_UNAVAILABLE，**绝不自动套最新 pack**

于是 criterion 4 的实现口径 = **"在允许 resume 的前提下，必须用 run 自己的 pack；找不到就拒绝"**。

**附带登记一个已知后果**（不是缺陷，是 P0 设计使然）：0-2 落地后，
`real-runs/20260924-004529-6b4dee03` **不能再静默 resume**（指纹变了）。我们会加一条离线测试，
把这个行为钉成"预期"，而不是等以后被当成 bug 发现。

### 冲突 C：换 memo key 公式 = 旧 run 被重复收费

**事实证据**：`run_store.py:326-327` ， `call_key` 的哈希**就是台账文件名**。
一旦换公式，旧 key 一个都算不出来 ⇒ 旧 run resume 时 `lookup_call` 全部 miss
⇒ **同一批模型调用会被再付一次钱**，而且 replay 语义直接退化。

**建议裁定**：**key 方案由 pack 决定，不由代码版本决定。**

| 方案 | 公式 | 何时使用 |
|---|---|---|
| `memo_scheme=1`（legacy）| `sha256({step, agent, model, family, messages})[:32]`（**现有公式，一字不改**）| pack = `legacy-full-history@1`（含**所有新 run** 的默认值）|
| `memo_scheme=2` | `sha256(prompt_semantics_fingerprint + step + agent + model + family + canonical_messages)` | 仅当 pack ≠ legacy |

这样 criterion 6 天然成立：**默认情况下 0-2 之后的系统与今天逐字节等价**，旧台账继续命中，不会重复收费。

---

## 四、版本结构与落点

    context_pack:
      id: legacy-full-history
      version: 1

以后：`id: layered-context, version: 2`（可以表达不同 pack 策略，而不只是 v1/v2）。

| 落点 | 字段 | 缺省（向后兼容） |
|---|---|---|
| `manifest.json` | `context_pack` | 缺失 ⇒ `legacy@1`（**run 级权威**）|
| `steps/*.json` | `context_pack` | 缺失 ⇒ `legacy@1`（自描述，呼应 P0 ②"steps 是真相来源"）|
| `calls/*.json` | `context_pack` + `memo_scheme` + `prompt_semantics_fingerprint` | 缺失 ⇒ `legacy@1` + `scheme=1` |

---

## 五、两个 fingerprint 的定义

1. **`workflow_fingerprint`**（现有，加一个可选入参）：回答"这个 run 能不能安全 resume"。
   新公式 = `sha256("schema=<v>;pack=<id>@<version>;" + Σ 文件哈希)`；不传 pack 时结果与今天**完全一致**。
2. **`prompt_semantics_fingerprint`**（新增）：回答"这次调用能不能再用 memo"。
   组成 = **pack id/version + role prompt 版本 + evidence/review 协议版本 + model + family**。
   **明确不含整个仓库 hash** ， 以后改 `pytest.ini`、event log 格式之类，不会莫名打穿模型 memo。

---

## 六、错误语义（没有 fallback 分支）

| 错误 | 触发条件 |
|---|---|
| `PACK_VERSION_UNAVAILABLE` | run 声明的 `(id, version)` 在当前代码里**没有注册实现** |
| `PACK_DECLARATION_CORRUPT` | `context_pack` 字段形状不对（不是 `{id:str, version:int}`）|

**不实现任何"找不到就退回最新 pack"的路径。** 这是 criterion 4「不能自动套最新版」的执行保证。

---

## 七、预登记判据

### 7.1 黄金向量（**今天实测，写死在测试里**）

0-2 之后，legacy pack 下这三条**必须一字不改**：

| 输入 | 期望 |
|---|---|
| `call_key("bootstrap", "gpt-5.5", "gpt-5.5", "openai-gpt", [{system:"S"},{user:"hello"}])` | `9da1da924faa1d395207162a7c9872a0` |
| `call_key("critics_done", "deepseek-chat", "deepseek-chat", "deepseek", [{user:"x"}])` | `f9f48fe2d5c6177d1f87563f12be1317` |
| `call_key("step", "a", "m", "f", [])` | `b5dab28ef3751eaab155f56df77e09a8` |
| `SCHEMA_VERSION` | `1` |

### 7.2 你点名的关键测试

    pack v1 + message X → 调用 → memo 落盘
    pack v1 + message X → replay  → calls=0
    pack v2 + message X → 必须 MISS → calls=1

    旧 run(pack v1) + 程序默认已是 v2 → resume → 仍强制用 v1
    v1 实现被删 → PACK_VERSION_UNAVAILABLE（不得偷偷用 v2）

### 7.3 其余判据

11. 老 run 缺 `context_pack` 字段时可读，不抛异常（criterion 8）
12. `legacy@1` 的 pack 实现是**恒等函数**：输入 messages 与输出**逐字节相同**
13. `workflow_fingerprint` 不传 pack 参数时，结果与今天**完全一致**（另一个黄金向量）
14. `context_pack.py` 必须**加入 MODULES**（否则改 pack 实现不会让指纹失效 → 漏洞）
15. 已知后果测试：0-2 之后旧 run 在 `open()` 被指纹门拒绝（预期行为，不是 bug）

---

## 八、影响面

| 文件 | 改动 |
|---|---|
| **新增** `context_pack.py` | 注册表 `{(id,version) → 实现}`、`resolve()`、`fingerprint_of()`；legacy 实现 = 恒等 |
| `run_store.py` | `workflow_fingerprint` 加可选 pack 入参；`call_key` 加 pack/scheme（**默认行为不变**）；manifest/step/call 落盘各加字段 |
| `vdc_resumable.py` | 解析 run 的 pack → 传给指纹与 `call_key`；两道门 |
| `review_gate.py` | P1-D 用的是同一个 `RunStore.call_key`（:377）→ 同源传 pack |
| `worker_runtime.py` | **不动**（P1-C 不使用 P0 journal）|
| `vdc_lite.py` | **不动**（不直接碰 call_key）|
| `MODULES` | 追加 `context_pack.py` |

---

## 九、兼容矩阵

| run 的 pack | 代码 | 结果 |
|---|---|---|
| legacy@1（含所有历史 run）| 有 legacy 实现 | 允许 resume（仍受代码指纹门约束）；memo 走 scheme 1 |
| legacy@1 | legacy 实现被删 | `PACK_VERSION_UNAVAILABLE` |
| layered@2 | 有 layered@2 | 正常；memo 走 scheme 2 |
| 字段缺失 | 任意 | 视为 legacy@1（criterion 8）|

---

## 十、回归要求

- 现有 **157 项**离线测试全绿。
- **prompt 字节不变**：legacy pack 恒等性测试。
- **黄金向量不变**（§7.1）。
- 跑完回归**就停**，不顺手写 Context Manager。

---

## 十一、风险与回滚

| 风险 | 处置 |
|---|---|
| pack 进 fingerprint ⇒ 新 run 的指纹与今天不同 | 可接受：只影响新 run，且这是不变式 1 的目的 |
| 忘记把 `context_pack.py` 加进 MODULES | 已列为判据 14（否则是静默漏洞）|
| 误让旧 run 套新 pack | 错误语义里**没有 fallback 分支**；判据 7.2 钉死 |
| 回滚 | 0-2 不改变任何既有字段的语义；缺省即 legacy ⇒ 删掉新读取路径即可回到今天 |

---

## 十二、执行顺序（**等你确认后**才动代码）

1. 新增 `context_pack.py`（注册表 + legacy 恒等实现）
2. `run_store.py`：可选参数 + 落盘字段（默认 legacy，行为不变）
3. `vdc_resumable.py`：解析 + 两道门
4. `review_gate.py`：P1-D journal 同源传 pack
5. 新增 `test_context_pack.py`（黄金向量 + §7.2 三条关键测试 + 判据 11–15）
6. 全量回归（157 + 新增）
8. **停** ， 不进 Context Manager

---

## 十三、需要你裁定的四件事

| # | 问题 | 我的建议 |
|---|---|---|
| Q1 | memo key 含不含 `workflow_fingerprint`？| **不含**，只用 `prompt_semantics_fingerprint`（冲突 A）|
| Q2 | criterion 4 的实现口径 | **pack 门比指纹门更硬**：允许 resume 也绝不套最新 pack（冲突 B）|
| Q3 | key 方案由 pack 决定（legacy ⇒ scheme 1） | **是**，否则旧 run 会被重复收费（冲突 C）|
| Q4 | `context_pack.py` 是否加入 MODULES | **是**（判据 14）|

Q1–Q4 若照建议走，我下一轮直接按 §十二 落地并做全量回归；任一条要改，先说，我再改方案。
