# 04 · OpenHands（研究卡片，原文归档）

- 官方地址：https://github.com/OpenHands/OpenHands（`All-Hands-AI/OpenHands` 已重定向至此）｜License: **MIT**（两仓 LICENSE 均实抓）
- ★88,975（GitHub API 实抓，2026-09-23）｜维护：All Hands AI（公司）+ 社区；SDK 最近 release v1.49.5；pushed_at 2026-09-23
- ⚠️ 子代理报告「现名 Agent Canvas」，**这条只出现一次、未二次复核，引用时需再确认**

## 1 解决什么问题
让 Coding Agent 在有隔离的 workspace 里实际运行命令/改文件，并把全过程作为**可回放事件流**服务化。

## 2 核心机制（均实抓源码）
- **事件流**：`openhands-sdk/openhands/sdk/event/base.py`（Event / EventID / ROOT_PARENT_ID / LLMConvertibleEvent）+ `sdk/conversation/event_store.py`（EventLog：**一事件一文件、parent 链 path_to_root、.eventlog.lock**）
- **并行防撞车**：`sdk/conversation/resource_lock_manager.py`（按资源 key 加 FIFO 锁、**排序获取防死锁**、file 30s / terminal 300s 超时）
- **命令执行**：`openhands-tools/openhands/tools/terminal/impl.py`（tmux 会话池、_execute_pooled、interrupt、_mask_observation）
- **文件编辑**：`openhands-tools/openhands/tools/file_editor/impl.py`（old_str/new_str 精确替换）
- **沙箱 workspace**：`openhands-workspace/openhands/workspace/docker/workspace.py`（_start_container/_wait_for_health/pause/resume/cleanup）+ agent_server/docker_runtime/{provisioning,registry,proxy}.py
- **持久化**：`agent_server/persistence/store.py`（_atomic_write_json + fcntl/msvcrt 文件锁）；事件广播 `pub_sub.py`（PubSub / MaxSubscribersError）

## 3 实际抓取的 URL
https://github.com/OpenHands/OpenHands ｜ https://raw.githubusercontent.com/OpenHands/OpenHands/main/docs/architecture/ARCHITECTURE.md ｜ https://github.com/OpenHands/software-agent-sdk/releases ｜ https://raw.githubusercontent.com/OpenHands/software-agent-sdk/main/openhands-sdk/pyproject.toml ｜ https://raw.githubusercontent.com/OpenHands/OpenHands/main/LICENSE

## 4 我们已有
gateway.py（模型调用层 ↔ 它的 LiteLLM 封装位）；vdc_run.py（↔ 其会话编排位）；异构/异议/Lock，**无对应**。

## 5 我们缺、它能补
Worker 执行层（sandbox / workspace / 命令 / 编辑）；跨进程持久化与失败恢复；并行施工认领与防撞车；可回放的事件日志。

## 6 值得借
① **resource_lock_manager 的资源锁 + 排序获取** → 补「并行施工防撞车」（**Python 原生，比 Cumora 的 SQL rowCount 更贴近我们的技术栈**）
② **EventLog 一事件一文件 + parent 链 + 长度标记重同步** → 补「跨进程持久化 / 进程死恢复」
③ TerminalExecutor 池化会话 + 超时中断 + 输出掩码 → 补 Worker 命令通道
④ DockerWorkspace 生命周期接口（start / health / pause / resume / cleanup）→ 补 workspace 抽象（**照接口自实现，不引 Docker 依赖**）

## 7 不要照搬
① 整套 Agent Server + REST + 前端订阅（1 人 1 机不值当）
② litellm / pydantic / fastmcp 全家桶（openhands-sdk pyproject 实抓：pydantic>=2.12.5、litellm、fastmcp，**Python>=3.12**，违背「反对堆依赖」）
③ **用事件流回放决定执行许可** → 会动摇硬约束③（execution_allowed 必须由程序判 blocking 异议）

## 8 落点
新增模块 `workspace.py` / `event_log.py` / `resource_locks.py`；**gateway.py 不动**。

## 9 token 成本
**低**，锁 / 事件日志 / 池化终端 / 沙箱均 0 次额外 LLM 调用，只增加磁盘 IO。

## 10 是否削弱 VDC 差异化
否，它没有 Objection Ledger / Evidence Gate / LOCK_DISPUTED 语义。

## 工程采用条件
- License：MIT（两仓 LICENSE 实抓）
- 活跃维护：SDK 最近 release v1.49.5；仓库 2026-09 仍在提交（pushed_at 2026-09-23）；维护方 = All Hands AI（公司）+ 社区
- 是否必须引入整个框架：**否**，机制分在独立发行包（openhands-sdk / -tools / -workspace 各有 pyproject）；**但资源锁与事件日志在 openhands-sdk 内，独立取用要连 pydantic 基类一起带**
- 能否只借思想/协议/数据结构：**是**，锁策略、事件文件格式、workspace 生命周期都可照设计自实现
- 与 Python 架构耦合：**高**，要 Python>=3.12 + pydantic2 + litellm + fastmcp；我们无异步 / 无 pydantic / 无容器，直接依赖 = 整套引入

## UNVERIFIED
docs.openhands.dev 的具体锚点页（只抓到首页 /sdk）；release 具体发布日期（只抓到 v1.49.5 changelog 文本）；"并行 tool execution" 仅在 local_conversation.py 注释中见 thread 相关描述，未找到独立官方文档锚点；"现名 Agent Canvas" 未二次复核。
