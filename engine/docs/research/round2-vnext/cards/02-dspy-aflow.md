# 卡 02 · DSPy + AFlow —— AI 公司如何离线变聪明

**证据等级**：机制条目 = **SOURCE VERIFIED**；外部 `gepa` 包内部与 AFlow README = **UNVERIFIED**

## 1. 真正解决什么问题

把「跑过的真实任务」变成**离线候选 artifact**，由 benchmark + 硬门决定能否上岗；**生产在线永不修改自己的 system prompt**。AFlow `run.py:85-96` 已经证明这在工程上可行：优化器模型与执行模型分离。

## 2. 核心机制（源码路径:类/函数）

- DSPy **BootstrapFewShot** `dspy/teleprompt/bootstrap.py:36`｜`_bootstrap:148`、`_bootstrap_one_example:182`：metric 判 success(:205-212)，**只有成功 trace 才变 demo**(:223-231)，失败样本另立 `self.validation`(:173)；`max_bootstrapped_demos=4 / max_labeled_demos=16 / max_rounds=1`(:42-45)。
- DSPy **MIPROv2** `mipro_optimizer_v2.py:60`｜`AUTO_RUN_SETTINGS` light n6/val100、medium n12/val300、heavy n18/val1000(:46-50)；`_estimate_lm_calls:353` 给出显式预算公式（prompt 模型 = 10 摘要 + 候选×predictors + (predictors+1)；task 模型 = minibatch×trials + valset×full_evals，:388-397）；需 `optuna`（`_import_optuna:28`）。
- DSPy **GEPA** `gepa/gepa.py:193`｜预算三选一 `max_metric_calls` / `max_full_evals` / `auto`(:451)；`reflection_lm` 必填(:465)；`candidate_selection_strategy="pareto"`、`skip_perfect_score`、`use_merge/max_merge_invocations`(:411-421)；`auto_budget:515` 由 predictors×candidates 推 trials。
- **GEPA 反馈环** `gepa_utils.py:76` `ScoreWithFeedback{score, feedback, objective_scores}`；`DspyAdapter.make_reflective_dataset:352` 逐 predictor 组反思样本，**优先取 FailedPrediction**(:392-401)。
- **AFlow 主循环** `scripts/optimizer.py:69/118`：`get_top_rounds → select_round`（`data_utils.py _compute_probabilities` α=0.2、λ=0.3 分数加权采样父代）→ LLM 只产**一处**修改 `GraphOptimize{modification, graph, prompt}`(:25) → `experience_utils.check_modification` 拒绝重复尝试 → 评估 → `update_experience`；早停 `convergence_utils.py:68 check_convergence(top_k=3, consecutive_rounds=5)`。
- **AFlow 的代价盲区** `run.py:85-96`：`--opt_model_name`(claude-3-5-sonnet) ≠ `--exec_model_name`(gpt-4o-mini)；`evaluator.py:37 graph_evaluate` 返回 `(avg_score, avg_cost, total_cost)`，但 `data_utils._load_scores:171` **只按 score 均值排序 —— cost 被记录却从不参与选择**，正是「只优化成功率 → token 爆炸」的现成实例。

## 3. 实际访问过的 URL + 文件

- https://api.github.com/repos/FoundationAgents/AFlow/git/trees/main?recursive=1
- https://raw.githubusercontent.com/FoundationAgents/AFlow/main/ ：`run.py`、`scripts/optimizer.py`、`scripts/operators.py`（ScEnsemble / Review / Revise / MdEnsemble / Test / Programmer，Test 真 exec 代码 :265-331）、`scripts/evaluator.py`、`benchmarks/benchmark.py`、`scripts/prompts/optimize_prompt.py`、`scripts/optimizer_utils/{data_utils, experience_utils, graph_utils, convergence_utils}.py`
- https://api.github.com/repos/stanfordnlp/dspy/contents/dspy/teleprompt
- https://raw.githubusercontent.com/stanfordnlp/dspy/main/ ：`dspy/teleprompt/bootstrap.py`、`random_search.py`、`mipro_optimizer_v2.py`、`gepa/gepa.py`、`gepa/gepa_utils.py`、`gepa/instruction_proposal.py`、`dspy/evaluate/evaluate.py`、`dspy/utils/saving.py`

