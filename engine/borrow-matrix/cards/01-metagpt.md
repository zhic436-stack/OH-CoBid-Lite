# 01 · MetaGPT（研究卡片，原文归档）

- 官方地址：https://github.com/FoundationAgents/MetaGPT ｜License: **MIT**（LICENSE 首行 "The MIT License"，Copyright (c) 2024 Chenglin Wu）
- ★70,576 / fork 8,962（2026-09 抓取）｜releases 页可见 v0.8.2 / v0.8.1(Latest) / v0.8.0；发布者 geekan、better629、garylin2099
- **pushed_at = 2026-01-21**（相对 2026-09 已约 8 个月无推送 → 活跃度信号偏弱，引用时注明）

## 1 真正解决什么问题
把「一行需求 → 文档/代码」的软件公司 SOP 固化成**角色流水线**，替代无结构的多 Agent 闲聊。

## 2 核心机制（均带源码路径）
① **Role 反应循环** `_observe/_think/_act/_react` — `metagpt/roles/role.py`
② **共享环境消息总线** `publish_message` + history — `metagpt/environment/base_env.py`（class Environment）
③ **出版物式交接**：Message(cause_by/sent_from/send_to) + Document — `metagpt/schema.py`；产物落盘（`actions/write_prd.py` 的 `_save_competitive_analysis`、`actions/design_api.py` 的 `_save_data_api_design/_save_seq_flow`）
④ **任务 DAG 分解与拓扑排序**：`Plan._topological_sort` + `Task.dependent_task_ids` — `metagpt/schema.py`；WriteTasks — `metagpt/actions/project_management.py`
⑤ **状态存档与成本闸**：`Team.serialize/deserialize` + `serialize_decorator` — `metagpt/team.py`；`CostManager` + `Team.invest/_check_balance` → `NoMoneyException` — `metagpt/utils/cost_manager.py`
⑥ **Worker 执行**：`RunCode.run_script/_install_requirements`（subprocess）— `metagpt/actions/run_code.py`

## 3 抓取过的证据
raw.githubusercontent.com/FoundationAgents/MetaGPT/main/ 下的 LICENSE、requirements.txt、setup.py，以及 metagpt/{team.py, schema.py, llm.py, roles/role.py, roles/project_manager.py, roles/engineer.py, environment/base_env.py, actions/__init__.py, actions/write_prd.py, actions/design_api.py, actions/project_management.py, actions/run_code.py, utils/cost_manager.py, provider/base_llm.py}；docs.deepwisdom.ai 介绍页；releases 页

## 4 我们已有
team_builder（组队）、vdc_lite（异议闭环）、gateway（模型调用）、registry、vdc_run（集成）。

## 5 我们还缺（它能补的）
Plan Lock 之后的任务分解与调度；跨进程持久化状态与失败恢复；Worker 执行层（subprocess / 工作区）；任务认领与防撞车。

## 6 值得借
- **Plan/Task + dependent_task_ids + _topological_sort** → 补「Lock 后分解与调度」
- **Team.serialize/deserialize**（model_dump + 写 team.json）→ 补「跨进程持久化与失败恢复」
- **Message 的 cause_by / sent_from / send_to 三元路由** → 补「任务认领 / 防撞车」的定向投递
- **RunCode 的 subprocess + requirements 安装** → 补「Worker 执行层」

## 7 不要照搬
- **全体共用一个无界 history 总线**（保序但无盲审）→ **直接破坏我们 Critic 互不可见**，等于把反信息级联的设计拆掉
- **固定角色流水线 / Code = SOP(Team)** → 会替换掉 VDC 的异议裁决，等于重写
- **Review 类动作**（WriteCodeReview / DesignReview / WritePRDReview）是**乐观单人复核、无 blocking 门禁** → 照搬会架空硬约束②③

## 8 落点
team_builder（分解与认领）+ 新增模块（plan_lock/decompose、run_store 持久化）。

## 9 成本
**中**。排序 / 存档 / 路由本身 0 次额外 LLM 调用；但 WriteTasks 式分解需 1 次 Planner 调用。

## 10 削弱 VDC 差异化
否。它没有异议账本、盲审、证据门；只提供骨架。

## 工程采用条件
- License：MIT（LICENSE 实测）
- 活跃维护：v0.8.x 系列；社区 + 公司团队发布；**pushed_at=2026-01-21（约 8 个月无推送）**
- 是否必须引入整个框架：**是**——机制与 metagpt 包运行时强绑定（Action/Role/Environment/Context + pydantic），**无独立可用的子包**
- 能否只借思想/协议/数据结构：**是**——Plan/Task DAG、Message 三字段路由、serialize 存档都能纯自实现
- 与 Python 架构耦合：**高**——requirements.txt 需 pydantic>=2.5.3、aiohttp、openai、tenacity、lancedb、faiss_cpu、qdrant-client、semantic-kernel、grpcio 等，且代码全 async

## UNVERIFIED
releases 的具体发布日期（页面抽取未含日期）；api.github.com/.../releases 因公共 IP 限流未取到（改用 releases HTML 页）；仓库是否有官方公司实体（README 仅提 MGX/mgx.dev，未核实法人）。
