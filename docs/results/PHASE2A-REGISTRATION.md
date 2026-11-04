# Phase 2-A 预登记（跑前登记，跑完不改）

**登记日期**：2026-09-16
**实验名**：phase2A_baseline_v1
**冻结配置**：src/ohcobid/experiments/configs/frozen_phase2A_v1.json
**通信底座**：tag bridge-channel-v1.0-verified / commit cb285c3（已冻结，本轮不改动）
**运行代码版本**：由结果文件的 experiment_meta.git_commit 自证（10db27c 引入该机制）

## 本轮要回答什么

通信底座冻结之后，**在固定实验环境下 G3 协商算法能否稳定复现**，即实验管线的可信度，
而不是重新发表统计结论（那由 900 runs 主实验承担）。

## 预登记参数

| 项 | 值 |
| --- | --- |
| 任务数 | 30（6 类 x 5 实例，数据集 sha256 e2502ef0…933e，与主实验同一份） |
| 方法 | G0_single / G1_independent / G2_debate / G3_ohcobid_full / G3_ohcobid_no_cross_check / G3_ohcobid_no_calibration |
| seed | 0（**单 seed，不临时增加**） |
| debate_rounds | 1 |
| 模型 | deepseek-chat（真实调用，非 mock） |
| 传输 | loopback（同进程环回） |
| **期望 runs** | **30 x 6 x 1 = 180** |

## 与主实验冻结文件的关系

不替代 frozen_v1.json。后者是 900 runs（5 seeds）主实验的登记；本文件是 Phase 2-A 复现轮（1 seed / 180 runs）的**独立登记**。
两者数据集哈希、方法集、模型、debate_rounds 一致，**仅 sample 不同**，因为闸门会强制校验 seeds（frozen.py:102），
用 1 seed 去挂主实验的冻结文件会被直接拒绝，所以另立一份而不是改主实验那份。

## 运行命令

    python -m ohcobid.experiments --name phase2A_baseline_v1 --real \
        --frozen src/ohcobid/experiments/configs/frozen_phase2A_v1.json \
        --seeds 0 --output-dir results/phase2A_baseline_v1 \
        --trace-dir logs/phase2A_baseline_v1 --transport loopback

## 失败处理原则（跑前写死）

**允许**：重试、记录失败原因、把失败如实计入 error_rate。
**不允许**：删任务、换 seed、改 prompt、改 method、改数据集、改模型，任何一条都会破坏本登记。

## 产出

- results/phase2A_baseline_v1/phase2A_baseline_v1.json（顶层含 experiment_meta 与 summary）
- results/phase2A_baseline_v1/phase2A_baseline_v1_tasks/*.json（180 个逐运行记录，含 input/result/messages/metrics/build_id）
- logs/phase2A_baseline_v1.*

## 口径边界

transport=loopback。**本轮数据不得表述为跨设备实验**；跨设备能力由已验收的 bridge-channel-v1.0-verified 单独主张。
环境是 openEuler Embedded 兼容栈 + QEMU，**不是 OpenHarmony 真机**。
