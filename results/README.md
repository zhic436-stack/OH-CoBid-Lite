# results/ 目录说明

> 实验输出与复现分析。**先看结论，再看原始数据。**

共 **48** 个文件 + **34** 个子目录。

## 先读这两份（结论与复现）

- [`ablation-3seed-ANALYSIS.md`](ablation-3seed-ANALYSIS.md)
- [`hard-10-ANALYSIS-3SEED.md`](hard-10-ANALYSIS-3SEED.md)
- [`hard-10-ANALYSIS.md`](hard-10-ANALYSIS.md)

## 消融与主实验

- [`real_5seeds_explore.json`](real_5seeds_explore.json)
- [`real_5seeds_main.json`](real_5seeds_main.json)
- [`real_agnes_mid.json`](real_agnes_mid.json)
- [`real_agnes_smoke.json`](real_agnes_smoke.json)
- [`real_deepseek_full.json`](real_deepseek_full.json)
- [`real_deepseek_r1.json`](real_deepseek_r1.json)
- [`real_glm_30x3.json`](real_glm_30x3.json)
- [`real_hetero.json`](real_hetero.json)
- [`real_hetero_explore.json`](real_hetero_explore.json)
- [`real_hetero_gpt.json`](real_hetero_gpt.json)
- [`real_homog_explore.json`](real_homog_explore.json)
- [`real_llmbid_30.json`](real_llmbid_30.json)
- [`real_llmbid_deepseek.json`](real_llmbid_deepseek.json)
- [`real_mid.json`](real_mid.json)
- [`real_no_exploration.json`](real_no_exploration.json)
- [`real_rounds2.json`](real_rounds2.json)
- [`real_rounds2_explore.json`](real_rounds2_explore.json)
- [`real_rounds3.json`](real_rounds3.json)
- [`real_rounds3_explore.json`](real_rounds3_explore.json)
- [`real_smoke.json`](real_smoke.json)

## L4 / 跨设备

- [`l4-dsoftbus-formal-20261006.json`](l4-dsoftbus-formal-20261006.json)
- [`l4-dsoftbus-mock-20260921-203627.json`](l4-dsoftbus-mock-20260921-203627.json)
- [`l4-dsoftbus-mock-20260921-222734.json`](l4-dsoftbus-mock-20260921-222734.json)
- [`l4-dsoftbus-mock-20260921-223749.json`](l4-dsoftbus-mock-20260921-223749.json)
- [`l4_cross_device.json`](l4_cross_device.json)
- [`l4_min_g3.json`](l4_min_g3.json)

## 端到端与冒烟

- [`e2e_g2.json`](e2e_g2.json)
- [`e2e_opt.json`](e2e_opt.json)
- [`e2e_smoke.json`](e2e_smoke.json)
- [`e2e_warmup.json`](e2e_warmup.json)
- [`e2e_warmup2.json`](e2e_warmup2.json)

## 其他原始数据

- `README.md`
- `debate_r2.json`
- `mock_expl_off.json`
- `mock_expl_off2.json`
- `mock_expl_on.json`
- `mock_expl_on2.json`
- `multiseed_r2.json`
- `power_multiseed_r2.json`
- `robustness.json`
- `robustness_drop00.json`
- `robustness_drop10.json`
- `robustness_drop30.json`
- `robustness_drop50.json`
- `statistics_report.json`

## 子目录

- `ablation-2x2-seed0/`（21 文件）
- `ablation-2x2-seed0-analysis/`（5 文件）
- `ablation-2x2-seed0-expoff/`（76 文件）
- `ablation-2x2-seed0-expon/`（76 文件）
- `ablation-2x2-seed1-expoff/`（76 文件）
- `ablation-2x2-seed1-expon/`（76 文件）
- `ablation-2x2-seed2-expoff/`（76 文件）
- `ablation-2x2-seed2-expon/`（76 文件）
- `fault_injection_v1/`（1 文件）
- `hard-10/`（12 文件）
- `hard-b1/`（16 文件）
- `hard-b1-s2/`（16 文件）
- `hard-b1-s3/`（16 文件）
- `hard-b2/`（16 文件）
- `hard-b2-s2/`（16 文件）
- `hard-b2-s3/`（16 文件）
- `hard-b3/`（21 文件）
- `hard-b3-s2/`（21 文件）
- `hard-b3-s23/`（11 文件）
- `hard-b3-s3/`（21 文件）
- `hard-probe/`（6 文件）
- `hard-probe2/`（11 文件）
- `hard-probe3/`（6 文件）
- `hard-probe4/`（6 文件）
- `l4-dsoftbus-formal-20261006_tasks/`（18 文件）
- `l4-dsoftbus-mock-20260921-203627_tasks/`（18 文件）
- `l4-dsoftbus-mock-20260921-222734_tasks/`（18 文件）
- `l4-dsoftbus-mock-20260921-223749_tasks/`（18 文件）
- `objection_expressiveness_v1/`（1 文件）
- `objection_v1/`（62 文件）
- `phase2A_baseline_v1/`（184 文件）
- `seed2-probe/`（6 文件）
- `validator_strength_repeat_v1/`（1 文件）
- `validator_strength_v1/`（1 文件）

## 复现命令

```bash
# 难题集（分批跑，--limit 0 会卡）
python -m ohcobid.experiments --real --env-file .env \
  --tasks datasets/slice_4_6.json --seeds 1 --limit 3 --no-debate --output-dir results/hard-b2
```

**判断跑完的依据**：输出目录里出现 `e2e.json`，不是进程还在不在。
