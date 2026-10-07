# 异议条数与 token 归因（真实产物，可直接复核）

数据：`results/ablation-2x2-seed0-{expon,expoff}/e2e_tasks/*_seed0.json`（共 **150** 个真实模型 per-task 文件）。
字段：`metrics.objection_count` · `metrics.input_tokens` · `metrics.output_tokens` · `metrics.total_tokens` ·
`metrics.correct` · `metrics.error_detected`。

复跑命令：

```powershell
cd D:\OH-CoBid-Lite
python tools\ablation_2x2.py --analyze-existing
```

## 表 1 异议条数（评审要的"条数"，不是比例）

| 格 | 臂 | n | 成功率 | **异议条数** | 均摊/题 | 检出错误数 |
|---|---|---|---|---|---|---|
| exploration=ON | `G0_single` | 15 | 0.8667 | **0** | 0.00 | 0 |
| exploration=ON | `G1_independent` | 15 | 0.8667 | **0** | 0.00 | 0 |
| exploration=ON | **`G3_ohcobid_full`** | 15 | 0.8667 | **4** | 0.27 | **2** |
| exploration=ON | `G3_ohcobid_no_calibration` | 15 | 0.8667 | **4** | 0.27 | **2** |
| exploration=ON | `G3_ohcobid_no_cross_check` | 15 | 0.8667 | **0** | 0.00 | 0 |
| exploration=OFF | `G3_ohcobid_full` | 15 | 0.8667 | **4** | 0.27 | **2** |
| exploration=OFF | `G3_ohcobid_no_cross_check` | 15 | 0.8667 | **0** | 0.00 | 0 |

**读法**：`G0`/`G1`/关掉交叉检查的 `G3` 都**提不出任何异议**（0 条），也就**检不出任何错误**（0 个）；
开着交叉检查的 `G3` 提出 **4 条异议**并且**检出 2 个错误**——异议条数与检出数一一对应。
⇒ "异议"不是叙事修辞，而是**可数的对象**；且**交叉检查是它的来源**。

## 表 2 token 归因（输入 / 输出拆分）

| 臂 | 输入 tokens（均） | 输出 tokens（均） | 合计（均） |
|---|---|---|---|
| `G0_single` | **102.3** | **6.7** | 109.0 |
| `G3_ohcobid_full` | **102.3** | **14.9** | **117.2** |
| `G3_ohcobid_no_cross_check` | 102.3 | 6.7 | 109.1 |
| `G1_independent` | 307.0 | 224.7 | 531.7 |

**读法（这条最关键）**：`G3_full` 与 `G0_single` 的**输入 tokens 完全相同（102.3）**，
增量 **+8.2 tokens 全部来自输出侧**（6.7 → 14.9）。
⇒ 机制**没有靠改写/压缩输入提示**取得成本优势；多花的钱**只用于"把异议说出来并核验"**。

## 边界（与结论同时出现）

- **单 seed、15 题、`--no-debate`、真实模型** ⇒ 方向性证据，非显著性检验；
- 成功率四格同为 0.8667（题集天花板）⇒ 差异体现在**未被发现的错误**（`G0`：2/15 = 0.1333；`G3_full`：0/15）与**异议条数**上；
- 结论只在当前任务子集与当前模型绑定下成立。
