# 实现细节与硬点清单

这一页收纳 README 不再展开的工程细节。首屏只讲四条机制创新（与答辩 PPT 的那四条一致），其余放在这里，供想深挖的人查阅。

> 说明：以下条目多为**工程基本功**（如资源锁、回放保真），列出来是为了可核对，不等于创新点。

## 十六个硬点：它到底强在哪

每条都挂着仓库里能查的东西。找不到出处的数字，不写。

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
`engine/review_gate.py`、`engine/P1A-Plan-Lock到DAG.md`、`engine/p1d-cross-acceptance.md`

**4. 终态只提交一次，而且有测试守着。**
终态写入的权威只有一条路径，状态机是传递的，不允许两个地方各自宣布「完成」。
`engine/test_runner_terminal_authority.py`、`engine/test_run_status_transitive.py`

**5. 跑挂了的 run 能续，且不许悄悄续错。**
恢复走 `workflow_fingerprint`：代码变了，旧 run 会被拒绝静默恢复，逼你显式处理。
这条很硬，也最容易被人忽略。
`engine/vdc_resumable.py`、`engine/p0-resumable-run.md`、`engine/p0-real-recovery-acceptance.md`

**6. 认领与资源锁串行化，多 Worker 抢不到同一份东西。**
`engine/resource_locks.py`、`engine/p1b-claim-and-resource-lock.md`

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

**14. 规模摆在这：414 个 `.py`（含 153 个驱动脚本）；总 55,302 行、排除后 41,658 行；84 个测试文件；162 篇文档。**
`engine/` 目录，自己数。没算 `_fire_r*.py` 那些一次性的驱动脚本。

**15. 失败也留在仓库里。** 一份 15.3KB 的自曝报告 `engine/1-1-calibration-a-g1-fail.md`，
加上冷启动死锁的修复记录（0.9333 → 1.0000）。把翻车过程写清楚，后面的人少走一遍。

**16. 发布前扫凭据，命中就替换并留痕。** 这次装载的时候扫出一个真实 provider key，
替换成 `REDACTED-CREDENTIAL`，记录在 `engine/INCLUSION-MANIFEST.md`；`.env` 不发布。

