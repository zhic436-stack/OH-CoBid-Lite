--------------------------- MODULE ohcobid_vdr ---------------------------
\* OH-CoBid 的异议闭环（VDR）形式化模型
\*
\* 为什么要有这个文件
\* ------------------
\* 仓库里有状态机代码（src/ohcobid/protocol/vdr.py）、有单元测试、
\* 有 C 实现。但「代码 + 测试」不等于「性质被证明了」：
\* 测试只能覆盖你想到的路径，形式化验证要回答的是
\* **在所有可能的迁移序列里，某条性质是否始终成立**。
\*
\* 本模型对着赛道命题里点名的那几条属性建模：
\*   1. 未解决的有效异议，是否一定阻止 Lock？        （Safety）
\*   2. 是否可能同时给出互斥的执行许可？              （Mutual Exclusion）
\*   3. 多轮之后是否一定收敛到终态？                  （Termination）
\*   4. 归档之后能否复活？                            （No Resurrection）
\*
\* ## 抽象与本体的对应关系（必须说清，否则模型没有意义）
\*
\*   模型里的 objections      ↔  一次协商里的若干条异议（每条独立状态机）
\*   模型里的 state[o]        ↔  ObjectionStatus（6 个状态，与 vdr.py 同名）
\*   模型里的 isBlocking[o]   ↔  weight >= BLOCKING_THRESHOLD(0.6)
\*   模型里的 locked          ↔  任务被锁定、进入可执行
\*   模型里的 rounds          ↔  已消耗的解决轮次（RESOLUTION_BUDGET = 1）
\*
\* ## 刻意抽象掉的东西
\*
\* - 不建模证据内容本身（那是评分器的事，不是状态机的事）；
\* - 不建模消息传输（传输层的性质由 C 服务端那套测保证）；
\* - 不建模多任务的并发（本模型是一次协商）。
\*
\* 这些抽象让模型可以在秒级跑完穷尽检查，而不是变成另一个仿真器。
\*
\* 运行：java -cp tla2tools.jar tlc2.TLC ohcobid_vdr.tla
\*

EXTENDS Naturals, FiniteSets, TLC

CONSTANTS Objections,        \* 异议集合（模型里是符号，不是真实 id）
          Blocking,          \* Blocking ⊆ Objections：权重 >= 0.6 的那些
          MaxRounds          \* 允许尝试解决的轮次上限（本体 RESOLUTION_BUDGET）

\* 与 vdr.py 的 ObjectionStatus 一一对应
States == {"OPEN", "VERIFYING", "VALIDATED", "REJECTED", "RESOLVED", "ARCHIVED"}

\* 「还在进行中」的状态 = 会阻止 Lock 的状态
InFlight == {"OPEN", "VERIFYING", "VALIDATED"}

\* 终态：不会再有出边（与 LEGAL_TRANSITIONS 的空集一致）
Terminal == {"ARCHIVED"}

\* 「已决」：异议的结论已经定下来了。
\*
\* 与 Terminal 的区别很重要：
\*   Terminal = {"ARCHIVED"}                     —— 连记账都做完了
\*   Decided  = {"REJECTED","RESOLVED","ARCHIVED"} —— 结论定了
\*
\* 本体里 REJECTED → ARCHIVED、RESOLVED → ARCHIVED 只是记账动作，
\* **不影响任何人能不能执行**。所以「收敛」应该按 Decided 判，
\* 而不是要求全部走完记账 —— 否则模型会把「已经定了但还没归档」误报成不收敛。
Decided == {"REJECTED", "RESOLVED", "ARCHIVED"}

\* 合法迁移表 —— 逐条对着 vdr.py 的 LEGAL_TRANSITIONS 抄：
\*   OPEN      → VERIFYING
\*   VERIFYING → VALIDATED | REJECTED
\*   VALIDATED → RESOLVED  | ARCHIVED
\*   REJECTED  → ARCHIVED
\*   RESOLVED  → ARCHIVED
\*   ARCHIVED  → （无）
Legal(from, to) ==
    \/ from = "OPEN"      /\ to = "VERIFYING"
    \/ from = "VERIFYING" /\ to \in {"VALIDATED", "REJECTED"}
    \/ from = "VALIDATED" /\ to \in {"RESOLVED", "ARCHIVED"}
    \/ from = "REJECTED"  /\ to = "ARCHIVED"
    \/ from = "RESOLVED"  /\ to = "ARCHIVED"


VARIABLES state,      \* [Objections -> States]
          locked,     \* BOOLEAN：任务是否已锁定
          rounds      \* 已消耗的解决轮次

vars == <<state, locked, rounds>>

Init ==
    /\ state = [o \in Objections |-> "OPEN"]
    /\ locked = FALSE
    /\ rounds = 0

\* 一条异议向前推进一步。
\* 非确定性：TLC 会穷尽**所有**可能的迁移顺序与分支。
Advance(o) ==
    /\ state[o] \in InFlight
    /\ \E s2 \in States :
         /\ Legal(state[o], s2)
         /\ state' = [state EXCEPT ![o] = s2]
         /\ UNCHANGED <<locked, rounds>>

