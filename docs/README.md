# 文档索引

> **`docs/` 下共 156 篇（含子目录）**。你不用都读 —— 按下面顺序走，十五分钟抓住全部要点。
>
> 评审第 11 条说：「docs/ 膨胀到 118 篇，内部代号文档混在对外 docs 里，评委会迷路。」
>
> **2026-10-31 起分了四层**，顶层只剩本索引 + 研究笔记：
>
> | 子目录 | 篇数 | 放什么 |
> |---|---:|---|
> | [`guide/`](guide/README.md) | 7 | 上手：安装 / 演示 / 复现 / runbook |
> | [`review/`](review/README.md) | 18 | 评审与答辩：走查报告、问答、声明核对、证据总表 |
> | [`architecture/`](architecture/README.md) | 15 | 设计与机制：架构、创新对比、形式化、边界 |
> | [`evidence/`](evidence/README.md) | 16 | 证据报告：每个结论的出处 |
> | 顶层 | 99 | 研究笔记与过程记录（保留原文件名，便于追溯）|
>
> 这份索引**已经错过三次**：写「36 篇」时实际 120；写「120 篇」时实际 149；
> 写「149 篇」时实际 156（分层时新生成的子目录索引没算进去）。
> **索引自己过期，比没有索引更误导** —— 所以这条数字现在由
> `tools/check_number_consistency.py` 按磁盘现数校验，不靠自觉。

---

## 一、必读（5 篇，约 15 分钟）

| # | 文档 | 讲什么 |
| --- | --- | --- |
| 1 | [`../README.md`](../README.md) | 首屏：三个数字、对齐评分表、原生层证据 |
| 2 | [`PITCH-5MIN.md`](PITCH-5MIN.md) | **五分钟讲述稿**，现场可直接念，每段标了放哪张图 |
| 3 | [`NATIVE-LAYER.md`](architecture/NATIVE-LAYER.md) | 原生层做了什么、设备实测数字、**没做到的四件事及原因** |
| 4 | [`DEVICE-PERFORMANCE.md`](evidence/DEVICE-PERFORMANCE.md) | 设备侧启动 / 内存 / 吞吐 / 断连 / 长时运行实测 |
| 5 | [`IMPLEMENTATION-DIFFICULTY.md`](IMPLEMENTATION-DIFFICULTY.md) | 114,431 行怎么分布、四个真难点、四条边界实测 |

**读完这五篇，能回答「这是什么、凭什么、难在哪、哪里做不到」。**

另有给评委的两个短入口：[`README-FOR-REVIEWERS.md`](process/README-FOR-REVIEWERS.md)（按提问索引）·
[`SCENARIO-30S.md`](SCENARIO-30S.md)（30 秒复述版）。

---

## 一·五、演示与答辩：**读哪一份**（先看这张，别乱翻）

`docs/` 里演示/答辩类文档有十几份，是**分五次评审逐步加的**，
内容有重叠。**对外只需要这四份**，其余是历史底稿。

| 场合 | 读这一份 | 里面有什么 |
| --- | --- | --- |
| **五分钟评委走查** | [`FINAL-JUDGE-REVIEW.md`](process/prep/FINAL-JUDGE-REVIEW.md) | 按时间轴的自我压力测试 + 打分 + 问题清单（**含 63→75 的重算说明**） |
| **现场演示** | [`DEMO-SCRIPT.md`](guide/DEMO-SCRIPT.md) | 30 秒版 + 三分钟四幕 + 翻车降级预案 |
| **答辩问答** | [`DEFENSE-QA.md`](process/prep/DEFENSE-QA.md) | 八个高频问题，每题「结论 / 证据 / 边界」三层 |
| **声明核对** | [`FINAL-CLAIMS-CHECK.md`](review/FINAL-CLAIMS-CHECK.md) | 可声称 / 必须带限定 / **绝对不能声称** |

**已被上述四份取代的（留作历史底稿，不要拿去讲）**：

`DEFENSE-30S.md` · `DEFENSE-CLAIMS.md` · `DEFENSE-QA-15.md` · `demo_plan.md` ·
`DEMO-FLOW-5MIN.md` · `DEMO-SCRIPT-EVIDENCE.md` · `DEVICE-DEMO-SCRIPT.md` ·
`DISTRIBUTED-DEMO-PLAN.md` · `HETERO-DEFENSE-AMMO.md` · `LIVE-DEMO.md`

