# P1-B · workboard + resource_locks（原子认领 + lease + 资源锁 + 防死锁 + 故障接管）

> 原名：`P1B-认领与资源锁.md`（2026-11-01 改名为 ASCII，内容未变）

> 2026-09-23 实施。**范围卡死**：不碰 Worker、不碰模型资格、不碰 P1-A。
> 用标准库 `sqlite3` 做唯一权威状态源。**全程 0 次模型调用、0 token、0 新增第三方依赖。**

## 一、交付物

| 文件 | 作用 |
|---|---|
| `workboard.py` | Task 状态机 + 原子认领 + lease + 过期接管 + 依赖门禁（CLI：init/load/claim/move/release/expired/state） |
| `resource_locks.py` | 资源占用权：规范化 + 排序 + 单事务 all-or-nothing + lease 接管（CLI：acquire/release/holders/expired/reap） |
| `test_p1b.py` | 13 项离线验收（覆盖用户预登记的 10 条判据，含真子进程并发） |
| `demo_p1b.py` / `p1b-demo.txt` | 答辩用并发演示 |

## 二、两个概念、一个权威

`@
workboard.claim(task)      ==  "这个任务归谁负责"
resource_locks.acquire(res) ==  "谁现在有修改这些资源的权利"
`@

共用同一个 sqlite 文件，但**语义完全分开**：可以"claim 成功、但拿不到资源"，
于是"任务归谁"和"文件会不会撞"不再被绑死。写事务一律 `BEGIN IMMEDIATE`，
条件 UPDATE 的 `rowCount` 是**唯一裁判**（这是从 Cumora 借来的那条）。

## 三、Task 状态机

`@
READY --claim--> CLAIMED --start--> RUNNING --submit--> REVIEW --accept--> DONE
  |                 |                  |                 |
  +-----------------+------------------+-----------------+--> BLOCKED --> READY
`@

- **状态只前进**：`DONE -> RUNNING`、`READY -> DONE` 一律 `ILLEGAL_TRANSITION`；
- `claim` 会把 `READY` 推进到 `CLAIMED`（用户给的状态机就是这样）；
- **接管过期租约时停在原状态** ， 于是"恢复动作"永远不会破坏"状态只前进"；
- 唯一允许回到 `READY` 的显式边是 owner 自己的 `release()`；
- 依赖未 DONE 时 `claim` 返回 `DEPS_NOT_DONE`；
- **`DISPATCH_INVALID` 的裁决根本进不了 workboard**（`load_dispatch` 直接抛 `NotDispatchable`）。

## 四、资源锁的关键设计

- `normalize_key`：像路径的按路径规范化（绝对化 + normcase + 正斜杠），否则当不透明逻辑 key；
- `normalize_keys` **去重 + 排序** ， 排序就是防死锁：所有竞争者用同一个申请顺序；
- **单事务 all-or-nothing**：预检发现任何一把被"别人未过期的锁"占着就整单放弃，
  绝不出现"拿到 A、拿不到 B、但 A 还占着"；
- 释放时逐 key 校验 `owner`，**别人的锁一把都不动**（返回 `skipped: NOT_OWNER`）。

## 五、预登记判据的验收结果

| # | 判据 | 结果 | 证据 |
|---|---|---|---|
| 1 | 两进程同抢一个 READY，恰好一个成功 | PASS | `test_c1`：真子进程 + barrier 同时起跑；一成功一 `LEASE_HELD`，库里 owner 唯一 |
| 2 | 依赖未完成不能 claim | PASS | `test_c2`：`DEPS_NOT_DONE`，且 owner 仍为 NULL；T1 走到 DONE 后 T2 可 claim |
| 3 | 未过期不能抢占 / 过期可唯一接管 | PASS | `test_c3`（READY 侧）与 `test_c3b`（RUNNING 侧，**接管后仍停在 RUNNING**） |
| 4 | 两进程争同一资源，恰好一个得到 | PASS | `test_c4`：真子进程；一个 `ACQUIRED`、一个 `RESOURCE_BUSY`，holders 恰好 1 条 |
| 5 | 多资源 all-or-nothing | PASS | `test_c5`：A 持 b.py，B 申请 [a.py, b.py] 失败后 **a.py 是空的** |
| 6 | `[A,B]` 与 `[B,A]` 并发不死锁 | PASS | `test_c6` + `normalize_keys` 顺序无关断言；两人最终**各持 0 或各持 2**，不出现各持一半 |
| 7 | 进程猝死后过期 claim 与 lock 都可恢复 | PASS | `test_c7`：子进程 claim+lock 后 `os._exit(9)`，lease 过期后 B 接管成功（`takeover_from=A`） |
| 8 | 非 owner 不能 release | PASS | `test_c8`：`NOT_OWNER`，且 A 的锁仍在 |
| 9 | 状态不能逆流 | PASS | `test_c9`/`c9b`/`c9c`：`DONE->RUNNING` 拒绝；`DISPATCH_INVALID` 不许装载；非 owner 推进返回 `NOT_OWNER` |
| 10 | 不调用模型、零 token、零新增依赖 | PASS | `test_c10`：AST 扫描 import，两个模块**不 import gateway/registry** |

