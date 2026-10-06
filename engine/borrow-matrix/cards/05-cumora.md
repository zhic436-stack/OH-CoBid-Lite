# 05 · Cumora（研究卡片，原文归档）

- 官方地址：https://github.com/yetone/cumora ｜License: MIT（LICENSE 实测，Copyright (c) 2026 yetone；API license.spdx_id=mit）
- ★3,861 / fork 504（GitHub API 实测）｜pushed_at 2026-09-22T13:02Z｜npm `cumora` 0.18.7 @ 2026-09-22（0.18.4→0.18.7 七天内连发 4 版）｜个人账号 yetone（type=User，非公司）；桌面版另在 yetone/cumora-releases

## 1 解决什么问题
把「多 Agent 同处一室、同看板协作」做成产品级团队聊天；真正下功夫的不是组队，而是多个独立 Agent 会话之间的**写冲突与重复劳动**（谁认领、做完没、别撞车）。

## 2 核心机制
- **任务认领 = 一条带 WHERE 守卫的原子 UPDATE**（board_cards.assignee_id，**rowCount 是唯一裁判**，含 20 分钟 stale 抢占）— server/src/agents/cli.ts:5791-5798
- 列语义只前进（todo→doing；kind=null 就不动，绝不倒退）— server/src/agents/board-columns.ts: claimTargetColumn
- 认领/指派即唤醒执行者，并附「用看板工具驱动」的 brief — server/src/agents/kanban-wake.ts: buildKanbanWakeBrief
- 唤醒选举：单主 + 90s 租约 + 扫掠降级到下一候选 + 全房间兜底（FOR UPDATE SKIP LOCKED）— server/src/agents/routing-claims.ts；BYOA 一机多 Agent、daemon 与大脑解耦 — docs/BYOA.md
- 发言防撞车三件套：seen-cursor 新鲜度预检 HELD / 事务内 verbatim-dup HOLD / hold-token 门控的 --send-anyway — docs/COORDINATION.md §5、§5b、§5d；server/src/agents/seen-boundary.ts

## 3 证据位置（实际抓取）
- https://github.com/yetone/cumora （README）
- https://raw.githubusercontent.com/yetone/cumora/main/docs/COORDINATION.md
- https://raw.githubusercontent.com/yetone/cumora/main/docs/BYOA.md
- https://raw.githubusercontent.com/yetone/cumora/main/benchmarks/README.md
- https://api.github.com/repos/yetone/cumora
- 关键源码：server/src/agents/{cli,routing-claims,kanban-wake,board-columns,seen-boundary}.ts；server/src/db/migrations/0009-agent-routing-claims.ts

## 4 我们已有
registry.py（availability/cooldown/DEGRADED）、team_builder.py（降级组队）、vdc_lite.py（Objection Ledger / Evidence Gate / Verifier 双判定）、vdc_run.py（team/participation/cost 回填）。**任务认领与看板：无。**

## 5 我们还缺（它正好能补）
Plan Lock 后的任务分解与调度、Worker 执行层、跨进程持久化与失败恢复、并行施工的任务认领/防撞车、执行状态看板。

## 6 值得借
- 单 UPDATE + WHERE + **rowCount 认领** + stale 阈值 → 补「并行施工的任务认领/防撞车」
- 认领即改状态、**状态只前进** → 补「Worker 执行阶段状态机」
- 认领行 = 持久化的选举记录 + 租约 + 扫掠降级 → 补「进程死 = run 丢」的失败恢复
- hold-token 思路（bypass 必须是对「服务器已展示过的状态」的确认）→ 补「异议合并去重」

## 7 不要照搬
- 整套运行时（Postgres + Redis + Express + K8s + FUSE）：1 人 1 机、工期紧，与纯 Python 标准库路线冲突
- **把 prompt 当协调机制**（GLANCE_YIELD_RULES 是软机制，作者自己写了 soft gates erode）：会削弱硬约束③，execution_allowed 必须是程序判定
- 通用（非交付物）claim：Cumora 自己已删除，cli.ts:5528-5543 明说占位式认领会让 agent 抢回合/插队

## 8 落到哪个模块
新增模块 **workboard.py**（认领 + 状态机 + 租约/失败恢复），由 vdc_run 在 Plan Lock 之后调用；不碰 gateway，不改 vdc_lite 判定链。

## 9 token 成本
低。认领本身 0 次模型调用（一条 SQL / 文件锁）；只有「认领后唤醒执行者」才调模型，可用规则唤醒替代它的 triage 小模型。

## 10 是否削弱 VDC 差异化
否。它只管「谁做 / 做没做 / 别撞车」，不参与「异议是否被解决」；只要 claim 不变成裁决票，硬约束②③不受影响。

## 工程采用条件
- License：MIT（LICENSE 文件实测 + API spdx_id=mit）
- 活跃维护：pushed_at 2026-09-22T13:02Z；npm 0.18.7 @ 2026-09-22，七天内连发 4 版；维护方 = 个人账号 yetone，无公司背书
- 是否必须引入整个框架：**否（就机制而言）**——认领就是一条带 WHERE 守卫的 UPDATE + rowCount 判胜；但该代码与 Express/Postgres/outbox 事务强绑定，仓库内**没有可独立安装的 claim 包**（agent-cli 是 BYOA daemon 包，不是认领库）
- 能否只借思想/协议/数据结构：**是**。可直接复刻四要素：assignee 字段 + stale 阈值（20min）+ rowCount 单裁判 + 只前进的列语义
- 与 Python 架构耦合：**低**。sqlite3 单文件即可（UPDATE…WHERE assignee IS NULL OR stale 后读 cursor.rowcount），无需异步框架/pydantic/容器；唯一要自补的是状态变更通知（轮询即可）

## UNVERIFIED
issue #69/#70 原文未读（仅在源码注释与 COORDINATION.md 中被引述）；看板 UI / 桌面端行为未实测；「官方是否提供 claim 机制的独立可安装包」为推断，非官方声明。
