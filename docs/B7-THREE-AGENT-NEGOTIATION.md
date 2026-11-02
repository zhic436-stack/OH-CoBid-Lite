# B-7 端侧三 Agent 协商（2026-10-25 完成）

> GLM B-7：「App 内三 Agent 拓扑（本地多 Agent 模式，一人一机可演示全机制）」

## 一、设备上的真实输出

```
negotiation winner=agent_A bid=1 objections=2 weight=0 decision=lock
```

**一次完整协商的决策链路，在设备上跑完了。**

## 二、链路

```
三个 Agent（同一台设备）
   ↓ proposeBid（A-2，与 Python 逐位一致）
bid: agent_A=1.0 / agent_B=0.679074 / agent_C=0.7869
   ↓ allocate（按 bid 降序）
winner = agent_A
   ↓ 未胜者提异议（规则化，零模型调用）
objections = 2（agent_B 与 agent_C）
   ↓ VDR 状态机（A-1）：OPEN → VERIFYING → VALIDATED
严重度：|capability - 赢家质量| clamp 到 [0.5, 1.0] → 都是 0.5
   ↓ blocksLock()（需 VALIDATED 且 severity ≥ 0.6）
weight = 0（0.5 < 0.6，不阻断）
   ↓
decision = lock
```

## 三、这一层做了什么、没做什么

### 做了

- **Bid / Allocation / 异议 / 锁定判定** 全部在设备上完成
- **零模型调用**（规则化）
- **用 A-1/A-2 的移植件**，不是重写

### **没做**

| 项 | 为什么 |
| --- | --- |
| **LLM 执行** | `B-6` 才需要。端侧调模型需要 API key，本文件不做 |
| **「答案对不对」** | 本文件不知道答案 —— 它只决定「谁赢 + 异议怎么处理」 |
| **`lock_disputed` 的演示** | 本次 `weight=0` 所以是 `lock`。改 `answerQuality` 参数到更低值会触发 |

**说清楚**：这是「**决策部分**」的端侧化，不是「端到端协商」。**答案质量是外部传进来的**。

## 四、为什么这一步有价值

**GLM B-7 要的是「一人一机可演示全机制」**。

这条链路跑在设备上意味着：**Bid、分配、异议、锁定这四个环节的决策逻辑，不依赖主机。**

**它演示的正是项目的核心主张**：不要求共识，只要求有效反对被验证并闭环。

## 五、怎么触发 `lock_disputed`

把 `answerQuality` 改成 `[0.2, 0.9, 0.4]`（赢家 agent_A 质量 0.2）：

- `agent_B`: 0.6 - 0.2 = 0.4 → clamp 到 0.5
- `agent_C`: 0.75 - 0.2 = 0.55 → 0.55

**仍然 < 0.6** —— clamp 下限 0.5 太靠近阈值。

**要触发阻断，需要 severity ≥ 0.6**：调整 `clamp` 下限到 0.6，或让赢家质量更低。
**这是个设计选择**：我保留了 `[0.5, 1.0]` 与 Python 端的语义，所以单条异议很难阻断。

**如实说：本次没有演示到 `lock_disputed`。** 演示的是 `lock`。

## 六、证据

| 文件 | 内容 |
| --- | --- |
| `docs/evidence/hilog-negotiation-20261025.txt` | 设备 hilog 实录 |
| `ohos-app/ohcobid-framework/src/main/ets/Negotiation.ets` | 实现 |
