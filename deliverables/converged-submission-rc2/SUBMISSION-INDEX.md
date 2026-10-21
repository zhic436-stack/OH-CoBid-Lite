# SUBMISSION-INDEX — CoBid 提交面单源（rc2）

> 本文件是提交面**唯一口径来源**。任何材料与本文件冲突时，以本文件为准；本文件自身的事实来源见
> 「证据指针」。

## 1. 作品

- 中文名：**面向 OpenHarmony 的多 Agent 自主协商系统**
- 英文/代号：**CoBid**
- 一句话：让认知不同的 AI 保持独立判断，同时仍然能够形成**可执行**的共同决策。
- 设计原则：**共享事实，不共享脑子**；**程序控制秩序，模型提供认知**。
- 差异点：不要求达成共识，只要求**每一条有效反对都被解决**（保护少数但有证据的一方）。

## 2. 与 OpenHarmony 的关系（三层，必须分开陈述）

| 层 | 内容 | 状态 |
|---|---|---|
| Layer 1 | 平台无关的协商/执行**内核**（盲批判、异构家族约束、证据门控、Plan Lock→Review Gate 权限分离、确定性状态机/租约/资源锁/崩溃恢复） | **已实现并测试**；另有真实 provider 下的完整生命周期证据（见 §3） |
| Layer 2+ | **QEMU 兼容栈上的 L4 G3 双端跑通**（mock 决策）| **正式 L4 G3 已执行并 verified**（`results/l4-dsoftbus-formal-20261006.json`，`criteria_passed=True`）|
| Layer 2 | 面向 OpenHarmony 的**兼容适配资产**（DSoftBus 库 / shim / bridge / AARCH64 工件 / QEMU 评估栈） | **资产已存在**；QEMU 环境 L1/L2 ✅、L3 双端信任+发现+定向链 ✅、L4 最小 G3（**mock 决策**）✅ |
| Layer 3 | **native OpenHarmony 端到端执行** | **未验证**（正式 L4 G3 已于 2026-10-06 执行并 verified，但那是 QEMU 兼容栈；native 端到端仍未证明）。**纪律：任何场合都不得把未验证表述为已完成。**|

设备侧：
**不是** native OpenHarmony 执行节点；QEMU/openEuler Embedded 是 DSoftBus 兼容评估环境，
**不能**作为"已在 OpenHarmony 硬件上验证"的依据。

## 3. 已验证 vs 未验证（对外只用这两栏）

**已验证（有 raw evidence 可查）**
- 内核自动化测试与离线回归（见 `demo/` 自检与仓库测试）。
- 真实 provider 上观察到**一次完整自主生命周期**：协商控制门完成 → 真实规划形成任务并通过准入 →
  **全部必需任务 DONE** → `canonical PROJECT SUCCESS` → 冻结闭包审计 **R1–R11 = 24/24 PASS**
  （含「四参数正调用 exit 0 并产出**本次调用**的 canonical 产物」）。
  运行身份：`PHASE4B-R191-REAL-PROJECT-001`；模型绑定：`deepseek-chat → deepseek-v4.1-flash`。
- OpenHarmony 方向：QEMU L3（hichain 信任、CoAP 发现、17 字节双向定向载荷）与 L4 最小 G3
  （`transport=dsoftbus`，18 runs，76 次跨设备发送/接收，0 拒绝、0 非法帧；**决策为 mock**）。

- native OpenHarmony 端到端执行；native L4 双端跑通（正式运行未启动）。
- token 效率的 A/B 数字 ， **不提供任何百分比**。

## 4. 材料清单（本包内）