## 4. 可借机制（缺口 → 落点）

1. 「只有成功 trace 进样例 + 失败样本另立验证集」 → 补 `run_store` 只记事实、无「可学 / 只验」二分 → `retrospective.py`
2. 「一次一处修改 + 拒绝重复尝试」 → 补 CoBid 完全没有的防重复犯错机制 → `offline_optimizer.py` 候选注册表
3. 「预算先声明 + 调用量公式」 → 补离线优化无上限烧 token 的风险 → `offline_optimizer.py` 无 `max_metric_calls` 即拒跑
4. 优化模型 ≠ 执行模型 → 补「优化器与生产同模型 = 自我强化」→ 优化器用独立 family 提案
5. `ScoreWithFeedback` 逐组件反思（优先失败片段）→ 补 ledger 只有原始条目、无失败归因 → `retrospective.py` 产出 per-artifact 反思包

## 5. 不借机制

- GEPA / optuna 是实依赖（第三方包）→ 只借形状，不引依赖；
- AFlow 用 LLM 改写 `graph.py` 源码并 import 执行（`WORKFLOW_TEMPLATE`）→ 生成可执行代码且无 invariant 门，**破坏 I3/I6**（裁决权漏到模型）；
- AFlow `format_experience` 把 success 与 failure 都写成 "Absolutely prohibit" → 经验表述含混；
- 拿 `objective_scores` 当最终裁决 → 分数只能排序，不能替代 Evidence Gate（**违反 I2/I3**）。

## 6. 与 CoBid 当前状态的差距

无 run→数据集抽取器；`workflow_fingerprint` 有但无版本目录 / rollback；无候选 → benchmark → promotion 通道；无 `(objection.kind, role, family)` 失败聚合。

## 7. token 影响

**离线高、生产零** —— 优化器新增 LLM 调用（必须声明预算，默认 light）；生产路径调用次数不变（promotion 只换 artifact 文本，不改调用次数），Context Pack 变小后生产 token 预期下降。

## 8. 异构性影响

风险最大，故写成代码级禁令：候选空间只含 intake 规则 / DAG 模板 / Context Pack 组成 / Repair Ticket 模板，**不含 Agent Role 与 family 适配器正文**；benchmark 把「family 分歧度」设为**硬非回归约束**（分数涨而分歧降 → 拒）；优化器自身用独立 family，避免单族自我强化。

## 9. 落到 CoBid 哪个模块

新增 `retrospective.py`（Run History → Retrospective Dataset）、`offline_optimizer.py`（候选生成 + 预算 + 去重）、`workflow_registry.py`（workflow version + checksum + rollback）；复用 `run_store.py` / `workflow_fingerprint`；`registry.py`、`planner_dispatch.py`、`review_gate.py` 只读消费候选，**硬门一行不动**。

## 10. UNVERIFIED 清单

- 外部 `gepa` 包内部（Pareto 前沿、merge、reflective mutation 真实实现）：未读源码。
- AFlow README / 论文称 MCTS：本次未读 README；仓库文件树无 MCTS 模块、实际父代选择是分数加权采样（SOURCE VERIFIED 部分）→「是否用过 MCTS」UNVERIFIED。
- `objective_scores` 是否真参与 GEPA 选择：选择逻辑在外部包，UNVERIFIED。
- AFlow `workspace/*/results.json` 实例（cost 是否真落盘）：抓取失败，UNVERIFIED。
- **历史校准**（success rate / validated objection rate / false objection rate / repair success rate / protocol compliance / token efficiency）：**两者源码中均无现成实现** → 属需自造；其唯一合法用法是**候选排序与 intake 提示等 soft signal**，永不进入 `registry.availability` / `role_eligibility`、`planner_dispatch` 硬门、Evidence Gate。
