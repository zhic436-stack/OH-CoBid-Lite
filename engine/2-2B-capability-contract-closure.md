# 2-2B Capability Contract Closure（PHASE A 结果）

> 用户 2026-09-28 裁定。**本阶段 `real_provider_calls = 0`，未发 canary #3。**
> STOP code：**`CAPABILITY_TAXONOMY_CONTRACT_GAP`**

## 1. 归责（在任何修复之前写入 immutable）

**分类：`RC-C — CAPABILITY_TAXONOMY_CONTRACT_GAP`**（`results/2-2B-root-cause-ruling.json`）

> capability 的**生产者规则**（Decomposer 词表 = `capability_universe(doc)` = 全体模型能力的并集，
> **role-blind**）与**消费者规则**（dispatch 谓词 = `AVAILABLE + role_eligibility[worker] +
> required_capabilities ⊆ capabilities`，**role-scoped**）**互相矛盾**：
> 词表把 `planning` 作为合法 `required_capability` 提供给 Decomposer，
> 而 registry 中**没有任何条目**能在 worker role 下满足它。

**为何不是其他分类**（逐条机械排除，见 ruling 的 `not_selected`）：
- **RC-A 不成立**：现有 contract **并未**清楚表明 T3 不应要求 planning —— 词表恰恰明确提供了它；
- **RC-B 不成立**：registry 中 `worker_eligible ∧ planning` 的条目数为 **0**（历史从未存在），
  所以不存在"本应被选中却被漏掉"的合法候选 ⇒ 不是编队选择 bug；
- **RC-D 不成立**：objective 自身没有提 capability，冲突根源就是 RC-C 的词表/谓词矛盾；
- **RC-E 不成立**：谓词正确实现了 role-scoped 语义，匹配/归一化无机械错误。

**confidence: high**；**unresolved ambiguity**：作者本意（planning 是 planner-only 的*分解能力*，
还是 worker 可拥有的*任务技能*）无文档可判 —— 需要人工裁定，**本阶段禁止自行决定**。

## 2. T3 provenance（`results/2-2B-T3-capability-provenance.json`）

| 项 | 值 |
|---|---|
| T3 objective | 「仅在 analysis.json 阶段一验收通过后，基于该文件生成包含固定 source_analysis 引用的 execution_plan.json」 |
| T3 required_capabilities | **`[planning, coding, reasoning]`** |
| 为何 coding | 需写出 `execution_plan.json`（文件交付物） |
| 为何 reasoning | 需对 requirements + 组件目录做取舍与依赖排序 |
| 为何 planning | Decomposer 把「制定执行计划」的任务语义直接映射为 capability token，而词表提供了 `planning` |
| planning 来自谁 | **Planner（Decomposer）自己添加**；VDC scheme **未**要求 worker planning |
| locked scheme 是否要求 worker planning | **否**（只在执行链之前被提及 0 次相关约束） |

**观测缺口（登记）**：production path **不持久化 Decomposer 原始文本** ⇒ CC-1 的"原 parser 重放"
只能从**解析后产物**重放（已做，且稳定复现 6 tasks 与 T3 能力）。

## 3. 逐候选淘汰轨迹（`CC-3`，机械复现 `CC-2`）

| model | provider/family | 被淘汰原因 | 缺什么 |
|---|---|---|---|
| `gpt-5.5` | lingyu / openai-gpt | `role_not_worker` | coding |
| `glm-4-flash` | zhipu / zhipu-glm | `role_not_worker` | coding, planning, reasoning |
| **`deepseek-chat`** | deepseek / deepseek | **`missing_capabilities`** | **仅 `planning`** |
| `glm-5.3` / `glm-4.6` / `gpt-5.6` / `gpt-5.4` / `gpt-5.2` | — | `status_not_AVAILABLE` | — |

`planning` holders = `[gpt-5.5, gpt-5.6]`；**worker-eligible 的 planning holder = `[]`**。
词表（producer）**包含** `planning`；谓词（consumer）**要求** role=worker ⇒ 结构性无解。

## 4. 未做任何修复

`pre_registered_production_files_to_modify = []`。**未**改 registry / Team Builder /
capability gate / task contract / checker / objective / AVAILABLE 状态。
**未**给 `deepseek-chat` 加 planning，**未**删除 T3 的 planning，**未**把 hard gate 改 soft，
**未** fallback、**未**让 planner 兼 worker。`phase_b_allowed = false`。

## 5. 测试基础设施修复（与根因分开记录，§12）

`test_orchestration.make_env` 原用非 canonical agents map（`registry.enrich`，缺 `agent_id`）。
已改为 **`vdc_run.build_agents(doc, env, team)`**，并在 fixture 缺必需字段时 **fail**，
防止 fake harness 再次掩盖 production contract drift。**这不是** `NO_ELIGIBLE_AGENT` 的根因。

## 6. 验收

| 项 | 结果 |
|---|---|
| `test_capability_contract_2_2B.py`（CT-1..CT-6, CT-11..CT-16 + §12 fixture） | **9 passed** |
| targeted（orchestration + 2-1A closure + wiring） | **53 passed** |
| 全量回归 | **430 passed**（421 + 9 CT，**无旧测试破坏**） |
| 2-2 / 2-2A 关键 artifact hashes | **byte-identical 未变**（CT-17） |
| `D:\OH-CoBid-Lite` | HEAD `121f9506…` 未变，**本阶段 0 写入**（CT-18） |
| `real_provider_calls` | **0** |
| registery / team_builder mutation | **无** |

**CT-7/CT-8（RC-A 专用）、CT-9（RC-B）、CT-10（RC-E）不适用**（分类为 RC-C）。

## 7. 结论与停机

**STOP：`CAPABILITY_TAXONOMY_CONTRACT_GAP`。** 未生成 2-2B freeze、未发 canary #3。
§9 RC-C 要求下一步是 **contract closure**（明确 `planning` 的正式定义、role scope、
producer/consumer rules、validation rules，并用 tests 固化），
但**不得在同一阶段一边发明 contract 一边用真实 canary"证明它"** ⇒ 等人工裁定。
**未执行**下一主线；`NEXT_MAINLINE_CANDIDATE = COMPETITION_EVIDENCE_CLOSURE` 仅登记。