# results/ 目录说明

> 实验输出与复现分析。**先看结论，再看原始数据。**

共 **59** 个文件 + **51** 个子目录。

## 先读这几份（结论与分析）

| 文件 | 是什么 |
|---|---|
| [`hard-20-ANALYSIS-3SEED.md`](hard-20-ANALYSIS-3SEED.md) | **20 题 × 3 seed × 300 次运行**，最新口径 |
| [`ablation-3seed-ANALYSIS.md`](ablation-3seed-ANALYSIS.md) | 2×2 消融，3 个种子 |
| [`hard-10-ANALYSIS-3SEED.md`](hard-10-ANALYSIS-3SEED.md) | 更早的 10 题 × 3 seed |
| [`hard-10-ANALYSIS.md`](hard-10-ANALYSIS.md) | 更早的 10 题单 seed |
| [`h20-AGGREGATE.json`](h20-AGGREGATE.json) | 难题集按种子聚合（`1` / `2` / `3` 三个键）|
| [`h20-ATTRIBUTION.json`](h20-ATTRIBUTION.json) | 各臂的归因拆解 |
| [`h20-COST.json`](h20-COST.json) | 各臂成本汇总 |

## 主实验（900 次运行）

| 文件 | 是什么 |
|---|---|
| [`real_5seeds_main.json`](real_5seeds_main.json) | 主实验正式口径（exploration 开）|
| [`real_5seeds_explore.json`](real_5seeds_explore.json) | 同批 900 次的另一套配置 |
| [`real_no_exploration.json`](real_no_exploration.json) | 关掉探索配额的对照 |
| [`real_agnes_mid.json`](real_agnes_mid.json) · [`real_agnes_smoke.json`](real_agnes_smoke.json) | 另两家模型的接入验证 |
| [`real_deepseek_full.json`](real_deepseek_full.json) · [`real_deepseek_r1.json`](real_deepseek_r1.json) | deepseek 的完整跑与探针 |
| [`real_glm_30x3.json`](real_glm_30x3.json) | glm 的 30 题 × 3 seed |
| [`real_mid.json`](real_mid.json) · [`real_smoke.json`](real_smoke.json) | 冒烟与中间产物 |
| [`real_llmbid_30.json`](real_llmbid_30.json) · [`real_llmbid_deepseek.json`](real_llmbid_deepseek.json) | 让模型自己出 Bid 的对照 |
| [`real_rounds2.json`](real_rounds2.json) · [`real_rounds2_explore.json`](real_rounds2_explore.json) | 两轮协商 |
| [`real_rounds3.json`](real_rounds3.json) · [`real_rounds3_explore.json`](real_rounds3_explore.json) | 三轮协商 |

## 异构 / 同构对照

| 文件 | 是什么 |
|---|---|
| [`real_hetero.json`](real_hetero.json) · [`real_hetero_explore.json`](real_hetero_explore.json) · [`real_hetero_gpt.json`](real_hetero_gpt.json) | 异构组（三家不同模型）|
| [`real_homog_explore.json`](real_homog_explore.json) | 同构组（3 × deepseek）|
| [`hetero-ANALYSIS.json`](hetero-ANALYSIS.json) | 异构 vs 同构的逐题差异：`common_wrong` / `only_hetero_wrong` / `only_homo_wrong` |
| [`hetero-stats.json`](hetero-stats.json) | 准确率汇总 |

分析见 [`../docs/architecture/HETEROGENEITY-RESULT.md`](../docs/architecture/HETEROGENEITY-RESULT.md)。

## 跨设备与 VDR

| 文件 | 是什么 |
|---|---|
| [`cross-device-vdr.json`](cross-device-vdr.json) | 设备 5555（节点 A）主动连 5557（节点 B），各自算 Bid、allocate 选赢家、输家按 VDR 状态机提异议、判 `lock_disputed` |
| [`cross-node-agent-result.json`](cross-node-agent-result.json) | 两台模拟器各跑 App，经 `hdc fport` + 主机 TCP 中继互投 Agent 级任务，各自用本地 MT19937 算 Bid |
| [`device-initiated-p2p.json`](device-initiated-p2p.json) | 设备发起的 TCP 连接：5555 连 5557 的桥、投任务、拿回对端本地算的 bid；主机只做端口转发 |
| [`disconnect-reconnect.json`](disconnect-reconnect.json) | 断连 / 重连实测：先杀对端进程再恢复，观察 A 的判定是否变化 |
| [`golden-vectors-diff.json`](golden-vectors-diff.json) | A-4 黄金向量 diff：设备侧是 hilog 实录，Python 侧是 `random.Random` 算出 |
| [`vdr-threshold-sweep.json`](vdr-threshold-sweep.json) | 阻断阈值 0.6 的敏感性扫描（`pool_size` / `sweep`）|

## L4 / DSoftBus

| 文件 | 是什么 |
|---|---|
| [`l4-dsoftbus-formal-20261006.json`](l4-dsoftbus-formal-20261006.json) | 正式 L4（mock 决策），`criteria_passed = true` |
| [`l4-dsoftbus-mock-20260921-203627.json`](l4-dsoftbus-mock-20260921-203627.json) | 早期 mock 轮次 |
| [`l4-dsoftbus-mock-20260921-222734.json`](l4-dsoftbus-mock-20260921-222734.json) | 同上 |
| [`l4-dsoftbus-mock-20260921-223749.json`](l4-dsoftbus-mock-20260921-223749.json) | 配对 `qemu-runs/20260921-223749-l4/l4-verdict.json`，76 次收发零拒绝 |
| [`l4_cross_device.json`](l4_cross_device.json) | 跨设备 L4 |
| [`l4_min_g3.json`](l4_min_g3.json) | L4 最小 G3 |

