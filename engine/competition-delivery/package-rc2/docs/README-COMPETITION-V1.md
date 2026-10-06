# CoBid — 面向 OpenHarmony 的异构多 Agent 自主协商与任务执行系统

> **一句话**：CoBid 让认知不同的 AI Agent 在**保持独立判断**的前提下协作完成复杂任务——
> 冲突不靠投票、不靠互相说服，而靠**结构化异议 + 证据门控 + 确定性程序裁决**；
> 同时以「每 token 的有效认知」为目标组织协作，并把平台执行权交给程序而非模型。

- 中文名：面向OpenHarmony的多Agent自主协商系统
- 英文工作名：CoBid

---

## 为什么做

多 Agent 系统的瓶颈不是"模型不够多"。把更多模型接进来，通常只会得到三种结果：
**协作成本上升、认知同质化、争论无法收敛**。更根本的问题是权威归属不清——
当多个模型各说各话时，**谁有权决定这件事能不能进入执行？**

CoBid 的出发点是把这个问题工程化：
**让模型负责认知，让程序负责秩序与权限。**

---

## 核心思想

### 共享事实，不共享脑子

如果所有 Agent 都读到彼此的完整推理过程，它们会迅速趋同——交叉检查就失去意义。
CoBid 的 critic 在同一轮内**互不可见**，并且强制**家族异构**（不同模型家族），
让"异议"来自不同的认知起点，而不是同一个脑子的回声。

### 冲突必须留下结构化证据

辩论、投票、"经理拍板"都不是可靠的真值来源。CoBid 要求：
每一轮冲突都产出**结构化异议**，由 verifier 与证据门控判定；
**未解决的阻塞异议会导致确定性锁状态 `LOCK_DISPUTED`，执行被拒绝。**

### 程序控制秩序，模型提供认知

候选提出、批判、规划由模型完成；
而**状态机、锁状态、任务准入、租约、依赖满足、终态推导、审查裁决**全部由确定性程序持有。

---

## 系统架构

```
        ┌──────────────────────── Agent Coordination Core（平台无关）────────────────────────┐
        │                                                                                   │
  Task ─┤  VDC 自主协商        Planner 规划         Workboard         Worker        Review  │
        │  ┌───────────┐      ┌───────────┐      ┌───────────┐    ┌────────┐    ┌───────┐  │
        │  │ Proposer  │      │ Decomposer│      │ 状态机     │    │ 执行    │    │ 审查   │  │
        │  │ Critics   │─────▶│ 确定性校验 │─────▶│ 租约/依赖  │───▶│ Runtime │───▶│ Gate  │──┤
        │  │ Evidence  │      │ Plan Lock │      │ ResourceLk │    │ 领任务  │    │ 唯一  │  │
        │  │ Gate      │      └───────────┘      └───────────┘    └────────┘    │ DONE  │  │
        │  │ LOCK_*    │                                                       │ 权威  │  │
        │  └───────────┘                                                       └───────┘  │
        └───────────────────────────────────────────────────────────────────────────────────┘
                                            │
                    ┌───────────────────────┴───────────────────────┐
                    │  Platform Adaptation Layer（已存在工程资产）    │
                    │  DSoftBus 库 · bridge/shim · AARCH64 工件      │
                    └───────────────────────┬───────────────────────┘
                                            │
                    ┌───────────────────────┴───────────────────────┐
                    │  Target: OpenHarmony 分布式设备场景（未验证）    │
                    └───────────────────────────────────────────────┘
```

---

## VDC 自主协商机制

VDC（Verifiable Disagreement Resolution）的核心不是"讨论出共识"，而是
**把每一条有效反对都处理掉**：

1. **Proposer** 提出候选方案。
2. **Blind Critics** 同轮互不可见地提出异议（强制异构家族）。
3. **Evidence Gate** 逐条判定异议：`evidence.kind = none` 的异议**永远不会**被判为
   VALIDATED——没有证据的主张不能靠措辞取胜。
4. **有界修复**：允许有限轮次的修复，而不是无限辩论。
5. **确定性锁状态**：
   - `LOCK_RESOLVED` → 允许进入执行
   - `LOCK_DISPUTED` → **存在未解决的阻塞异议 ⇒ 执行被拒绝**

关键点：**系统不要求所有 Agent 达成共识，只要求所有有效反对都被解决。**

---

## Autonomous Execution Pipeline（authority-separated）

```
VDC(LOCK_RESOLVED) → Plan Lock → DAG → Workboard → Resource Lock → Worker → Review Gate
```

- **Plan Lock**：规划结果经确定性校验后才成锁，不允许模型自封"计划已就绪"。
- **DAG / Workboard**：任务依赖、状态转移、租约全部由程序状态机管理。
- **Resource Lock**：任务所需资源必须显式获得，零资源需求是**一致的空操作**而非报错。
- **Worker Runtime**：**Worker 自己拥有权威的 `board.claim()`**；编排器只持有
  确定性的调度意图——这条边界是刻意设计的，避免"两个大脑都以为自己有权派活"。
- **Review Gate**：**唯一的 DONE 权威**。Worker 说"我做完了"不构成完成；
  只有审查通过才进入 DONE，否则打回或阻塞。

崩溃/恢复：`safe_boundary_resume + ambiguous_side_effect_fail_closed`；
不可变 checkpoint；`EXACTLY_ONCE_CLAIM = False`（我们不声称已做到恰好一次语义）。

