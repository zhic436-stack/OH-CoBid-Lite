# Phase 2-A 报告：冻结实验管线后的单 seed 复现轮

**日期**：2026-09-16
**实验名**：phase2A_baseline_v1
**产物目录**：`results/phase2A_baseline_v1/`
**预登记**：`docs/results/PHASE2A-REGISTRATION.md`（跑前登记，跑完未改）
**冻结配置**：`src/ohcobid/experiments/configs/frozen_phase2A_v1.json`

---

## 1. 实验目的

通信底座冻结（tag `bridge-channel-v1.0-verified`）之后，验证**在冻结实验管线下 G3 协商算法能否稳定复现**，
并产出**可追溯的 baseline artifact**。本轮不承担科学结论，科学结论由 900 runs 多 seed 主实验承担。

## 2. 配置（与主实验同口径，仅采样规模不同）

| 项 | 值 |
| --- | --- |
| 任务数 | 30（6 类 x 5 实例）；数据集 sha256 `e2502ef0…933e`，与主实验同一份 |
| 方法 | G0_single / G1_independent / G2_debate / G3_ohcobid_full / G3_ohcobid_no_cross_check / G3_ohcobid_no_calibration |
| seed | 0（单 seed） |
| debate_rounds | 1 |
| 期望 runs | 30 x 6 x 1 = **180** |
| 模型 | deepseek-chat（真实调用） |
| 传输 | loopback（同进程环回） |

## 3. 运行环境与版本绑定

结果文件顶层 `experiment_meta` 自证：

```json
{"git_commit": "4a92b08", "bridge_tag": "bridge-channel-v1.0-verified",
 "bridge_build_id": "cb285c3", "transport": "loopback"}
```

- **环境**：openEuler Embedded 22.03-LTS-SP4 + DSoftBus 3.1 兼容栈 + QEMU + LD_PRELOAD shim。
  **不是 OpenHarmony 真机。**
- **通信底座**：tag `bridge-channel-v1.0-verified`（commit `cb285c3`），六项预登记判据全 PASS，
  见 `docs/TRANSPORT-BASE-FREEZE-V1.0.md`。
- **完整性**：180 / 180 逐运行记录；覆盖 30 个 task_id；每方法各 30 次；
  180 / 180 条记录带 `actual_llm_calls` 与 `llm_calls_source="runtime_log"`。

## 4. 指标表

| 方法 | 成功率 | LLM 调用 | total_tokens | messages_sent | bytes_sent | 未检出错误率（分母=全部运行） | 异议率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G0_single | 0.9333 | 1 | 127.0 | 0 | 0 | 0.0667 | 0.0 |
| G1_independent | 0.9333 | 3 | 536.3 | 0 | 0 | 0.0667 | 0.0 |
| G2_debate | 0.9667 | 6 | 1410.1 | 3.0 | 1021.1 | 0.0333 | 0.0 |
| **G3_ohcobid_full** | 0.9333 | **1** | **126.6** | 4.27 | 920.5 | **0.0** | 0.0667 |
| G3_no_calibration | 0.9333 | 1 | 127.0 | 4.27 | 921.2 | 0.0 | 0.0667 |
| G3_no_cross_check | 0.9333 | 1 | 126.9 | 3.0 | 665.1 | 0.0667 | 0.0 |

### 4.1 亮点一：成本优势稳定复现（最强结果）

| 指标 | Phase 2-A | 900 runs 主实验 |
| --- | --- | --- |
| G3 vs Debate：LLM 调用 | 1 vs 6 = **降低 5 次** | 降低 5 次（显著） |
| G3 vs Debate：total_tokens | 126.6 vs 1410.1 = **降低 1283.5** | 降低 1243（显著） |

两项独立运行给出**同方向且量级相近**的结果。

### 4.2 亮点二：通信量与 LLM 成本的取舍（不要回避）

本轮的 `messages_sent`：G3 = 4.27，Debate = 3.0，**G3 的轻量消息反而更多**，与 900 runs 的观察一致。

标准表述：

> OH-CoBid 的优化目标不是最小化消息数量，而是减少**昂贵的大模型调用**。结构化 Bid 与验证过程会增加轻量通信，
> 但换取 LLM 调用次数与 token 消耗的显著下降，这是面向端侧资源约束的工程取舍，不是缺陷。

### 4.3 亮点三：cross-check 消融（机制证据）

| 方法 | 未检出错误率 |
| --- | --- |
| G3_ohcobid_full | **0.0** |
| G3_ohcobid_no_cross_check | **0.0667**（2 / 30） |

