# 端到端贯通 trace：一次运行里每一步跑在哪里

> 目的：把目前**分散在各处的证据**（引擎 SUCCESS / 兼容栈传输 / App 编译）串成**一条可追踪记录**，并明确**每一步的执行位置**。
> 所有条目都指向仓库内或运行目录内的**可复核文件**；**未能证实的部分一律标注"未证"**。

---

## 1. 两条真实流程（不要混为一谈）

| 流程 | 起点 | 传输 | Agent 决策位置 | 设备侧 |
| --- | --- | --- | --- | --- |
| **A. 引擎自主生命周期（r191）** | 一条人类 objective | 进程内（宿主机） | **宿主机** | 无 |
| **B. 兼容栈跨节点（L4 正式 run）** | 同题集实验 | **DSoftBus**（QEMU 桥 + openEuler Embedded 兼容栈） | **宿主机**（Python Agent） | 兼容栈节点收发包 |
| **C. 鸿蒙端交互终端（App）** | 用户点按 | HTTP 到宿主机控制台 | **宿主机** | HarmonyOS 鸿蒙设备/鸿蒙 |

> **口径（与仓库内既有表述一致）**：`results/l4-dsoftbus-formal-20261006.json → transport_run.scope` 原文为
> 「**OpenHarmony 兼容栈（openEuler Embedded + DSoftBus）经 QEMU 桥；Python Agent 决策仍在宿主机，不是 OpenHarmony 真机侧 Agent 执行**」。
> 任何"Agent 运行在鸿蒙设备上"的表述都**不成立**。

---

## 2. 流程 A：r191 ， 用户发起 → Agent 决策 → 约束检查 → 执行/拒绝

运行身份：`PHASE4B-R191-REAL-PROJECT-001`，`run_dir = D:\CoBid-ProjectRuns\phase4b-r191\PHASE4B-R191-REAL-PROJECT-001`

| # | 步骤 | 跑在哪里 | 可复核证据 |
| --- | --- | --- | --- |
| A1 | **用户发起**：一条 objective（为 Project Runner 实现正式 CLI；`AUTO_APPLY_TO_SOURCE=false`） | 宿主机（CLI 调用） | `engine/EVIDENCE-RUNS/r191/pipeline-result.json → objective` |
| A2 | **Planner 真实生成 + dispatch admission** | 宿主机 | 同上（`planner_received_vdc_output=true`）+ `engine/planner_dispatch.py` |
| A3 | **VDC 控制门**（候选竞争 → lock） | 宿主机 | `vdc_run_dir`、`vdc_result_digest=1290b656…`、`vdc_lock_state=LOCK_RESOLVED`、`vdc_execution_allowed=true` |
| A4 | **门控判定**：`execution_allowed != true` ⇒ ProjectRunner 不被调用（fail-closed） | 宿主机 | `engine/project_pipeline.py`（该分支写 `fail_closed=true`） |
| A5 | **Worker 执行**（在隔离 workspace 内产生交付物） | 宿主机；写入 `run_dir\workspace` | `artifacts/project-result.json`（535,567 B）、`artifacts/project-diff.json`（526,281 B）、`artifacts/project-diff.patch`（724 B） |
| A6 | **约束检查 / 契约** | 宿主机 | 闭包日志：`canonical pytest -q → 709 passed in 76.46s`、`strict dispute-verifier audit → 14 passed, 695 deselected` |
| A7 | **ReviewGate 真实裁决** | 宿主机 | `ALL required tasks DONE {T1..T4}`、`ReviewGate 真实裁决 {'T1':'DONE',...}`、`reviewer 调用有界（≤4/task）= [1,1,1,1]` |
| A8 | **终态：canonical PROJECT SUCCESS（单一 terminal 提交，恰一次）** | 宿主机 | `[PASS] canonical PROJECT SUCCESS`、`[PASS] 单一 terminal 提交（恰一次）['0026-run_terminal_committed.json']`、`pipeline-result.json` 终态 `SUCCESS` |
| A9 | **只读闭包审计 R1–R11** | 宿主机（只读） | `engine/EVIDENCE-RUNS/r191/closure-24of24.log` → **24/24 PASS** |

**"执行或拒绝"两种终局的证据**：正常路径 ⇒ A8 的 `PROJECT SUCCESS`；拒绝路径 ⇒ A4 的 `fail_closed=true`（本次未触发，作为**门控设计**而非本次结果）。

---

## 3. 流程 B：兼容栈跨节点通信（真正"跨节点"的那条）

来源：`results/l4-dsoftbus-formal-20261006.json`（`criteria_passed: true`）

