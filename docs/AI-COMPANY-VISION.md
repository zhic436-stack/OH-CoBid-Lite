# AI 公司设计纲要

> **本文不含任何数字。** 这是刻意的：愿景文档最容易被超售，
> 而项目历史上两次编造（0.167/0.833、把恒等式当发现）都发生在这一层。
> 所有可核实的数字指向下面的出处，本文只讲「为什么这样设计」。

## 1 为什么需要异构

多模型的价值不是「更聪明」，而是**错误分布不同**。
同一个模型扮演三个角色，会在同一个地方犯同一个错——**盲区属于模型，不属于角色**。
交叉检查的前提是检查者与被检查者可能看见不同的东西；同源模型看不见。

有一条可核实的结构性事实：在本项目里，三个 Agent 的作答提示词**本来就不同**——
代码给每个 Agent 配了不同的本机上下文描述（`src/ohcobid/experiments/factory.py` 的
`DEFAULT_LOCAL_CONTEXTS`），再连同设备标识一起拼进提示词
（`src/ohcobid/agents/agent.py` 的 `build_prompt`）。

但「输入不同」不等于「判断不同」。后者需要实验，见
[`HETEROGENEITY-RESULT.md`](architecture/HETEROGENEITY-RESULT.md)（n 很小，只到方向性强度）。

**同质化为什么致命，一句话**：
**一个模型分饰多角，等于把同一个错误复制三份，再让它们互相复核。**

### 质量口径（只看出处，本文不复述）

主实验的质量差**不显著**，且差异集中在单一任务类别。
完整数字与置信区间见 [`PER-CATEGORY-BREAKDOWN.md`](PER-CATEGORY-BREAKDOWN.md)
与 [`PER-TASK-MATRIX-AND-ABLATION.md`](PER-TASK-MATRIX-AND-ABLATION.md)。

**本项目不主张质量优势。** 主张的是：质量相当的前提下，**成本结构**与**错误可见性**的差别。

## 2 为什么不能让 AI 打起来

多方协商的失败不是达不成共识，是三种病：**无限循环**（反驳没有终点）、
**权威压制**（最会说的赢）、**假共识**（为了收敛而妥协）。
**病根相同：协商过程交给了模型自己。**

程序侧约束是一个药方治三种病：

- **防无限循环**：协议是单向状态机——竞价一轮、校验一次、锁定，状态图里**没有回头路**。
  rebid 不是被禁止，是**不存在这条路径**。
- **防权威压制**：谁执行由分数决定，分数来自校准后的竞价，**由程序计算**，
  口才不进入分配函数。校验者只能输出 PASS / OBJECTION / DISPUTED 并附证据，不能改写答案。
- **防假共识**：系统里没有需要伪造的东西。分歧不必抹平成一致，它以异议标记挂在结果上下发。
  **没有共识环节，就没有假共识。**

**这些约束不是纸面设计**：协商消息已在真实跨节点链路双向跑通。
证据见 [`CROSS-NODE-EVIDENCE.md`](evidence/CROSS-NODE-EVIDENCE.md)。

 **边界**：跑通的是**传输层**（两个 QEMU 节点之间的桥级收发）。
**Agent 级跨节点没有做** —— 两个节点上没有 Agent，Agent 消息全程 loopback。
见 [`ADAPTATION-EVIDENCE.md`](evidence/ADAPTATION-EVIDENCE.md) 第 3a / 3b 格。

## 3 错误发生时为什么不停线

一次异议就停下等人，AI 公司的效率不如一个人。机制是「**错误被处理，但不拦路**」：

- **记下**：每个任务留完整 trace，异议进记录，执行者历史成功率更新，下次竞价被压低。
  **【机制已实现，该收益未测】**
- **隔离**：结果带状态位下发（`lock` / `lock_disputed`），下游看得见标记，
  **错误不会静默传播**。
- **转交**：`lock_disputed` 的结果进复核队列按新任务处理，原任务已 Lock 关闭。
  **【设计中——复核队列尚未实现】**

**错误可见性的证据来自独立的故障注入实验**——注入器与评分器**不同源**，避开恒等式。
数据与**预注册边界**见 [`fault_injection` 结果](../results/fault_injection_v1/verdict.json) 与
[`CORRECTION-UNDETECTED-RATE.md`](CORRECTION-UNDETECTED-RATE.md)。

 **预注册的边界原文**（跑实验之前写下的）：
「本实验只支持一句结论：**有效反对可以阻止未经解决的问题进入 Lock**。
**不得表述为「VDR 保证正确性」**。」

## 4 省 token 不是抠门

**token 成本在画架构图时就定了，不在写 prompt 时。** 压缩 prompt 省零头，砍掉调用省整笔。
一次协作里，竞价由程序按 capability 计算，分配由规则裁决，校验由代码执行——
**只有「干活」这一步模型不可替代**。

 **不得省略的前提**：这个成本优势**直接来自「Bid 不走模型」这个设计选择**。
如果把 Bid 也交给模型，调用次数与 token 都会上升，优势会缩小但不消失。
两种口径的完整对比见 [`COST-LATENCY.md`](COST-LATENCY.md)。

**记住这句**：**最便宜的调用，是不发生的那次。**

## 5 一句话定义

**一家由程序当管理层、异构 AI 当员工的公司。**

---

## 附一：本文的数字策略

本文**不含任何数字**，这是刻意的。

理由：这是**唯一一份会复述别处数字**的文档。每复述一次，就多一个可能失同步的副本——
而项目历史上两次编造（旧 WORKLOG 里的 0.167/0.833、把「漏检率 0」当发现）
都发生在这种「愿景/叙事层」的文档里。

**规则**：本文只讲为什么这样设计；要数字，去下面这几份：

| 要什么 | 去哪里 |
| --- | --- |
| 六组方法对比（成功率/tokens/调用/耗时） | [`HARD20-FIVE-ARM.md`](HARD20-FIVE-ARM.md) |
| 异构实验（分歧度、成功率、执行且错误） | [`HETEROGENEITY-RESULT.md`](architecture/HETEROGENEITY-RESULT.md) |
| 成本与延迟 | [`COST-LATENCY.md`](COST-LATENCY.md) |
| 按任务类别拆分 / 置信区间 | [`PER-CATEGORY-BREAKDOWN.md`](PER-CATEGORY-BREAKDOWN.md) |
| 逐题矩阵与消融 | [`PER-TASK-MATRIX-AND-ABLATION.md`](PER-TASK-MATRIX-AND-ABLATION.md) |
| 鸿蒙适配五列表 | [`ADAPTATION-EVIDENCE.md`](evidence/ADAPTATION-EVIDENCE.md) |
| 跨节点传输证据 | [`CROSS-NODE-EVIDENCE.md`](evidence/CROSS-NODE-EVIDENCE.md) |
| 恒等式更正 | [`CORRECTION-UNDETECTED-RATE.md`](CORRECTION-UNDETECTED-RATE.md) |

## 附二：本文与 v1 的差异

| 项 | v1（已废弃） | v2（本文） |
| --- | --- | --- |
| 数字 | 多处引用（含编造的 0.167/0.833） | **零数字**，全部指向出处 |
| 异构 | 用旧 WORKLOG 的编造数字 | 只讲结构事实（`DEFAULT_LOCAL_CONTEXTS`）+ 指向实验 |
| 漏检率 | 当卖点 | 只讲流程保证，指向更正文档 |
| 边界 | 未标 | 跨节点只到传输层 / 复核队列未实现 / 收益未测，逐条标出 |
