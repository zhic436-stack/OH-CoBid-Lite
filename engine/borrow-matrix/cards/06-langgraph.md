# 06 · LangGraph（研究卡片，原文归档）

- 官方地址：https://github.com/langchain-ai/langgraph ｜License: **MIT**（LICENSE 文件 + API spdx_id=MIT）｜★42,179（API 瞬时值）｜版本 1.2.12（libs/langgraph/pyproject.toml）
- 维护：LangChain, Inc.（商业公司）；pushed_at 2026-09-23T14:59:12Z（API 实测）

## 1 真正解决什么问题
把「长时运行的有状态 agent」从进程内控制流，变成**可持久化、可中断、可从任意一步重放**的状态机；进程死了不必从头跑。

## 2 核心成熟机制（均实测源码存在）
- **StateGraph 图构建 API**（节点/条件边/编译）：`libs/langgraph/langgraph/graph/state.py`（StateGraph / add_node / add_conditional_edges / compile）
- **Checkpointer 抽象**（快照/写入/列举）：`libs/checkpoint/langgraph/checkpoint/base/__init__.py`（BaseCheckpointSaver / get_tuple / put / list）
- **本地持久化实现**：`libs/checkpoint-sqlite/langgraph/checkpoint/sqlite/__init__.py`（SqliteSaver）
- **Pregel 执行循环 + 检查点/恢复**：`libs/langgraph/langgraph/pregel/_loop.py`（tick / put_writes / RESUME 常量）、`_checkpoint.py`（create_checkpoint / empty_checkpoint）
- **失败重试与重放**：`libs/langgraph/langgraph/pregel/_retry.py`；**RetryPolicy** 定义在 `langgraph/types.py`（NamedTuple：initial_interval=0.5 / backoff_factor=2.0 / max_attempts=3）
- **动态并行 Send**：`libs/langgraph/langgraph/pregel/_algo.py`（prepare_next_tasks / apply_writes）+ types.py（class Send）
- **HITL**：types.py 的 `interrupt()` / `Command(resume=...)`；文档锚点 docs.langchain.com/oss/python/langgraph/interrupts

## 3 实际抓取的 URL
raw.../main/README.md ｜ raw.../main/LICENSE ｜ raw.../main/libs/langgraph/pyproject.toml ｜ https://docs.langchain.com/oss/python/langgraph/persistence ｜ .../interrupts ｜ https://api.github.com/repos/langchain-ai/langgraph
关键源码：上节 8 个路径（逐个抓取并校验符号存在）

## 4 我们已有
- gateway.py：错误分类 + RETRYABLE + 简单重试 ≈ _retry.py 的一小部分（**无参数化策略**）
- vdc_lite.py：LOCK_RESOLVED / LOCK_DISPUTED 状态机 ≈ 图状态，但**纯内存**
- registry.py：cooldown / DEGRADED ≈ 可用性标记，非重试策略
- vdc_run.py：顺序集成层 ≈ 无并行的"图"
- **无**：checkpoint / persistence、interrupt / HITL、Send / 并行扇出

## 5 我们还缺（它能补的）
跨进程持久化状态与失败恢复；Plan Lock 后的任务分解/调度与并行施工（Send 可作扇出骨架）；人工审批闸（interrupt）。

## 6 值得借
- **「每步落快照 + thread_id 当指针 + 可重放」** → 补「进程死 = run 丢」，落 vdc_run
- **interrupt() / Command(resume) 的「暂停即存、恢复值即返回值」语义** → 补 HITL 审批闸（可挂在 Evidence Gate 前）
- **Send 的 map-reduce 动态扇出** → 补并行施工扇出（**但认领 / 防撞车它不管，要自己加**）
- **RetryPolicy 数据化**（NamedTuple 参数：backoff / max_attempts）→ 补 gateway 的硬编码重试

## 7 不要照搬
- **不用它的运行时 / Graph 抽象重写 vdc_lite**：会把「异议账本」从中心变成图节点副产物，硬约束②「evidence.kind=none 永不 VERIFIED」会被图路由语义稀释
- **不用它的 channel / reducer 覆盖语义做状态合并**：**隐式覆盖与「未解决异议必须显式保留为 disputed」直接冲突**
- 不依赖它的 checkpointer 表结构与序列化（jsonplus / pickle serde）：引入 langchain-core 与 pydantic 会推翻「纯标准库」基线

## 8 落点
新增模块 `checkpoint_store.py`（每步快照 + run_id 指针 + 恢复入口），由 vdc_run.py 接线；interrupt 语义落 vdc_lite.py 的 Evidence Gate 前置人工闸。

## 9 token 成本
**低**。框架本身零模型调用（纯执行 / 持久化）；唯一成本是重放会重跑节点——**若节点内含 LLM 调用会重复计费，需我们自己加「已完成 step 跳过」**。

## 10 削弱 VDC 差异化
否。它管「怎么可靠地跑完」，不管「什么算异议被解决」——判定权仍在我们的程序里。

## 工程采用条件
- License：MIT（LICENSE 原文 + API spdx_id 一致）
- 活跃维护：pushed_at 2026-09-23T14:59:12Z；维护方 LangChain, Inc.
- 是否必须引入整个框架：**否**（但只用 persistence 也不轻——pyproject 声明 langchain-core>=1.4.7、pydantic>=2.7.4、xxhash>=3.5.0，requires-python>=3.10）
- 能否只借思想/协议/数据结构：**是**（「每步快照 + thread_id 指针 + 从最后快照重放」是纯设计，可自己用 sqlite3/json 实现）
- 与 Python 架构耦合：**高**（CPython>=3.10 + langchain-core + pydantic + asyncio 基座全部冲突）

## UNVERIFIED
最新 release tag / release 日期（API 限流 403，只拿到 pushed_at 与仓库元数据）；42,179 星是抓取瞬时值。
