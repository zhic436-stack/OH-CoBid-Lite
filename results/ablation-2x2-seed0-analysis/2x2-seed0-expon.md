# 2x2 消融 · exploration=on 格（真实模型，15 题，seed 0）

生成：2026-10-07 08:45:28

| 臂 | 成功率 | 错答进入执行的比率 | 平均调用 | 平均 tokens |
|---|---|---|---|---|
| `G0_single` | 0.8667 | 0.1333 | 1 | 109.0 |
| `G1_independent` | 0.8667 | 0.1333 | 3 | 531.7 |
| `G3_ohcobid_full` | 0.8667 | 0.0000 | 1 | 117.2 |
| `G3_ohcobid_no_calibration` | 0.8667 | 0.0000 | 1 | 117.3 |
| `G3_ohcobid_no_cross_check` | 0.8667 | 0.1333 | 1 | 109.1 |

**读法**：成功率相同（0.8667，已到题集天花板），差异在「错答进入执行的比率」——
关掉交叉检查是 0.1333，打开是 0.0000；代价是 +8.2 tokens（109.0 → 117.2，约 +7.5%）。

规模：15 题 × 5 臂（`--no-debate`）× seed 0，真实模型。
命令行见 [`docs/results/DATA-COVERAGE-AUDIT.md`](../../docs/results/DATA-COVERAGE-AUDIT.md) 第 5 节。
