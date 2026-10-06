# CoBid — PPT Storyboard V1（12 slides）

> 每页给出：标题 / 单一信息 / 3–5 要点 / 推荐视觉 / 讲者意图 / **claim 边界**。
> 凡涉及未验证内容，页面必须显式标注，不得让观众误读。

---

### Slide 1 — Title
- **单一信息**：CoBid = 面向 OpenHarmony 的异构多 Agent 自主协商与任务执行系统
- 要点：项目名 · 一句话 · 团队 · "共享事实，不共享脑子"
- 视觉：项目 logo + 三层结构极简示意
- 讲者意图：30 秒建立"这不是 chatbot"
- **边界**：不得出现"已适配 OpenHarmony"

### Slide 2 — Problem
- **单一信息**：多 Agent 的瓶颈不是模型数量，而是协作成本、同质化、无效争论与权威模糊
- 要点：token 膨胀 / 趋同 / 无法收敛 / 谁决定执行 / 模型说完成≠完成
- 视觉：五个痛点图标 + 一条"Agent 越加越乱"曲线
- 讲者意图：让评委认同问题真实存在
- **边界**：无

### Slide 3 — Core Insight
- **单一信息**：共享事实，不共享脑子；程序控制秩序，模型提供认知
- 要点：完整推理共享 ⇒ 趋同；异议需留证据；权限归程序
- 视觉：两个脑图——共享推理（向同一色收敛）vs 共享事实（保持异色）
- 讲者意图：这是全项目最重要的一页
- **边界**：描述为**设计原则**

### Slide 4 — Architecture
- **单一信息**：四层职责分离的平台无关协作内核
- 要点：VDC / Planner / Workboard+ResourceLock / Worker / ReviewGate
- 视觉：主架构图（Diagram A）
- 讲者意图：展示工程完整度
- **边界**：标注"平台无关内核，已实现并测试"

### Slide 5 — VDC
- **单一信息**：冲突靠结构化异议 + 证据门控 + 确定性锁解决，不靠投票
- 要点：盲批判 / 异构硬门 / `evidence.kind=none` 永不 VALIDATED /
  blocking objection ⇒ `execution_allowed=False` / `LOCK_DISPUTED`
- 视觉：状态流图（Diagram B）
- 讲者意图：这是最能体现原创性的一页
- **边界**：机制为已实现架构

### Slide 6 — Autonomous Execution
- **单一信息**：authority-separated 执行流水线——程序掌握权限边界
- 要点：Plan Lock → DAG → Workboard → Resource Lock → Worker → Review Gate；
  Worker 拥有权威 claim；Review Gate 是唯一 DONE 权威
- 视觉：流水线图（Diagram C）
- 讲者意图：说明"不是模型自己说了算"
- **边界**：机制已实现；**真实 provider 全链已跑通一次**（**r191 全链**：T1–T4 全 DONE → canonical PROJECT SUCCESS → 冻结闭包 R1–R11 **24/24**（ReviewGate 真实裁决 reviewer=[1,1,1,1]））；native OpenHarmony 端到端仍未验证

### Slide 7 — OpenHarmony Architecture
- **单一信息**：核心协商与平台适配**刻意解耦**，OpenHarmony/DSoftBus 是目标设备场景
- 要点：Layer 1 内核（已实现）/ Layer 2 兼容资产（已存在）/ Layer 3 native 执行（**未验证**）
- 视觉：三层图（Diagram D），Layer 3 用虚线 + "NOT YET PROVEN" 标签
- 讲者意图：**主动、清楚地说明边界**，把诚实转成可信度
- **边界**：本节最敏感——只说"面向/适配层工程探索"，**不得**说已原生运行

### Slide 8 — What We Actually Built
- **单一信息**：真实 provider 观察到三段，且限制同样明确
- 要点：VDC 控制门（真实）/ Planner 生成 + dispatch admission（真实）/
  Worker 执行（历史回放：**仅 T1**）/ 现已 **r191 全链**：T1–T4 全 DONE → canonical PROJECT SUCCESS → 冻结闭包 R1–R11 **24/24**（ReviewGate 真实裁决 reviewer=[1,1,1,1]）
- 视觉：三段绿色路径 + 灰色未完成路径，caveat 直接写在图上
- 讲者意图：让评委相信我们的证据是真的
- **边界**：caveat 不可省略

### Slide 9 — Evidence / Demo
- **单一信息**：证据纪律本身就是工程成果
- 要点：fail-closed preflight / 拒绝 host relay 冒充正式环境 /
  拒绝把 validator 契约测试当通信证据 / 不可变证据固化
- 视觉：证据分层示意 + 演示截图位
- 讲者意图：把"我们没跑 L4"转化为"我们不会造假"
- **边界**：不得暗示 L4 已完成

### Slide 10 — Innovation
- **单一信息**：四个主创新
- 要点：异构认知协商 / VDC+Evidence Gate / 能力感知自主执行 / token 高效组织（**设计目标**）
- 视觉：四象限卡片
- 讲者意图：收束"原创性"
- **边界**：token 效率不得给数字

### Slide 11 — Boundaries & Engineering Integrity
- **单一信息**：我们明确知道哪里没做到
- 要点：native OH 未验证 / L4 未跑 / ReviewGate 未观察 / 无 token 效率数字 /
  exactly-once 未声称
- 视觉：检查清单，未完成项打灰
- 讲者意图：**主动交出边界**，让评委不再需要"抓"
- **边界**：本页本身就是边界声明

### Slide 12 — Vision / Next Step
- **单一信息**：环境就绪后执行唯一一次正式 L4 run，并评估 native OpenHarmony 落地
- 要点：补 kernel/rootfs → 验证启动契约 → 一次正式 L4 run（成败皆留）→
  打通 T2/T3 与 ReviewGate → native 路线独立评估
- 视觉：路线图三阶段
- 讲者意图：以清晰的工程路径收尾，而不是空愿景
- **边界**：全部标为 future
