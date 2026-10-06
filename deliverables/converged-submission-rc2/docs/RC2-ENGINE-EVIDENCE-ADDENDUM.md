# RC2 追加件 — 引擎侧新证据并入（Phase 4B / r191）

> 本追加件**更新**包内两处已过时的状态表述，并给出可查证据。它**不**改变任何 OpenHarmony 边界：
> **native OpenHarmony 端到端执行仍未验证**。

## 1. 被本追加件取代的过时表述（逐字引用）

以下表述来自 `PHASE2C-FINAL-REPORT.md`（rc1 冻结版）：

- 「Worker：仅 T1 执行；T2/T3 未执行；ReviewGate 未观察到（reviewer 调用 = 0）」
- 「OpenHarmony：面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明」
  （**这一条仍然有效，保留**）
- 「L4：正式 L4 evidence run 未启动（formal_run_count = 0）；历史 raw chain 未闭合」（**已被 §2b 取代**：正式 L4 G3 于 2026-10-06 执行并 verified，mock 决策）

来自 `docs/PROJECT-STATUS-V1.md` / `submission/SUBMISSION-COPY-FINAL-CANDIDATE.md` 的
「其余任务与审查环节尚未在真实模型路径上跑通」——**已被 §2 取代**。

## 2. 新证据（真实 provider，一次完整生命周期）

- 运行身份：`PHASE4B-R191-REAL-PROJECT-001`（`D:\CoBid-ProjectRuns\phase4b-r191\`）。
- 终态：`canonical PROJECT SUCCESS`；`ALL required tasks DONE = {T1,T2,T3,T4}`；ReviewGate 逐任务 DONE。
- 冻结闭包审计：**24/24 PASS**，其中
  - `R7 源码引用 canonical 模块（调用路径）`：`canonical_module=True call_path=True`
  - `R7 正向调用 exit 0 且产出 canonical 产物`：`exit=0`，产物 `pipeline-result.json`、
    `artifacts/project-result.json`、`vdc/run/`
  - `R6 不存在的 source ⇒ 非零 + 明确错误`：`exit=3`
  - `reviewer 调用有界（≤4/task）`：`[1,1,1,1]`
- 口径（可直接引用）：
  > 在真实模型上，项目已跑通**一次完整的自主生命周期**：协商控制门完成、真实规划形成任务并通过准入、
  所有必需任务完成，系统最终给出 canonical 的 PROJECT SUCCESS；随后由独立闭包审计对 R1–R11
  逐项复核并全部通过。我们仍然**不声称** native OpenHarmony 端到端执行，也**不提供** token 百分比。

## 3. 非主张（不得越界）

- 该成果与本包的 OpenHarmony 兼容栈证据**相互独立**：不得据此声称"已在 OpenHarmony 上运行"。
- 该生命周期运行在 `deepseek-chat → deepseek-v4.1-flash` 绑定上（原 `deepseek-v4-pro` 已被上游退役），
  模型绑定变更留痕于 provenance。

## 2b. 正式 L4 G3 运行（唯一一次，已完成）

- 命令：`adapters/ohos/run_l4_cross_device.ps1 -StartQemuPair -ResultName l4-dsoftbus-formal-20261006`
  （**mock 决策**口径，`-Real` 未使用 ⇒ 不消耗模型配额）。
- 结果：`D:\OH-CoBid-Lite\results\l4-dsoftbus-formal-20261006.json`（sha256[:16] `2e12ac8948130e93`），`criteria_passed=True`、`problems=[]`；
  运行器输出 `ok: true` 与 **L4 evidence verified**；消融校验 `full=1.0 ≥ no_calibration=0.333`。
- 证据目录：`adapters/ohos/evidence/qemu-runs/20261006-100822-l4`（含 `l4-verdict.json`、`l4-relay.json`）。
- 前置复现：同日 **L3 复现通过**（`run-20261006-100239/l3-report.json`，`verified=True`：
  `found=1 joined=1 join_result=0 session=1 sent=1 received=1`，双向 17 字节 `OHCOBID_L3_PROBE`）。
- 边界：以上证明的是 **QEMU/openEuler 兼容栈上的 DSoftBus 双端 G3 闭环**，
  **不证明 native OpenHarmony 执行**，也不涉及真机（MatePad 仍为演示/交互终端）。
