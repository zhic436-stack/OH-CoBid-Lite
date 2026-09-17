# OH-CoBid-Lite

> **面向 OpenHarmony 多 Agent 自主协商系统的验证驱动异议生命周期机制（VDR）**
> 一句话：**让系统不再把「没有人反对」当成「已经解决」。**
>
> `Python 3.11` · `Apache-2.0` · 离线可复现 · 全部测试不触网

## 问题

多 Agent 系统可以产出一致的答案，但**一致不等于正确**。真实模型实验中我们观察到：三个 Agent 讨论完，
系统判定达成一致并**锁定**，而答案是错的。更关键的是——**错误可以被 100% 检出，却仍然可能 0% 被修正**。

本项目关注的不是「如何让 Agent 说得更多」，而是：

> **当系统已经出现有效反对时，如何避免未经解决的结论被直接锁定。**

## 我们发现（Key Results）

1. **检出 ≠ 修正。** 形式级校验下 `validator_pass` 可以到 **1.00**，而 `ground_truth_correct` 只有 **0.33**——
   三个案例全部通过校验，只有一个真的对了。**「验证通过」本身不构成闭环。**
2. **换修正者无效。** 把「由谁修正」设为唯一变量，两个 Agent 给出**逐字相同**的结果（1.00 / 0.33 / 0.67）。
3. **加强验证器只买到「诚实」，不买到「正确」。** 在真值不可推导的任务上，它把错误的 Lock 变成
   `lock_disputed`（阻断），但正确率没有上升；在真值可推导的任务上**零触发、零收益**。
4. **任务信息完备性决定「能不能改对」，验证器强度决定「能不能发现没改对」——两者串联。**
   这是四轮单变量消融（C → A → A2 → A3）逐个排除变量后的结论。

> ⚠️ 以上是**带条件限定的实验观察**，不是无条件断言；适用边界见「边界与限制」。

## VDR：一条异议的生命周期

VDR 不按多数决定，而按**反对是否有证据、是否被解决**决定是否允许锁定。

```
OPEN ──► VERIFYING ──► VALIDATED ──┬──► RESOLVED  （已解决，可锁定）
                                   └──► ARCHIVED  （已归档，不再阻断）
                       └─ REJECTED ────► ARCHIVED
DISPUTED（不可验证）─────────────────► 只记录，不阻断
```

- `blocking = VALIDATED and severity × reliability × domain_match ≥ 0.6`；`lock_allowed = not any(blocking)`
- 存在阻断项时系统给出 **`lock_disputed`**，而不是「已锁定」
- 有界性：`MAX_ROUNDS=2`、`RESOLUTION_BUDGET=1`、异议按内容哈希去重、已归档不可重开
- 成本：异议由规则校验器产生，**不额外增加模型调用**（实测 `mean_llm_calls` 1.03× 基线）

## 与经典协商机制的关系

CoBid 在形式上借鉴了基于 Bid 的任务分配思想，与 Contract Net Protocol 等经典多 Agent 协商机制存在关联。
但本项目关注的问题不同：**CoBid 关注任务分配之后的协商可靠性**，而 VDR 进一步管理协商过程中产生的有效异议，
避免系统把「未被反对」误认为「已解决」。

## 与 OpenHarmony 的关系（口径写死）

| 项 | 事实 |
|---|---|
| 运行环境 | **openEuler Embedded 22.03-LTS-SP4 + DSoftBus 3.1 兼容栈 + QEMU + LD_PRELOAD shim** |
| **不是** | **不是 OpenHarmony 真机**；不得宣称「已在 OH 兼容栈验证（非真机）」 |
| 跨设备能力 | 由冻结的桥**单独主张**（六项预登记判据全 PASS）；`transport=loopback` 的结果不得说成跨设备 |
| 华为 MatePad 11 | 定位为**用户侧交互入口**（HarmonyOS 商用平板，非 OpenHarmony 设备），不作核心运行节点 |

## 系统结构

```
 agent_A      agent_B      agent_C
    └────────────┼────────────┘
                 ▼   Transport：loopback / DSoftBus（可插拔）
  ┌────────────────────────────────────────────┐
  │ CoBid 协商协议                              │
  │ Bid → Calibration → Allocation → Cross-check│
  └──────────────────────┬─────────────────────┘
                         ▼   VDR 异议生命周期
           Lock 允许  ／  lock_disputed 阻断
```

## 实际运行画面

| 只读控制台（数据来自 `results/phase2A_baseline_v1/`） | 一次协商的六步 |
|---|---|
| ![系统总览](docs/assets/demo_01_overview.png) | ![协商过程](docs/assets/demo_02_negotiation.png) |

| VDR 异议生命周期（`OPEN → VERIFYING → VALIDATED → RESOLVED → ARCHIVED`） | G3 与 VDR 的逐场景对比 |
|---|---|
| ![VDR 生命周期](docs/assets/demo_03_vdr_lifecycle.png) | ![G3 vs VDR](docs/assets/demo_04_lock_disputed.png) |