| # | 项 | 值 | 说明 |
| --- | --- | --- | --- |
| B1 | transport | `dsoftbus` | 与登记一致（`criteria_results` 全部 `ok`） |
| B2 | bridge | tag `bridge-channel-v1.0-verified` · build `cb285c3` | 冻结的桥 |
| B3 | 规模 | 3 题 × 6 方法 = **18 runs**，seed 0 | `task_count=3`、`runs=18` |
| B4 | **跨节点消息（真实发送）** | `G3_ohcobid_full`：**4 条 / 808 字节**；`G2_debate`：3 条 / 503 字节；`G1`=0；`G0`=0 | `mean_messages_sent` / `mean_bytes_sent` |
| B5 | 丢包 | `mean_broadcast_drops = 0` | 同上 |
| B6 | 异议 | `objection_rate`：`full=0.0`、`no_calibration=0.6667` | 同上 |
| B7 | **执行位置** | Python Agent 决策在**宿主机**；兼容栈节点只承担传输 | `transport_run.scope`（原文见 §1） |

> **诚实标注**：本文件的 `reproducibility.git_dirty = true`（工作区非干净）与 `task_count=3`（题量小）都应随数字一起引用。

---

## 4. 流程 C：鸿蒙端交互终端

| # | 步骤 | 跑在哪里 | 证据 |
| --- | --- | --- | --- |
| C1 | App 真编 | 宿主机（DevEco hvigor） | `hvigor BUILD SUCCESSFUL`（全量 36 s 29 ms / 增量 1 s 306 ms） |
| C2 | 装机 | 鸿蒙设备（OpenHarmony 7.0.0.105 镜像） | `hdc install -r … → msg:install bundle successfully.` |
| C3 | 启动/前台 | 同上 | `aa dump -l → com.ohcobid.lite.terminal:entry:EntryAbility · state #FOREGROUND` |
| C4 | 界面渲染（离线演示） | 同上 | `deliverables/converged-submission-rc2/evidence/harmonyos-offline-demo.png` |
| C5 | **用户点按 → 请求到达主机控制台** | 设备 → QEMU NAT（`10.0.2.2`）→ 宿主机 | 控制台 stdout：`[access] 127.0.0.1 /api/overview`、`/api/access-log` |
| C6 | 服务端留证 | 宿主机 `logs/` | `deliverables/…/evidence/run-logs/run-once-audit.jsonl` |

> 口径：C 链证明**终端可交互 + 服务端收到并记录**；**不**证明"Agent 在设备上运行"（界面本身亦如此标注）。

---

## 5. 形式化主张：必须单列假设与证明范围

### 5.1 预算类字段**只**界定了轮数/次数，**不蕴含**任何一致性或安全性结论

| --- | --- | --- | --- |
| `MAX_ROUNDS=2`（及 `budget=3` repair / `budget=4` replan） | **允许**的重试/重规划**轮数上限** | 过程**有界**、且**有留痕**（`0 repair_attempt steps（budget=3）`、`replan attempts=1（budget=4）`） | ~~最终一致~~、~~无冲突~~、~~安全执行~~ |
| `reviewer ≤ 4/task`（实测 `[1,1,1,1]`） | 审查调用**次数上限** | 审查**有界** | 审查**结果正确** |
| `单一 terminal 提交（恰一次）` | 终态**只提交一次** | 终态**唯一** | 中间过程**无分歧** |

### 5.2 若要主张"最终一致 / 无冲突 / 安全执行"，需要**另行给出**：
1. **术语定义**（"一致"指什么状态谓词？"冲突"指何种事件？"安全"指哪条不变量？）；
2. **前提假设**（模型行为假设、消息通道假设、失败模型：崩溃/丢包/重复投递）；
3. **证明范围**（在什么条件下成立、反例条件是什么）；
4. **机械可检验的形式**（不变量断言 + 可复跑的检查脚本），而不是引用预算数字。

> 现有材料**尚未**提供 5.2 的任一项 ⇒ **不建议**在答辩中使用"最终一致/无冲突/安全执行"的表述。

---

## 6. 复核命令

```powershell
cd D:\OH-CoBid-Lite
# A 链：终态 + 24/24
Get-Content engine\EVIDENCE-RUNS\r191\pipeline-result.json | Select-String 'vdc_|source_|auto_apply|SUCCESS'
Get-Content engine\EVIDENCE-RUNS\r191\closure-24of24.log
# B 链：跨节点计数与执行位置
Get-Content results\l4-dsoftbus-formal-20261006.json -Raw | ConvertFrom-Json | Select-Object -ExpandProperty transport_run
# C 链：设备侧
Get-Content deliverables\converged-submission-rc2\DEVICE-RUN-EVIDENCE.md
```