**全套离线测试 85 passed**（P1-B 13 + P1-A 17 + P0 12 + 原有 39 + 假模型等）。

## 六、答辩用演示（`demo_p1b.py`，可重复）

`@
[0] load(P1-A 的真实裁决 p1a_dispatch.json)      -> REJECTED  DISPATCH_INVALID 不允许进入 workboard
    load(一个 DISPATCH_READY 的示例裁决)            -> SUCCESS   loaded 2

[1] Agent-A -> claim T1                          -> SUCCESS   lease=1.5s
    Agent-A -> lock [src/a.py, src/b.py]         -> SUCCESS   2 把锁一次拿全
    Agent-B -> claim T1                          -> REJECTED  LEASE_HELD (owner=Agent-A)
    Agent-B -> lock src/b.py                     -> REJECTED  RESOURCE_BUSY

[2] Agent-A 的进程被杀了（os._exit(9)，不做任何清理），它没有机会释放任何东西

[3] 程序现在能看到 Agent-A 留下的过期占用：T1 / src/a.py / src/b.py
    Agent-B -> reclaim T1                        -> SUCCESS   TAKEOVER, takeover_from=Agent-A
    Agent-B -> lock src/b.py (接管)               -> SUCCESS   ACQUIRED

[4] Agent-B -> move T2 READY -> DONE（跳过中间状态）  -> REJECTED  ILLEGAL_TRANSITION
    Agent-A -> release T1（它不是 owner）           -> REJECTED  NOT_OWNER
    Agent-A -> release src/b.py（它不是 owner）     -> REJECTED  NOTHING_RELEASED / skipped: NOT_OWNER
`@

**这段演示要说的话**：**AI 可以提出谁去干，但谁真正拥有任务、谁能碰文件，由程序决定。**
这与 Evidence Gate 是同一种权力结构 ， 模型负责智能判断，程序负责不可妥协的边界。

## 七、过程中修掉的三个真问题（都是自测抓出来的）

1. **并发建连不稳**：`busy_timeout` 没在最前面设，两个进程同时启动时 PRAGMA/建表会直接撞
   `database is locked`，两条子进程都失败。已改为先设 busy_timeout + 建表遇锁重试。
2. **拒绝理由不准**：原来先判状态再判租约，导致"别人持着未过期租约"被报成 `LOST_RACE`。
   已改为**先判"有人持着未过期租约"（与状态无关）**，理由才是 `LEASE_HELD`。
   顺带把 `transition` 的判定顺序改成**先判归属再判合法性** ， 非 owner 应得到 `NOT_OWNER` 而不是被"合法性"掩盖。
3. **`rowCount` 上报值恒为 -1**：`COMMIT` 再用了同一个 cursor，把 `rowcount` 复位了。
   判决本身在 COMMIT 之前已经做过（所以行为是对的），但返回体里的 `rowcount` 是错的 ，
   这会让"rowCount 是唯一裁判"这条**在证据上无法自证**。已改为立刻取值。

## 八、诚实边界

- **接管 = 认定对方已死。** lease 过期即视为死亡，一个"还活着但很慢"的 Worker
  可能被抢走任务。这是租约的固有代价；要缓解就得让长任务定期 `renew()`（接口已留）。
- `claim` 与 `acquire` 的 lease 是**各自独立**的；本刀没有做"两者原子绑定"，
  因为那会把"任务分配"和"文件冲突"重新绑死，正是用户要求避免的。
- 演示里的 `DISPATCH_READY` 是**示例裁决**（真实 P1-A 裁决是 DISPATCH_INVALID，
  按规则不允许进入 workboard，演示第 [0] 步专门证明这一点）。
- `plan_refs` 那个"能挡完全跑偏、挡不住部分跑偏"的缺口**按用户要求原样登记，本刀未修**。

## 九、明确没做的事（范围纪律）

没启动 Worker、没改 `models.json` 的 `worker`/`supports.tools`、没碰 P1-A、
没写 `workspace`/`event_log`/`exec_policy`、没做历史评分、没加 UI。
下一刀按用户排序是 **P1-C `workspace + event_log`**。
