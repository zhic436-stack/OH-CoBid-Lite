# 三张图

> 每张图都标注**已实现** / **部分实现** / **规划中**，不给设计图当实现证明。
> 图里的模块名、文件路径都能在仓库里找到。

## 图一：总体架构

```mermaid
flowchart TB
    subgraph HOST["主机侧（Python，全部已实现）"]
        T["任务 TaskSpec<br/>datasets/*.json"]
        A["Agent A / B / C<br/>src/ohcobid/agents/"]
        BID["投标与评分<br/>baselines/cobid.py"]
        CC["交叉检查<br/>protocol/cross_check.py"]
        V["校验器（6 种，纯规则）<br/>tasks/validators.py"]
        L["锁定<br/>protocol/locking.py"]
        M["指标计算<br/>evaluation/metrics.py"]
        T --> A --> BID --> CC
        CC --> V
        V --> L
        L --> M
    end
    subgraph TRANS["传输层（已实现，两种）"]
        LP["loopback<br/>900 次主实验用它"]
        DS["DSoftBus 桥<br/>adapters/ohos/"]
    end
    subgraph OHOS["鸿蒙端（已实现，非计算节点）"]
        APP["ArkTS 应用<br/>ohos-app/entry/"]
        HAR["HAR 共享包<br/>@ohcobid/framework"]
    end
    BID <--> TRANS
    TRANS --> DS
    APP -.HTTP 只读查询.-> HOST
    HAR -.被 entry 依赖.-> APP
    style V fill:#dff,stroke:#088
    style HAR fill:#dff,stroke:#088
```

**图例**：

| 模块 | 状态 | 证据 |
| --- | --- | --- |
| 三个 Agent、投标评分、交叉检查、锁定、指标 | **已实现** | `src/ohcobid/` 全部代码 + 889 项测试 |
| 6 种校验器（纯规则） | **已实现** | `tasks/validators.py` |
| loopback 传输 | **已实现** | 900 次主实验全部用它 |
| DSoftBus 桥 | **已实现**（兼容栈上验证） | `adapters/ohos/` + L3/L4 证据 |
| 鸿蒙端 ArkTS 应用 | **已实现**（API 26 模拟器真装真跑） | `docs/evidence/ADAPTATION-EVIDENCE.md` |
| HAR 共享包 | **已实现**（`entry` 真实依赖） | `ohos-app/ohcobid-framework/` |
| **鸿蒙端跑 Agent** | **未做**（也不打算做） | 边界见 `REPO-LAYOUT.md` |

**这张图想说明的一件事**：**鸿蒙端是查询终端，不是计算节点**。Agent 在主机侧，鸿蒙端通过 HTTP 只读查询主机状态。

## 图二：异议的生命周期

```mermaid
stateDiagram-v2
    [*] --> OPEN: 校验器判错，提出异议
    OPEN --> VERIFYING: 交给再验证
    VERIFYING --> VALIDATED: 严重度 ≥ 0.6
    VERIFYING --> ARCHIVED: 严重度 < 0.6（不阻断）
    VALIDATED --> RESOLVED: 原 Agent 修正且再验证通过
    VALIDATED --> VALIDATED: 预算耗尽 / 修正失败（保持未解决）
    RESOLVED --> [*]: 允许锁定
    VALIDATED --> BLOCKED: 仍有一致未解决异议 → lock_disputed
    ARCHIVED --> [*]: 允许锁定
    BLOCKED --> [*]
```

**代码位置**：`src/ohcobid/protocol/vdr.py` 的 `LEGAL_TRANSITIONS`（白名单，非法迁移抛 `IllegalTransition`）。

**关键不变量**（在 `docs/evidence/VDR-GATE-AUDIT.md` 里详述）：

> **在 G4 上，凡是仍未 `RESOLVED` 的 `VALIDATED` 异议，都不能进入最终锁定状态。**

 **注意 G3 与 G4 的区别**：G3（主实验方法）的 `lock_disputed` 表示「有异议但照样锁定」，
**G4**（VDR 闭环）的 `lock_disputed` 才表示「VDR 判定不允许锁定」。同名不同义，见审计文档第二节。

## 图三：实验数据流

```mermaid
flowchart LR
    D["任务集<br/>datasets/tasks_hard_v2.json<br/>+ 5 个切片"]
    R["跑批<br/>ohcobid.experiments"]
    E["批次目录<br/>results/h20-*
    /e2e.json
    /e2e_tasks/*.json"]
    S["汇总表<br/>merge_h20.py"]
    A["分析文档<br/>docs/results/ATTRIBUTION.md"]
    C["成本表<br/>docs/results/COST-LATENCY.md"]
    D --> R --> E
    E --> S
    S --> A
    E --> C
    style E fill:#ffd,stroke:#a80
```

**每个产物里有什么**：

| 文件 | 内容 | 用它算什么 |
| --- | --- | --- |
| `e2e.json` | 汇总（`summary`）+ 元信息（`experiment_meta`）+ 300 条 `metrics` | 主表、成本表 |
| `e2e_tasks/*.json` | **每个 (任务 × 方法 × 种子) 一个文件** | 任务级核对、案例研究 |
| `h20-ATTRIBUTION.json` | 归因表的机器可读版 | 复算 |
| `h20-COST.json` | 记录数 | — |

**为什么任务级文件重要**：`docs/architecture/WHY-THIS-WORKS.md` 那个案例就是直接打开四个 `e2e_tasks/*.json` 做的，
不是从汇总表转述的。

## 这三张图不能核验什么

1. 图一是**组件关系**，不证明系统在真实设备上协同工作过（那是 `ADAPTATION-EVIDENCE.md` 的边界）；
2. 图二是**状态机定义**，不证明所有异常路径都被测过（那是 `VDR-GATE-AUDIT.md` 的审计表）；
3. 图三是**文件关系**，不证明别人能跑出同样的数（那是 `REPRODUCE.md` 的任务）。

## 原始文件

图里的 Mermaid 源码就在本文件里，GitCode 会自动渲染。若渲染失败，可把 ```` ```mermaid ```` 之间的内容粘到任意 Mermaid 编辑器。
