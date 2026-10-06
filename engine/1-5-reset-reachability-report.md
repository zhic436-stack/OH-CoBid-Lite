# 1-5 Reset Reachability Repair · 报告

> 发令：用户 2026-09-28。**0 次真实模型调用。**
> 自证产物：`results/reset-reachability.json`（`verify_reset_reachability.py` 可复跑）
> 只做**接线**：不开开关、不选阈值、不做 token/crossover 实验、不优化 L3。

**允许的唯一结论句**

> `epoch/reset mechanism is production-configurable and mechanically reachable, while remaining disabled by default.`

---

## 0. 分类

| 项 | 值 |
|---|---|
| 修复前 | **`PRODUCTION_RESET_REACHABILITY_BROKEN`** —— 设计/实现存在，但 `policy file → loader → effective policy → should_reset` 这条 production configuration path 没有 `state_segment` 通路，reset 在生产下**永不可达** |
| 不叫 `intentionally disabled` | "disabled" 应意味着存在合法配置路径但默认不开；当时连合法路径都不存在 |
| 不叫 `dead mechanism` | 机制代码存在且可运行（`l3_fixtures` / `test_l3_epoch_segment` 早就直接构造 policy 用过它） |
| 修复后 | **`REACHABLE_BUT_DEFAULT_DISABLED`** |

## 1. 三态设计（关键：不能把"缺省"一律改叫 disabled）

| `state_segment.enabled` | basis | 触发态 | 语义 |
|---|---|---|---|
| **`false`（显式）** | `explicit_disabled` | **`disabled`** | 明确的配置决定（production 默认） |
| `true` | `explicit_enabled` | `fired` / `below` | 开启，按阈值判 |
| **缺省（无该键）** | `legacy_missing_state_segment` | `threshold_unknown` | 历史/未决策 ⇒ 不可达 |

第三态**故意保留** 0-1B 的 `threshold_unknown` 不变式（"阈值未知 ≠ 查过了没问题"）。
若把缺省也改成 `disabled`，就等于偷偷改写项目早已建立的语义，并会破坏既有测试。
`reset_reachability()` 让三个状态**机械可区分**（`basis` 字段）。

## 2. 改动面

| 文件 | 改动 | 在 MODULES？ |
|---|---|---|
| `context_manager.py` | `DEFAULT_POLICY` 增加 `state_segment.enabled=False`；`load_policy()` 增加 `state_segment` 带通 + 校验；新增 `effective_policy_digest()` | **是** |
| `epoch_state.py` | 新增 `reset_reachability()` 与 `BASIS_*`、`STATE_SEGMENT_*_KEYS`；`should_reset()` 在 `enabled=False` 时五触发器一律报 `disabled` | **是** |
| `context_policy.json` | 增加**显式** `state_segment.enabled=false`（**不选任何阈值**） | 否 |
| `canary_orchestration.py` | freeze bundle 增加 `reset_reachability` / `effective_policy_digest` / 历史解释 | 否 |
| `test-fixtures/test_only_reset_policy.json` | 新增 test-only fixture（见 §4） | 否 |
| `test_reset_reachability.py`、`verify_reset_reachability.py` | 新增 | 否 |

**没有借机重构 Context Manager**，也没有改 `observation_tail`（1-4 已证明它是当前真正生效的机制）。

## 3. Reachability hard gates：8/8 PASS

| gate | 结果 | 关键证据 |
|---|---|---|
| **RCH-1 默认明确 disabled 且 0 reset** | PASS | basis=`explicit_disabled`；最大压力下五触发器**全为 `disabled`**（不是 `threshold_unknown`，也不是"loader 丢配置"）；24 步 fixture 上 `reset_count=0` |
| **RCH-1b disabled 与 unreachable 可机械区分** | PASS | `explicit_disabled` vs `legacy_missing_state_segment`；缺省态触发集保留 `threshold_unknown` |
| **RCH-2 显式 policy 经真 loader 到达 `should_reset`** | PASS | `load_policy(test-fixtures/…)` → `_source` 命中、`enabled=True`、`max_deltas=2` **逐层一致** → `should_reset` fired 且 reason 含 **T2**（**未**手搓 dict 绕过 loader） |
| **RCH-3 多 epoch 可达** | PASS | **23 次 reset**、epoch 序列 `0..22`、每次 reason 均为 `T2: 2 vs 2`、**增量/全量对账全 match** |
| **RCH-4 默认 prompt 逐字节不变** | PASS | 正式 canary 两臂 recorded replay 均 **PASS**；1-3 的 7 步冻结摘要**未变**；1-4 的 64 步冻结摘要**未变** |
| **RCH-5 reset 真的改变装配（data path）** | PASS | 首次 reset 在 call 1；`messages_digest` 不同；epoch 1（test-only）vs 0（默认）；reset 后段内 delta=1 ≤ 阈值 2 |
| **RCH-6 确定性** | PASS | 同 fixture + 同 policy 两次运行：reset 序列 / epoch 序列 / snapshot 摘要 / messages 摘要**逐项一致** |
| **F memo-policy 隔离** | **`MEMO_POLICY_ISOLATION = PASS`** | 首次产生不同 prompt 的调用是 call 3；两条路径的 memo key **不同**（`f7489317…` vs `0e98998f…`） |

