# 07 · CrewAI（研究卡片，原文归档）

- 官方地址：https://github.com/crewAIInc/crewAI ｜License: **MIT**（LICENSE 全文实测 + API license.spdx_id=MIT）｜★58,946（2026-09-23 API 单次读取）
- 维护：crewAI, Inc.（公司）；最新 release **1.15.22 / 2026-09-16**（releases.atom）；pushed_at 2026-09-23
- ⚠️ 仓库是 monorepo，源码在 `lib/crewai/src/crewai/`，**不在 src/**

## 1 真正解决什么问题
把多 Agent 协作拆成两层：**Flow 提供确定性、可持久化、可恢复的编排骨架；Crew 只在某个步骤内提供自治 Agent 团队。**

## 2 核心成熟机制
- **Flow 事件驱动 DSL**：@start / @listen / @router — `lib/crewai/src/crewai/flow/dsl/__init__.py`；docs.crewai.com/en/concepts/flows
- **Flow 运行引擎与状态**：`class Flow(BaseModel, Generic[T])` — `flow/runtime/__init__.py:444`，state 含 uuid 贯穿全程
- **状态持久化与恢复契约**：`FlowPersistence` 抽象 `save_state/load_state` — `flow/persistence/base.py`；`SQLiteFlowPersistence` — `flow/persistence/sqlite.py`；`from_pending/resume` — `runtime/__init__.py:1256 / :1341`
- **hierarchical process = 单 manager agent 规划/委派/复核**：`crew.py:1526 _run_hierarchical_process`、`:1531 _create_manager_agent`（tools=AgentTools(agents).tools()、allow_delegation=True）；Process 枚举 — `lib/crewai/src/crewai/process.py:3`
- **委派即工具**：`DelegateWorkTool` schema {task, context, coworker} — `tools/agent_tools/delegate_work_tool.py`，由 `base_agent_tools.py:_execute` 做名字归一与**真实执行**

## 3 证据位置（实际抓取）
https://github.com/crewAIInc/crewAI ｜ .../main/LICENSE ｜ https://docs.crewai.com/en/concepts/flows ｜ .../concepts/processes ｜ https://github.com/crewAIInc/crewAI/releases.atom ｜ api.github.com/repos/crewAIInc/crewAI、pypi.org/project/crewai/、docs.crewai.com/en/concepts/agents
关键源码（main 分支已读）：lib/crewai/src/crewai/{flow/dsl/__init__.py, flow/runtime/__init__.py, flow/persistence/base.py, flow/persistence/sqlite.py, crew.py, process.py, tools/agent_tools/delegate_work_tool.py, tools/agent_tools/base_agent_tools.py, translations/en.json, pyproject.toml}

## 4 我们已有
team_builder（组队/降级）、vdc_run（集成/回填）、vdc_lite（异议跑通）；「Plan Lock 后的调度」= 无；「跨进程持久化」= 无

## 5 我们还缺（它只补这些）
Plan Lock 之后的任务分解与调度；跨进程状态持久化与失败恢复（进程死 = run 丢）；任务粒度契约（认领/防撞车的载体）

## 6 值得借
- **Flow / Crew 分层：确定性骨架 + 仅步骤内自治** → 补「Plan Lock 后无调度」
- **持久化契约（flow_uuid + method_name → state，每步完成即落盘、可 resume）** → 补「进程死 = run 丢」
- **Task 的 expected_output / 结构化输出 + guardrail 校验点** → 补 Evidence Gate 缺的「可机检期望值」载体
- **委派做成受限工具**（coworker 白名单、**程序裁决执行**）→ 补 Agent 认领 / 防撞车

## 7 不要照搬
- **hierarchical 的 manager 单点裁决**：manager 自行判定任务完成 = 让 Judge 吞异议，破坏约束②③
- **用模型名字符串配置模型**：无 family 异构概念，照搬破坏约束①
- 全框架依赖（pydantic v2 + chromadb + openai + instructor + otel，见 lib/crewai/pyproject.toml）：与「1 人 1 机、反对堆依赖」冲突

## 8 落点
新增模块 `plan_lock_scheduler.py`（Flow 式骨架 + 持久化）＋ team_builder 加委派白名单校验；**不改动 vdc_lite**

## 9 token 成本
**中**。Flow 自身 0 次额外 LLM 调用（纯 Python 步骤）；但 Crew / hierarchical 的 manager 会为每个任务额外产生规划 + 复核调用。

## 10 削弱 VDC 差异化
**否**（只借调度与持久化外壳，异议裁决仍在我们程序里）；**但若照搬 hierarchical 让 manager 判定完成则会削弱**。

## 工程采用条件
- License：MIT（LICENSE 全文实测 + API spdx_id=MIT）
- 活跃维护：release 1.15.22 / 2026-09-16；pushed_at 2026-09-23；维护方 crewAI, Inc.（公司）
- 是否必须引入整个框架：**是**（Flow/Crew 是 crewai 包内类，**Flow 继承 pydantic BaseModel** 并依赖 crewai-core）；但其机制概念可独立复刻
- 能否只借思想/协议/数据结构：**是**（装饰器 DSL、状态落盘契约、delegate schema 均可手写）
- 与 Python 架构耦合：**高**（引其代码即引入 pydantic v2 与 openai 等，Flow 是 BaseModel 子类而非普通 class）；**只借设计则低**

## UNVERIFIED
manager 委派提示词模板源文件（只抓到 manager agent 构造与 en.json 的 role/goal/backstory，未抓到分配任务的 prompt 模板）；task.py 的 guardrail 源码（抓取仅回少量行，未核实）；stars 为单次快照。