> **为什么不删**：它们里面有仍然有效的细节（比如 `HETERO-DEFENSE-AMMO` 的异构答辩素材）。
> **但结论以那四份为准** —— 它们是在更正之后写的。

---

## 二、按主题查

### 机制与创新

| 想知道 | 看这里 |
| --- | --- |
| 核心机制到底在做什么 | [`WHY-THIS-WORKS.md`](architecture/WHY-THIS-WORKS.md) |
| 创新点在哪一层 | [`INNOVATION-LAYER.md`](architecture/INNOVATION-LAYER.md) |
| 异议闭环怎么工作 | [`VDR-GATE-AUDIT.md`](evidence/VDR-GATE-AUDIT.md) |
| **异议闭环的形式化验证（TLA+/TLC）** | [`FORMAL-VERIFICATION.md`](architecture/FORMAL-VERIFICATION.md) —— 四条性质、1713 个状态穷尽检查 |
| **鸿蒙多设备任务集（20 题，贴近命题场景）** | [`OHOS-TASK-SET.md`](OHOS-TASK-SET.md) —— 12 题可自证、约束力实测 12/12；**注意：没跑过模型** |
| **两个独立校验器的对抗测试** | [`ADVERSARIAL-VALIDATION.md`](ADVERSARIAL-VALIDATION.md) —— 23 条受控缺陷、检出率/漏检率/误报率，抓到一个真漏检 |
| 为什么不是「多问几个模型」 | [`SINGLE-AGENT-VS-MULTI-AGENT.md`](SINGLE-AGENT-VS-MULTI-AGENT.md) |
| 异构模型实验 | [`HETEROGENEITY.md`](architecture/HETEROGENEITY.md) · [`HETEROGENEITY-RESULT.md`](architecture/HETEROGENEITY-RESULT.md) |

### 数据与实验

| 想知道 | 看这里 |
| --- | --- |
| 主实验怎么跑的 | [`MAIN-EXPERIMENT-TWO-RUNS.md`](MAIN-EXPERIMENT-TWO-RUNS.md) |
| **每个数从哪来** | [`NUMBER-PROVENANCE.md`](evidence/NUMBER-PROVENANCE.md) ← **对外引用前必读** |
| 断言与证据的对应 | [`CLAIM-EVIDENCE-MATRIX.md`](evidence/CLAIM-EVIDENCE-MATRIX.md) |
| **「未被发现」有两个口径** | [`UNDETECTED-ERROR-TWO-DENOMINATORS.md`](UNDETECTED-ERROR-TWO-DENOMINATORS.md) ← **不读会误读所有相关数字**。<br>口径警告：这个 0 是**恒等式**的结果 —— 判定与评分用的是同一个 `run_validator`，所以「被标记」与「答错」必然重合；**它不构成检测能力证据**。要检验检测能力，看独立校验器那两篇（它不读标准答案，只用任务约束重推）。 |
| 独立校验器（不读标准答案） | [`SELF-PROVING-EXPERIMENT.md`](evidence/SELF-PROVING-EXPERIMENT.md) · [`SELF-PROVING-VALIDATOR.md`](evidence/SELF-PROVING-VALIDATOR.md) |
| 成本与延迟 | [`COST-LATENCY.md`](COST-LATENCY.md) |
| **演示视频逐帧检查（3 处缺陷 + 重录建议）** | [`VIDEO-FRAME-AUDIT.md`](VIDEO-FRAME-AUDIT.md) —— 标题叠加 / 文字被切 / 落款压住数字 |
| **现场演示（评委改输入即时跑）** | [`LIVE-DEMO.md`](process/prep/LIVE-DEMO.md) —— `python tools/demo_live.py --answer '<你的答案>'`，秒级、不联网 |
| **结果口径的三层分级** | [`RESULT-SCOPES.md`](RESULT-SCOPES.md) —— 全局 / 类别切片 / 高难子集，提数字必须带层号 |
| **安全 vs 可用的量化权衡** | [`SAFETY-UTILITY.md`](SAFETY-UTILITY.md) —— 错误执行率 / 拦截率 / **误拦截率** / 覆盖率，六个方法并排 |
| 消融 | [`PER-TASK-MATRIX-AND-ABLATION.md`](PER-TASK-MATRIX-AND-ABLATION.md) |
| 一次运行里每一步跑在哪 | [`END-TO-END-TRACE.md`](END-TO-END-TRACE.md) |
| 数据覆盖审计 | [`DATA-COVERAGE-AUDIT.md`](DATA-COVERAGE-AUDIT.md) |

