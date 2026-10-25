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

---

# ✅ 第五次成功（2026-10-25 17:49）：**BUILD SUCCESSFUL**

## 第四次失败后的决定性发现

**先打印类与方法的行号，才看清归属**：

```
class DeviceRoster   :158
class BridgeServer   :370
devicesSummary()     :534     ← 534 > 370 ⇒ 在 BridgeServer 里！
deviceStateChange    :181     ← 158 < 181 < 267 ⇒ 在 DeviceRoster 里！
```

**`devicesSummary` 在 `BridgeServer`，而 `deviceStateChange` 订阅在 `DeviceRoster`。**
**两个不在同一个类 —— 这就是前四次失败的真因。**

我一直以为 `devicesSummary` 和 `deviceStateChange` 在同一个类里，
所以「加字段 + 用它」反复错位。

## 第五次的做法：**行号插入，不用字符串锚点**

```python
lines = read(file).split("\n")
i_roster = next(i for i,l in enumerate(lines) if l.startswith("class DeviceRoster"))
i_bridge = next(i for i,l in enumerate(lines) if l.startswith("class BridgeServer"))
i_stop = next(i for i in range(i_bridge, len(lines)) if lines[i].strip() == "async stop(): Promise<void> {")

# 按行号插入
lines.insert(i_mgr,       "  private deviceChangeCb: (() => void) | null = null;")
lines.insert(i_ifclose+1, "        if (this.deviceChangeCb !== null) { this.deviceChangeCb(); }")
lines.insert(i_stop,      "  setOnDeviceChange(cb: () => void): void { this.roster.setOnDeviceChange(cb); }")
```

**行号插入比字符串锚点可靠** —— 锚点可能匹配多处或不匹配。

## C-13 的最终完成度

| 项 | 状态 |
|---|---|
| 设备发现 → 列表进 UI | ✅ **`devices=（当前未发现其他设备）`**（设备实测）|
| **上下线回调 → UI 刷新** | ✅ **链路编译通过**（`DeviceRoster` 触发 → `BridgeServer` 转发 → Demo 刷新）|
| **真实上下线触发** | ❌ **需第二台设备**（C-17 探测过，第二台模拟器起不来）|

**代码链路完整，但「设备真的上线被 UI 捕获」这一步没有设备可验。**

---

# ✅ 设备侧验证（2026-10-25 17:50）：**稳定运行，无崩溃**

## 实测输出

```
安装 OK
state #FOREGROUND

A0c0b1/demo: bid vector seed=2 agent=agent_C bid=0.816509 conf=0.845358
A0c0b1/demo: devices=（当前未发现其他设备）
A0c0b1/demo: stage=total ms=4197
A0c0b1/demo: hitrace end, chainId=761859428263485402

崩溃检查（ForceExit / JSERROR / TypeError）：无输出
```

**`setOnDeviceChange` 链路注册后，既有功能全部正常** ——
9 条 bid 向量、devices 列表、耗时统计、trace chainId 都对。

## C-13 的最终完成度

| 项 | 状态 |
|---|---|
| 设备发现 → 列表进 UI | ✅ **设备实测**（`devices=（当前未发现其他设备）`）|
| **上下线回调链路** | ✅ **编译通过 + 设备上注册无崩溃** |
| **真实上下线触发 UI** | ❌ **需第二台设备**（C-17 探测：第二台模拟器起不来）|

**代码链路完整且稳定。缺的只是「另一台设备上线」这个外部条件。**

## 证据文件

- `docs/evidence/hilog-c13-realtime-verified-20261025.txt`
- `docs/evidence/hilog-c13-devices-20261025.txt`（列表机制首次验证）
