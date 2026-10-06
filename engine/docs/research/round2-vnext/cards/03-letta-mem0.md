# 卡 03 · Letta + Mem0 —— 四层记忆，但不能把团队同质化

**证据等级**：**SOURCE VERIFIED** = mem0 `memory/main.py`、`configs/prompts.py`、letta-code `src/memory-constraints.ts` / `memory-frontmatter.ts` / `memory-confinement.ts`；**README ONLY** = letta-ai/letta README；其余见第 10 条。

## 1. 真正解决什么问题

让团队跨 run 积累经验，同时保证「一个模型犯错」不会变成「全体模型收到同一 prompt 补丁」。

## 2. 核心机制

- `mem0/memory/main.py::_add_to_vector_store`：V3 三阶段管道 —— Phase 0 `self.db.get_last_messages(session_scope, limit=10)`；Phase 1 `self.vector_store.search(top_k=10)` **先检索已有记忆**；Phase 2 单次 `llm.generate_response`（`ADDITIVE_EXTRACTION_PROMPT`；失败 `raise LLMError`，不再静默 `return []`）。
- 同文件：`uuid_mapping[str(idx)] = mem.id`，注释 "Map UUIDs to integers (anti-hallucination)"。
- `mem0/configs/prompts.py`：对每条新事实做 **ADD / UPDATE / DELETE / NONE** 四选一，UPDATE 须回填 `old_memory`。
- `letta-code/src/memory-constraints.ts::validateMemoryTreeConstraints`：**硬字符预算** `maxFileCharacters`、`maxCoreMemoryCharacters`、`fileCharacterLimits[]`（glob→正则）、`maxDepth`，超限**只报错不截断**；v2 布局要求每级目录有 `MEMORY.md` 索引。
- `letta-code/src/memory-frontmatter.ts`：显式区分「变更提议的内容」与可信 `previousContent`。
- `letta-code/src/memory-confinement.ts::createMemoryConfinementLauncher`：进程可读宿主、**只能写自己的记忆、不能读写其他 agent 的记忆**；无内核沙箱时抛错（**fail closed**）。

## 3. 实际访问过的 URL + 文件

- https://github.com/mem0ai/mem0/blob/main/mem0/memory/main.py
- https://raw.githubusercontent.com/mem0ai/mem0/main/mem0/configs/prompts.py
- https://api.github.com/repos/mem0ai/mem0/contents/mem0/memory（含 `graph_memory` 未读）
- https://github.com/letta-ai/letta（README 指向 letta-code）
- https://raw.githubusercontent.com/letta-ai/letta-code/main/src/memory-constraints.ts
- .../src/memory-frontmatter.ts
- .../src/memory-confinement.ts

## 4. 可借机制（缺口 → 落点）

1. 写入前先检索 + 四选一判定 → 补「记忆是无去重的追加日志」→ **新增 `memory_store.py`**
2. UUID→整数映射反幻觉 → 补「模型伪造 evidence / 异议引用」→ `vdc_lite.py` 的 evidence 提议解析
3. 硬字符预算 + 目录索引 → 补「P1-C Worker 12288 input 无上界」→ `workspace.py` / `worker_runtime.py` 上下文装配
4. 记忆隔离的执行手段（不可读写他人记忆、无沙箱 fail closed）→ 补「没有记忆隔离概念」→ **新增 `memory_scope.py`**
5. 只信 `previousContent` 的写入前校验 → 补「记忆写入自证」→ `memory_store.py`

## 5. 不借机制

1. Mem0 向量库 / embedding / 图记忆栈：重依赖；且**实体合并会抹平 family 差异**，破坏 I1。
2. Letta unattended memory subagent 自动改写记忆：违反「学习只能离线」，且不满足机器可验证门槛。
3. 模型驱动的 UPDATE / DELETE 合并作用于 Company Memory：低置信会覆盖高置信（已有「最小合规修改」反例）；**CM 只由程序追加 / 标 `superseded`，永不 delete**。

## 6. 与 CoBid 当前状态的差距

目前完全没有记忆层；`run_store` 只有调用台账不是知识；已验证事实与模型声明未做类型分离；记忆无预算（Worker 每步整段重发会更糟）；Objection Ledger 的 RESOLVED / DISPUTED 未沉淀 —— 这是 CM 第一批候选来源。

## 7. token 影响

**中**。新增 LLM 调用 = **+1 次 / 记忆写入批次**（抽取判定），读取侧 0 新增。CM 若整段注入会推高固定区开销，须 **id + 一行摘要**渐进披露。

## 8. 异构性影响

设计上不收敛 —— FM 只注入同 family、RM 只注入同 role、AM 只给自己（借鉴 confinement），CM 禁止含 family 特有表述且要求跨 family 复现。唯一「趋同」是协议层约束（如 JSON 契约），属预期。

## 9. 落到 CoBid 哪个模块

**新增 `memory_store.py`**（四层 + Promotion / Expiry / Provenance）、**新增 `memory_scope.py`**（隔离）；改造 `workspace.py` / `worker_runtime.py`（受预算装配）、`vdc_lite.py`（evidence id 映射）。

### 四层规则

- **Company Memory**：只放已机器验证事实 / 项目确定规则 / 已证工程经验。
- **Role Memory**：Critic 常见审查模式 / Worker 常见执行坑 / Reviewer 常见漏检。
- **Family Memory**：某 family 的协议错误模式与实际表现。
- **Agent Memory**：实例私有经历与状态。

### ① 允许升 CM 的门槛（须全满足）

- **P1** 有机器可判证据（validator_pass + ground_truth_correct，引 Evidence Gate / 完成契约事实字段）；
- **P2** 至少 **2 个不同 family** 独立复现同一结论；
- **P3** 不含任何 family 特有表述或提示词文本，只能抽象为契约 / 字段 / 校验规则；
- **P4** 带明确 scope + 到期时间；
- **P5** 模型只能提议，程序写入（同 Evidence Gate，保 I3）。

### ② 阻止同质化

- **D1** 单模型犯错**只进 Family Memory，永不进 CM**（P2 挡住「一个模型犯错 → 全体打同一补丁」）；
- **D2** 注入按层分权 + 隔离（letta confinement 的可执行版本）；
- **D3** CM 只允许影响契约 / 校验器 / 任务模板，**禁止直接改写 system prompt**（与「学习只能离线」一致）；
- **D4** 某 family 在某类任务反复失败记为 FM 偏差（diversity signal），**不得据此把它踢出候选池**；
- **D5** 首次独立意见前禁止注入任何他方记忆（盲审扩展到 FM / AM）。

### ③ Expiry

CM 带 `verified_at / expires_at`，过期转 STALE 需重验；被反例推翻则降级到 RM / FM 并标 `superseded_by`，**不删除**；RM / FM 按命中率 + 最后命中时间归档（不注入仍可检索）；AM 必须有 `maxCharacters`，超限显式淘汰而非静默截断。

### ④ Provenance

每条记忆强制带 `source_run_id / step / agent_id / model / family / evidence_ref(checksum) / proposed_by(model) / adjudicated_by(program) / verified_at / scope / supersedes`；注入时带 provenance 行，让下游模型可质疑。

## 10. UNVERIFIED

- Letta 经典 memory blocks / archival / recall API 源码（`letta/schemas/memory.py`、`letta/services/summarizer`）—— 仓库已重构，代码不在公开 repo 根，**未读到**；
- Mem0「90% token 节省 / 91% p95 延迟」未核 arXiv 2504.19413；
- Mem0 `graph_memory.py` 未读（仅目录清单）；
- Letta 上下文压缩阈值源码未拿到。