### 鸿蒙与原生层

| 想知道 | 看这里 |
| --- | --- |
| 用了哪些鸿蒙 API、到哪一层 | [`OHOS-SCOREBOARD.md`](evidence/OHOS-SCOREBOARD.md) |
| 原生层做了什么、踩过什么 | [`NATIVE-TIMELINE.md`](evidence/NATIVE-TIMELINE.md) |
| 设备侧性能与稳定性实测 | [`DEVICE-PERFORMANCE.md`](evidence/DEVICE-PERFORMANCE.md) |
| 鸿蒙构建怎么交接 | [`OHOS-BUILD-HANDOVER.md`](process/OHOS-BUILD-HANDOVER.md) |
| 鸿蒙运行手册 | [`DEVICE-RUNBOOK.md`](guide/DEVICE-RUNBOOK.md) |
| DSoftBus API 用到什么程度 | [`DSOFTBUS-API-USAGE.md`](DSOFTBUS-API-USAGE.md) |
| 边界：兼容栈 ≠ 分布式协商 | [`DISTRIBUTION-BOUNDARY.md`](architecture/DISTRIBUTION-BOUNDARY.md) |
| 双模拟器为什么不通 | [`C14-C15-DUAL-EMULATOR-RESULT.md`](process/C14-C15-DUAL-EMULATOR-RESULT.md) |
| **编译 SDK 与运行时镜像是两回事** | [`SDK-AND-RUNTIME.md`](SDK-AND-RUNTIME.md) |
| **HAP 怎么签名、卡在哪** | [`HAP-SIGNING.md`](HAP-SIGNING.md) |
| **交稿当天照着做什么** | [`SUBMISSION-HANDOFF.md`](process/prep/SUBMISSION-HANDOFF.md) |
| **赛题每条要求，我们满足到哪一步** | [`PROPOSITION-COMPLIANCE.md`](review/PROPOSITION-COMPLIANCE.md) |
| **真机会多验证什么、我们有什么替代** | [`DEVICE-GAP-LEDGER.md`](DEVICE-GAP-LEDGER.md) |
| 跨设备两类证据为什么不能拼成一句 | [`CROSS-DEVICE-CLAIMS.md`](architecture/CROSS-DEVICE-CLAIMS.md) |
| 端侧与主机侧的判定规则是否一致 | [`CROSS-IMPLEMENTATION-CONFORMANCE.md`](CROSS-IMPLEMENTATION-CONFORMANCE.md) |

### 工程与合规

| 想知道 | 看这里 |
| --- | --- |
| 仓库怎么组织 | [`REPO-LAYOUT.md`](REPO-LAYOUT.md) |
| 测试覆盖 | [`TEST-COVERAGE.md`](TEST-COVERAGE.md) |
| 推送前有哪些闸门 | [`PRE-COMMIT-HOOK.md`](PRE-COMMIT-HOOK.md) |
| 还没做完的事 | [`OPEN-ITEMS.md`](OPEN-ITEMS.md) |
| 复现缺口 | [`REPRO-GAPS.md`](process/REPRO-GAPS.md) |
| 安全 | [`SECURITY.md`](SECURITY.md) |
| **威胁模型：哪些攻击防住了、哪些没有** | [`THREAT-MODEL.md`](THREAT-MODEL.md) —— 四条防住（有测试）· 七条没防住（每条指出缺什么） |

### 演示与提交

| 想知道 | 看这里 |
| --- | --- |
| 五分钟怎么讲 | [`PITCH-5MIN.md`](PITCH-5MIN.md) |
| 现场演示脚本 | [`DEVICE-DEMO-SCRIPT.md`](process/prep/DEVICE-DEMO-SCRIPT.md) · [`DEMO-FLOW-5MIN.md`](process/prep/DEMO-FLOW-5MIN.md) |
| 提交材料 | [`SUBMISSION-FORM.md`](process/prep/SUBMISSION-FORM.md) · [`SUBMISSION-INTRO-2000.md`](SUBMISSION-INTRO-2000.md) |
| 答辩主张（收敛版） | [`DEFENSE-CLAIMS.md`](process/prep/DEFENSE-CLAIMS.md) |

---

## 三、内部工作记录（**可以不读**）

下面这些是项目推进过程里的工作记录。**它们不是给人读的正文**，
是「当时为什么这么做、后来怎么改的」台账 —— 留档是为了可追溯，不是为了从头读。

### 任务代号文档（A / B / C / D / F / P 系列）

