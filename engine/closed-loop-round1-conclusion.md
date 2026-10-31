# 第一条真实跑通：两次真实运行 vs 预登记判据

> 原名：`闭环验证-第一轮结论.md`（2026-11-01 改名为 ASCII，内容未变）

判据见 `bug_run1_criteria.md`（跑之前写死）。原始结果：`bug_run1.json` / `bug_run2.json`。
机器核查器：`sandbox/check_port_fix.py`；命令证据：`python sandbox/check_port_fix.py`。

## run1（12 次调用）， 失败，但暴露了 3 个真缺陷
- 组队：planner=gpt-5.5(openai-gpt) / critic=deepseek-chat(deepseek) / verifier=glm-4-flash(zhipu-glm) → C1 PASS
- 终态：LOCK_DISPUTED，grade=UNVERIFIABLE，execution_allowed=True
- **缺陷 1（我的设置错误）**：任务书只给了文件路径、没贴工件本体。Planner 明说
  "由于当前未提供 port_util.py 的实际内容，无法判断现有实现是否已经满足需求" ， VDC 的
- **缺陷 2（协议 bug，run1 收敛失败的真正根因）**：`SYS_CRITIQUE` 从未定义异议 JSON 的字段名，
  deepseek-chat 自造字段 → `critique_round` 用 `it.get("claim","")` 取到 4 个空字符串 →
  修订提示词里塞进 4 条空 claim → 修订必然无效 → 双向空转到 max_repair_rounds。
- **缺陷 3（协议空缺）**：`evidence_execute` 虽然收到 `scheme`，但 `kind=command` 分支从不使用它，
  命令只能对"世界"断言、不能对"当前方案"断言 ， 证据永远不会随方案变化，也就永远无法从
  fail 翻成 pass。已加最小改动：执行为命令证据前，把当前方案落盘到 `ROOT/_vdc_scheme.txt`。
- 附带观察：glm-4-flash 在 `evidence_result.passed=True` 时仍判 VALIDATED（证据对判定没有约束力）。

## run2（5 次调用）， 机制打通，但没走到修订段
- 组队同 run1 → C1 PASS
- 终态：**LOCK_RESOLVED**，execution_allowed=True，**grade=REVIEWED**
- C2 PASS：3 条真实异议，claim 非空且有 affected_part（缺陷 2 已修好）
- C3 部分 PASS：O-0002 提议 `kind=command`，Evidence Gate 接受并**真实执行**，
  当前方案上 5/5 行为断言通过（`executed=True, passed=True, exit_code=0`）
- **C4/C5/C6 FAIL**：没有任何异议进入 VALIDATED ， 因为 **Planner(gpt-5.5) 第一轮就自己改对了 port=0**，
  方案里不存在缺陷，机器核查直接通过，于是 3 条异议全部被证据驳回（REJECTED）。
- C7 PASS；**C8 FAIL**：3 条异议里 2 条是 `evidence.kind=none` ， 它们攻击的是
  "需求没规定非法端口（-1/65536）该怎么处理，所以你的 ValueError 超出需求"，
  这类**规格缺口型异议没有机器证据可用** → 硬约束② 按设计拒绝给出 VERIFIED。

## 结论（带条件限定）
- 已被真实模型验证：异构组队 / 盲审互不可见 / 异议 schema 解析 / Evidence Gate 真实执行机器命令 /
  Verifier 判定被原始证据约束（证据与异议相反时必须 REJECTED）/ LOCK_RESOLVED。
- **尚未被验证：`VALIDATED → 定向修订 → RESOLVED` 这一段。**
- 未走到的原因不是机制坏了，而是**这个 bug 对 gpt-5.5 不构成挑战**。
- 要拿到那一段只有两条路：① 换成 L1 便宜档真意（deepseek-chat 起草 + gpt-5.5 审查）；
  ② 换一个第一稿确实容易写错的任务。两条都需要拍板，不自行重跑。