| 路径 | 作用 |
|---|---|
| `SUBMISSION-INDEX.md` | 本单源索引 |
| `docs/RC2-ENGINE-EVIDENCE-ADDENDUM.md` | r191 引擎成果并入 + 被取代的过时表述声明 |
| `docs/RC3-HAP-BUILD-EVIDENCE.md` | **HAP 构建产物证据（文件级：字节码/资源索引/清单字段）** |
| `docs/RC3-MECHANISM-ABLATION.md` | **机制归因：2×2 消融完成，交叉检查是有效机制** |
| `docs/RC3-PPT-SKELETON.md` | **答辩 PPT 章节骨架（12 页，含每页不能用的话）** |
| `docs/RC3-EVIDENCE-DISCIPLINE.md` | **答辩版证据纪律：数字出处 / 两套数据角色 / 三个不能说 / 鸿蒙边界** |
| `docs/RC2-EXPERIMENT-CLAIMS.md` | **OH 线实验主张并入**（900 次主实验配置 + 主结果表 + 冷启动死锁修复，逐字来源）|
| `docs/PROJECT-DESCRIPTION-V1.md` / `docs/README-COMPETITION-V1.md` | 作品描述 / 仓库首页文案 |
| `docs/PROJECT-STATUS-V1.md` / `PHASE2C-FINAL-REPORT.md` | 状态与阶段报告（**受 §5 追加件更新**） |
| `submission/SUBMISSION-COPY-FINAL-CANDIDATE.md` | 各字数档提交文案 |
| `submission/DEFENSE-CHEATSHEET.md` / `docs/DEFENSE-SCRIPT-V1.md` / `docs/JUDGE-QA-V1.md` | 答辩口径 / 脚本 / 追问库 |
| `presentation/CoBid-Competition-Presentation-V1.pptx|html|md` + `presentation/rendered/` | 演示文稿与逐页渲染 |
| `demo/`（`run_demo.py`、`RUN-COMMANDS.md`、自检 JSON、rehearsal 记录） | 三模式离线演示 |
| `evidence-cards/` | 证据卡（主张 ↔ 证据 ↔ 不证明什么） |
| `visuals/` | 四张图（架构 / 三层鸿蒙 / 执行流水线 / VDC 状态流） |
| `internal-validation/` | 口径与材料自检记录 |
| `MANIFEST.json` / `RC2-ACCEPTANCE.md` / `RC2-FROZEN.json` | 包清单与门记录 |

## 5. 状态与冻结

- `package-rc1` 于 **2026-09-29 22:59:14 冻结**（`RC1-FROZEN.json`），其内容在本增量包中**逐字节保留**。
- 本包 `package-rc2` 为**增量**：新增本索引与 `docs/RC2-ENGINE-EVIDENCE-ADDENDUM.md`，并重算 `MANIFEST.json`；
  状态 **DRAFT — 待人工授权**（授权事项见 `RC2-ACCEPTANCE.md`）。
- 已知挂账（继承自 rc1）：PDF 导出需外部 renderer；PPT 像素级视觉 QA 需人工。

## 6. 证据指针（含 SHA256 前 16 位）

| 证据 | 路径 | sha256[:16] |
|---|---|---|
| r191 运行结果 | `D:\CoBid-ProjectRuns\phase4b-r191\PHASE4B-R191-REAL-PROJECT-001\pipeline-result.json` | `0038c5e6446ba7e6` |
| r191 项目产物 | `D:\CoBid-ProjectRuns\phase4b-r191\PHASE4B-R191-REAL-PROJECT-001\artifacts\project-result.json` | `422c8d82f6760f3a` |
| 闭包审计 24/24 日志 | `D:\CoBid-ProjectRuns\logs\_closure_r191_matched-window_1006-0542.log` | `d45688a01c980115` |
| Phase 4B provenance | `D:\CoBid-Desk\results\phase4b-planner-dispatch-feedback-migration.json` | `a29cef4b6fbbde13` |
| 引擎（plan planner/decomposer 契约） | `D:\CoBid-Desk\planner_dispatch.py` | `e45facfe4a2efc59` |
| OH 执行状态板 | `D:\OH-CoBid-Lite\docs\execution_status.md` | `1c21f79058a5f39c` |
| OH L4 verdict（mock） | `D:\OH-CoBid-Lite\adapters\ohos\evidence\qemu-runs\20260921-223749-l4\l4-verdict.json` | `cbc3354fbc1a09af` |
| OH L4 mock 结果 | `D:\OH-CoBid-Lite\results\l4-dsoftbus-mock-20260921-223749.json` | `a2e65b26cf062c1f` |

## 7. 决策记录

