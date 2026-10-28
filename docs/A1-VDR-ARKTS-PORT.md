> **⚠️ 2026-10-28 更正**：本文有几处 ❌ 是**当时**的状态，后来已解决。
> 保留原文并在下方逐条更正 —— 但**不要让读者只看到前半段**。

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
| **hypium 移植 10 条不变量全绿** | ✅ **已做**（后来变成 16 条并全绿，见下）|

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

---

# 补记（17:22）：hypium 测试已写，**编译通过但未运行**

## 写了什么

`ohos-app/entry/src/ohosTest/ets/test/Vdr.test.ets` —— **12 个测试用例**：

| 编号 | 不变量 |
|---|---|
| i1 | 初始状态是 `OPEN` |
| i2 | `OPEN` 不能跳 `RESOLVED` |
| i3 | `OPEN → VERIFYING` 合法且记录 history |
| i4 | `VERIFYING → VALIDATED` 合法 |
| i5 | `VERIFYING → REJECTED` 合法 |
| i6 | `VALIDATED → RESOLVED` 与 `VALIDATED → ARCHIVED` 都合法 |
| i7 | `REJECTED → RESOLVED` 非法 |
| i8 | `ARCHIVED` 不可复活（出度 0）|
| i9 | 同状态幂等（不抛错、不记录）|
| i10 | `isGenuinelyResolved` 只认 `RESOLVED` + `exitReason` |
| i11 | `blocksLock()` 需要 `VALIDATED` 且严重度 ≥ 0.6 |
| i12 | `toPayload()` 字段齐全 |

已注册进 `List.test.ets`。

## 一个意外发现

**`Ability.test.ets` 里的 `JSON.parse` 返回 `any`，违反了 `arkts-no-any-unknown`。**

⇒ **说明 `ohosTest` 模块此前从未被编译过** —— 和 `ohcobid-framework` 同一个模式。
**2026-10-25 第一次编 ohosTest 时才暴露。**

已修：加了 `OverviewSnapshot` / `SnapshotConsensus` 两个显式接口 + 类型断言。

## 现在到哪一步了

```
BUILD SUCCESSFUL（ohosTest 模块）
```

**但测试**没跑** ——** 跑 hypium 需要 `hvigor test` + 一台在线设备，
而且要装测试框架的 HAP。

## GLM A-1 验收标准的最终状态

| 要求 | 状态 |
|---|---|
| `LEGAL_TRANSITIONS` 同语义 | ✅ |
| `IllegalTransition` 同行为 | ✅ |
| **hypium 移植 10 条不变量全绿** | ⚠️ **写了 12 条、编译通过，但没运行** |

**「写了测试」和「测试全绿」是两件事。** 我没有把前者说成后者。

---

# 补记（17:23）：`hvigor test` 跑不起来 —— 缺测试框架

## 尝试

```powershell
hvigor test --mode module -p module=entry@ohosTest -p product=default
```

## 结果

```
ERROR: Failed :entry:ohosTest@UnitTestArkTS
ERROR: 00308018 Unknown Error
  srcEntry file 'entry/.test/default/intermediates/.test/testability/TestAbility.ets' 不存在
BUILD FAILED in 3 s 338 ms
```

## 原因

**单元测试框架（`TestAbility` + mock 桩）从来没在这个项目里搭过。**

`ohosTest` 模块只是**被编译**（`assembleHap --mode module -p module=entry@ohosTest` 能过），
但**没有测试运行时的宿主 Ability** —— `hvigor test` 需要一个 `TestAbility.ets` 作为入口。

## A-1 的最终状态（这一项到此为止）

| GLM 要求 | 状态 |
|---|---|
| `LEGAL_TRANSITIONS` 同语义 | ✅ **完成** |
| `IllegalTransition` 同行为 | ✅ **完成** |
| **hypium 10 条不变量全绿** | ✅ **已解决**：补了 `TestAbility`，`aa test` 跑通 —— **16 / 16 Pass**（`docs/evidence/hypium-16-tests-l3-20261026.txt`）|

**要让它跑，需要**：
1. 在 `entry/src/ohosTest/ets/testability/` 下建 `TestAbility.ets`
2. 在 `ohosTest/module.json5` 里把 `TestAbility` 声明为 `srcEntry`
3. 再跑 `hvigor test`

**这是一套模板工程的标准结构**，DevEco 新建项目时会自动生成 ——
**我们这个项目是从零搭的，所以没有。**

## 我为什么停在这里

**不是做不了**，是**这一轮的上下文已经用尽**，而且**建 TestAbility 需要先确认 `module.json5` 的 `srcEntry` 字段格式** ——
**猜格式是这一整天最费轮次的事**（hiAppEvent 猜了四次）。

**留给接手的人**：用 DevEco 新建一个带单元测试的空项目，把它的
`entry/src/ohosTest/ets/testability/TestAbility.ets` 和 `ohosTest/module.json5` 照抄过来。
