# P0 真实恢复验收（真实 provider，只跑一次）

> 原名：`P0-真实恢复验收.md`（2026-11-01 改名为 ASCII，内容未变）

用户 2026-09-23 批准：只跑一次；目的不是再证明 VDC，而是证明**真实 provider 调用也能被台账再用**。
路线（L1 最小流程）：

## 结果（真实 provider，已跑完）

run_id = `20260924-004529-6b4dee03`

第一次进程（真调用 + 猝死）：
`@
   [checkpoint] seq=1  team_built   已调用=0 再用=0
== 1. Planner ==
   [checkpoint] seq=2  planner_done   已调用=1 再用=0

!!!! 模拟进程猝死（os._exit(9)：不做任何清理、不写任何收尾）
     在第 2 个 checkpoint 落盘之后猝死
`@

第二次进程（同一 run_id）：
`@
[resume] run_id=20260924-004529-6b4dee03  最后一个完整 checkpoint = planner_done (seq 2)
== 1. Planner ==
   [replay] bootstrap / gpt-5.5 命中台账，未调用模型（0 token）
== 2. Critics（互相独立、互不可见）==
   共 4 条异议
   [checkpoint] seq=1  critics_done   已调用=1 再用=1
== 3. Evidence Gate + 判定 ==
   O-0001 [major] deepseek-chat -> REJECTED
   O-0002 [major] deepseek-chat -> REJECTED
   O-0003 [blocking] deepseek-chat -> REJECTED
   O-0004 [blocking] deepseek-chat -> REJECTED
   [checkpoint] seq=2  evidence_done   已调用=5 再用=1
   [checkpoint] seq=3  lock   已调用=5 再用=1

run_id=20260924-004529-6b4dee03  状态=LOCK_RESOLVED  证据等级=REVIEWED  允许执行=True
本次进程：新增模型调用 5 次；从台账再用 1 次；checkpoint 3 个
`@

### 判据逐条核对

| 判据 | 结果 | 证据 |
|---|---|---|
| **R1** 已成功的 Planner 没有再次出网 | **PASS** | 第二次进程打印 `[replay] bootstrap / gpt-5.5 命中台账，未调用模型（0 token）` |
| **R2** 台账里 Planner 只有唯一一条记录 | **PASS** | 台账总计 6 条；按 agent 计数 `{glm-4-flash: 4, gpt-5.5: 1, deepseek-chat: 1}` ， gpt-5.5 恰好 1 条（key `8aa11c6f...`） |
| **R3** 第二进程消费第一次的真实输出 | **PASS** | `steps/0002-planner_done.json` 恢复前后字节 sha256 **完全一致**（`5ef6859...`，即冻结步未被重写）；`result.json` 的 `final_scheme` sha256 = `613e6a3...` **等于**第一次进程 planner_done 状态里记的 `plan_sha256` |
| **R4** 终态与不中断运行语义一致 | **PASS** | `LOCK_RESOLVED / execution_allowed=True / grade=REVIEWED`；4 条异议全 REJECTED（含 2 条 blocking）→ 无 blocking 未解决 → `True` 自洽 |
| **R5** 不改 prompt / 不换模型 / 不重跑 | **PASS** | 只跑这一轮；模型、prompt、判据全程未动 |

第一次进程的 Planner 真实开销：`prompt 4759 / completion 925 tokens`，**这笔钱只花了这一次**。

## P0 冻结

`run_store.py` / `vdc_resumable.py` 自本文件起冻结；后续任何改动都会改变 `workflow_fingerprint`，
旧 run 将**拒绝静默恢复**（这正是设计要的行为）。
