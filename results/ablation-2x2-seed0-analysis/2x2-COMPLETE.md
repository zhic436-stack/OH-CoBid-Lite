# 2×2 消融：完整四格结果（真实模型 · 15 题 · seed 0）

生成：2026-10-07 08:56:59
数据来源（per-task 全部入库，可复核）：
`results/ablation-2x2-seed0-expon/`（75 个 per-task + e2e.json）
`results/ablation-2x2-seed0-expoff/`（75 个 per-task + e2e.json）

命令行（可复跑）：

```powershell
cd D:\OH-CoBid-Lite; $env:PYTHONPATH='src'
python -m ohcobid.experiments --real --env-file .env --seeds 0 --limit 15 --no-debate --output-dir results\ablation-2x2-seed0-expon
python -m ohcobid.experiments --real --env-file .env --seeds 0 --limit 15 --no-debate --no-exploration --output-dir results\ablation-2x2-seed0-expoff
```

## 表格（成功率 / 未被发现的错误率 / 平均调用 / 平均 tokens）

| 臂 | exploration=ON | exploration=OFF |
|---|---|---|
| `G0_single`（单 Agent） | 0.8667 / **0.1333** / 1 / 109.0 | 0.8667 / **0.1333** / 1 / 108.8 |
| `G1_independent`（独立多 Agent） | 0.8667 / 0.1333 / 3 / 531.7 | 0.8667 / 0.1333 / 3 / 549.8 |
| `G3_ohcobid_full`（全机制） | 0.8667 / **0.0000** / 1 / **117.2** | 0.8667 / **0.0000** / 1 / **117.3** |
| `G3_ohcobid_no_calibration`（关历史校准） | 0.8667 / 0.0000 / 1 / 117.3 | 0.8667 / 0.0000 / 1 / 117.5 |
| `G3_ohcobid_no_cross_check`（关交叉检查） | 0.8667 / **0.1333** / 1 / 109.1 | 0.8667 / **0.1333** / 1 / 109.1 |

## 三条可辩护的结论

1. **有效机制是交叉检查（cross_check）**：关掉它，未被发现的错误率从 0.0000 回到 **0.1333**，与单 Agent 相同；
   开着它即为 **0.0000**。⇒ 本项目此前把「历史校准 / 交叉检查 / 可验证反对」三类机制并列陈述，
   本消融把功劳**收敛到交叉检查**这一项。
2. **exploration（探索）在本子集上无差异**：两列数字逐格一致。
3. **历史校准在本子集上无差异**：`no_calibration` 与 `full` 同为 0.0000。

## 代价与对比

- 相对单 Agent：**+8.2 tokens（109.0 → 117.2，约 +7.5%）**，调用次数仍为 **1 次**；
- 相对独立多 Agent（`G1`）：调用 **1 次对 3 次**，tokens **117.2 对 531.7（约 1/4.5）**，而未被发现的错误率 **0.0000 对 0.1333**。

## 边界（必须与结论同时出现）

- **单 seed（seed 0）、15 题（phase2A 题集前 15 个）、`--no-debate`** ⇒ 本结果是**机制方向性证据**，
  不是显著性检验；harness 自身也提示「当前仅 1 个 seed，跳过检验」。
- 成功率四格全为 0.8667 ⇒ 该子集对成功率而言已到天花板，与评审第 3 点一致：**要看未被发现的错误率**。
- 结论只在本子集与 `deepseek` 绑定下成立；换模型家族/更难题集需重跑同类消融。
