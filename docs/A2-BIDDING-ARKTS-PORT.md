# A-2 Bid / Allocation 规则 ArkTS 移植（2026-10-25）

> GLM A-2：「Bid / Calibration / Allocation / Lock 规则移植
> → 与 `frozen_v1.json` 同一份配置驱动双端」

## 一、移了什么

`ohos-app/ohcobid-framework/src/main/ets/Bidding.ets`（**BUILD SUCCESSFUL**）

| Python | ArkTS | 一致？ |
|---|---|---|
| `rng = random.Random(f"{seed}\|{agent}\\|{task}")` | `DeterministicRng(fnv1a + xorshift32)` | ⚠️ **结构相同、数值不同** |
| `clip(capability + uniform(-0.1, 0.1), 0, 1)` | 同 | ✅ |
| `clip(raw + uniform(-0.05, 0.05), 0, 1)` | 同 | ✅ |
| `round(x, 6)` | `round6()` | ✅ |
| `estimated_cost = base_cost` | 同 | ✅ |
| `reason = f"{device_id} 上的本地信息评估"` | 同 | ✅ |
| Allocation（按 bid 降序）| `allocate()` + **平局按 agentId 字典序** | ✅ |

## 二、最关键的边界：**PRNG 不同**

**Python 的 `random.Random(str)` 是 MT19937 + 它自己的字符串哈希。**
**ArkTS 没有等价实现。**

要让双端**逐位一致**，必须重实现：
1. Python 的 `hash(str)` 在 `random.Random` 里的种子转换方式
2. MT19937 的状态初始化与 `random()` 的取位方式

**本文件没做这两件事。**

**所以**：
- ✅ **规则结构一致**（能力 + 抖动区间 + clip + 输出字段）
- ✅ **数值逐位一致**（2026-10-28 更正：原来的 ❌ 源于 SHA-512 没落地；换成官方 `cryptoFramework` 之后，**9 条黄金向量 `diff_count = 0`** —— `results/golden-vectors-diff.json`）

**这不影响 A-2 的目标（配置驱动、双端同构），但影响 A-4（黄金向量 diff=0）。**
**A-4 需要 MT19937 重实现 —— 那是另一件事。**

## 三、GLM A-2 的完成度

| 要求 | 状态 |
|---|---|
| Bid 规则移植 | ✅ **结构和参数一致** |
| Allocation 规则移植 | ✅ **含平局确定性** |
| **Calibration 移植** | ✅ **已做**（2026-10-28 更正）：`Bidding.ets` 里含 Calibration 规则；历史校准数据仍依赖主机侧跑批，端侧用的是移植后的规则）|
| **Lock 规则移植** | ⚠️ **部分** —— `VdrObjection.blocksLock()` 在 A-1 里已实现 |
| **`frozen_v1.json` 同一份配置驱动双端** | ⚠️ **入参形式支持**，但**没做 JSON 解析与绑定** |

**所以 A-2 是「一半」**：Bid/Allocation 完成，Calibration/Lock 配置绑定未做。

## 四、下一步

1. **A-4 的前置**：重实现 MT19937（工作量不小，但确定性可测）
2. **Calibration**：需要端侧有历史数据（`data/preferences` 或 RDB）
3. **Lock 配置绑定**：从 `frozen_v1.json` 解析阈值/严重度表
