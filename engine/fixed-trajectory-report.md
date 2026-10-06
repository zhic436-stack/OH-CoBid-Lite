# 1-3 Fixed-Trajectory Attribution Probe · 报告

> 发令：用户 2026-09-28。**这不是 capability canary，也不是第二次 Agent run。**
> 机器可读：`results/fixed-trajectory-probe.json`、`results/fixed-trajectory-internal-attribution.json`
> 冻结制品：`demo-runs/fixed-traj-20260928/canonical-trajectory.json`、`…/fixed-trajectory-prompts.json`

**做法**：behavior / observation / artifact state 全部固定，只让 `context pack / renderer` 变。

```
behavior    = fixed（用 canonical trajectory 的历史 action/observation；模型输出一律丢弃）
observation = fixed（同一份 recorded raw，连 `passed in 0.03s` 都原样保留，**未做任何 normalize**）
artifact    = fixed
唯一变量     = context pack / renderer
```

---

## 1. Canonical trajectory 冻结（裁定 B）

| 项 | 值 |
|---|---|
| source | `demo-runs/formal-canary-20260928/log-A`（**formal canary 第一臂 / legacy**） |
| 选择规则 | 预先执行的第一臂；规则在**看 provider token 结果之前**固定；不按结果挑 `0.02`/`0.03` |
| source event-chain digest | 见 fixture（按 seq 对 `(event_id, checksum)` 取 sha256） |
| pair 数 | 6（对应 7 次调用） |
| `canonical_trajectory_digest` | 见 fixture |
| 逐 pair 摘要 | 每个 `assistant_raw` / `user_raw` 各带 sha256 |
| 原样性 | **未删除 / 未 regex 替换 / 未 normalize** 墙钟文本；**未把 B 的字段拼进 A** |
| 可重建性 | `verify_rebuild` + 落盘往返（带 checksum 读回）**均 byte-identical** |

**为什么固定轨迹而不是删墙钟**：duration 在 performance / timeout / benchmark / 慢测试诊断里
**可能是有效事实**。为让实验漂亮而把它从 observation 里抹掉，等于改变产品语义。
本轮消除 confound 的方式是**固定轨迹**，不是修改产品。

---

## 2. Hard gates（裁定 D）—— 10 项全 PASS，且**在 provider 调用之前**

| gate | 结果 |
|---|---|
| G1 两臂使用相同 canonical prefix | PASS |
| G2 canonical raw digest 相同 | PASS |
| G3 `@3` boundary reconstruction exact | PASS |
| G4 legacy boundary reconstruction exact | PASS |
| G5 provenance 不进入 messages | PASS |
| G6 messages 冻结且可复现 | PASS |
| G7 除 pack/renderer 外无配置漂移 | PASS |
| **G8 A 臂冻结 prompt == 正式 canary 真正发出的 prompt（7/7）** | PASS |
| **G9 B 臂 == 记录（step 1–6），step 7 差异如预期** | PASS |
| **G10 step 7 的差异只能由 canonical source 解释** | PASS |

`frozen_prompt_set_digest = 782dcadf8101ae02b1a0ef6dcf40a4884a14d2da967fb1ffc1308323812573df`

保真数组：A = `[T,T,T,T,T,T,T]`；B = `[T,T,T,T,T,T,F]`；**B 用自己记录的 pairs 重建 = `[T,T,T,T,T,T,T]`**
⇒ step 7 的唯一差异就是 canonical source 本身（`0.03s` vs `0.02s`），**不是**装置误差。

**★ G8/G9/G10 是本轮真正的"仪器好不好用"的门，它们当场抓出了三个装置 bug**：
① fixture 只保留 4 个字段（`delta_of` 需要 `ok`/`path`/`command`/`content_sha256`/`sha256`）；
② `recorded_payload` 没摊平（状态层再次看不到字段）；③ fixture 落盘缺 checksum。
三个都已修，**没有一个是产品问题**。若没这三道门，会静默产出一份**伪造的 @3 prompt 测量**。

---

## 3. Layer 1 —— provider 观测的整条 prompt 用量（authoritative）

每臂 7 次 measurement-only 请求（`max_tokens=1`，两臂同配置；content 标 `ignored_for_trajectory`）。

