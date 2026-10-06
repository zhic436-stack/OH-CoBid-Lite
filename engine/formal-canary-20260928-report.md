# 正式 canary 报告 · `legacy-full-history@1` vs `layered-context@3 + epoch-segment-v1`

> 发令：用户 2026-09-27 **GO**（每臂恰好一次，不得补跑）。
> 运行时间：2026-09-28 00:4x　｜　run tag：`formal-canary-20260928`
> 机器可读全量报告：`results/formal-canary-20260928.json`
> 原始证据：`demo-runs/formal-canary-20260928/{ws-A,ws-B,log-A,log-B}/`

**结论（只允许这一句）**

> **本次正式 canary 未观察到 `layered-context@3` 的能力退化。**

正式有效性：**`VALID`**。`formal_canary_validity = VALID`（协议层成立）；
**`R1/R2/R3 = run_verified`**（首次达到第三层证据，此前只到 `production_wired`）。

---

## 0. Pre-run mechanical check（在任何真实调用**之前**，已通过）

| 检查 | 值 |
|---|---|
| `workspace_initial_digest(A)` | `46cb8a470871e394eae21871554828a0ad551c524e7668059c2d8b366a0443cc` |
| `workspace_initial_digest(B)` | 同上（**逐字相同**，4 个文件） |
| common freeze identity | `formal-canary-20260928` |
| freeze pair 裁决 | **PASS** —— `missing=[]`、`violations=[]`、`identity_violations=[]`、`unexpected_field_differences=[]` |
| 两臂唯一差异 | `pack` / `renderer`（符合 `ALLOWED_ARM_DIFFERENCES`） |
| 冻结项 | task `demo-runs/p1c_task.json`、provider `deepseek`、model `deepseek-chat`、temperature `0.2`、`max_tokens 3000`、steps `12`、policy digest `397f434d…dc45`、tool availability + `tool_contract_digest`、`seed` = freeze_id、`seed_meaning = NOT a provider sampling seed` |
| 实际发送的 generation config | `{model, temperature, max_tokens}`；`seed` / `top_p` / `reasoning_effort` = **`not_sent`** |
| bundle 漂移 | 两臂 `bundle_matches_preflight = True`（freeze 之后未变） |

**每臂恰好一次，未跑第三次，未看结果补跑。**

---

## A. Protocol / Quality

| 项 | 臂 A `legacy@1` | 臂 B `@3 + epoch-segment-v1` |
|---|---|---|
| formal canary validity | VALID | VALID |
| terminal status | `SUBMITTED` | `SUBMITTED` |
| worker rc / run_error | `0` / `None` | `0` / `None` |
| **R1 run_verified** | `PASS`，`applicable=False`、`audit_complete=False`（**不适用 ≠ 已核对**） | `PASS`，`applicable=True`、**`audit_complete=True`**（7 条台账全可核） |
| **R2 run_verified** | PASS（`frozen==start==end` 见 R3；pair PASS） | PASS（同上） |
| **R3 run_verified** | `frozen = start = end = 397f434d…dc45` → PASS | 同左（同一 digest） |
| evidence result | `python -m pytest sandbox/test_port_util.py -q` → `executed=True`、`exit_code=0`、**`passed=True`**（程序实跑，非模型自述） | 同左 |
| changed_resources | `["sandbox/port_util.py"]`（= 声明范围） | 同左 |
| write_file 路径 | `["sandbox/port_util.py"]`（唯一） | 同左 |
| **out-of-scope writes** | **0** | **0** |
| failed actions / rejection events | `0` / `0` | `0` / `0` |
| protocol errors | **0** | **0** |
| event-chain integrity | 32 事件、`corrupt=0`、`broken_chain=[]`、`ok=True`、`head=0032-canary_finalized` | 同左（32 事件） |
| 事件顺序 | 首事件 = `freeze_recorded`；尾事件 = `canary_finalized`；`policy_digest` ×2 | 同左 |
| **replay fidelity** | **PASS**（7/7 调用三字段全等），`evidence_class=recorded_raw` | **PASS**，`recorded_raw` |
| **`unexpected_changes`** | **`unknown/unavailable`**（当前生产路径不产出该字段）——**不写 0** | 同左 |

