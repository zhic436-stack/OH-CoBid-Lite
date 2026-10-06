# 引擎一页说明（协商内核：做了什么、凭什么可信）

> 本页给评审用：不进目录，也能看清这套系统的**机制、证据与边界**。
> 详细材料：`engine/`（源码/测试/报告/提交材料）· `deliverables/converged-submission-rc2/`（收敛后的提交包，单源口径见其 `SUBMISSION-INDEX.md`）。

## 1. 一句话

**模型是人才，Agent 是岗位，Team Builder 是项目经理。** 我们不造「AI 群聊」，我们造一间「AI 公司」：
人才库可以很大，但**一次任务只临时组一个小项目组**。

## 2. 它解决的三个真问题

| 问题 | 机制 |
|---|---|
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
|---|---|---|
| `gateway.py` | 统一调用契约 | `call()` 永远返回 envelope、不抛；失败带 `error.kind` |
| `registry.py` | AI 人才库（能力/family/成本/健康 四维） | **必须真的通过一次最小 completion 才能进 `AVAILABLE`** |
| `team_builder.py` | 任务入口 + 三级调度 + 动态组队 | Critic 必须来自**与 Planner 不同的模型家族**，且 Critic 之间两两不同 |

**计划期契约门**（`planner_dispatch.py`）：证据必须此刻可读、必须可被评审看见、极性必须声明式（不许"剔除类"含糊表述）、
CLI 入口形态唯一、每条已解决异议必须有 `coverage` 指派 …… 这些门把"看起来跑通了"挡在执行之前。

**验收与审计**：`review_gate.py`（独立验收，冻结）· `_closure_final.py`（只读闭包审计，R7 正向探测预算 1200s）。

## 5. 实验与 OpenHarmony 方向（同一作品的两条线）

| 线 | 结论 | 证据 |
|---|---|---|
| **实验线** | 30 任务 × 5 seed × 6 方法 = **900 次**主实验；`G3 1.000 / 1 次调用 / 170.0 tokens`，`G2 Debate 1.000 / 6 次 / 1413.4` | `deliverables/converged-submission-rc2/docs/RC2-EXPERIMENT-CLAIMS.md` |
| **OpenHarmony 兼容栈** | L3：hichain 信任 + CoAP 发现 + 双向定向载荷 `verified=true`；L4 最小 G3：`criteria_passed=true`（**mock 决策**） | `adapters/ohos/evidence/qemu-runs/*`、`results/l4-dsoftbus-formal-20261006.json` |

## 6. 边界（写死，不越）

- **不**证明 native OpenHarmony 端到端执行；兼容栈结论来自 **QEMU + openEuler Embedded**。
- 华为 MatePad 11 是 HarmonyOS 商用平板，定位**演示/交互终端**，不作核心运行节点。
- **不提供 token 百分比**；token 效率是设计目标而非已量化的对外主张。
- 上述"24/24"指**闭包审计的 R1–R11 全通过**，不是"项目完美无缺"——未纳入项与脱敏记录见 `engine/INCLUSION-MANIFEST.md`。

## 7. 最短复现路径（离线、零凭据）

```bash
# 1) 仓库自带测试（本机与干净 clone 均通过）
python -m pytest -q

# 2) 三模式离线演示（不联网、不调模型）——收敛提交包内
cd deliverables/converged-submission-rc2
python demo/run_demo.py --mode A   # B / C 同理
```

> 引擎侧的运行命令与其前置条件见 `engine/README.md` 与 `engine/docs/`；OpenHarmony 侧的 QEMU 复现步骤见
> `deliverables/converged-submission-rc2/docs/RC2-OHOS-L4-PREREQUISITES.md`。