| step | legacy prompt_tokens | v3 prompt_tokens | Δ(v3−legacy) |
|---|---|---|---|
| 1 | 408 | 447 | **+39** |
| 2 | 453 | 492 | **+39** |
| 3 | 529 | 568 | **+39** |
| 4 | 638 | 696 | **+58** |
| 5 | 972 | 1053 | **+81** |
| 6 | 1145 | 1247 | **+102** |
| 7 | 1245 | **1246** | **+1** |
| **sum** | **5390** | **5749** | **+359** |

**Crossover：7 步内未观察到符号翻转**（v3 每步 ≥ legacy）。
但**第 7 步出现非单调塌缩**：Δ 从 +102 掉到 **+1**，与 `@3` 的 epoch reset 同一步发生。

> 只报**实际观察到的**：`crossover_step_observed = null`。
> **不外推**"再跑 N 步就会 crossover"。

### ★ 决定性发现

**固定轨迹下的 7 步总量 `5390 / 5749 / +359` 与正式 canary 的 provider 实测总量逐数字相同。**

含义（严格限定）：

1. 第 6 个 observation 的 `0.03s` vs `0.02s` **没有改变 token 计数**；
2. formal canary 的 `+359` 在**行为与观测都被固定**的条件下被**完整复现**
   ⇒ 它就**是** context assembly 造成的，而不是那处 observation divergence 造成的；
3. 顺带独立验证了整条测量链：冻结 prompt == 真正发出的 prompt（G8/G9）。

这比 formal canary 的 `+359` 更强；但**仍只是同一条 trajectory 上的观测**（见证据边界）。

---

## 4. Layer 2 —— 内部结构归因（explanatory，**不是** provider token 归属）

`basis = recorded_message_utf8_bytes`（字节与摘要），token 估计另标 `project_token_estimator`。
**禁止** `provider_tokens_in_<component>`。

**稳定项（每步恒定）**：`immutable_prefix` 1111 B ／ `task_context_pack` 542 B（两臂相同）。

| 分量 | legacy | @3 |
|---|---|---|
| `state_snapshot` | 不存在 | **102 B，每步恒定** |
| `tail_hint` | 不存在 | **10 B，每步恒定** |
| `state_delta` | 不存在 | step 4 起出现（44 B 起步，随段内 delta 增长） |
| `observation_tail` | 0 → 118 → 328 → 656 → 1746 → 2220 → **2563 B** | 0 → 118 → 328 → 656 → 1746 → … |
| messages/次 | 2,4,6,8,10,12,**14** | 4,6,8,11,14,…,**13** |

**结构解释（Layer 2 只解释形状，不宣称 token 归属）**：

- `+39` 的恒定开销 ≈ `@3` 每步多出的 `state_snapshot`(102 B) + `tail_hint`(10 B) 两条消息；
- 随后 Δ 增长（+58/+81/+102）与 `state_delta` 累积、以及**每步消息条数多于 legacy**
  （provider 序列化要为每条消息支付 role / 边界开销，这部分**不属于任何 content 分量**）；
- 第 7 步 Δ 塌缩到 +1，与 **epoch reset** 同步（消息数 14 → **13**）。

> ⚠️ **content 字节数不能线性换算成 token**：`@3` 每步消息条数更多，
> 而消息边界/role 的开销不在 content 字节归因里。这正是 Layer 1 与 Layer 2 必须分开的原因，
> 也是 **Serialization Equivalence 继续为 `unknown`** 的原因。

---

## 5. 证据边界（裁定 I / J）

**本轮能说**：

> 在本次固定轨迹 measurement probe 中，action / observation history 完全相同的条件下，
> provider 观测到的整条 prompt input token 总量对 `@3` 每步都更高，7 步合计 **+359**
> （+39 恒定开销 → 增长到 +102 → reset 步塌缩到 +1）。

**本轮不能说**：

- `@3 architecture globally costs more` —— 只有一条 trajectory；L3 的价值可能在长任务 / 多 reset；
- `L3 saves X%` / `L3 优于 legacy` / `应切换默认 pack`；
- 任何 `provider_tokens_in_state_segment = X` 形式的**分量级 provider 归因**；
- 从 7 步**外推** crossover 的位置。

**本轮未做**（按发令）：未跑第二个 Agent canary、未做 3×3、未调 L3（未缩 snapshot / 未删 state /
未调 tail / 未调 reset / 未合并 messages / 未去 wrapper）、未修 cache carry-through、
未修 `prompt_tokens|completion_tokens` missing→0。`D:\OH-CoBid-Lite` 全程只读。

**成本**：14 次 measurement-only 调用，input 11139 tokens（= 5390+5749），output 14 tokens。
