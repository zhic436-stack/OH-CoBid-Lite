# 架构图设计规格（Diagram Spec）

> 每张图给出 nodes / edges / grouping / 配色语义 / 标签 / **不可暗示的内容**。
> Mermaid 仅作 source 草图，最终视觉可采用任何工具重绘。

## 配色语义（全图统一）
- **蓝实线** = 已实现且被真实观察到的路径
- **蓝虚线** = 已实现（真实 provider 路径**已跑通一次**：**r191 全链**：T1–T4 全 DONE → canonical PROJECT SUCCESS → 冻结闭包 R1–R11 **24/24**（ReviewGate 真实裁决 reviewer=[1,1,1,1]））
- **灰虚线** = 仅有工程资产 / 未闭合
- **红/橙边** = 拒绝/阻塞/失败路径（有价值，必须保留）
- **灰底 + "NOT YET PROVEN"** = 未验证区域

---

## Diagram A — Overall CoBid Architecture

**Nodes**：Task Input · VDC · Planner · Workboard · Resource Lock · Worker Runtime ·
Review Gate · (Platform Adaptation Layer) · (OpenHarmony Target)
**Edges**：Task→VDC→Planner→Workboard→ResourceLock→Worker→ReviewGate；
Workboard↔Worker（认领/状态）；Platform Layer 以灰虚线接 Worker。
**Grouping**：上框 = Agent Coordination Core（平台无关）；中框 = Platform Adaptation；
下框 = OpenHarmony Target（灰）。
**标签**：每框标注实现状态。
**不可暗示**：不能画成"Worker 直接跑在 OpenHarmony 上"；Layer 3 必须灰显。

```mermaid
flowchart TB
  T[Task] --> VDC
  subgraph CORE["Agent Coordination Core (平台无关, 已实现并测试)"]
    VDC[VDC 协商<br/>LOCK_RESOLVED / LOCK_DISPUTED]:::impl
    PL[Planner DAG<br/>Plan Lock]:::impl
    WB[Workboard<br/>状态机/租约/依赖]:::impl
    RL[Resource Lock]:::impl
    WR[Worker Runtime<br/>权威 claim]:::impl
    RG[Review Gate<br/>唯一 DONE 权威]:::impl
    VDC --> PL --> WB --> RL --> WR --> RG
    WB <--> WR
  end
  subgraph ADAPT["Platform Adaptation (资产已存在, 流程未闭合)"]
    DS[DSoftBus 库]:::asset
    SH[shim / fixbind.so]:::asset
    BR[bridge / probe]:::asset
  end
  subgraph TGT["OpenHarmony Target (NOT YET PROVEN)"]
    OH[OpenHarmony native execution]:::todo
  end
  WR -.-> ADAPT -.-> TGT
  classDef impl fill:#DBF3FF,stroke:#0077CC,stroke-width:2px
  classDef asset fill:#F2F7FA,stroke:#4E6A82,stroke-dasharray:4 3
  classDef todo fill:#EFEFEF,stroke:#999,stroke-dasharray:6 4
```

---

## Diagram B — VDC Negotiation State Flow

**Nodes**：PROPOSTE · BLIND_CRITIQUE · EVIDENCE_GATE · BOUNDED_REPAIR · LOCK_RESOLVED ·
LOCK_DISPUTED · EXECUTION_ALLOWED / DENIED
**Edges**：主循环 + 两条终止边（resolved / disputed）
**Grouping**：协商区 vs 判定区
**标签**：`evidence.kind=none` ⇒ never VALIDATED；blocking ⇒ `execution_allowed=false`
**不可暗示**：不能画成"投票"或"多数通过"；不能暗示无限轮次。

