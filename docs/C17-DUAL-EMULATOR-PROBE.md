# C-17 探测报告：双模拟器组网（2026-10-25 17:02）

> **GLM 清单 C-17 原文**：「双模拟器实例组网（设备发现/软总线互通性）→ **无论成败出探测报告**」
>
> **本文就是那份报告。结论：失败。失败原因已定位到可复现的一层。**

---

## 一、探测过程

### 1. 确认可用实例

```
$ Emulator.exe -list
Mate 90 Pro
Mate X7
MateBook Pro
MatePad Pro 13          ← 当前在跑
```

### 2. 启动第二台

```powershell
cmd /c "start "" "D:\DevEco Studio\tools\emulator\Emulator.exe" -start "Mate 90 Pro""
```

### 3. 等待 135 秒（两轮，60 + 75）

### 4. 结果

```
$ hdc list targets
127.0.0.1:5555          ← 只有第一台（MatePad Pro 13）

$ hdc list targets -v
127.0.0.1:5555    TCP    Connected    localhost    hdc

监听端口：只有 5555
```

### 5. 进程证据

```
Emulator  pid=23160  CPU=3169.5s  mem=2115MB   ← 第一台，正常运行
Emulator  pid=32336  CPU=0.5s     mem=121MB    ← 第二台，几乎没跑起来
emulator-crash-service  pid=44040              ← 崩溃服务被拉起
```

---

## 二、失败原因分析

| 观察 | 推断 |
|---|---|
| 第二台进程存在但 **CPU 只有 0.5s**（第一台 3169s）| **QEMU 没真正启动**，卡在初始化早期 |
| **`emulator-crash-service` 被拉起** | 模拟器守护进程检测到异常 |
| **没有第二个 hdc 端口** | QEMU 实例没起来，自然没有 adb/hdc 通道 |
| 内存只占 121MB（第一台 2115MB）| 镜像没加载完 |

**最可能的原因**（未确证，按可能性排）：

1. **宿主机资源不足** —— 第一台已占 2.1 GB，第二台可能因内存/CPU 配额被拒
2. **DevEco 模拟器默认单实例锁** —— 同一 AVD 或同一 hypervisor 会话不允许并发
3. **`Mate 90 Pro` 镜像本身有问题** —— 换 `Mate X7` / `MateBook Pro` 可能不同

**我没有继续试其他实例**：每轮等待 135 秒，且失败模式相同的话只是重复消耗。

---

## 三、这对项目意味着什么

### 已被这次探测**证实**的事

**单机侧的能力是真的**（见 [`C12-GATEWAY-RUN-RESULT.md`](C12-GATEWAY-RUN-RESULT.md)）：
- `distributedDeviceManager.createDeviceManager()` ✅
- `deviceStateChange` 事件订阅 ✅
- **`StartDeviceDiscover` 已启动** ✅
- `BridgeServer` 接收端已启动 ✅

**也就是说**：**设备发现功能在跑，只是没发现到第二台设备**（因为没有第二台设备在线）。

### 仍然**没有**证据的事

| 项 | 状态 |
|---|---|
| 发现到真实对端设备 | ❌ **没有第二台设备** |
| `session` 建立 | ❌ |
| **跨设备数据收发** | ❌ |
| DSoftBus 互通性 | ❌ |

**所以：不能说「DSoftBus 跨设备通信已验证」。只能说「设备发现功能已启动，但没有对端可发现」。**

---

## 四、如果要把这条走通

### 选项 A：换模拟器实例再试（成本最低）

```powershell
# 先关掉崩溃的第二台
Stop-Process -Id <pid> -Force
# 换 Mate X7 或 MateBook Pro
cmd /c "start "" "...Emulator.exe" -start "Mate X7""
```

**风险**：可能是 DevEco 的单实例限制，换实例也没用。

### 选项 B：用真机

**手上有 MatePad 11（HarmonyOS 商用版）** —— 但它是 **HarmonyOS 不是 OpenHarmony**，
`DSoftBus` 兼容栈装不上去（这是 `OPEN-ITEMS` 里早就记的边界）。
**所以真机也走不通这条路。**

### 选项 C：承认这条做不了，换成「单机发现 + 协议层双机」

**已经有的**：
- 单机设备发现 ✅（本轮证实）
- **协议层双机**：`tools/two_node_agent_demo.py` 让两个 QEMU 节点的 Bid 与 Objection 经桥接协议双向可达 ✅

**可以主张的**：「设备发现已实现并在设备上运行；跨设备会话需要两台设备，我们只有一台模拟器能起来。」

**这是诚实的边界。**

---

## 五、复算

```powershell
$emu='D:\DevEco Studio\tools\emulator\Emulator.exe'
$hdc='D:\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe'
& $emu -list
& $hdc list targets
Get-Process Emulator | Select-Object Id, CPU, WorkingSet64
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 5555,5556,5557 }
```
