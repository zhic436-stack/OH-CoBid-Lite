<!-- SCOREBOARD -->
## 一眼看到底（六个数字，全部可可核验）

| 数字 | 含义 | 证据 |
| --- | --- | --- |
| **24 / 24** | 真实模型上走完完整自主生命周期：全部必需任务 DONE → `PROJECT SUCCESS` → 只读闭包审计 R1–R11 全过；ReviewGate 真实裁决 `[1,1,1,1]`；终态只提交一次 | [`engine/EVIDENCE-RUNS/r191/closure-24of24.log`](engine/EVIDENCE-RUNS/r191/closure-24of24.log) |
| **709 passed** | `canonical pytest -q`（无 `--ignore`/`skip`） | 同上闭包日志第一行 |
| **808 字节 / 零丢包** | 跨节点真实通信：DSoftBus 正式 run 中 G3 实发 4 条消息 / 808 字节，`broadcast_drops = 0`，`criteria_passed = true` | [`results/l4-dsoftbus-formal-20261006.json`](results/l4-dsoftbus-formal-20261006.json) |
| **1 / 8** | 同样成功率下，平均 tokens **170.0 对一轮 Debate 的 1413.4**；调用次数 **1 次对 6 次** | [`RC2-EXPERIMENT-CLAIMS.md`](deliverables/converged-submission-rc2/docs/RC2-EXPERIMENT-CLAIMS.md) |
| **被拦成 `lock_disputed` 的比例** | 全机制：错误一律被拦；单 Agent / 关掉交叉检查：错误不再被拦（⚠️ 「未被发现的错误率 0.0000 vs 0.1333」是恒等式，**不能归因给交叉检查的检测能力**） | [`results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md`](results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md) |
| **真编 → 装机 → 前台运行** | 原生 **ArkTS + ArkUI** 应用（无 WebView）跑在 **OpenHarmony 7.0.0.105 镜像**上；设备侧界面含随包真实快照与服务端访问留证 | [`DEVICE-RUN-EVIDENCE.md`](deliverables/converged-submission-rc2/DEVICE-RUN-EVIDENCE.md) |

> 边界（与上表同时成立）：`native OpenHarmony 执行未验证`；`单 Agent 成功率与我们相同（0.8667）`；r191 的运行**未回写源项目**（`AUTO_APPLY_TO_SOURCE=false`），但**在源树内创建了 3 个交付物文件**，详见 [`docs/EVIDENCE-FIELD-EXPLAINERS.md`](docs/EVIDENCE-FIELD-EXPLAINERS.md)。
# 引擎一页说明（协商内核：做了什么、凭什么可信）

> 详细材料：`engine/`（源码/测试/报告/提交材料）· `deliverables/converged-submission-rc2/`（收敛后的提交包，单源口径见其 `SUBMISSION-INDEX.md`）。

## 1. 一句话

**模型是人才，Agent 是岗位，Team Builder 是项目经理。** 我们不造「AI 群聊」，我们造一间「AI 公司」：
人才库可以很大，但**一次任务只临时组一个小项目组**。

## 2. 它解决的三个真问题

| 问题 | 机制 |
| --- | --- |
| 多个 Agent 说一样，不等于对 | **共享事实，不共享脑子**：同轮 critic 互不可见 + 强制**异构模型家族** |
| 「没被反对」被误当成「已解决」 | **异议必须带证据**，无证据的反对永不生效；不要求达成共识，只要求**每条有效反对都被解决** |
| 「模型说完成」≠ 完成 | **程序控制秩序与权限，模型只提供认知**：Plan Lock → Review Gate 权限分离 |

## 3. 一次完整自主生命周期（今天真实跑通一次）

```
人给一个目标
  → 协商控制门完成（团队组建 / 盲批判 / 证据门控 / 计划锁定）
  → 真实规划形成任务清单，并通过「计划期契约门」准入
  → 逐任务派发 → Worker 交付 → ReviewGate 独立验收（有界：≤4 次/任务）
  → 全部必需任务 DONE
  → canonical PROJECT SUCCESS（恰一次提交）
  → 独立闭包审计 R1–R11 逐项复核：24/24 PASS
```

**可查证据**（原始产物已入库）：

