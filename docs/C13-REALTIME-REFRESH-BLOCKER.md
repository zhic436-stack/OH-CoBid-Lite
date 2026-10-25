# C-13 实时刷新：三次失败与真实根因（2026-10-25）

> GLM C-13 的后半句：「上线/下线**实时刷新**」。

## 三次尝试，三次失败

| 次 | 做法 | 失败原因 |
|---|---|---|
| 1 | 找 `// [2] 本机作为发送端` 作锚点插 `refreshDevicesLive` | **锚点不存在** → 下游引用未定义方法 |
| 2 | 加「锚点校验，有一个不在就整体中止」 | **校验拦住了**（`trusted: data.action === 1` 不在，我以为是枚举名）—— **这次没改坏文件** |
| 3 | 用完整块（`trusted` + `if` 结束 + 回调结束 + `);`）作锚点，位置对了 | **`deviceChangeCb` 加错了类** → `Property 'deviceChangeCb' does not exist on type 'DeviceRoster'` |

## 真实根因：**两个类，我把回调加错了一个**

`DSoftBusGateway.ets` 里有**两个类**：

| 类 | 有什么 | 谁在用 |
|---|---|---|
| **`DeviceRoster`** | `devicesSummary()` / `visible` map / `deviceStateChange` 订阅 | `BridgeServer` 持有它的实例（`private roster`）|
| **`BridgeServer`** | TCP 桥 / `start` / `stop` / `reply` | `DistributedDemo` 持有它的实例 |

**`devicesSummary()` 在 `DeviceRoster` 里** ✓ —— 我把 `setOnDeviceChange` 也加在那儿了 ✓
**但 `DistributedDemo` 调的是 `this.server.setOnDeviceChange(...)`** ✗ —— `server` 是 `BridgeServer` ✗

**正确的改法**（四步，我没做全）：

1. `DeviceRoster` 加 `deviceChangeCb` 字段 + `setOnDeviceChange(cb)` —— **我加了**
2. `DeviceRoster` 的 `deviceStateChange` 回调里触发 —— **我加了，位置也对了**
3. **`BridgeServer` 加 `setOnDeviceChange(cb)`，转发给 `this.roster`** —— **我漏了**
4. `DistributedDemo` 订阅 —— **我加了**

**漏了第 3 步，所以编译失败。**

## 为什么这一项反复失败

**因为它是「跨两个类接线」的改动**，而我一直按「单文件锚点替换」的套路做 ✗。
**前两次失败在「锚点」，第三次失败在「类的归属」—— 三次都在同一个认知盲区里。**

## 正确的做法（给接手的人）

```typescript
// DeviceRoster 里
private deviceChangeCb: (() => void) | null = null;
setOnDeviceChange(cb: () => void): void { this.deviceChangeCb = cb; }

// deviceStateChange 回调里（if 块之后、回调 } 之前）
if (this.deviceChangeCb !== null) { this.deviceChangeCb(); }

// BridgeServer 里新增（关键的一步，我漏了）
setOnDeviceChange(cb: () => void): void { this.roster.setOnDeviceChange(cb); }

// DistributedDemo
this.server.setOnDeviceChange((): void => { this.refreshDevicesLive(); });
```

**四步，缺一不可。**

## 当前状态

**已回退，`BUILD SUCCESSFUL`，工作区干净。**

**C-13 的「实时刷新」仍是未完成** —— 列表机制（`devices=` 日志）已完成，**但上下线不会自动更新 UI**。
