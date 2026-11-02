# 不可验证异议的第三档：`SUSPENDED`

> 外部评审第 3 条。**这是冻结前的最后一个主动技术实验。**

## 一、要解决的问题

原来对「不可验证」的反对只有**一个**处理：`DISPUTED` —— **记录但不阻断**。

工程上可以理解（不能让任何未经证实的反对无限阻塞），
但**对「严重但说不清」的反对过于激进**：

> 如果 Agent 提出一个无法立即验证、却可能非常严重的反对，
> 系统直接继续锁定 —— 这不合理。

## 二、三档

| 类型 | 处理 | 状态 |
| --- | --- | --- |
| 已验证且达到阻断条件 | 阻止锁定 | `VALIDATED` + 权重 ≥ 阈值 |
| **无法验证但潜在影响严重** | **暂缓锁定 / 人工复核** | **`SUSPENDED`** ← 新增 |
| 已证明不成立 | 解除阻断 | `REJECTED` → `ARCHIVED` |

## 三、实现：**最小**

只加**一个状态**、**两条迁移**、**一处分支**，已有四态语义**一个字节没变**：

```
OPEN → VERIFYING → VALIDATED → RESOLVED → ARCHIVED
                 ↘ REJECTED  → ARCHIVED
                 ↘ SUSPENDED →（只能）→ VERIFYING     ← 新增
```

### 两条硬约束（写进迁移表，不是注释）

| 约束 | 实现 |
| --- | --- |
| **`SUSPENDED → ARCHIVED` 必须非法** | 迁移表里 `SUSPENDED` 出度**只有** `{VERIFYING}` |
| **预算耗尽不能解缓** | `BUDGET_EXHAUSTED` 不满足 `is_genuinely_resolved` ⇒ 继续挡 |

**为什么不给 `SUSPENDED → ARCHIVED`**：那样就能用「归档」绕过暂缓，第三档白加。

### 分档判据**复用**已有阈值，不另立标准

`DISPUTED` 分支里：

```python
sev = severity_of(result.evidence)
if sev >= threshold:          # 高严重度 -> SUSPENDED（锁不上）
    ...造 SUSPENDED 异议...
else:                         # 低严重度 -> 保持原语义：记录不阻断
    disputed += 1
```

`severity_of` 是**可验证异议用的同一个映射**（`F2`=1.0 / `F1`=0.9 / `F4`=0.8 / 未知=0.5）。
**不另立一套标准** —— 否则「什么算严重」会有两个答案。

## 四、一个顺序陷阱（踩了）

第一版把 `SUSPENDED in history` 的判断放在 `is_genuinely_resolved` **之前**，
结果：一条暂缓的异议后来补充证据、真解决了
（`SUSPENDED → VERIFYING → VALIDATED → RESOLVED`），**却永远挡着** ——
因为 `history` 里永远留着 `SUSPENDED`。

**⇒ 那等于「暂缓即永久封死」，与「补充证据后能进正常验证流程」矛盾。**

**正确顺序**：

```
is_genuinely_resolved  -> 放行
SUSPENDED in history   -> 挡住（没解决，含归档放弃）
```

## 五、三实现一致性：**测试立刻抓到了**

加完 Python 侧，`test_vdr_transition_conformance.py` **4 条红** ——
因为项目有**三份独立的 VDR 状态机实现**（Python / ArkTS / C），
而我只改了 Python。

**⇒ 这正是那个测试存在的意义**（文件头写着：
「三份代码各自看着都对，但**少写一条边不会有任何编译错误**」）。

补齐三份：

| 实现 | 改动 |
| --- | --- |
| Python | `ObjectionStatus.SUSPENDED` + 迁移表 + `blocks_lock` + `run_vdr` 分支 |
| ArkTS | `VdrStateMachine.ets` 常量 + `legalTargets` 两条 |
| C | `vdr_state.h` 枚举 + `vdr_state.c` 名字表 + 迁移表 |

**一个编译器抓到的错**：

```c
error: duplicate case value: 'OC_VDR_ARCHIVED' and 'OC_VDR_SUSPENDED' both equal '5'
```

我原以为 `OC_VDR_ARCHIVED,` 后面跟一个 `OC_VDR_SUSPENDED = 5` 就能顺延编号 ——
**实际是 ARCHIVED 隐式取 5，SUSPENDED 也写 5**。
改成显式 `ARCHIVED = 5, SUSPENDED = 6, UNKNOWN = 7`。

## 六、六条验收（外部评审原文）

| # | 验收 | 测试 |
| --- | --- | --- |
| 1 | 高严重度、不可验证异议确实会暂缓锁定 | `test_high_severity_unverifiable_suspends_lock` |
| 2 | 低严重度、不可验证异议不会无差别阻断 | `test_low_severity_unverifiable_does_not_block` |
| 3 | 补充证据后能够进入正常验证流程 | `test_suspended_can_reenter_verification` |
| 4 | **暂缓不能通过 ARCHIVED 或预算耗尽绕过** | `test_suspended_cannot_be_archived` / `test_suspended_always_blocks_regardless_of_budget` / `test_suspended_blocks_even_after_transitions` |
| 5 | 并发、重复、异常不破坏状态约束 | `test_suspended_transition_is_atomic_under_contention`（500 轮）、`test_duplicate_suspended_is_idempotent` |
| 6 | 原有闸门全部通过 | 46 项 |

**另加两条防退化**：

- `test_legal_transitions_keep_the_original_four_states` —— 断言原来四态的迁移**逐条不变**；
- `test_threshold_boundary_is_exactly_the_blocking_threshold` —— 分档边界**就是** `BLOCKING_THRESHOLD`。

## 七、边界（不能声称的）

1. **`SUSPENDED` 不会自动解除** —— 它等**人**补证据或复核。
   **我们没做人工复核界面**，`SUSPENDED → VERIFYING` 只有代码路径；
2. **分档只按 severity** —— 没有考虑「影响面」「可逆性」这些维度；
3. **没有真实样本验证** —— 现有 1,264 条 per-task 结果里**没有 `verifiable=False` 的病例**，
   所以第 1、2 条测试用的是**合成 validator**，不是真实模型输出；
4. **三实现表一致 ≠ 语义一致** —— 一致性测试只比迁移表（文件头自己写着这条边界）。
