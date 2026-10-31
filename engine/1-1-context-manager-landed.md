# 1-1 Context Manager 落地报告（A/B 未开跑）

> 原名：`1-1-Context-Manager-落地.md`（2026-11-01 改名为 ASCII，内容未变）

**状态**：已实现并通过测试。**专项 15 项 PASS；全量回归 189 passed**（1-1 之前 174）。

## 一、做了什么

| 文件 | 改动 |
|---|---|
| **新增** `context_manager.py` | 七层装配（纯函数、确定性、**无模型调用**）；legacy 逐字节复刻；状态/工件/窗口/黑名单；遥测 digest；**零成本 dry-run** |
| **新增** `context_policy.json` | `estimated_token_budget=600` / `max_items=6`（**provisional**，见 §三） |
| `context_pack.py` | 注册 `layered-context@2`（memo_scheme=2 / semantics_scheme=1） |
| `worker_runtime.py` | 循环从「构造一次 + 每步 append」改成**每步重新装配**；三处 append 收敛为 `_push()`；`model_call` 加 pack/前缀哈希链/canonical digest；新增 `--pack`。**其余一字未动** |
| `vdc_resumable.py` | MODULES 加 `context_manager.py` |
| `test_p1c.py` | **只改一行**（本地模块白名单加两个新模块） |

单变量纪律**由构造保证**：`_push()` 存的 assistant/user 文本与 0-2 之前 append 的逐字节相同，
所以 legacy 装配出来等于旧行为，不靠人眼比对（有专门测试）。**冻结不变**：SYS_WORKER 字节、brief() 内容、
`[:1500]`/`[:3000]` 截断、action 协议、步数。

## 二、零成本 dry-run：先量曲线，再花钱

demo-runs/p1c-log 里录着真实轨迹的每个 observation，足以**精确重建** legacy 当时发出的 (assistant, user) 对。
于是可以在**不花一次 API 调用**的前提下，把两套 pack 在同一段真实轨迹上跑一遍：

    legacy : 792 -> 820 -> 861 -> 940 -> 1211 -> 1970 -> 2020 -> 2092
    layered: 808 -> 836 -> 877 -> 980 -> 1261 -> 1652 ->  994 -> 1081

把轨迹拉长（同一批 observation 重复 2x / 3x，纯 what-if 外推）：

    pairs   legacy   layered   delta%   legacy_last   layered_last
      7      10706      8489   -20.7%          2092           1081
     14      29720     17281   -41.9%          3392           1081
     21      57834     26073   -54.9%          4692           1081

**这就是 1-1 要证的那件事**：legacy 的单次 prompt 一直涨（2092 → 3392 → 4692），
layered 的单次 prompt **被钉在 1081 不动**。收益随任务变长越来越大，不是某一次任务偶然省钱，
而是把「随任务长度膨胀」的成本结构换成「每步近似有界」。

## 三、第一次扫描就把 provisional 阈值打回去了

| N | W=None | W=2000 | W=900 | W=600 | W=400 |
|---|---|---|---|---|---|
| 1 | -23.2% | -23.2% | -23.2% | -23.2% | -23.2% |
| 2 | -12.2% | -12.2% | -14.6% | **-21.6%** | -21.6% |
| 3 | -1.6% | -1.6% | -6.8% | -21.0% | -21.0% |
| 6 | **+4.2%** | **+4.2%** | -6.6% | **-20.7%** | -21.0% |

原来定的 N=6 / W=2000 是**负收益（+4.2%）**，窗口几乎不丢东西，还白搭上 ④⑥ 的开销。
**真正的主旋钮是 W 不是 N**：W ≤ 600 时无论 N 取几都约 -21%；W ≥ 2000 时可能倒亏。
定为 **W=600 / N=6**（N 只作条目数兜底），依据写进了 `context_policy.json`。**仍是 provisional**。

## 四、测试与自查抓出的四个真缺陷

1. **预算是个死开关**：`select_tail` 里 `mandatory = set(keep)` 写在「按 max_items 扩窗口」**之后**，
   optional 恒为空、预算永远不丢东西。这是第一轮扫描里「W 怎么都不生效」的真因，
   **没有测试就会带着一个假预算旋钮上线**。
2. **④ 会对已经看不见的文件说「不用重读」**：④ 的状态来自全部历史，⑤ 只放一个窗口。
   模型被告知某文件已看过（不用再读），而它的正文早已滑出上下文，
   这正是「省 token 变成给模型过期/缺失信息」。已改成 **④⑥ 与 ⑤ 统一**：
   只有正文真在上下文里的才写 no need to re-read，滑出去的进 ⑥ 并标成 content NO LONGER in context。
3. `worker_runtime.py` 少 import `hashlib`（`_push` 里算 read 内容的 sha）→ 3 个 P1-C 测试当场红。
4. `test_p1c` 本地模块白名单需加 `context_manager` / `context_pack`（同 0-2 先例）。

## 五、15 项专项判据

legacy 逐字节复刻 ｜ 层结构与顺序 ｜ ② 留空但留位 ｜ ④ 只声明真的在上下文里的文件 ｜
**artifact 版本失效**（读过 v1 又被写成 v2 ⇒ v1 立即作废、进 stale）｜ ⑤ mandatory（最后一条 + 最后一次失败，超预算也保留）｜
N/W 只约束可选条目 ｜ `estimated_` 命名（不许出现 exact_）｜ **曲线有界** ｜ 确定性（同输入 ⇒ 同 digest）｜
不同 pack ⇒ 不同 digest ｜ **不减少探索权限**（build 不改 pairs，源码无 max_reads 之类）｜
⑦ 黑名单自检 ｜ 未注册 pack 直接抛 ｜ 真实日志 replay 正确（7 对）。

## 六、诚实边界（这些数不能当成果引用）

- dry-run 用的是**重建**的 pairs：assistant 文本按 `{"action": kind}` 近似，而当时模型实际输出更长。
  所以 **dry-run 的绝对值与实测 12,288 不可比**；可比的只有同一条轨迹上两套 pack 之间的差。
- 2x / 3x 那两行是 **what-if 外推**，不是测量。
- 真实 A/B 的动作序列会不同，曲线形状会变，dry-run 只回答「值不值得花钱去跑」。

## 七、下一步（已获预授权）

全量回归已过（189 passed）→ 跑 **A1/B1** → 质量三门通过才补 A2/B2、A3/B3。
A1/B1 之前必须先 `--seed sandbox --seed-into sandbox` 重建工作区（demo-ws/T1 已被上一轮改过），
两臂交替、同模型同步数同温度。质量门任一退化 ⇒ **立刻停，不烧 B2/B3**。