- `engine/EVIDENCE-RUNS/r191/pipeline-result.json`（终态 `SUCCESS`）
- `engine/EVIDENCE-RUNS/r191/artifacts/project-result.json`（本次运行的交付物）
- `engine/EVIDENCE-RUNS/r191/closure-24of24.log`（闭包审计逐行输出）

闭包审计里的硬判据（摘自该日志）：`R1-5` CLI 可运行且 `--help` 含四参数；`R6` 不存在的 source ⇒ 非零退出 + 明确错误（`exit=3`）；
`R7` 源码静态引用 canonical 根（`call_path=True`）且**正向调用 exit 0 并产出本次调用的 canonical 产物**；
`R10` `AUTO_APPLY_TO_SOURCE=false`（代码 + 记录双证据）；`reviewer` 调用有界 `[1,1,1,1]`。

## 4. 底座三层与关键不变量

| 模块 | 职责 | 不变量 |
| --- | --- | --- |
| `gateway.py` | 统一调用契约 | `call()` 永远返回 envelope、不抛；失败带 `error.kind` |
| `registry.py` | AI 人才库（能力/family/成本/健康 四维） | **必须真的通过一次最小 completion 才能进 `AVAILABLE`** |
| `team_builder.py` | 任务入口 + 三级调度 + 动态组队 | Critic 必须来自**与 Planner 不同的模型家族**，且 Critic 之间两两不同 |

**计划期契约门**（`planner_dispatch.py`）：证据必须此刻可读、必须可被评审看见、极性必须声明式（不许"剔除类"含糊表述）、
CLI 入口形态唯一、每条已解决异议必须有 `coverage` 指派 …… 这些门把"看起来跑通了"挡在执行之前。

**验收与审计**：`review_gate.py`（独立验收，冻结）· `_closure_final.py`（只读闭包审计，R7 正向探测预算 1200s）。

## 十六个硬点：它到底强在哪

每条都挂着仓库里能查的东西。找不到数字的，我不写。

**1. 异质认知是硬约束，不是提示词建议。** 批评者同轮互不可见，只能凭自己的判断开口；
Critic 必须与 Planner 不同模型家族，Critic 之间也两两不同。同源模型容易同错，我们从结构上避开。
`engine/team_builder.py`

**2. 异议必须带证据，没证据的反对不生效。**
系统按「反对是否有证据、是否被解决」决定能不能锁定，不按多数票。
有未解决的 `VALIDATED` 异议时，结论只能是 `lock_disputed`。
`engine/vdc_lite.py`、`engine/docs/`（VDR 设计）

**3. 权限分离：模型管认知，程序管权限。**
规划阶段与验收阶段分开跑。模型说「完成」不算完成，验收器独立判断，而且有上限，每个任务最多问它 4 次，
实测 `[1,1,1,1]`（`engine/EVIDENCE-RUNS/r191/closure-24of24.log`）。
`engine/review_gate.py`、`engine/docs/P1A-Plan-Lock到DAG.md`、`engine/docs/p1d-cross-acceptance.md`

**4. 终态只提交一次，而且有测试守着。**
终态写入的权威只有一条路径，状态机是传递的，不允许两个地方各自宣布「完成」。
`engine/test_runner_terminal_authority.py`、`engine/test_run_status_transitive.py`

**5. 跑挂了的 run 能续，且不许悄悄续错。**
恢复走 `workflow_fingerprint`：代码变了，旧 run 会被拒绝静默恢复，逼你显式处理。
这条很硬，也最容易被人忽略。
`engine/vdc_resumable.py`、`engine/docs/p0-resumable-run.md`、`engine/docs/p0-real-recovery-acceptance.md`

**6. 认领与资源锁串行化，多 Worker 抢不到同一份东西。**
`engine/resource_locks.py`、`engine/docs/p1b-claim-and-resource-lock.md`

**7. 回放保真：同一轨迹重跑，结果可统一。**
不是「大概一样」，是有专门的保真测试与轨迹规范化层。
`engine/canonical_trajectory.py`、`engine/test_replay_fidelity.py`、`engine/epoch_state.py`

**8. token 计量有数据分级纪律：`fact` / `computed` / `estimated`。**
估算字段必须带 `estimated_` 前缀；供应商不给的指标写 `unknown`，**不许填 0**。
18 项离线验收测试守着这一层（`engine/0-1A-Token-Accounting.md`、`engine/test_token_account.py`）。