> 四张图都由仓库内已有命令真实产出（`python tools/demo_vdr.py` 与只读控制台，均离线、不调用 LLM），
> 复现方式见 [`docs/assets/README.md`](docs/assets/README.md)。

## Quick Start

> PowerShell 下先执行 `$env:PYTHONPATH = "src"`，再去掉下面命令开头的 `PYTHONPATH=src`。
> 完整操作手册见 [`docs/使用手册.md`](docs/使用手册.md)。

```bash
# 0. 零凭据、秒级：看一次协商怎么跑完
python tools/demo_g3.py

# 1. 全量离线测试（不触网、不依赖任何外部服务）
python -m pytest

# 2. 生成任务数据集（6 类 × 5 = 30 个任务）
PYTHONPATH=src python -m ohcobid.tasks

# 3. 跑一遍对照实验（离线 mock，不需要 API key）
PYTHONPATH=src python -m ohcobid.experiments --seeds 0 --name e2e

# 4. 真实模型 + 多 seed（需要 OHCOBID_LLM_API_KEY，见 .env.example）
PYTHONPATH=src python -m ohcobid.experiments --real --seeds 0,1,2 --name real_run
```

中断恢复：`python -m ohcobid.experiments.recover logs/<name>.jsonl`。

## 实验结果（真实 LLM，非 mock）

**配置**：30 tasks × 5 seeds × 6 方法 = **900 runs**；`deepseek-chat`；`temperature=0.0`；
两阶段校准（热身 → 冻结配置）；执行顺序**交错**以摊平外部扰动。

| 方法 | 成功率 | undetected_err | 消息数 | LLM 调用 | tokens |
|---|---|---|---|---|---|
| G0_single | 0.933 | 0.067 | 0.00 | 1 | 129.1 |
| G1_independent | 0.927 | 0.073 | 0.00 | 3 | 522.5 |
| G2_debate（1 轮） | 1.000 | 0.000 | 3.00 | 6 | 1413.4 |
| **G3_full** | **1.000** | **0.000** | 4.00 | **1** | **170.0** |

- **质量追平、成本约 1/8**：G3 1.000 vs G2 1.000，tokens 170.0 vs 1413.4；
- **前提必须一起说**：G3 的 Bid 由程序按 capability 生成、**Bid 阶段不调用 LLM**。若 Bid 也走模型
  （`--llm-bid`），G3 变成 4 calls / 744.6 tokens，**成本优势消失甚至反超**；
- **H2 不成立**：方案对齐的 1 轮配置下 G3 消息数**显著更多**（4.00 vs 3.00）——结构性结果，不调参去「修」它。

## 仓库地图

| 路径 | 作用 |
|---|---|
| `src/ohcobid/` | 主体：`transport/` `agents/` `protocol/` `tasks/` `llm/` `baselines/` `evaluation/` `experiments/` |
| `docs/` | 文档索引见 [`docs/README.md`](docs/README.md) |
| `results/` | 实验结果与索引，见 [`results/README.md`](results/README.md) |
| `adapters/ohos/` | OpenHarmony 侧适配层：DSoftBus 桥 + QEMU 验收证据（含失败运行的登记） |
| `tools/` | 演示与产物工具（`demo_g3.py` / `statistics_report.py` / 提交自检） |
| `deliverables/` | 参赛材料：作品简介 / 项目文档 / 视频脚本（答辩草稿不入库） |
| `tests/` · `datasets/` | 离线测试 · 任务数据集 |

## 边界与限制（诚实声明）

1. **VDR 管理不确定性，不创造缺失信息。** 当两个 Agent 都错、又没有可机检的期望值时，它无法凭空产生正确答案——
   它能做的是**阻止错误被直接确认**。
2. **适用范围**：需要存在**可机检的期望值**（单元测试 / 类型检查 / 编译器 / 形式规约 / 参考答案）。
   扩展到开放世界知识任务需另建可信验证来源，属当前边界之外。
3. **样本量**：N = 30 在检出小效应时功效不足，故**只报告显著项**，不把「不显著」解释成「没有差异」。
4. **方法学**：本装置 LLM 采样**非确定**，单 run 的对照只能算观察、不能算因果；我们只对
   「两臂输出逐字相同、仅判定不同」的那一格下因果结论。
5. **同质性**：主实验的三个 Agent 使用同一模型；异质性对照另行完成。

## 文档索引

| 想了解 | 去哪里 |
|---|---|
| 文档总导航 | [`docs/README.md`](docs/README.md) |
| 系统架构与模块边界 | [`docs/architecture.md`](docs/architecture.md) |
| 协商协议与 cross-check 规则 | [`docs/protocol.md`](docs/protocol.md) |
| 实验规范（方法臂 / 指标 / 判据） | [`docs/experiment_spec.md`](docs/experiment_spec.md) |
| 当前阶段与证据等级 | [`docs/execution_status.md`](docs/execution_status.md) |
| 完整操作手册 | [`docs/使用手册.md`](docs/使用手册.md) |

## 许可证

Apache License 2.0，全文见 [`LICENSE`](LICENSE)；与 `pyproject.toml` 的 `license = { text = "Apache-2.0" }` 一致。