### 3.1 F 项的机制说明（重要，且**不需要改代码**）

`run_store.call_key` 的 body 含 **`messages`**（`run_store.py:376-377`）：
⇒ 不同 prompt **必然**得到不同 key。隔离来自 **key body 里的 actual messages**，
**不是**来自 `semantics_fingerprint`（policy 不进 sf，实测 sf 逐字节不变）。

**因此不需要新 key scheme，也不需要改协议。** 本项只做机械对照，未改任何 memo 语义。

## 4. test-only fixture 声明

`test-fixtures/test_only_reset_policy.json`：

```json
{ "test_only": true, "not_production_policy": true,
  "state_segment": { "enabled": true, "max_deltas": 2 } }
```

`max_deltas=2` **没有优化含义**：只为短、小、确定地触发 T2，使测试快且可复现。
**不得**据此填写 production 阈值；也没有看任何 token/crossover 结果来挑这个值。

## 5. Policy identity / digest（裁定 G）

| 问题 | 答案 |
|---|---|
| raw policy digest 是否变化？ | **变化**：`397f434d…dc45` → 见 `results/reset-reachability.json` |
| effective policy 是否可序列化审计？ | **是**：`context_manager.effective_policy_digest()`（canonical） |
| run freeze 能否看出 reset enabled/disabled？ | **能**：freeze 新增 `reset_reachability`，prod=`explicit_disabled` / test-only=`explicit_enabled` |
| 历史 run 缺少该字段如何解释？ | 明确写死为 `legacy_missing_state_segment`：当时配置路径不可达、reset 不可用；**不得回填成 reset-enabled** |

> `policy_digest` 是**审计/freeze identity**，**不**自动证明 prompt semantics identity。
> memo 安全以 §3.1 的实际碰撞对照为准。两件事不混（裁定 H）。

## 6. 指纹与黄金向量（裁定 I）

| 项 | OLD | NEW |
|---|---|---|
| `wf_fingerprint(legacy)` | `cf278390e3daa405a14a376bed3075cd3b0c1178deb1af8d3aec9822e9813ea7` | **`e26934b8e2cfc0b90e9facdf01c90c49dd508202436c5d3ef2752c590436bfe4`** |
| `wf_fingerprint(v3)` | — | **`8a12691721f309c859ea0a49df55c2e07c4ac23227dd6874b87b8f66c3a6a591`** |

变化原因：`context_manager.py` 与 `epoch_state.py` 均在 `MODULES` 内（`reason = reset configuration reachability repair`）。
**没有**为保指纹而绕过正确实现。

黄金向量（**全部未变**）：

```
memo key legacy   c6b5e18f0798e35cecbe60761478ecd5   ✓
call_identity v3  b70142cd3ef61c97715dce70abe0ce83023819aca17b06807e346fd0ae580587  ✓
memo key v3       a27fab7a157e97490e4ba25ff7cb17a1   ✓
1-3 7 步冻结摘要   782dcadf8101ae02b1a0ef6dcf40a4884a14d2da967fb1ffc1308323812573df  ✓
1-4 64 步冻结摘要  未变  ✓
正式 canary replay log-A / log-B  PASS / PASS  ✓
```

## 7. 本轮登记的**第二个、独立**接线缺口（未修）

**`T5_OBSERVED_VALUE_NEVER_COMPUTED`**：`epoch_state._stats()` 把 `steps_remaining` **恒置 `None`**
（`epoch_state.py:451`）⇒ 即使配置了 `min_steps_remaining`，T5 也永远停在 `threshold_unknown`、**永不触发**。

本轮**只登记不修**：修它需要 `max_steps` 的取值决策（谁把步数预算传进 `_stats`），
属于 reachability 之外的语义变更。已有测试 `test_T5_observed_value_is_never_computed_registered_not_fixed` 钉住现状。

## 8. 证据边界

- `provider_calls = 0`；**没有**重跑 1-4、**没有**测 crossover；
- 只证明 **mechanism reachable**；**不**证明 `threshold good`、**不**证明 `reset beneficial`；
- 本轮**未**改 `observation_tail`（`max_items` / budget / eviction / duration normalization 一律未动），
  也**未**修 cache carry-through、`prompt_tokens|completion_tokens` missing→0；
- 禁止写：reset 有效 / reset 节省 token / reset 应该开启 / reset threshold 合理 / L3 已完整成功；
- `D:\OH-CoBid-Lite` 全程只读。

**后续路线 A/B 的选择未执行**（维持 reset 默认关闭 vs 预注册 reset-enabled candidate policy）——
按发令留到 1-5 通过之后再裁定。