即：**开启 cross-check 时，本轮全部错误都被检出；关闭后一个都没被检出。**
注意不要写成「提升准确率」——本轮准确率并未提升。

> **但这里有一个必须一起说的口径问题**
>
> **「全部错误都被检出」在这个项目里是恒等式，不是能力。**
>
> 本项目的 checker 与评分器调用的是**同一个** `run_validator`、同一份 `task.expected`。
> 所以「评分器判错 ⇒ checker 就会反对」是**结构保证**：
> 只要 cross-check 开着、且它用的就是那个 validator，0 漏检就成立。
>
> **它说明的是「错误不会静默通过」，不是「检测能力有多强」。**
> 真正的检测能力只有 A3 实验能给出（人为削弱校验器，`gap = 0.667`），且只在那组任务上。
>
> 另外这列的分母是**全部运行**（30 题）。换成「错误中未检出」这个与字段名相符的
> 定义，G0 是 **1.0000**（2 个错误全没检出）、G3 是 **0.0000**；
> `G2` 的 0.0333 对应的是 1/30，它成功率 0.9667 ⇒ 1 个错误 ⇒ 错误中也是 1.0000。
>
> 完整推导：`docs/results/CORRECTION-UNDETECTED-RATE.md`、`docs/results/UNDETECTED-ERROR-TWO-DENOMINATORS.md`。

## 5. 与 900 runs 主实验的比较

| 指标 | Phase 2-A（180 runs，1 seed） | 900 runs 主实验 | 判定 |
| --- | --- | --- | --- |
| LLM 调用（G3 vs Debate） | −5 | −5（显著） | 一致 |
| total_tokens（G3 vs Debate） | −1283.5 | −1243（显著） | 方向一致，量级相近 |
| messages_sent（G3 vs Debate） | +1.27 | +1（显著） | 反直觉现象复现 |
| 成功率（G3 vs Debate） | −0.0333（恰好 1 个任务） | +0.0000 | 单 seed 下差 1 题，**不用于替代多 seed 结论** |
| 消融方向（预登记判据） | full 0.9333 ≥ no_calibration 0.9333 | ， | 成立 |

### 5.1 成功率差异的正确表述

> 单 seed 验证轮中，Debate 在两个资源约束任务上取得额外正确结果，使得成功率高于 G3 约 3.3 个百分点；
> 该差异来自少量任务实例，不用于替代多 seed 主实验结论。

不要写成「G3 与 Debate 打平」，也不要写成「OH-CoBid 优于 Debate」，两者都超出本轮证据。

## 6. 失败分析（11 / 180 = 6.11%）

| 维度 | 分布 |
| --- | --- |
| 按任务 | `resource_002` x5、`resource_003` x5、`resource_004` x1 |
| 按性质 | `F4_verifiable` x10（validator 判「价值不是最优」）、`F1_schema` x1（Debate 未能解析出 JSON） |
| **执行层失败** | **`F3_execution` = 0** |

解读：

- `resource_002` / `resource_003` 在**除 Debate 外的 5 个方法里全部失败**，且都只差在最优值上一题
  （实际 13 / 最优 15；实际 8 / 最优 9），属**任务级难度**（多方法共同困难任务，差距集中在验证规则边界），
  不是方法缺陷。Debate 靠自然语言来回恰好做对了这两题，这正是它成功率 +0.0333 的唯一来源。
- **180 次真实模型调用里没有一次执行层失败**，管线与系统稳定性正常。
- 失败未做任何处理：没有删任务、没有换 seed、没有改 prompt / method，与预登记一致。

## 7. 限制说明（口径边界，材料中不得越界）

1. **传输**：本轮 `transport=loopback`（同进程环回）。**不得表述为跨设备实验**；
   跨设备能力由已验收的 tag `bridge-channel-v1.0-verified` **单独主张**。
2. **环境**：openEuler Embedded 兼容栈 + QEMU。**不是 OpenHarmony 真机**，不得宣称兼容栈验证（非真机）。
3. **统计效力**：单 seed，**不做统计推断**（无 p 值、无显著性）。
   900 runs 主实验负责科学结论，本轮负责交付可信度与管线复现。
4. **定位**：本轮是「验证实验流程、产物可追溯性、与主实验方向一致性」，
   **不是**「重新证明 OH-CoBid 优于 Debate」。

## 8. 复现方式

    python -m ohcobid.experiments --name phase2A_baseline_v1 --real \
        --frozen src/ohcobid/experiments/configs/frozen_phase2A_v1.json \
        --seeds 0 --output-dir results/phase2A_baseline_v1 \
        --trace-dir logs/phase2A_baseline_v1 --transport loopback