```mermaid
stateDiagram-v2
  [*] --> PROPOSE
  PROPOSE --> BLIND_CRITIQUE: 候选
  BLIND_CRITIQUE --> EVIDENCE_GATE: 结构化异议(盲,异构)
  EVIDENCE_GATE --> BOUNDED_REPAIR: 可修复
  BOUNDED_REPAIR --> BLIND_CRITIQUE: 有限轮次
  EVIDENCE_GATE --> LOCK_RESOLVED: 所有有效反对已解决
  EVIDENCE_GATE --> LOCK_DISPUTED: 存在未解决阻塞异议
  LOCK_RESOLVED --> ALLOW[execution_allowed = true]
  LOCK_DISPUTED --> DENY[execution_allowed = false]
  note right of EVIDENCE_GATE
    evidence.kind = none ⇒ 永不 VALIDATED
    无证据不能靠措辞取胜
  end note
```

---

## Diagram C — Autonomous Execution Pipeline

**Nodes**：PLAN_LOCK · DAG_BUILD · DISPATCH_VALIDATE · WORKBOARD · RESOURCE_LOCK ·
WORKER_CLAIM · WORKER_EXECUTE · REVIEW_GATE · DONE / REJECTED / BLOCKED
**Edges**：顺序主链 + 拒绝边（`DISPATCH_INVALID` / `PLANNER_CAPABILITY_INFEASIBLE` /
`NO_ELIGIBLE_AGENT` / 交付物为空被打回）
**Grouping**：控制平面（程序）vs 执行平面（模型）
**标签**：控制平面节点标"程序裁决"，执行节点标"模型"
**不可暗示**：不能暗示 Worker 可自行宣布 DONE；不能暗示 T2/T3 已执行。

```mermaid
flowchart LR
  subgraph CP["控制平面（确定性程序裁决）"]
    PLK[Plan Lock]:::impl --> DAG[DAG 构建]:::impl --> DV[dispatch 校验]:::impl
    DV --> WBD[Workboard]:::impl --> RLC[Resource Lock]:::impl
  end
  subgraph EP["执行平面（模型认知）"]
    WC[Worker 领取<br/>权威 claim]:::impl --> WX[执行产出交付物]:::impl
  end
  subgraph RV["审查（唯一 DONE 权威）"]
    RG[Review Gate]:::impl --> DN[DONE]:::impl
    RG --> RJ[REJECTED / BLOCKED]:::rej
  end
  RLC --> WC --> WX --> RG
  DV -.->|DISPATCH_INVALID| RJ
  DV -.->|PLANNER_CAPABILITY_INFEASIBLE| RJ
  WX -.->|交付物为空 ⇒ 程序打回| RJ
  classDef impl fill:#DBF3FF,stroke:#0077CC,stroke-width:2px
  classDef rej fill:#FFE9E0,stroke:#C2410C,stroke-width:2px
```

---

## Diagram D — Three-Layer OpenHarmony Relationship

**Nodes**：Layer 1 Core · Layer 2 Adaptation · Layer 3 Target
**Edges**：L1 ⇢ L2 ⇢ L3（灰虚线）
**Grouping**：三层纵向
**标签**：强度标注 **A 强 > B 中 > C 未验证**
**不可暗示**：Layer 3 不能与 Layer 1 同色；不能画双向实线箭头。

```mermaid
flowchart TB
  L1["Layer 1 · Agent Coordination Core（平台无关）<br/>VDC / Planner / Workboard / Worker / ReviewGate<br/><b>已实现并测试</b>"]:::impl
  L2["Layer 2 · OpenHarmony-oriented Compatibility Layer<br/>DSoftBus 库 / shim / bridge / AARCH64 工件<br/><b>资产存在，流程未闭合</b>"]:::asset
  L3["Layer 3 · Native OpenHarmony Target<br/><b>NOT YET PROVEN</b>"]:::todo
  L1 -.-> L2 -.-> L3
  classDef impl fill:#DBF3FF,stroke:#0077CC,stroke-width:2px
  classDef asset fill:#F2F7FA,stroke:#4E6A82,stroke-dasharray:4 3
  classDef todo fill:#EFEFEF,stroke:#999,stroke-dasharray:6 4
```
