# P1-D · 交叉验收（程序预验收 → 异构独立 Reviewer → Objection/Evidence → 有界 Repair → Evidence 重验 → 程序裁决）

> 原名：`P1D-交叉验收.md`（2026-11-01 改名为 ASCII，内容未变）

> 2026-09-23 实施。**范围按用户发令卡死**：不碰 P1-A 的 EMPTY、不扩 provider、不做 UI、不做历史评分。

## 一、流程与权力结构

`@
Worker submit -> REVIEW
  -> 程序预验收（0 次模型调用）
  -> 异构独立 Reviewer（Reviewer.family != Worker.family）
  -> 结构化 Objection -> Evidence Gate（程序执行机器证据）
  -> 有 VALIDATED blocking ？
       ├─ 否 -> DONE
       └─ 是 -> Repair Ticket（程序签发）-> 原 Worker 定向返修
                 -> 重跑【同一条 Evidence】-> PASS 才 RESOLVED -> DONE
                 -> 未解决 / 超预算 -> BLOCKED
`@

**Worker 不能宣布自己 DONE；Reviewer 也不能宣布 DONE。最终状态只能由程序根据 Evidence 和 Ledger 决定。**

## 二、按用户定的几条关键设计

- **返修期间 Workboard 不允许 `REVIEW → RUNNING`**：主状态始终停在 `REVIEW`，
  返修是独立的 review/repair 子状态（落在 `review_result.json` 与 `RepairTicket` 里）。
  返修时**完全不碰 board**（`WorkerRuntime(board=None)`），最后只能 `REVIEW → DONE` 或 `REVIEW → BLOCKED`。
- **先程序、后模型**：`pre_accept()` 完全 0 次模型调用（交付物是否存在 / 越界修改 / 契约自洽 /
  证据命令重跑 / 继承约束 / 任务证据是否全部满足）。失败就直接判 BLOCKED，**根本不花钱请 Reviewer**。
- **Reviewer 只给四样东西**：锁定后的方案 + Task contract + 最终工件全文 + 程序验收事实。
  **不给 event log、不告诉它 Worker 是谁** ， 省 token，也避免被过程叙述带偏。
- **Reviewer 只能提异议**：再用 VDC 的 Objection 数据结构（claim / severity / affected_part /
  task_ref / plan_ref / evidence），提示词里明确禁止 score / approved / looks_good / lgtm。
- **默认判定不花模型**：Evidence Gate 跑出来的机器事实就是判据 ，
  证据 `passed=False` → 机器支持该异议 → `VALIDATED`；
  证据 `passed=True` → 与异议矛盾 → `REJECTED`；
  `kind=none` → 永远不 VALIDATED，记为 `UNRESOLVED`（既不假装验证过，也不悄悄丢掉）。
  GLM 只在真出现难以判定的 dispute 时才会作为额外 Verifier（本刀已留接口，本轮未触发）。
- **有界**：`max_repair_rounds = 2`、`max_review_rounds = 2`；超了不拉更多 AI 来救场，转 `BLOCKED` 并完整保留未解决问题。

## 三、13 条预登记判据 ， 16 项测试全 PASS（全套离线 116 passed）

| # | 判据 | 证据 |
|---|---|---|
| 1 | submit 永远不能直接进入 DONE | `can_transition(REVIEW,RUNNING) is False`；P1-C 只到 REVIEW |
| 2 | 程序 Evidence 失败不能被 LGTM 覆盖 | 工件没过验收 + Reviewer 回 `{"approved":true,"score":9.5}` → BLOCKED，且 **Reviewer 调用次数 = 0** |
| 3 | Reviewer 必须与 Worker 不同 family | 同族 → `ABORTED`，且**不偷改状态** |
| 4 | Reviewer 不能直接改变终态 | 模型自称 `status:RESOLVED / approved / score` 一律无效，程序按机器证据判 → REJECTED |
| 5 | REJECTED 不触发返修 | repairs_done=0，直接 DONE |
| 6 | VALIDATED blocking 必须生成 Repair Ticket | ticket 含 task_id / repair_round / validated_objection_ids / allowed_resources / required_evidence |
| 7 | 返修期间不出现 REVIEW→RUNNING | 从 workboard 的 history 里逐项核对：REVIEW 之后没有 RUNNING |
| 8 | 返修必须重新取锁且不能越界 | 无 ticket → `REVIEW_WRITE_NOT_AUTHORIZED`；越出 ticket → `REPAIR_SCOPE_EXCEEDED` |
| 9 | 必须重跑原 Evidence，PASS 才 RESOLVED | 修好 → RESOLVED → DONE；没修好 → 不允许 RESOLVED → BLOCKED |
| 10 | repair budget 耗尽仍有 blocking → BLOCKED | repairs_done 封顶 2，未解决 blocking 完整保留 |
| 11 | Event Log / Worker / Reviewer 声明单独都不能制造 DONE | 往日志写 "DONE" 不改状态；工件没过验收时模型说"没问题"也没用 |
| 12 | 只有程序验收通过 + 无 unresolved blocking 才能 DONE | 两个正例 / 三个反例都测了 |
| 13 | 全流程记录进 P0 恢复机制，崩溃不重复调用 | Review 的 Reviewer 调用走 P0 台账；重跑同一 brief → `calls=0 / replayed=1` |

