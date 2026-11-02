# VDR 异议门控审计

> 审计问题：**有没有哪条路径，让「未解决的有效异议」绕过了门控、直接进入锁定？**
> 结论先给：**G4（VDR 闭环）没有绕过路径；G3（主实验方法）不设 VDR 门控——这是两个方法的定义不同，不是缺陷。**
> 下面把状态、迁移、异常路径与测试逐条列清。

## 一、异议的完整状态

VDR 的状态定义在 `src/ohcobid/protocol/vdr.py`，**只允许**这些迁移，其余一律抛 `IllegalTransition`：

```
OPEN  →  VERIFYING  →  VALIDATED  →  RESOLVED
                    ↘  ARCHIVED
```

`LEGAL_TRANSITIONS`（`vdr.py:71`）是白名单，非法迁移直接抛错——**审计链断了要立刻可见**，不允许悄悄改状态。
同状态重复调用是幂等空操作。

**阻断判据**：`BLOCKING_THRESHOLD = 0.6`（严重度）、`MAX_ROUNDS = 2`（最多两轮）、`RESOLUTION_BUDGET = 1`（修正预算）。
凡是 `VALIDATED` 且未 `RESOLVED` 的异议，按定义**必须阻断锁定**。

## 二、两条锁定路径（这是本文最重要的部分）

### G3（主实验方法）：不设 VDR 门控

`src/ohcobid/baselines/cobid.py:170`：

```python
decision = lock(task.task_id, selected_id, checks)   # checks 只来自交叉检查
```

`lock()`（`locking.py:46`）的判据是：

```python
disputed = any(result.status == CheckStatus.DISPUTED for result in results)
decision = DECISION_LOCK if not objections and not disputed else DECISION_LOCK_DISPUTED
```

⇒ **G3 的 `lock_disputed` 含义是「检测到异议，但照样锁定」**。
它**不消费 VDR 状态**，所以 VDR 的未解决异议**不会**阻止它锁定 —— 这是**设计如此**，不是漏洞。

### G4（VDR 闭环）：门控强制

`src/ohcobid/baselines/cobid_objection.py` 在 G3 管线之上加一层 VDR：

```
异议提出 → 原 Agent 修正 → 再验证 → 决定是否允许 Lock
```

其 `lock_disputed` 含义是「**VDR 判定不允许锁定**（存在未解决的有效异议）」。

⇒ **两个方法同名不同义**，G4 更严格。跨臂比较 `lock_disputed` 占比时**必须指明是哪条臂**，
不能混着说——这一点写在 `cobid_objection.py` 的模块 docstring 里。

## 三、异常路径逐条核对

| 异常路径 | 处理方式 | 是否可能绕过门控 |
| --- | --- | --- |
| **超时**（接收端 2.0s） | `recv_timeout` 返回空，`_schema_error` → 不影响 VDR 状态 | 不会（超时不会把 VALIDATED 变 RESOLVED） |
| **模型报错** | `gateway.call()` 返回带 `error.kind` 的 envelope，不抛异常 | 不会 |
| **预算耗尽**（`RESOLUTION_BUDGET=1`） | 修正预算用完 → 异议保持未解决 | 不会（反而更可能阻断） |
| **重试** | `MAX_ROUNDS=2` 上限 | 不会 |
| **恢复执行** | run 带 `workflow_fingerprint`，代码变了拒绝静默恢复 | 不会 |
| **重复提交** | 终态恰一次提交（引擎 journal 里的 `*-run_terminal_committed.json` 为证） | 不会 |
| **非法状态迁移** | `IllegalTransition` 直接抛错 | 不会（失败即暴露） |
| **绕过门控直接锁定** | 见第二节：G3 不设门控（设计如此）、G4 门控强制 | **G3 是定义，不是绕过** |

## 四、不变量

> **在 G4 上，凡是仍未 `RESOLVED` 的 `VALIDATED` 异议，都不能进入最终锁定状态。**

这条不变量由两处保证：
1. `vdr.py` 的状态白名单（非法迁移抛错）
2. `cobid_objection.py` 在锁定前显式检查未解决异议

## 五、测试覆盖

| 测试文件 | 用例数 | 覆盖 |
| --- | --- | --- |
| `tests/test_vdr.py` | 40 | 状态机、迁移合法性、阻断阈值、预算 |
| `tests/test_vdr_isolation.py` | 11 | G3 侧字节一致性（保证加 G4 没动 G3） |
| `tests/test_numeric_final_answer.py` | 7 | 校验器取最终答案（本轮新增） |

```
python -m pytest tests/test_vdr.py tests/test_vdr_isolation.py -q   -> 51 passed
python -m pytest tests/ -q                                          -> 363 passed
```

## 六、遗留与边界

- **G3 不设 VDR 门控是设计选择**：主实验要比的是「交叉检查带来的错误检出」，若同时叠加 VDR 门控就分不清归因。
- **跨臂 `lock_disputed` 不可直接比较**：G3 与 G4 同名字段含义不同，见第二节。
- **真机/双机上的门控行为未验证**：现有验证都在 loopback 与 QEMU 兼容栈上。
