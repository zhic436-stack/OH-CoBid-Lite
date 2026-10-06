# 1-4 Long-Horizon Fixed-Trajectory Crossover Probe · 报告

> 发令：用户 2026-09-28。**characterization，不是 optimization。**
> 机器可读：`results/long-horizon-20260928.json`、`results/long-horizon-20260928-phase1.json`
> **本轮 verdict = `RESET_COVERAGE_INSUFFICIENT` ⇒ 按预注册停止条件，未调用 provider（0 次真实调用）**

---

## 0. 本轮最重要的发现（根因，机械证明）

**`@3` 的 epoch reset 机制至今从未运行过 —— 在任何步数下都不可能运行。**

证据链（三条互相独立）：

| # | 证据 | 内容 |
|---|---|---|
| 1 | `context_policy.json` | 只有 `observation_tail`；**没有 `state_segment` 块** |
| 2 | `context_manager.load_policy()` | 只拷 `observation_tail` 的两个键；`DEFAULT_POLICY` 也没有 `state_segment` ⇒ **任何配置路径都不存在该块** |
| 3 | `epoch_state.should_reset(stats, policy)` 在**最大压力**输入下的触发表 | `T1 threshold_unknown / T2 threshold_unknown / T3 disabled / T4 disabled / T5 threshold_unknown` ⇒ **`NO_TRIGGER_CAN_FIRE`** |

而 `epoch_state.build_segments` 里**唯一**递增 `epoch` 的路径就是 `should_reset` 返回 fired
（517–523 行）。⇒ `epoch` 恒为 0，`segments` 永远只有一条 `reset_reason=None` 的开放段。

**64 步实测**：`epochs_seen = [0]`、`reset_count = 0`。

所以 §3 的停止条件**不是"horizon 太短"**，而是**reset 触发器集整体未被配置**。
按发令：**不调 threshold 让实验通过**，也不做 provider measurement。

---

## 1. 对 1-3 报告的一处必要更正（append-only）

1-3 报告 B 节写的"**第 7 步 Δ 塌缩到 +1，与 `@3` 的 epoch reset 同步**"——**后半句是错的。**

对那条 7 步 canonical 轨迹逐步取证：

```
step 1 epoch=0 reset=None msgs=4  kept=0 dropped=0
step 2 epoch=0 reset=None msgs=6  kept=1 dropped=0
step 3 epoch=0 reset=None msgs=8  kept=2 dropped=0
step 4 epoch=0 reset=None msgs=11 kept=3 dropped=0
step 5 epoch=0 reset=None msgs=14 kept=4 dropped=0
step 6 epoch=0 reset=None msgs=17 kept=5 dropped=0
step 7 epoch=0 reset=None msgs=16 kept=4 dropped=2   ← 消息数回落在这里
```

**`epoch` 恒为 0、`reset_reason` 恒为 None**；第 7 步 `kept 5→4`、`dropped 0→2`。

⇒ 那次塌缩来自**有界 observation tail 的驱逐**（`W=600` / `max_items=6`），
**不是 epoch reset**。正确表述：

> 第 7 步 Δ 由 +102 塌缩到 +1，与**观察尾窗的预算驱逐**同步（`dropped_pairs` 0→2）；
> 当时 **epoch reset 并未发生**（`epoch` 恒为 0）。

（`+359` 的归属结论不受影响——1-3 的固定轨迹复现仍然成立。）

---

## 2. Phase 1 · 零网络（64 步）

synthetic fixture 身份：`kind = synthetic_long_horizon_fixture`、**`is_real_workload = false`**。
生成规则在看任何长时程 token 结果之前冻结：周期 5 的
`read_file → write_file → run_command(成功) → run_command(失败) → reread`；
确定性 sha256 文本，**无时钟无随机**；observation 有界写实（读 ~220–320 B、命令输出 ~60–120 B）；
**不复制递增历史文本来人为制造 legacy 劣势**。

**Hard gates：6/6 PASS**

