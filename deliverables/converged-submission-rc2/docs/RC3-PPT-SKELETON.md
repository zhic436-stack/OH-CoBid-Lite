# 答辩 PPT 章节骨架（与仓库口径一致）

每页给：**标题 · 要点 · 用哪张图/哪个文件 · 不能说的地方**。数字一律带出处（见 `RC3-EVIDENCE-DISCIPLINE.md`）。

## P1 封面
- 一句话：**让 AI 保持独立判断，仍然给出可执行的共同决策。**
- 角标：`闭包审计 24/24` · `900 次真实模型运行` · `L3 + L4（QEMU 兼容栈）verified`

## P2 问题：多 Agent 的失败不是聊得少，是"聊成了一个人"
- 三句：共享完整推理 ⇒ 答案同质化 ⇒ 交叉检查失效；辩论没有终止条件；"模型说完成 ≠ 完成"。
- 图：无（纯文字，留白）。

## P3 我们的判据：不要求共识，只要求每条有效反对被解决
- 异议必须带证据才生效；有未解决 `VALIDATED` ⇒ 只能 `lock_disputed`。
- 文件：`engine/vdc_lite.py`；图：`visuals/vdc-state-flow.svg`。
- **不能说**：不能声称"多 Agent 协商提升了成功率"（见 P6 口径）。

## P4 异议的生命周期（VDR）
- `OPEN → VERIFYING → VALIDATED → RESOLVED / ARCHIVED`；有界：`MAX_ROUNDS=2`、`RESOLUTION_BUDGET=1`、哈希去重、归档不可重开。
- 图：`visuals/vdc-state-flow.svg`。

## P5 系统架构（14 模块 / 56 功能点）
- 图：`docs/assets/architecture.png`（PNG，任何设备都能开）；左翼协商内核 7 模块、右翼鸿蒙与交付 7 模块。
- 一句话：**每一步都有产物，每一步都能被复核。**

## P6 实测：成本与正确性（**只说能证的部分**）
- ✅ 可复算：`G0 1 次 / 127.0`、`G1 3 次 / 536.27`、`G2 6 次 / 1410.13`（`results/phase2A_baseline_v1/summary.json`，命令 `python tools/ablation_2x2.py --analyze-existing`）。
- ✅ 主结果表（900 次、5 seed）：G3 与一轮 Debate 同为 1.000 成功率，平均 tokens **170.0 对 1413.4** ⇒ 调用 **1 次对 6 次**、tokens 约 **1/8**（出处：`deliverables/作品简介.md`，per-task 不在仓库）。
- ✅ **异议条数与归因（2026-10-07 实测）**：`G3_full` 提 **4 条异议**、检出 **2 个错误**；`G0`/`G1`/关交叉检查的 `G3` 均为 **0 条 0 检出**。
  且 `G3_full` 与 `G0` 的**输入 tokens 完全相同（102.3）**，+8.2 全在输出侧（6.7→14.9）⇒ 成本优势不靠改提示。
- ⚠️ **不能说**：2×2 交互已验证；异构家族在实验中生效；成功率可从仓库复算。
- 图：`visuals/fig2_round_curve.svg` 或自制对比条。

## P7 引擎线：一次完整自主生命周期
- 任务全 DONE → `PROJECT SUCCESS` → 只读闭包审计 **R1–R11 = 24/24**（`engine/EVIDENCE-RUNS/r191/closure-24of24.log`）。
- 图：`docs/assets/architecture.svg` 或闭包日志截图（日志是证据，不是 PPT 美化图）。

## P8 鸿蒙侧：原生终端 + 可复跑的检查
- 工程 **74/74**（`python ohos-app/verify-structure.py`）· 契约 **15/15**（`contract-test.py`）· 逻辑 **10/10**（`node ohos-app/logic-test.mjs`）。
- App 能力：连接 · 刷新 · **访问留证** · **离线演示** · **发起协商**（受控端点，默认关闭、零注入面、写服务端审计）。
- 图：App 截图（装上平板后现场截）+ `docs/HARMONYOS-EVIDENCE.md`。

## P9 鸿蒙边界（主动说清，反而加分）
- 本项目使用 HarmonyOS 终端作为**用户侧交互入口**，展示分布式 Agent 协商过程；核心协商实验与通信验证运行于 OpenHarmony 兼容环境（openEuler Embedded + DSoftBus 兼容栈 + QEMU）中。
- **未在 OpenHarmony 真机部署**；L4 的 agent 决策为 mock；缓存命中率 `unknown`；不给 token 百分比；UA **不能**证明 Agent 在该设备上运行。

## P10 工程纪律（我们敢写不能说什么）
- 三份审计：`docs/NUMBER-PROVENANCE.md`（数字出处）· `docs/DATA-COVERAGE-AUDIT.md`（数据覆盖）· `docs/CLAIM-EVIDENCE-MATRIX.md`（断言-证据矩阵）。
- 一句话：**说出来的每一句，都能在仓库里点到出处；点不到的，我们标成"设计意图"。**

## P11 现场演示（5 步）
- 见 `docs/DEVICE-DEMO-SCRIPT.md`：主机起控制台 → 平板 App 连接 → 看异议 → **平板发起协商** → 断网离线演示 → 留证。

## P12 收尾
- 待办与边界：2×2 补跑（210–420 次，命令与判据已就位）· 真机部署未做 · PPT 像素级 QA 人工。
