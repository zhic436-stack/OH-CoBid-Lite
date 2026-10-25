# A-1【心】VDR 状态机 ArkTS 移植（2026-10-25 完成）

> **GLM 清单 A-1**：「VDR 状态机移植（`LEGAL_TRANSITIONS` 同语义、`IllegalTransition` 同行为）
> → hypium 移植 Python 10 条不变量全绿」

---

## 一、做了什么

新增 `ohos-app/ohcobid-framework/src/main/ets/VdrStateMachine.ets`（**BUILD SUCCESSFUL**）。

**逐条对照 `src/ohcobid/protocol/vdr.py`**：

| 项 | Python | ArkTS 移植 |
|---|---|---|
| 六个状态常量 | `OPEN/VERIFYING/VALIDATED/REJECTED/RESOLVED/ARCHIVED` | **同名同值** |
| 迁移表 | `LEGAL_TRANSITIONS` 6 条 | **逐条照搬**（`legalTargets()`）|
| 阻断阈值 | `BLOCKING_THRESHOLD = 0.6` | **0.6** |
| 硬上限 | `MAX_ROUNDS=2` / `RESOLUTION_BUDGET=1` | **同** |
| 非法迁移 | 抛 `IllegalTransition` | **抛 `IllegalTransition`** |
| 同状态幂等 | 空操作 | **同** |
| `ARCHIVED` 出度 | 空集（不可复活）| **空集** |
| `history` 语义 | 追加**目标状态** | **同** |

## 二、迁移表（照搬，未改一字）

```
OPEN       → {VERIFYING}
VERIFYING  → {VALIDATED, REJECTED}
VALIDATED  → {RESOLVED, ARCHIVED}
REJECTED   → {ARCHIVED}
RESOLVED   → {ARCHIVED}
ARCHIVED   → {}          ← 不可复活
```

## 三、一处**有意差异**（写在代码注释里）

Python 的 `is_resolved` 把 `ARCHIVED` 也算「已解决」（为保持既有实验语义）。
移植版**同时提供两个**：

- `isResolved()` —— 与 Python 一致（`RESOLVED` 或 `ARCHIVED`）
- `isGenuinelyResolved()` —— 严格版（只认 `RESOLVED` 且有 `exitReason`）

**评审 09 要求的「归档 ≠ 已解决」靠后者表达。**

## 四、GLM 验收标准的完成度

| GLM 要求 | 状态 |
|---|---|
| `LEGAL_TRANSITIONS` 同语义 | ✅ **逐条照搬** |
| `IllegalTransition` 同行为 | ✅ **抛同名异常** |
| **hypium 移植 10 条不变量全绿** | ❌ **未做** —— 没有写 hypium 测试 |

**所以 A-1 是「移植完成、编译通过」，不是「测试全绿」。**
差的那一步：用 hypium 写测试（`entry/src/ohosTest/` 下已有 hypium 依赖）。

## 五、为什么这一步重要

**GLM 把 A-1 标为【心】（换心脏必做）。**

在此之前，「VDR 状态机」只存在于 Python 端（`src/ohcobid/protocol/vdr.py`），
**端侧完全没有这个逻辑** —— 所以设备上不可能独立判断「一条异议该不该阻断锁定」。

现在它有了一份**语义对齐的 ArkTS 实现**。**这是「协议内核 ArkTS 化」的第一步。**

## 六、下一步（A-1 的收尾 + A-2）

1. **写 hypium 测试**：把 Python 的 `tests/test_vdr_audit.py` 里的 10 条不变量移植过去
2. **A-2**：Bid / Calibration / Allocation 规则移植（比状态机复杂，需要同一份 `frozen_v1.json` 驱动双端）
