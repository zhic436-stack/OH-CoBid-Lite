# Phase 3A Final Report — Real E2E Prerequisite Closure（FROZEN）

| 门 | 结果 |
|---|---|
| D1 workspace materialization + submission→REVIEW | CLOSED |
| D2 transitive blockage（六类 DAG） | CLOSED |
| D3 runner terminal authority | CLOSED |
| D4 Planner raw persistence（真实 dispatch） | CLOSED |
| Happy T-A→T-B→T-C | DONE ×3；Gate 调用时均 REVIEW；`reviewer_path_invocations = 3`；canonical **SUCCESS** |
| Upstream blocked | T-A `REVIEW→BLOCKED`；T-B/T-C claim/worker/gate **全 0**；canonical **BLOCKED** |
| Invalid / empty output | Runtime fail-closed；gate invocations **0** |
| Scheduler | CASE A —— 无 bug |
| Full regression | 504 passed / 0 failed / 0 skipped |
| real_provider_calls | **0** |

## 口径锁死（重要）

- Happy 的 3 次是 **Reviewer 路径被走到的次数**，provider transport = **deterministic fake**，**不是**真实模型调用。
- **真实 Reviewer provider call 尚未发生**；Phase 3B 成功后才第一次可以这样说。
- 具体控制路径事实：CHECKER_FAIL 时 gate invocation > 0 而 Reviewer 模型调用 = 0（程序预验收足以裁决时不花模型调用）。**不得**扩张为系统整体 token 下降已被测量证明。

## 永久不变量

见 `permanent-invariants.json`：生产者边界（claim 权威属 WorkerRuntime）、ReviewGate 的 DONE authority、依赖准入、pre-Review fail-closed、terminal authority。

登记 `REAL_E2E_PREREQUISITES_CLOSED`。**Phase 3A 冻结；Phase 3B READY 但未启动。**