- **提交树 = `D:\CoBid-Desk\competition-delivery\package-rc2`**（rc1 的增量后继；rc1 保持冻结）。
- `D:\OH-CoBid-Lite` 是**已冻结的历史仓库 + 适配层证据源**：只按它自己的状态文档收尾
  （提交 QEMU/L4 证据 + 干净 clone 复现），正式 README 不改。

## rev9 追加：鸿蒙设备运行证据（鸿蒙设备）

- `DEVICE-RUN-EVIDENCE.md` ， 鸿蒙设备（HarmonyOS 7.0.0 鸿蒙镜像）上的**真编 / 装机 / 前台运行 / 离线演示渲染 / 服务端访问记录**；
- `evidence/harmonyos-offline-demo.png` ， 设备上离线演示的真实对比条截图；
- `evidence/harmonyos-app-home.png` ， App 图标出现在鸿蒙桌面；

## rev10 追加：证据字段解释 / 单 Agent 对照 / 端到端 trace（应评委三点追问）

| 文档 | 作用 |
|---|---|
| `docs/EVIDENCE-FIELD-EXPLAINERS.md` | 逐字解释 r191 的三个可疑字段：`vdc_real_provider_calls=null`（字段不存在，非 0、非调用证明）、`source_untouched=false`（**附 `project-diff.patch` 全文**：本次只新增 3 个交付物 + 缓存/字节码，无既有源码被改）、以及终态字段区分；并给出建议替换的措辞 |
| `docs/SINGLE-AGENT-VS-MULTI-AGENT.md` | 回答"单 Agent + 同一校验器是否等效"：成功率四臂相同（0.8667），差异在**未被发现的错误率 0.1333 → 0.0000**，且**归因收敛到交叉检查**；同时列出**不能说**与**未测**（异议生命周期、多 seed 显著性） |
| `docs/END-TO-END-TRACE.md` | 把引擎生命周期 / 兼容栈跨节点 / 鸿蒙端交互三条链串成一条可追踪记录，**逐步标注执行位置**；并把 `MAX_ROUNDS` 等预算与"最终一致/无冲突/安全执行"形式化主张**分开**（单列假设与证明范围） |
## rev10 追加 ②：答辩主张（收敛版）唯一入口

| 文档 | 作用 |
|---|---|
| `docs/DEFENSE-CLAIMS.md` | **答辩口径唯一入口**：主张「已实现可审计的协作与异议处理机制 + 完成兼容栈通信验证」+ 两条子主张的逐条支撑；随主张必须同时出现的**5 条边界**；以及**逐项补齐后再加入**的更强主张清单（native OH 端到端、真机侧 Agent 执行、安全/一致性形式化、多 Agent 提升效果、异议生命周期量化）与各自补齐条件；末尾附一句话答辩稿 |

## rev11 追加：媒体文件（提交包内）

| 文件 | 内容 |
|---|---|
| `media/ohcobid-demo-60s.mp4` | **56 秒演示短片**（h264 / 1280×720）。七镜头：四数字封面 → 鸿蒙端真机截图 → 跨节点 808 字节 → 引擎 24/24 → 成本 1/8 → 机制归因 0.0000 vs 0.1333 → 尾卡。脚本 `tools/make_demo_video.py` 可重跑改数字 |
| `media/OH-CoBid-Lite-deck.pptx` | **12 页 16:9 答辩 PPT**。每页一个硬数字 + 一条证据路径；脚本 `tools/make_deck.py` 可重跑 |
| `media/device-offline-demo.png` | 鸿蒙端运行界面（离线演示，随包真实快照 + 六行真实对比条） |
## 作者与联系方式

**稚辰.** · 上海 · 本科在读 · `1024111787@qq.com`（大一）

方向：AI 前沿与 Agent 系统 · 多 Agent 协作机制与评测 · Agent 工程化（状态机 / 权限分离 / 可审计留痕） · OpenHarmony 端侧 Agent · **昇腾生态：金融研究 Agent**

- 邮箱（主）：`1024111787@qq.com`
- 邮箱（备）：**zhic436@gmail.com**

欢迎交流、合作或指正。