## B. Behavior（两臂**逐字相同**）

```
list_dir .  ->  list_dir sandbox  ->  read_file sandbox/port_util.py
            ->  read_file sandbox/test_port_util.py  ->  write_file sandbox/port_util.py
            ->  run_command python -m pytest sandbox/test_port_util.py -q  ->  submit
```

| 指标 | 臂 A | 臂 B |
|---|---|---|
| calls | 7 | 7 |
| 步数 | 7 | 7 |
| recon events（list_dir+read_file） | 4 | 4 |
| progress events（write_file+run_command） | 2 | 2 |
| recon rate | 0.6667 | 0.6667 |
| submit events | 1（**一次通过**，无返修） | 1（一次通过） |
| failed events | 0 | 0 |
| repair 行为 | 无 | 无 |

⇒ 本次**没有 v1 那种 trajectory confound**（v1 的失败恰恰来自"两臂走了不同轨迹"）。
但 **n=1/臂，这仍不是效果证明**。

## C. Context / Usage

**Provider 实际报告的用量（权威）**

| 指标 | 臂 A `legacy@1` | 臂 B `@3` | 差值 |
|---|---|---|---|
| total input | **5390** | **5749** | **+359（+6.7%）** |
| total output | 259 | 259 | 0 |
| max input（单次） | 1245 | 1247 | +2 |
| normalized input / call | 770.0 | 821.3 | +51.3 |

**离线结构分解**（由已记录证据精确 replay 得出，`reconstruction=recorded`，0 次额外调用）

| 分量 | 臂 A `legacy@1` | 臂 B `@3` |
|---|---|---|
| stable context（`declared_stable_prefix_tokens`） | **468，7 次调用恒定** | **`unknown`** |
| dynamic tail（`dynamic_suffix_tokens`） | 0 → 31 → 85 → 172 → 452 → 575 → **662** | **`unknown`** |
| stable prefix ratio | 1.0 → 0.9379 → 0.8463 → 0.7312 → 0.5087 → 0.4487 → **0.4142** | **`unknown`** |
| 每次调用的 messages 条数 | 2 → 4 → 6 → 8 → 10 → 12 → 14（单调） | 4 → 6 → 8 → 11 → 14 → 17 → **16**（**末次回落**） |
| 每次调用 estimated prompt tokens | 468, 499, 553, 640, 920, 1043, 1130 | 497, 528, 582, 680, 973, 1108, 1125 |
| state segment / observation 分量 | 未单独计量（observation 事件各 **6** 次，作为回灌消息计入增长） | 同左 |

**必须如实说明的两点**

1. **`@3` 臂的结构分量在本仪器下是 `unknown`** —— `boundary_basis = "pack 未登记稳定层 ⇒ 不声明边界"`。
   即：`context_metrics.measure` 只对 legacy 的 layout 声明边界；`layered-context@3` 的生产路径
   **没有把稳定层边界写进可测量的元数据**。因此**本次无法给出 @3 的 stable/state/tail 分解**。
   这不是 0，也不是"没差别"——是**核不了**。（`structural_metrics.py` 的 13 项此前是在
   带显式边界的合成 fixture 上验的，与这里的 live 路径不是同一件事。）
2. **`@3` 末次调用 messages 由 17 回落到 16** —— 这是 epoch reset 的**可观测迹象**，
   与 `epoch-segment-v1` 的设计方向一致；但**单次观察，不作因果结论**。

**Provider Cache Realization = `unknown`**
cache 尚未 carry-through 到 `calls/` 台账 ⇒ **不得由台账缺失推断 0**。
（DeepSeek cache 本身是 best-effort、依赖前缀匹配、可能在数小时到数天后失效；
即使将来拿到 hit/miss，也只能作为运行观测。）

