# 09 · FreeLLMAPI（研究卡片，原文归档）

- 官方地址：https://github.com/tashfeenahmed/freellmapi ｜License: MIT（LICENSE 实抓，Copyright (c) 2026 Tashfeen Ahmed）
- ★28,252 / fork 3,873（GitHub API 实抓）｜语言 TypeScript｜最新 release v0.11.1｜pushed_at 2026-09-23

## 1 真正解决什么问题
把 34 家免费 LLM 的额度聚合成一个 OpenAI 兼容端点（宣称 7.4B tokens/月），免去多 SDK、多限流规则、多处失败点的接入与配额管理。

## 2 核心机制（带证据）
- 四维配额账本 RPM/RPD/TPM/TPD，按 (platform, model, key)，滑动分钟 + UTC 日界，落 SQLite：`server/src/services/ratelimit.ts`（docs/en/architecture/02-quota-and-cooldown-engine.md §2）
- 冷却阶梯 90s→2m→10m→1h→1d + 探测式提前恢复、从错误 body/header 反向学习真实限额：`server/src/services/cooldown-probe.ts`（同 §4）
- 路由打分用 Thompson 采样 bandit，五因子（可靠性/速度/智能/余量/限流）+ 10% explore floor：`server/src/services/router.ts`（docs/en/architecture/01-routing-and-bandit-scoring.md）
- 同一模型在多 provider 合并为一条目录项 + 组内严格 failover；命名 fallback-chain profile（auto:coding）：README Features → docs/en/api/01-rest-api.md
- Fusion 多模型 panel+judge：`server/src/services/fusion.ts`（实抓前 2.5KB：PANEL_K=4 / HARD_MAX_PANEL_K=8 / SYNTHESIS_QUORUM=2 / MAX_SLOT_ATTEMPTS=4，每个 panel 槽位单独做 key rotation）

## 3 证据位置（实际抓取）
- https://github.com/tashfeenahmed/freellmapi
- https://raw.githubusercontent.com/tashfeenahmed/freellmapi/main/README.md
- .../main/docs/en/architecture/00-high-level-index.md
- .../main/docs/en/architecture/02-quota-and-cooldown-engine.md
- .../main/server/src/services/fusion.ts
- .../main/LICENSE ｜ https://github.com/tashfeenahmed/freellmapi/releases
- 关键源码：server/src/services/{router,ratelimit,cooldown-probe,provider-quota,health,fusion}.ts、server/src/lib/{error-classify,tool-call-rescue}.ts、server/src/providers/*.ts

## 4 我们已有
gateway.py（统一调用 + 错误分类 ↔ 它的统一入口 + error-classify）；registry.py（availability/cooldown/DEGRADED ↔ 它的 health.ts）；team_builder.py 的档位逻辑与它的 profile/chain 部分重合。

## 5 我们还缺（它能补的）
key rotation；per-key RPM/RPD/TPM/TPD 四维账本；跨 provider failover；provider 级共享配额池（inferQuotaPoolKey）；并发 in-flight lease（check-then-act 竞态）。

## 6 值得借
① 四维配额账本（滑动分钟 + UTC 日界 + 落库）→ 补"多 key 配额 / 多 provider failover"缺口
② 冷却阶梯 + 指数退避 + 探测式提前恢复 → 补 registry 只有单一 cooldown 的缺口
③ least-remaining key 选择（挑余量最大的 key，而非最差的）→ 补"没有 key rotation"缺口
④ acquireLease / releaseLease 并发租约 → 补"并行施工的任务认领 / 防撞车"缺口

## 7 不要照搬
① **Fusion panel+judge 的 judge 合成**：judge 会变成"裁判吞异议"，直接违背"不靠投票或 Judge 强行吞掉、解决不了必须显式留 disputed"，也危及硬约束②③
② **bandit 自动挑"最优模型"**：与 team_builder"Critic 必须与 Planner 不同 family 且彼此不同族"的硬约束①冲突——按分数选会破坏异构性
③ 自更新签名目录 + Premium 计划：单人单机引入外部信任链与订阅依赖，零收益

## 8 落到哪个模块
gateway.py（配额账本 / key rotation / failover 属统一调用层）＋ registry.py（冷却阶梯与余量信号）；并发 lease 若要做，落"新增模块 scheduler/claim"。

## 9 token 成本
低。四维账本、冷却、key 选择、lease 全是纯程序记账，零额外 LLM 调用；只有 Fusion 会成倍放大（panel 4 次 + judge 1 次），而 Fusion 恰是不借的那条。

## 10 是否削弱 VDC 差异化
否。这些机制全在"模型接入 / 配额 / 路由"层，不触碰 Objection Ledger、Evidence Gate、Verifier 双判定与 LOCK_* 语义。

## 工程采用条件
- License：MIT（SPDX 标识实抓自仓库 LICENSE）
- 活跃维护：最新 release v0.11.1、最近 commit 约 2026-09-23（GitHub API pushed_at）；维护方 = 个人开发者 Tashfeen Ahmed，无公司背书
- 是否必须引入整个框架：**是**。机制都在 server/src/services/*.ts 内，无独立可用的 npm 包；server/package.json 依赖只有 express/zod/better-sqlite3/sharp/undici 等通用件 → 配额/路由逻辑与该 Express 运行时强绑定
- 能否只借思想/协议/数据结构：是。四维滑动窗口、冷却阶梯、lease、pool key 都是通用数据结构与策略，可照文档用 Python 重写
- 与 Python 架构耦合：低。不需换运行时/事件循环，sqlite3 + threading 即可；反而是它依赖的 better-sqlite3 / node 异步在这里不可用 —— 这正是"只借思想不搬代码"的原因

## UNVERIFIED
release 精确发布日期（实抓到 v0.11.1 正文但未取时间戳，仅 API pushed_at=2026-09-23）；fusion.ts 只实抓前 2.5KB，judge 提示词细节与是否额外计费未逐行核实；"635 端点 / 34 provider / 7.4B tokens" 是 README 自述，未独立复核。
