# 02 · CAMEL（研究卡片，原文归档）

- 官方地址：https://github.com/camel-ai/camel ｜License: **Apache-2.0**（pyproject.toml `license = "Apache-2.0"` 实读）｜★17,760（GitHub API 实读）
- 维护：CAMEL-AI 组织/社区；release v0.2.91a7（PR #4313）；pushed_at 2026-09-20（API 实读）

## 1 解决什么
多 Agent 的「任务分解 → 分派 → 执行 → 失败恢复」闭环，把角色扮演扩成可扩缩的 workforce 引擎。

## 2 核心机制（带源码）
- **Workforce 编排器**：Coordinator 分派 + Task Planner 分解 + 运行时动态建 worker — `camel/societies/workforce/workforce.py:176-200` docstring；`_decompose_task:1549`；`_create_worker_node_for_task:4186`
- **TaskChannel/Packet 状态机** SENT→PROCESSING→RETURNED→ARCHIVED — `task_channel.py:25-45`：发布订阅解耦 + 任务被「认领」语义
- **失败恢复枚举** RETRY / REPLAN / DECOMPOSE / CREATE_WORKER / REASSIGN — `utils.py:202-209`；`_apply_recovery_strategy(workforce.py:1828)`、`_handle_failed_task(:4642)`
- BaseNode 每节点持自己的 TaskChannel — `base.py:20-40`；Worker._process_task 返回 TaskState — `worker.py:34-75`
- 常量 MAX_TASK_RETRIES=3 / TASK_TIMEOUT_SECONDS=600.0 / DEFAULT_WORKER_POOL_SIZE=10；WorkforceSnapshot(:149)、WorkforceMode AUTO_DECOMPOSE / PIPELINE(:142)
- RolePlaying 双角色 + 可选 `critic_in_the_loop`（`role_playing.py:35-60`，默认 False）；CriticAgent 是「from candidates **选一个**」式（`camel/agents/critic_agent.py:40`，retry_attempts=2）

## 3 实抓 URL
github.com/camel-ai/camel ｜ raw.githubusercontent.com/camel-ai/camel/master/pyproject.toml ｜ docs.camel-ai.org/key_modules/workforce ｜ github.com/camel-ai/camel/releases

## 4 我们已有
team_builder（静态规则 ↔ 它运行时动态建 worker）、vdc_lite 异构 Critic（盲审 + 异议台账，**强于 CriticAgent**）、gateway 简单重试（**弱于 RecoveryStrategy**）。

## 5 只它可补的缺口
Plan Lock 后的分解调度、任务认领/防撞车、跨进程快照与失败恢复、恢复策略枚举。

## 6 值得借
① **Packet 四态状态机** → 任务认领/防撞车
② **RecoveryStrategy 五策略** → 失败恢复
③ **WorkforceSnapshot 结构** → 跨进程持久化
④ BaseNode(持 Channel) + Worker(_process_task 返回状态) → Worker 执行层骨架

## 7 不要照搬
① **LLM 自主分派**（Coordinator / Task Planner 两个 ChatAgent 决定谁干活）→ 破坏「纯规则 intake + 按 family 判异构」，可能生成非异构团队
② **CriticAgent「选一个」+ critic_in_the_loop** → 投票/Judge 范式，会让「有效反对必须被解决」退化成打分，违反核心思想与硬约束③
③ 整框架依赖 pydantic / httpx / openai + 全异步 → 与纯标准库 urllib 直连冲突，违背不堆依赖

## 8 落点
team_builder（接 RecoveryStrategy 与 Packet 状态机）+ **新增模块 planner_dispatch**（Plan Lock 后分解调度 + 快照）

## 9 成本
中—高（用它的 coordinator/task_agent 则每次分派、分解各多 1 次 LLM 调用；**只借状态机与数据结构则 0 额外调用**）

## 10 是否削弱 VDC
否——它以「任务完成」为终点，无异议台账与 Evidence Gate；只要不引入 LLM 分派与投票式 critic 即不冲突

## 工程采用条件
- License：Apache-2.0（pyproject.toml 实读）
- 活跃维护：release v0.2.91a7、pushed_at 2026-09-20；CAMEL-AI 组织/社区维护
- 是否必须引入整个框架：**是**——Workforce 与 ChatAgent / ModelBackend / asyncio 运行时强绑定，无独立包
- 能否只借思想/协议/数据结构：**是**——Packet 状态机、RecoveryStrategy 枚举、Snapshot 结构可照设计自行实现
- 与 Python 架构耦合：**高**——requires-python >=3.10,<3.15，依赖 pydantic>=2.10.6、httpx、openai，全程 asyncio；我们无异步框架、无 pydantic

## UNVERIFIED
官方 Workforce 基准/准确率数字（未抓到）；CriticAgent「选一个」的性能证据。