| gate | 结果 |
|---|---|
| H1 两臂共享逐字节相同的轨迹 | PASS |
| H2 生成确定性（重复生成摘要一致 + pair 字节一致） | PASS |
| H3 provenance exact（两臂） | PASS |
| H4 reconstruction exact（两臂） | PASS |
| H5 无模型/无网络调用 | PASS |
| H6 policy 与 1-3 相比未变（**按文件字节摘要比**） | PASS |

`fixture_digest = 5e0a0499c37bb171ff2f6f6096e1da4137ba7061b8e115155b61bdbdf1fd08cb`

> 首跑 H6 = False 是**我的 gate bug**：拿文件原始 JSON 去比 `load_policy()` 的合并对象
> （含 `_source`/`_warnings`）。改成比**文件字节摘要**后 PASS。

**Reset 覆盖（预注册停止条件）**

```
covered_min_cycles = false ｜ epochs_seen = [0] ｜ epoch_count = 1 ｜ reset_count = 0
⇒ verdict = RESET_COVERAGE_INSUFFICIENT ⇒ **不调用 provider**
```

## 3. 结构曲线（仅 estimator；**不得据此宣布 crossover**）

| step | legacy est | v3 est | est Δ | v3 msgs | kept | dropped |
|---|---|---|---|---|---|---|
| 1 | 468 | 497 | +29 | 4 | 0 | 0 |
| 4 | 735 | 800 | +65 | 13 | 3 | 0 |
| 7 | 1020 | 1122 | **+102（峰值）** | 22 | 6 | 0 |
| 8 | 1116 | 1124 | +8 | 23 | 6 | 1 |
| **9** | 1182 | 1108 | **−74（首次转负）** | 24 | 6 | 2 |
| 12 | 1467 | 1184 | −283 | 27 | 6 | 5 |
| 62 | 5947 | 1805 | −4142 | 77 | 6 | 55 |
| **64** | 6109 | 1791 | **−4318（最小）** | 79 | 6 | 57 |

**这张曲线真正的结论**：`@3` 在长时程变便宜，来源是
**有界 observation tail（`kept` 恒为 6）对上 legacy 的无界全历史**，
**与 epoch reset 完全无关**（本轮 0 次 reset）。`v3 msgs` 也随之有界（4→79），
而 legacy 是 2→128 单调增长。

**per-epoch 形状**：只有一个 epoch ⇒ 无法给出"增长 → reset → 下降 → 再增长"的重复性判断。
`delta_first=29`、`delta_peak=102`、`delta_last=−4318`。

---

## 4. Provider measurement：**未执行**（0 次真实调用）

§3 的停止条件命中，且 §4 规定 gate 失败不做 provider measurement。
虽然按 checkpoint 规则 A（step 1）+ C（最后一步）仍能凑出 2 个点，
但发令要求覆盖不足即停 ⇒ 本轮**不测**，也不擅自抽样。

因此本轮：

```
provider_crossover_observed = NOT MEASURED
provider checkpoint 数       = 0
真实调用成本                  = 0
```

**只有 estimator 的首次符号翻转**（step 9）——它按预注册**只用于选择 checkpoint**，
**不是** crossover 结论。

---

## 5. 证据边界

- fixture 是 **synthetic**，`is_real_workload = false`，**不得**作为 real workload 证据；
- 曲线是 **project estimator**，不是 provider authoritative tokens；
- 单条合成轨迹；无 provider 观测；
- **Provider Cache Benefit / Serialization Equivalence / Global Token Benefit /
  Long-Horizon Crossover / Real-Workload Behavioral Benefit 全部保持 `unknown`**；
- 禁止写 `@3 is more expensive` / `L3 failed` / `L3 should be optimized now`；
- 本轮**未调** snapshot / state_delta / tail size / reset threshold / reset policy /
  message layout / wrapper / renderer semantics；未修 cache carry-through；
  未修 `prompt_tokens|completion_tokens` missing→0；未做 observation duration normalization。
- `D:\OH-CoBid-Lite` 全程只读。