| 系列 | 文件 | 是什么 |
| --- | --- | --- |
| **A** | `A1-VDR-ARKTS-PORT.md` · `A2-BIDDING-ARKTS-PORT.md` · `A3-MESSAGE-CONTRACT.md` · `A4-BID-VECTORS-REFERENCE.md` · `A4-MT19937-FINDING.md` | ArkTS 移植与契约核对 |
| **B** | `B7-THREE-AGENT-NEGOTIATION.md` | 三方协商 |
| **C** | `C12-GATEWAY-RUN-RESULT.md` · `C13-DEVICE-LIST-VERIFIED.md` · `C13-REALTIME-REFRESH-BLOCKER.md` · `C14-C15-DUAL-EMULATOR-RESULT.md` · `C17-DUAL-EMULATOR-PROBE.md` | 网关与双模拟器排查 |
| **D** | `D20-HILOG-MIGRATION.md` · `D22-HISYSEVENT-FINDING.md` | 日志系统迁移 |
| **F** | `F5-UNREACHABLE-VS-F3.md` · `F4-…` | 不可达性分析 |
| **P** | `P1A-Plan-Lock-DAG.md` · `P1B-…` · `P1C-Worker-Runtime.md` · `p1d-cross-acceptance.md` | 编排引擎分阶段 |

**这些不是「正文」，是证据链的一部分** —— 每条对外主张都要指得到「当时是怎么验的」。

### 评审往返

`REVIEW-10-RESPONSE.md` · `REVIEW-RESPONSE.md` · `external-review-summary.md` ·
`harmony-adaptation-index.md` · `CORRECTION-UNDETECTED-RATE.md` · `DEFENSE-QA-15.md`

**「被指出问题 → 怎么改的」的记录。** 想核对某条改了没有时再翻。

### 排查与复现记录

`UI-REFRESH-REPRO-20261026.md` · `UI-REFRESH-ROOT-CAUSE-AND-FIX.md` ·
`INPUT-INJECTION-AND-IME-BLOCKER.md` · `QEMU-ENVIRONMENT.md` ·
`B-RUNBOOK.md` · `RESOURCE-MATRIX-BOOTSTRAP.md` · `C-BRIDGE-RECONNECT.md` ·
`CROSS-NODE-EVIDENCE.md` · `CROSS-DEVICE-VDR-LOOP.md` · `DISCONNECT-RECONNECT-VERIFIED.md`

### 其他过程文档

`retrospective.md` · `execution_status.md` · `phase2A-registration.md` · `phase2A-report.md` ·
`ARCHIVED-SUPERSESSION.md` · `ATTRIBUTION.md` · `ATTRIBUTION-SPLIT.md` ·
`AI-COMPANY-VISION.md` · `ROADMAP.md` · `DISTRIBUTED-DEMO-PLAN.md` ·
`PPT-TEMPLATE-CONTENT.md` · `PPT-TEXT-FIX.md` · `demo_plan.md` · `experiment_spec.md` ·
`protocol.md` · `architecture.md` · `ohos_native_design.md` · `openharmony-base-plan.md` ·
`user-manual.md` · `experiment-metadata-selfproof.md` · `transport-base-freeze-v1.0.md` · `ATOMGIT-REPO-SETTINGS.md` ·
`DELIVERABLE-HAP-SYNCED.md` · `IMPLEMENTATION-NOTES.md` · `3B-CROSS-NODE-AGENT-REAL.md` ·
`3B-DEVICE-INITIATED-P2P.md` · `EVIDENCE-FIELD-EXPLAINERS.md` · `MAIN-EXPERIMENT-TWO-RUNS.md` ·
`PER-CATEGORY-BREAKDOWN.md` · `UNANSWERABLE-TASKSET.md` · `VDR-THRESHOLD-SENSITIVITY.md` ·
`REPO-INTRO.md` · `FAQ.md`

---

## 四、为什么不全删

评审问过「为什么不收敛」。答案是**删不得**：

- **代号文档是证据链的一部分** —— 每条对外主张都要指得到「当时是怎么验的」。
  删掉之后，主张还在，出处没了。
- **评审往返记录是修改凭据** —— 「他们说的那条到底改了没有」，靠这些查。
- **但读者不该从头读** —— 所以有了这份索引。

**真正要收敛的不是文件数，是入口数。**
以前入口只有一个（`README` 指向全部文档），现在入口是这份索引：
**必读 5 篇，其余按主题查，代号文档明说可跳过。**