\* 消耗一轮「尝试解决」的预算：把在途的异议统一推进一格。
\* 这对应本体里「解决预算只有 1 轮」：bounded，不会无限重试。
SpendRound ==
    /\ rounds < MaxRounds
    /\ \E f \in [Objections -> States] :
         \* ⚠️ 这里**必须**用 IF/THEN/ELSE，不能用 `=> ... \/ ...`。
         \*
         \* 第一版写的是：
         \*   (state[o] \in InFlight => Legal(state[o], f[o]))
         \*     \/ (state[o] \in Terminal => f[o] = state[o])
         \* 对于**既不在途也不归档**的状态（REJECTED / RESOLVED），
         \* 两个分支都为假 —— 整个析取式假 —— 于是 f[o] **完全不受约束**。
         \* TLC 立刻找到一个反例：ARCHIVED 的异议被改回 OPEN（复活）。
         \*
         \* **这就是形式化验证该抓的东西**：单元测试不会去试
         \* 「预算轮里把已归档的异议改回 OPEN」，而模型检查会穷尽。
         /\ \A o \in Objections :
              IF state[o] \in InFlight
              THEN Legal(state[o], f[o])
              ELSE f[o] = state[o]
         /\ state' = f
    /\ rounds' = rounds + 1
    /\ UNCHANGED locked

\* 锁定：**只有当没有任何「在途的阻塞异议」时，才允许锁**。
\* 这是本体里那道门的直接翻译。
Lock ==
    /\ ~locked
    /\ \A o \in Blocking : state[o] \notin InFlight
    /\ locked' = TRUE
    /\ UNCHANGED <<state, rounds>>

\* 完成态的自反动作。
\*
\* 一次协商**正常结束**时（异议都有了结论、预算用完或已锁），没有任何动作可执行 ——
\* TLC 会把它报成 "Deadlock reached"。
\* **那是误报**：协商成功终止本来就该停住，不是系统卡死。
\* 所以显式加一个 stutter 动作，把「合法的终止」和「真的卡住」区分开。
\*
\* 判据用 Decided（结论已定）而不是 Terminal（记账done）——
\* 停在 REJECTED / RESOLVED 也是合法终止。
Done ==
    /\ \A o \in Objections : state[o] \in Decided
    /\ (locked \/ rounds = MaxRounds)
    /\ UNCHANGED vars

Next ==
    \/ \E o \in Objections : Advance(o)
    \/ SpendRound
    \/ Lock
    \/ Done

\* 公平性假设（这是活性成立的前提，不是装饰）
\*
\* 只给 SpendRound 公平性是不够的 —— TLC 立刻找到一条反例：
\* 预算用完时某条异议停在 VALIDATED，之后再也没有 Advance 发生。
\* 没有公平性，模型允许「永远不再推进」，那 Terminations（leads-to）就不可能成立。
\*
\* 所以对**每条异议**的 Advance 都给弱公平性：
\* 「只要 Advance(o) 一直可执行，它最终会被执行」。
\* 这对应真实系统里的假设 —— 协商循环不会永远不给某条异议处理机会。
Spec == Init /\ [][Next]_vars
             /\ WF_vars(SpendRound)
             /\ \A o \in Objections : WF_vars(Advance(o))


-------------------------------------------------------------------------------
\* 属性
-------------------------------------------------------------------------------

\* P1（Safety）：**只要锁上了，就没有任何「在途的阻塞异议」**。
\*     这是本项目最核心的那句话：「有未解决的异议，就锁不上」。
\*     注意它同时覆盖了「锁之前」与「锁之后」——因为锁一旦置 TRUE 就不再变。
SafetyNoBlockingInFlightWhenLocked ==
    locked => \A o \in Blocking : state[o] \notin InFlight

\* P2（Mutual Exclusion）：本模型里「执行许可」只有一个变量 locked，
\*     它只能从 FALSE 变成 TRUE 一次（Lock 里要求 ~locked）。
\*     所以「同时给出两个互斥许可」在模型里对应「locked 被重复置位」——
\*     这个不可能发生，因为 Lock 的前置条件禁止它。
\*     如果将来引入多个许可位，这条要改成真正的互斥断言。
MutualExclusion ==
    [][locked => UNCHANGED locked]_vars

\* P3（No Resurrection）：归档是终态，**不能被改回任何其它状态**。
\*     本体里 RESOLVED/REJECTED → ARCHIVED 之后没有出边。
NoResurrection ==
    [][ \A o \in Objections :
          state[o] = "ARCHIVED" => state'[o] = "ARCHIVED" ]_vars

\* P4（Termination）：消耗完预算之后，所有异议都能走到终态。
\*     这是「有界退出」的形式化：不会永远卡在 VERIFYING。
\*     用 leads-to（~>）表达：预算耗尽之后，最终全部归档。
\*     （本项目不主张「无条件的活性」—— 如果预算耗尽仍有分歧，
\*       那正是 lock_disputed 的语义：放弃而不是强行达成。）
Termination ==
    (rounds = MaxRounds) ~> (\A o \in Objections : state[o] \in Decided)

-------------------------------------------------------------------------------

\* 常量由 ohcobid_vdr.cfg 提供（TLA+ 模块里不写默认值）：
\*   Objections = {"o1","o2","o3"} · Blocking = {"o1","o2"} · MaxRounds = 1
\* 3 条异议、其中 2 条阻塞、预算 1 轮 —— 够小到穷尽，又够大到有交错。

====