**判据 11 的一个特殊情形**（用户点名）：`kind=none + blocking` 的异议 → UNRESOLVED → 终态 `BLOCKED`，
**绝不假装 VERIFIED**；非 blocking 的未决会被记进 `unresolved_nonblocking` 随结果保留，不会偷偷消失。

## 四、真实运行：拿 P1-C 的真实工件做一次 GPT 异构 Review

`@
P1-D 交叉验收  task=T1  Worker=deepseek-chat  Reviewer=gpt-5.5
   == 1. 程序预验收（0 次模型调用）==
   == 2. 异构 Reviewer：gpt-5.5（openai-gpt） vs Worker deepseek-chat（deepseek）==
   == 3.1 Review 第 1 轮 ==
   Review 第 1 轮：提出 0 条异议 → {"VALIDATED": 0, "REJECTED": 0, "UNRESOLVED": 0}
   == 4. 程序裁决 = DONE ==
裁决 = DONE   未解决 blocking = []
Reviewer 调用：1 次（再用 0 次）  tokens 5324 / 45
`@

Reviewer 的**原始输出是 ` [] `**（不是解析失败 ， 已从 P0 台账里把原文取出来核对过）。
board: `REVIEW → DONE`。事件日志：pre_accept / reviewer_brief / reviewer_result / decision。

**这就是一次正常的真实 `REVIEW → DONE`**：程序预验收通过、异构 Reviewer 没有提出可核查缺陷、
没有任何未解决的 blocking。**没有为了让案例漂亮而塞 bug、也没有换 prompt 重跑。**

## 五、返修跑通是怎么被真实淬过的（离线，但用的是真场景）

真实 Reviewer 这次没提异议，所以返修段由离线测试覆盖 ， **而且用的不是人造假 bug**：
新增了一个**更严格的核查器** `sandbox/check_range.py`（要求 get_port 拒绝 0-65535 之外的端口），
原任务的证据 `test_port_util.py` 覆盖不到这一点。于是：

`@
工件能过原任务证据        -> 程序预验收 PASS
Reviewer 提 blocking 异议 -> 证据 check_range 失败 -> 机器支持 -> VALIDATED
程序签发 Repair Ticket    -> 原 Worker 定向返修（补上范围校验）
重跑【同一条 Evidence】   -> PASS -> RESOLVED -> DONE
`@

这个场景正好复刻了我们做 VDR 时反复得到的那条结论：**任务自带的证据可能比交叉验收要求的弱**，
而"更强的验证器"才是真正的旋钮。

## 六、修掉的几个问题（都是自测抓出来的）

1. **证据执行必须在 workspace 里**：`vdc_lite.evidence_execute` 用的是进程 cwd，Reviewer 的命令会跑到
   仓库根目录去验错对象。已改为 `review_gate.run_evidence(..., cwd=ws.root)`（规则型证据仍再用 vdc_lite.RULES）。
2. **"工件没过验收"根本进不到 Reviewer**：这是设计使然（先程序后模型），但第一版测试把它当成返修场景写错了。
   返修的正确触发条件是"**过了任务证据、但被更严的核查抓住**"，测试已按真实语义重写。
3. `make_repair_ticket` 里留了一行死代码（`if False` 的空集合推导），已清掉。
4. Ticket 新增 `objection_evidence`，返修任务书里会带上"这条异议的核查方式"，避免 Worker 盲修。

## 七、登记的债（按用户要求，不在 P1-D 扩大范围）

`supports.tools = true` 现在的实际含义是"**这个模型能遵守 CoBid Worker JSON action protocol、
并通过程序间接使用工具**"，**不等于** provider 原生 function calling。
模型多起来之后应拆成 `supports_native_tools` / `supports_worker_actions`，
否则接 Kimi / GLM / Hy / MiMo 时容易把两种能力混淆。**先记债，不阻塞。**

## 八、明确没做的事

没碰 P1-A 的 EMPTY、没扩 provider、没做 UI、没做历史评分、没做多任务并行与项目级最终验收。

## 九、流程现状

`@
用户目标 → 多模型组队 → 方案协商/异议解决 → Plan Lock → 任务 DAG
        → 认领 + 资源锁 → Worker 开工 → 产生真实工件
        → 【交叉验收】← 本轮打通 → 失败返修 → 最终交付
                                    ↑ 只剩"多 Task 并行整合 + 项目级最终验收"了
`@