**9. 预算有影子模式：策略文件就算写 `enforce`，也会被降级成 shadow 并留痕。**
宁可不动手，也不偷偷掐掉你的调用（`engine/0-1B-Token-Budget-Shadow.md`、`engine/test_token_budget.py`）。

**10. append-only 前缀纪律：从不挖掉已经发过的上下文再重写。**
我们用 `estimated_prefix_stability` 与 `prefix_stability_append_only` 两个指标盯着自己，
给供应商的前缀缓存创造条件（`engine/test_gateway_cache_usage.py`）。

**11. 供应商抽风时能活下来。** 直连传输、流式协议、shell 方言、重试与失败留痕都有独立测试：
`engine/test_phase4b_provider_direct_transport.py`、`test_phase4b_provider_resilience.py`、
`test_phase4b_gateway_streaming.py`、`test_phase4b_shell_dialect.py`、`test_phase4b_vdc_failure_provenance.py`。

**12. 计划期契约门挡在派发之前。** 证据必须此刻读得到、必须能被评审看见、极性必须写清楚、
CLI 入口形态唯一、每条已解决的异议都要有 `coverage` 指派。
约 25 个 `test_phase4b_*` 用例钉着这些门，让「看起来跑通了」在执行前露馅。

**13. 交付物真的落地，不是截图。**
递归物化、范围读、写进度回传都有测试：
`engine/test_phase4b_recursive_materialization.py`、`test_phase4b_range_read.py`、`test_phase4b_write_progress_wiring.py`。

**14. 规模摆在这：414 个 Python 文件 / 55,302 行；84 个测试文件；159 篇文档。**
`engine/` 目录，自己数。没算 `_fire_r*.py` 那些一次性的驱动脚本。

**15. 失败也留在仓库里。** 一份 15.3KB 的自曝报告 `engine/1-1-calibration-a-g1-fail.md`，
加上冷启动死锁的修复记录（0.9333 → 1.0000）。把翻车过程写清楚，后面的人少走一遍。

**16. 发布前扫凭据，命中就替换并留痕。** 这次装载的时候扫出一个真实 provider key，
替换成 `REDACTED-CREDENTIAL`，记录在 `engine/INCLUSION-MANIFEST.md`；`.env` 不发布。

## 5. 实验与 OpenHarmony 方向（同一作品的两条线）

| 线 | 结论 | 证据 |
| --- | --- | --- |
| **实验线** | 30 任务 × 5 seed × 6 方法 = **900 次**主实验；`G3 1.000 / 1 次调用 / 170.0 tokens`，`G2 Debate 1.000 / 6 次 / 1413.4` | `deliverables/converged-submission-rc2/docs/RC2-EXPERIMENT-CLAIMS.md` |
| **OpenHarmony 兼容栈** | L3：hichain 信任 + CoAP 发现 + 双向定向载荷 `verified=true`；L4 最小 G3：`criteria_passed=true`（**mock 决策**） | `adapters/ohos/evidence/qemu-runs/*`、`results/l4-dsoftbus-formal-20261006.json` |

## 6. 边界（写死，不越）

- **不**证明 native OpenHarmony 端到端执行；兼容栈结论来自 **QEMU + openEuler Embedded**。
- 华为 MatePad 11 是 HarmonyOS 商用鸿蒙，定位**演示/交互终端**，不作核心运行节点。
- **不提供 token 百分比**；token 效率是设计目标而非已量化的对外主张。
- 上述"24/24"指**闭包审计的 R1–R11 全通过**，不是"项目完美无缺"，未纳入项与脱敏记录见 `engine/INCLUSION-MANIFEST.md`。

## 7. 最短复现路径（离线、零凭据）

```bash
# 1) 仓库自带测试（本机与干净 clone 均通过）
python -m pytest -q

# 2) 三模式离线演示（不联网、不调模型），收敛提交包内
cd deliverables/converged-submission-rc2
python demo/run_demo.py --mode A   # B / C 同理
```

> 引擎侧的运行命令与其前置条件见 `engine/README.md` 与 `engine/docs/`；OpenHarmony 侧的 QEMU 复现步骤见
> `deliverables/converged-submission-rc2/docs/RC2-OHOS-L4-PREREQUISITES.md`。