---

## OpenHarmony 关系（三层，必须分开看）

**Layer 1 — Agent Coordination Core（平台无关，已实现并测试）**
VDC / Planner / Workboard / Worker / Review Gate。这一层刻意**不依赖任何特定模型或设备运行时**。

**Layer 2 — OpenHarmony-oriented Compatibility Layer（工程资产已存在）**
AARCH64 兼容工件、DSoftBus 库、shim（LD_PRELOAD 机制）、bridge/probe 相关工程资产与
兼容性探索。这些资产**存在于本机并已验证架构一致**，但**链路尚未闭合**。

**Layer 3 — Native OpenHarmony Target（未验证）**
目标是未来真正落到 OpenHarmony native 环境与设备。
**当前状态：NOT YET PROVEN。**

> 为什么要这样解耦？因为 Agent 协商架构的价值不应绑定在某一个模型或某一个设备运行时上；
> 而 OpenHarmony 的分布式设备协同（DSoftBus）是这个架构**最有意义的落地场景之一**。
> 我们把适配层与协商内核解耦，是为了让核心机制可以先被严格验证，
> 再接入平台执行层——而不是把"未验证的平台执行"混进核心机制的声明里。

---

## 已验证到哪里

| 类别 | 内容 | 说明 |
|---|---|---|
| **真实 provider 观察到** | VDC 控制门完成（`LOCK_RESOLVED`，`execution_allowed=true`） | 冻结 canary 的真实调用台账 |
| **真实 provider 观察到** | 真实 Planner 生成任务 + dispatch admission 成功 | 同一 canary |
| **真实 provider 观察到** | 真实 Worker 执行了**首层任务 T1** | **仅 T1**；T2/T3 未执行 |
| 架构与测试 | VDC / 编排 / 工作板 / 审查 / 恢复控制链 | 已实现并有自动化测试覆盖 |
| 兼容工程资产 | AARCH64 DSoftBus 库、shim、SDK sysroot、宿主 QEMU 可执行 | 资产存在；**未**证明 guest 可启动 |
| **未验证** | native OpenHarmony 端到端执行 | 无 native raw evidence |

**必须同时说清的限制**：
- `CD-003`（Worker 真实执行）历史为**仅 T1**；**现存状态**：**r191 全链**：T1–T4 全 DONE → canonical PROJECT SUCCESS → 冻结闭包 R1–R11 **24/24**（ReviewGate 真实裁决 reviewer=[1,1,1,1]）；
- **ReviewGate 的真实 provider 路径未被观察到**（Reviewer 调用 = 0）；
- **完整自主执行链尚未被证明**；
- 正式 L4 evidence run **未启动**（formal quota 0/1 未消耗），历史 raw chain 未闭合。

---

## Demo

演示按 `demo-truth-boundary` 分层标识（LIVE / RECORDED REAL / ARCHITECTURE VISUALIZATION /
SIMULATION），屏幕上任何 SIMULATION 内容都会明确标注。
演示主路径：一个任务进入系统 → Agent 产生异议 → 证据门控判定 → 计划成锁 → 任务进入执行控制。
**失败路径同样演示**：阻塞异议 + 证据不足 → `LOCK_DISPUTED` → 执行被拒绝。
（详见 `DEMO-PLAN-V1.md`）

---

## 项目结构（核心）

```
src/ohcobid/            # OpenHarmony 侧工程与实验资产
adapters/ohos/          # 平台适配层：DSoftBus / bridge / shim / QEMU 相关脚本与源码
tests/                  # 自动化测试
tools/                  # 证据检查与运行辅助脚本
```

CoBid-Desk（协作内核开发仓）主要模块：
`vdc_lite.py` / `planner_dispatch.py` / `workboard.py` / `orchestrator.py` /
`worker_runtime.py` / `review_gate.py` / `run_store.py`。

---

## 如何运行当前可运行部分

当前**可真实运行**的部分是 Agent 协作内核与其自动化测试（不需要 OpenHarmony 设备）：

```bash
python -m pytest -q          # 协作内核自动化测试
```

平台执行侧（QEMU/DSoftBus guest）**当前不可运行**：已检查的项目资产范围内
未发现可启动 kernel，且现有 sysroot 为 SDK-only（无可启动 rootfs/init）。
我们**不使用** host relay 替代正式环境来制造"看起来像跨设备通信"的结果。

---

## 当前边界（明确写清，不回避）

- native OpenHarmony 端到端执行：**未验证**
- native OpenHarmony L4 双端通信：**未验证**（无闭合 raw chain）
- ReviewGate 真实 provider 路径：**未观察到**
- 完整自主执行链：**未证明**
- token 效率：**设计目标**，无可靠 A/B 数字，因此**不给任何百分比**
- MatePad 11：定位为**演示/交互终端**，**不是** native OpenHarmony 执行节点

---

## Future Work

1. 补齐可启动 guest 环境（kernel + rootfs/init），验证 harness 启动契约；
2. 执行**保留的唯一一次**正式 L4 evidence run（compatibility-stack 域，
   `max_formal_runs = 1`，结果无论成败都保留）；
3. 在真实 provider 上打通 T2/T3 与 ReviewGate 路径；
4. 评估 native OpenHarmony 设备落地路线（独立实验，不与 compatibility-stack 混淆）。