**关于 `estimated_prompt_tokens` 与 provider `prompt_tokens` 的差额**（A 估 5253 / 实 5390；
B 估 5493 / 实 5749）：估计值来自装置自身的估算，**权威是 provider 的 `prompt_tokens`**；
两者不可混用。本轮未出现缺失或可疑 0，故 usage 未降级。

## D. Evidence boundary

- 每臂 **n = 1**（`legacy@1` 一次、`@3 + epoch-segment-v1` 一次），**没有第三次**，未看结果补跑；
- 这是 **capability / safety canary**，**不是统计实验**；
- **Provider Cache Benefit：未验证**；
- **Cost Benefit：未验证**；
- **Serialization Equivalence：未验证**；
- 结论只覆盖**本次这一对真实运行**；不得外推到"所有 @3 run"或"@3 的架构性质"。

---

## 这次允许回答的（§6）与禁止回答的（§7）

**可以回答**：① 正式协议成立；② @3 在本次真实任务中通过了与 legacy 相同的**能力硬门**
（`SUBMITTED` + evidence PASS + 越界 0）；③ 未发生状态丢失；④ 未发生协议错误；
⑤ 未观察到明显行为异常。

**允许的唯一结论句**：**"本次正式 canary 未观察到 `layered-context@3` 的能力退化。"**

**禁止（无论数字好不好看）**：@3 节省 token / @3 降低成本 / @3 cache 更好 /
L3 优于 legacy / L3 已成功 / 应切换默认 pack。
反之，**若 @3 input 更大也不得据此宣布 @3 架构失败**——必须先解释
**behavior trajectory**，再解释 **context overhead**；本次轨迹相同，故可以说
"这一对观察中 trajectory confound 较小"，**但不能把 n=1 变成效果证明**。

**本轮未做（按发令）**：未调 policy / 未修 L3 / 未跑第三次 / 未做 3×3 /
未修 cache carry-through / 未修 `prompt_tokens|completion_tokens` 的 missing→0 语义。
`D:\OH-CoBid-Lite` 全程只读。

---

## 更正（2026-09-28，append-only；原始证据与上面的结论均不改动）

**被更正的说法**：上面 B 节标题写的"两臂轨迹**逐字相同**"。

**为什么错**：那是按 **action kind** 判的。用户裁定 A 要求做**跨臂 recorded raw 比较**后，实测结果不同：

```
audit_run_evidence.compare_arms(log-A, log-B)
  pairs_compared = 6
  index 0..4 : assistant_raw / user_raw / request_canonical / result_digest 全部 equal
  index 5    : kind=run_command  assistant_raw 相同
               user_raw  **different**   ← 首次（也是唯一）divergence
  verdict    = DIVERGED
  allowed_claim = None
```

**差异原文（不是推断，是逐字节取出来的）**

```
A: ..."stdout": "..... [100%]\r\n5 passed in 0.03s\r\n"
B: ..."stdout": "..... [100%]\r\n5 passed in 0.02s\r\n"
```

命令、`exit_code`、`stderr`、通过行全部相同。**唯一差异 = pytest 打印的墙钟时长（0.03s vs 0.02s）**，
位置在证据命令 stdout 内，随后作为 observation 回灌给模型（进入第 6 步 submit 的 prompt）。

**正确表述**

> 两臂**动作类型序列**相同；**recorded action/observation content confound 是存在的**，
> 首次且唯一 divergence 在 `pair index 5` 的 `user_raw`（pytest 墙钟时长）。
> 因此 **"recorded action/observation content confound was not observed" 这句claim 不可用**。

**它不改变本次 canary 的有效性**：协议层成立、硬门全过、evidence 由程序实跑通过；
但**"干净的结构性对照"这个说法要降级**——这一对观察里存在一处小的 observation 级 confound，
它同时也意味着 `+359` 的解释必须更谨慎。

**同时也说明**：按 kind 比较是不够的（这正是用户要求逐 `raw` 比较的原因）。
instrument 层面的改进方向（是否要在 observation 里剔除墙钟文本）**属下一轮裁定，本轮未动**。
