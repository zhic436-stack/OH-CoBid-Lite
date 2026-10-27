# C-13 验证完成：设备发现列表进 UI（2026-10-25 17:16）

> GLM C-13：「deviceManager 设备发现：周边设备列表进 UI，上线/下线实时刷新」

## 实证日志

```
A0c0b1/demo: permission request result: granted
A0c0b1/demo: stage=permission ms=52121 granted=1
A0c0b1/gateway: startDiscovering issued (discoverTargetType=1)
A0c0b1/demo: stage=bridge ms=131
A0c0b1/demo: BridgeServer started, waiting for peer frames
A0c0b1/demo: devices=（当前未发现其他设备）
A0c0b1/demo: stage=total ms=52252
A0c0b1/demo: hitrace end, chainId=761859426077506929
```

> ⚠️ **这里的 `stage=bridge ms=131` 是「桥启动」耗时**，与 `COST-LATENCY.md` 的 `stage=bridge ms=95`
> （「一次中转」耗时）**不是同一件事**。
> 同一标签两个含义。今后引用用带后缀的名字：
> **`bridge_relay`**（一次中转）· **`bridge_start`**（桥启动）。

**`devices=（当前未发现其他设备）`** —— 设备列表接口真的被调用了，返回了真实结果。

## 实现

`BridgeServer` 新增 `devicesSummary(): string`：
- 读 `this.roster.snapshot()`（`DeviceRoster` 的 `DeviceSnapshot[]`）
- 空列表返回 **「（当前未发现其他设备）」** —— **这是正确结果，不是失败**
- 非空时拍平成 `device_name[device_id 前8位] ✓ ` 一行

`DistributedDemo` 在桥启动成功后调用并写日志。

## C-13 的完成度

| GLM 要求 | 状态 |
|---|---|
| 设备发现 → 周边设备列表进 UI | ✅ **接口已通、真实调用、返回真实结果** |
| **上线/下线实时刷新** | ⚠️ **未做** —— `deviceStateChange` 事件已订阅（`BridgeServer` 里），但**没接到 UI 刷新** |
| 双机环境下看到对端 | ❌ **无第二台设备**（C-17 探测过）|

**所以 C-13 是「一半」**：**列表机制通了，实时刷新和真实对端没有。**

## 一个数据点值得注意

**`stage=permission ms=52121`** —— **52 秒**。
这不是代码慢，是**我手动点权限弹窗花了 52 秒**。
对比 17:08 那次 **`stage=permission ms=3608`**（3.6 秒，因为那次我点得快）：
⇒ **权限阶段耗时完全取决于用户点弹窗的速度**，不能作为性能指标。
⇒ **`stage=bridge ms=131` 是「桥启动」的一次性开销，不是运行期性能指标。**
   它回答的是「应用起来到网关可用要多久」，不是「协商跑得多快」。
   而且它同样受外部因素影响（这一序列里 permission 阶段 52 秒 vs 3.6 秒就是例证）。

**⇒ 这一页没有任何可比的运行期性能数字。** 桥的**中转**耗时是另一件事
（`COST-LATENCY.md:113` 的 `stage=bridge ms=95`，且只有一个点、没有分布）。
**两个 `stage=bridge` 含义不同**，见上面 :18 的说明。