每次 L4 运行还配一个 `*_tasks/` 目录，存该轮逐任务的中间产物：

`l4-dsoftbus-formal-20261006_tasks/` · `l4-dsoftbus-mock-20260921-203627_tasks/` ·
`l4-dsoftbus-mock-20260921-222734_tasks/` · `l4-dsoftbus-mock-20260921-223749_tasks/`

## 端到端与冒烟

[`e2e_g2.json`](e2e_g2.json) · [`e2e_opt.json`](e2e_opt.json) · [`e2e_smoke.json`](e2e_smoke.json) ·
[`e2e_warmup.json`](e2e_warmup.json) · [`e2e_warmup2.json`](e2e_warmup2.json)

## 其他原始数据

| 文件 | 是什么 |
|---|---|
| `debate_r2.json` | 两轮辩论 |
| `multiseed_r2.json` · `power_multiseed_r2.json` | 多种子重复 |
| `mock_expl_on.json` · `mock_expl_on2.json` | mock 下探索开 |
| `mock_expl_off.json` · `mock_expl_off2.json` | mock 下探索关 |
| `robustness.json` | 鲁棒性基准 |
| `robustness_drop00.json` · `robustness_drop10.json` · `robustness_drop30.json` · `robustness_drop50.json` | 按丢包率 0/10/30/50% 扫 |
| `statistics_report.json` | 统计汇总 |

## 子目录：难题集（20 题 × 3 seed）

**目录名里的 `-s2` / `-s3` 是第 2、第 3 个种子，不是第二批、第三批。**

| 段 | 题号 | seed 1 | seed 2 | seed 3 |
|---|---|---|---|---|
| 1 | 1–4 | `h20-1_4-s1/` | `h20-1_4-s2/` | `h20-1_4-s3/` |
| 2 | 5–8 | `h20-5_8-s1/` | `h20-5_8-s2/` | `h20-5_8-s3/` |
| 3 | 9–12 | `h20-9_12-s1/` | `h20-9_12-s2/` | `h20-9_12-s3/` |
| 4 | 13–16 | `h20-13_16-s1/` | `h20-13_16-s2/` | `h20-13_16-s3/` |
| 5 | 17–20 | `h20-17_20-s1/` | `h20-17_20-s2/` | `h20-17_20-s3/` |

`h20-g2-all/` 是 G2（一轮辩论）补齐的那一组。

**每个 `e2e.json` 的 `summary` 只覆盖本段**，所以直接打开单个文件会看到互相矛盾的数：

- `h20-1_4-s1/e2e.json` 里的 `G0_single.undetected_error_rate` 只反映那 4 题
- 另一段的同一个字段可能完全不同

**两个数都对，但都不是总数。** 同一 seed 的五段合并后才是对外公布的数字，
合并逻辑见 `tools/merge_h20.py`，聚合结果在 `h20-AGGREGATE.json`。

## 子目录：消融（2×2 × 3 seed）

| 目录 | 是什么 |
|---|---|
| `ablation-2x2-seed0/` | seed 0 原始输出 |
| `ablation-2x2-seed0-expon/` | seed 0，探索开 |
| `ablation-2x2-seed0-expoff/` | seed 0，探索关 |
| `ablation-2x2-seed1-expon/` · `ablation-2x2-seed1-expoff/` | seed 1 |
| `ablation-2x2-seed2-expon/` · `ablation-2x2-seed2-expoff/` | seed 2 |
| `ablation-2x2-seed0-analysis/` | seed 0 的分析产物（`2x2.md` / `2x2-COMPLETE.md` 等）|

### 较早的难题集分段（10 题，仍保留）

`hard-b1/` · `hard-b1-s2/` · `hard-b1-s3/` · `hard-b2/` · `hard-b2-s2/` · `hard-b2-s3/` ·
`hard-b3/` · `hard-b3-s2/` · `hard-b3-s3/` · `hard-b3-s23/` · `hard-10/` ·
`hard-probe/` · `hard-probe2/` · `hard-probe3/` · `hard-probe4/` · `seed2-probe/`

同样按「段 × 种子」组织，`-s2`/`-s3` 是种子编号。

## 子目录：其他

| 目录 | 是什么 |
|---|---|
| `phase2A_baseline_v1/` | Phase 2-A 冻结管线复现轮（184 文件）|
| `objection_v1/` | 异议表达性实验（62 文件）|
| `objection_expressiveness_v1/` | 同上，单份产物 |
| `validator_strength_v1/` · `validator_strength_repeat_v1/` | 弱校验器放行率 |
| `fault_injection_v1/` | 故障注入 |
| `capability-sweep/` | 能力扫描 |
| `gsm8k-s1/` | 外部基准 GSM8K |
| `hetero-B-s1/` | 异构 B 组 |
| `traps-s1/` | 陷阱题 |
| `main-with-meta/` | 主实验带元数据那版 |
| `resource-bench/` | 框架资源基准（单核当量 / RSS / P50）|
| `transport_fault_sweep/` | 传输故障扫描（丢包 / 延迟）|
| `two-node-agent/` | 双节点 Agent |

## 复现命令

```bash
# 难题集（分批跑，--limit 0 会卡住）
python -m ohcobid.experiments --real --env-file .env \
  --tasks datasets/slice_4_6.json --seeds 1 --limit 3 --no-debate --output-dir results/hard-b2
```

**判断跑完的依据**：输出目录里出现 `e2e.json`，不是进程还在不在。
