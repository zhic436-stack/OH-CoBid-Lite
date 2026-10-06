# 03 · Microsoft Agent Framework (MAF)（研究卡片，原文归档）

- 官方地址：https://github.com/microsoft/agent-framework ｜License: **MIT**（实测 LICENSE 文件 + pyproject classifier）
- 维护：Microsoft（pyproject authors=Microsoft, af-support@microsoft.com）；最新 release **1.19.0 @ 2026-09-18**（releases 页实测）
- ★约 14k（shields.io 读数；GitHub API 限流未能直读页面）

## 1 解决什么问题
把多 Agent 从"单 prompt / 无状态聊天循环"升级为**图结构工作流**（sequential / concurrent / handoff / group chat / Magentic），并内置持久化、重启恢复、人审、多 provider 接入。

## 2 核心成熟机制（带证据）
- **编排五件套**：`python/packages/orchestrations/agent_framework_orchestrations/{_sequential,_concurrent,_handoff,_group_chat,_magentic}.py`（doc: /user-guide/workflows/orchestrations/overview）
- **superstep 执行模型 + 检查点**：`python/packages/core/agent_framework/_workflows/_checkpoint.py` 的 `WorkflowCheckpoint`（workflow_name + **graph_signature_hash** + **previous_checkpoint_id 链**）；storage 三实现 InMemory / File / Cosmos（doc: /user-guide/workflows/checkpoints）
- **模型接入抽象**：`python/packages/core/agent_framework/_clients.py` 的 `SupportsChatGetResponse` Protocol + `BaseChatClient` ABC；provider 拆成独立包（openai / anthropic / ollama / gemini / bedrock…）
- **上下文 / 发言权控制**：sequential 默认传上一 Agent 完整会话、可配置只传其 response；group chat 星型拓扑 + 可插拔 speaker selection（round-robin / prompt / custom）
- **Magentic 任务台账与计划复核**：`_magentic.py` 的 `MagenticProgressLedger` / `MagenticPlanReviewRequest`

## 3 实际抓取的 URL（6 个）
github.com/microsoft/agent-framework ｜ raw.../main/LICENSE ｜ raw.../python/packages/core/pyproject.toml ｜ raw.../python/packages/orchestrations/agent_framework_orchestrations/__init__.py ｜ learn.microsoft.com/en-us/agent-framework/user-guide/workflows/checkpoints ｜ 同站 /workflows/orchestrations/overview

## 4 我们已有
team_builder.py（组队）、gateway.py（provider 抽象）、vdc_lite.py 的 Objection Ledger（**比它的台账更严，6 状态**）；checkpoint / 持久化 → **无**。

## 5 我们还缺（它能补）
Plan Lock 后的任务分解与调度；跨进程持久化与失败恢复（进程死 = run 丢）。

## 6 值得借
- **checkpoint 的「图指纹 + 前一检查点链」** → 补跨进程持久化与失败恢复
- **superstep 边界落盘**（本步全部完成后） → 补「进程死 = run 丢」
- **speaker selection 与参与者解耦** → 补并行施工的认领 / 防撞车
- **Protocol 化最小 provider 契约** → 补 gateway.py 的 key rotation / failover 接缝

## 7 不要照搬
- **不要引入其 Workflow / Executor / WorkflowContext 类型体系**：会把 vdc_lite 显式状态机埋进框架事件流，破坏「未解决异议显式保留」的可审计性
- **不要用群聊 / Magentic 的 manager 收敛语义**：与硬约束③冲突（**manager 可自行宣布完成**）
- 不要整体换 pydantic + msgspec + asyncio：我们纯标准库 + urllib，成本 > 收益

## 8 落点
新增模块 `run_store.py`（借检查点思想，JSON 落盘，不引框架）；`scheduler.py`（分解 + 调度 + 认领，学可插拔选择器）；gateway.py 借 Protocol 式最小契约加 failover。

## 9 token 成本
**低**。checkpoint / 调度是确定性逻辑，MAF 侧 0 次额外 LLM 调用；仅 group chat 的 prompt 式选人要额外调用，我们不用。

## 10 是否削弱 VDC 差异化
否。只借「何时落盘」「谁被选中执行」，不借「如何判定异议是否解决」。

## 工程采用条件
- License：MIT（LICENSE 实测 + pyproject classifier）
- 活跃维护：Microsoft；release 1.19.0 @ 2026-09-18（releases 页实测）
- 是否必须引入整个框架：**否**——编排是独立包 `agent-framework-orchestrations`（v1.2.0），**但硬依赖 `agent-framework-core>=1.19.0,<2`**
- 能否只借思想/协议/数据结构：**是**——checkpoint 是 dataclass + storage Protocol，可照设计自实现
- 与 Python 架构耦合：**高**——core 硬依赖 pydantic>=2、msgspec、python-dotenv、opentelemetry-api、pyyaml、regex，并要求 asyncio 事件循环（_checkpoint.py import asyncio / pytest asyncio_mode="auto"）
- **子代理结论：只借设计，不装依赖。**

## UNVERIFIED
★数约 14k（shields.io 读数，API 限流未能直读页面）；_sequential/_concurrent/_group_chat/_magentic 的存在由 orchestrations/__init__.py 的 import 证实，其中三个只读了文件头；CosmosCheckpointStorage 实际可用性未验。
