# Demo Plan V1

> 严格服从 `demo-truth-boundary.json`。屏幕上任何 SIMULATION 内容必须标注 `SIMULATION`。
> Demo 讲一个完整故事，而不是随机敲命令。

## 演示目标（观众应该记住的一句话）

> 一个任务进入系统后，**异议如何产生、证据如何裁决、计划如何成锁、执行如何受控**。

## 分层标识（必须上屏）

| 标识 | 含义 | 本 demo 中的内容 |
|---|---|---|
| `LIVE` | 现在真的在跑 | 协作内核确定性控制链、工作板状态机、validator 契约测试（含负例） |
| `RECORDED REAL` | 已有真实运行证据，录屏播放 | 冻结 canary 的真实调用台账、VDC 控制门、Planner+admission、首层 Worker（T1） |
| `ARCHITECTURE VISUALIZATION` | 架构演示，非运行 | 四层架构图、三层 OpenHarmony 关系、权限边界图 |
| `SIMULATION` | 模拟演示 | 任何端到端 OpenHarmony 执行流程（**必须标注 SIMULATION**） |

**禁止**：把 host relay、validator 契约测试、架构动画当作真实跨设备通信/原生执行。

---

## 主路径（约 7 分钟）

**场景**：给定一个需要多步执行的任务（示例：为某设备协作场景生成并验证一个交付物）。

1. **任务进入**（`LIVE`）：任务提交，进入 VDC。
2. **候选 + 盲批判**（`LIVE`）：Proposer 出方案；两位**异构家族** critic **同轮互不可见**地出异议。
   → 指出台上：critic 之间没有互相看到推理。
3. **证据门控**（`LIVE`）：对一条异议做 `evidence.kind = none` 演示 ——
   **该异议永不 VALIDATED**。再给一条带证据的异议，展示判定差异。
4. **失败路径（必演）**（`LIVE`）：
   **阻塞异议 + 证据不足** → `LOCK_DISPUTED` → **`execution_allowed = false`，执行被拒绝**。
   → 解说词："这就是我们不投票的原因——多数不能裁定真值，只有证据能。"
5. **修复后通过**（`LIVE` 或 `RECORDED REAL`）：补足证据 → 有界修复 → `LOCK_RESOLVED`。
6. **计划成锁**（`LIVE`）：分解 → 确定性校验 → Plan Lock（展示 `DISPATCH_INVALID` 分支如何阻断）。
7. **执行控制**（`LIVE` + `RECORDED REAL`）：
   Workboard 状态机 → Resource Lock → Worker 领取（**权威 claim 在 Worker**）→
   交付物提交 → **Review Gate 裁决**。
   → 展示"Worker 说完成 ≠ DONE"：演示一次**交付物为空被程序打回**。
8. **收尾**（`ARCHITECTURE VISUALIZATION`）：三层 OpenHarmony 关系图，
   明确标注 Layer 3 = `NOT YET PROVEN`。

---

## 时间分配建议

| 段 | 时长 | 类型 |
|---|---|---|
| 问题与洞察 | 40s | 讲述 + 图 |
| VDC 盲批判 + 证据门控 | 2m | LIVE |
| **失败路径（LOCK_DISPUTED）** | 1m | LIVE |
| 计划成锁 + 执行控制 | 2m | LIVE |
| 真实 provider 观察记录 | 1m | RECORDED REAL |
| 边界声明 | 40s | 讲述 |

---

## 现场风险预案

- **网络/模型不可用** → 全部走 `RECORDED REAL` + `LIVE` 离线确定性链，**不临时改用 host relay**。
- **被问"这是真的在 OpenHarmony 上跑吗？"** → 统一口径：
  「**不是**。今天演示的是协作内核与执行控制；OpenHarmony 侧我们完成的是适配层工程资产，
  native 端到端执行尚未被证明。」（见 `JUDGE-QA-V1.md` Q1）
- **任何不确定的现场操作** → 宁可标注 `SIMULATION`，也不含糊过去。
