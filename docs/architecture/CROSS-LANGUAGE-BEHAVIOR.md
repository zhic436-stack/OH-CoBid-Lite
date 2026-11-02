# 跨语言行为一致性：同一组输入，三套实现，同一个结论

> **外部评审第 4 条**：「三种语言一致，不等于三种运行环境一致。」
>
> 本文补的就是那半句 —— 测试代码在 `tests/test_vdr_behavior_conformance.py`。

## 一、原来只比了什么

`tests/test_vdr_transition_conformance.py` 比的是**迁移表**（7×7 的边），
**不看运行时语义** —— 它自己的文件头就写着这条边界：

> 表一致**不代表**语义一致（比如「同状态幂等」是三份各自的行为）。
> 这一点写在 `docs/architecture/NATIVE-LAYER.md`，不要混着说。

## 二、补上之后，立刻炸出两个真实缺陷

新增 `tests/test_vdr_behavior_conformance.py`：**同一组输入走完整生命周期**，
比对最终 `history` / `is_genuinely_resolved` / `blocks_lock`。

第一次跑，**ArkTS 与 C 各 4 条红**：

```
A_resolved:         ArkTS isGenuinelyResolved()=False, Python=True
B_budget_exhausted: ArkTS blocksLock()=False,  Python blocks_lock=True
C_suspended:        ArkTS blocksLock()=False,  Python blocks_lock=True
D_suspended_then_resolved: ArkTS isGenuinelyResolved()=False, Python=True
（C 侧同样的四条）
```

### 根因：两套实现看 `status`，Python 看 `history`

| 实现 | `is_genuinely_resolved` 原实现 | 问题 |
| --- | --- | --- |
| **Python** | `RESOLVED in history and exit_reason == RESOLVED` | 2026-10-28 已修 |
| **ArkTS** | `status == RESOLVED && exitReason.length > 0` | **恒为 false** |
| **C** | `status == RESOLVED && exit_reason[0] != '\0'` | **恒为 false** |

**恒为 false 的原因**：`LEGAL_TRANSITIONS[RESOLVED] = {ARCHIVED}`（见 `src/ohcobid/protocol/vdr.py`），
所以完整生命周期走完后 `status` 已是 `ARCHIVED`，不等于 `RESOLVED`。
（`legalTransitions(RESOLVED) = [ARCHIVED]`），所以完整生命周期走完后
`status` 已经是 `ARCHIVED`，永远不等于 `RESOLVED`。

**⇒ Python 侧 2026-10-28 修的就是这个 bug（注释里写着「它永远返回 False」），
但 ArkTS 与 C 当时都没同步。**

### 更严重的：核心不变量在 ArkTS 与 C 上根本不成立

| 实现 | `blocks_lock` 原实现 | 后果 |
| --- | --- | --- |
| **Python** | 看 `history`：SUSPENDED→挡、VALIDATED+权重→挡、真解决→放行 | 是 |
| **ArkTS** | `status == VALIDATED && severity >= 0.6` | **归档后不再阻断** |
| **C** | `status == VALIDATED && severity >= 0.6` | **归档后不再阻断** |

**⇒ 那正是本项目核心不变量要挡的东西：「放弃」不等于「解决」。**
**在 ArkTS 与 C 的实现上，这条不变量之前根本不成立 —— 一条 VALIDATED 后被归档的
高权重异议，在设备上不会挡住锁。**

**这不是文档问题，是**设备端实现与 Python 侧行为不同**。

## 三、修复

三套实现统一成同一判定顺序：

```
1. 真解决了（RESOLVED in history && exit_reason == "resolved"） -> 放行
2. 曾经 SUSPENDED（在 history 里）                            -> 无条件阻断
3. 历史里没有 VALIDATED                                       -> 不阻断
4. 其余                                                       -> 权重达阈值才阻断
```

| 实现 | 改动 |
| --- | --- |
| **ArkTS** | `isGenuinelyResolved()` / `blocksLock()` 改成看 `history`，顺序同上 |
| **C** | 加 `history_contains()` 静态函数；两个判定改成同上；补 `#include <string.h>` |

## 四、五组输入（判据写死在测试里）

| # | 输入序列 | 期望 `blocks_lock` | 验的性质 |
| --- | --- | --- | --- |
| A | OPEN→VERIFYING→VALIDATED→RESOLVED→ARCHIVED（exit=resolved） | **False** | 真解决 ⇒ 放行 |
| B | OPEN→VERIFYING→VALIDATED→ARCHIVED（exit=budget_exhausted） | **True** | **放弃 ⇒ 仍然挡住** |
| C | OPEN→VERIFYING→SUSPENDED | **True** | **暂缓 ⇒ 挡住** |
| D | OPEN→VERIFYING→SUSPENDED→VERIFYING→VALIDATED→RESOLVED→ARCHIVED（exit=resolved） | **False** | 暂缓后补证据真解决 ⇒ 放行 |
| E | OPEN→VERIFYING→REJECTED→ARCHIVED（exit=evidence_rejected） | **False** | 证据不成立 ⇒ 放行 |

**场景 D 是最重要的一组** —— 它同时钉住两件事：
**暂缓不能永久封死**（补证据后能真解决），**但也不能靠「重开一次」就解除**（必须真解决）。

## 五、结果

```
pytest tests/test_vdr_behavior_conformance.py -q
...............  (15 passed)
```

15 条 = 5 场景 × 3 实现（Python 对判据 / ArkTS 对 Python / C 对 Python）。

## 六、这件事的意义

**外部评审第 4 条经复查成立，而且更严重**（本节测试首次运行红 8 条，见 `tests/test_vdr_behavior_conformance.py`）：

- 不是「证明方式不够」，是**两套实现真的有 bug**；
- 那个 bug 恰好落在**项目的核心不变量**上（归档不解除阻断）；
- **如果只比迁移表，这个 bug 永远发现不了** —— 因为迁移表是对的，判定函数是错的。

**⇒ 这条修复的价值，大于任何一份新文档。**

## 七、边界（不能声称的）

1. **比的是行为结论，不是逐位等价** —— `history` 数组比了，但 `to_payload()` 的
   字段名/顺序没有跨语言逐字节比对；
2. **只覆盖 5 组输入** —— 不是所有可能的迁移路径；
3. **并发下的跨语言一致性没测** —— 三套各自的锁机制不同（Python `threading.Lock`、
   ArkTS 单线程事件循环、C 无锁），**没有做跨语言的并发对照**；
4. **C 的 `blocks_lock` 现在有 `strcmp("resolved")` 硬编码** ——
   如果 `ExitReason.RESOLVED` 的值改了，C 侧不会自动跟随。
   **这是一个真实的漂移风险，没有闸门守**。
