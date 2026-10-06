# Evidence Boundary（机械边界，非宣传材料）

## 已证明（PROVEN = 3）
三条均为 **CoBid-Desk 域**（`results/2-2C-final-review-handoff.json` + 冻结 canary run）：
- `CD-001` 真实 provider 观察到 VDC 控制门
- `CD-002` 真实 Planner 生成 task 且 dispatch admission 成功
- `CD-003` 真实 Worker 执行 —— **ONLY_T1_EXECUTED / T2_T3_NOT_EXECUTED /
  REVIEW_GATE_NOT_OBSERVED**
> 域 = `COBID_DESK_ORCHESTRATION`，**不是** `OPENHARMONY_EXECUTION`。

## 部分证明（PARTIALLY_PROVEN = 8）
L4/bridge 存在、跨节点通信候选组、compatibility stack 组成、MatePad 交互入口等——
**存在相关 evidence，但双端 linkage 未闭合**。

## 未证明（UNVERIFIED = 13）
包含 native OpenHarmony 各项、L4 six-criteria、版本绑定、MatePad 节点角色等。

## 明确没有证明
- native OpenHarmony 6.0.0.1 execution
- native OH L4
- six criteria PASS（定义亦未机械恢复）
- L4 raw evidence chain closed（`CHAIN_CLOSED = 0`）
- MatePad 作为 native OH node
- ReviewGate real-provider path
- autonomous real-provider SUCCESS
- competition complete

## L4 现状
`CHAIN_PARTIAL = 14`｜`CHAIN_AMBIGUOUS = 13`｜`CHAIN_CLOSED = 0`。
**bundle 内不得出现任何 L4 PASS / six criteria PASS 表述**；如出现，只能作为
`UNVERIFIED_HISTORICAL_CLAIM` 记录。
