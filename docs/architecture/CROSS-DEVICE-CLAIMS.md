# 跨设备：两条证据、两个环境、**不能拼成一句**

> **一句话**：我们有两类跨设备证据，**分别成立，但没有任何一处能支持
> 「原生鸿蒙应用之间跑通了 DSoftBus 端到端协商」**。
> 本文把每条证据的边界钉死，免得被（或被我们自己）说成一条完整的链路。

---

## 一、两条证据

| | **A · 原生双模拟器** | **B · QEMU 兼容栈双节点** |
| --- | --- | --- |
| **跑的是什么** | 两个 OpenHarmony 模拟器上**各装一份原生 App**（ArkTS + 原生 C） | openEuler Embedded 22.03 的**软总线兼容栈**（适配层，不是 OpenHarmony App） |
| **链路** | **TCP 桥**：`hdc fport` 转发 + 设备 A **主动 `connect`** 到设备 B 的 `BridgeServer` | **真 DSoftBus 会话**：hichain 互信 + CoAP 发现 + 定向消息 |
| **谁发起** | **设备 A 自己**（不是主机中继） | 节点侧脚本驱动 |
| **实测数字** | **`diff_count = 0`**（对端结论与独立 Python 验算逐位一致） | **4 条消息 / 808 字节 / `broadcast_drops = 0`**，`criteria_passed = true` |
| **证据文件** | `results/cross-node-agent-result.json` | `results/l4-dsoftbus-formal-20261006.json` · `adapters/ohos/evidence/qemu-runs/` |

### 各自支持什么

**A 支持的是**：
- 两个 **OpenHarmony 实例**上的 App 能各自运行、能**自己发起**连接、能交换协商数据；
- 交换的结果与一份**独立实现**的 Python 验算逐位一致（`diff_count = 0`）。

**B 支持的是**：
- 在**软总线兼容栈**上，两台节点能建立 **DSoftBus 会话**（hichain 互信 + 发现 + 定向投递）；
- 投递完整（`broadcast_drops = 0`），判据全过。

### 各自**不**支持什么

| 不能说 | 为什么 |
| --- | --- |
| **「原生鸿蒙应用之间跑通了 DSoftBus 会话」** | A 的链路是 TCP 桥，**不是** DSoftBus；B 的一端**不是** OpenHarmony App。**没有任何一条同时满足「两端都是原生 App」和「链路是 DSoftBus」。** |
| 「A 的 `diff_count = 0` 说明 DSoftBus 通」 | `diff_count` 量的是**结论一致性**，与链路类型无关。换任何能传字节的链路都能量。 |
| 「B 的 808 字节说明 App 之间能协商」 | B 投的是**兼容栈**上的定向载荷，不经过 App 的协商逻辑。 |
| 「两条加起来就是端到端」 | 拼不起来：缺的正是**交叉点**——「原生 App ⇄ 原生 App 且走 DSoftBus」这一种组合，**本轮两个环境都做不出来**。 |

---

## 二、为什么拼不起来（四个已实测的成因）

在 OpenHarmony 模拟器上建 DSoftBus 会话，卡在下面四处（逐条实测记录见
`docs/evidence/ADAPTATION-EVIDENCE.md` 与 `docs/OPEN-ITEMS.md`）：

| # | 成因 | 换什么能破 |
| --- | --- | --- |
| ① | 两台模拟器各自 NAT，**都报 `10.0.2.15`**，组播过不去 | 桥接网络 |
| ② | 模拟器**没有桥接网络选项**（`--help` 与 `config.ini` 均无该开关） | 模拟器版本支持，或真机 |
| ③ | 每个实例约 4 GB，两台 8 GB，**本机内存不够** | 更大内存 |
| ④ | 两台 `deviceId` **都是占位符 `PHONE-001`** | **只能真机** |

前三条是环境问题，第四条是**身份问题**——而身份问题不解决，即使网络通了，
两台设备在软总线眼里也是同一台。

---

## 三、所以「跨设备」这一栏我们到底主张什么

**主张**（每一条都能被独立核对）：

1. **协议与传输解耦**：同一套协商协议跑在 loopback、TCP 桥、软总线兼容栈三种链路上，
   协议层代码不感知差异（`transports.py` 的 `mode` 只影响建连方式）。
2. **跨设备决策可复核**：A 那条路里，设备 A 自己发起连接拿回结论，并与独立实现逐位比对
   （`diff_count = 0`）。
3. **软总线兼容栈这一层是通的**：B 那条路支持「会话能建、消息能投、能不丢」（`broadcast_drops = 0`）。

**不主张**：

- 「原生鸿蒙应用之间的 DSoftBus 端到端协商已完成」——**没有这条证据**，本轮也做不出来。
- 「DSoftBus 上的性能/规模」——B 只发了 4 条 / 808 字节，量级不足以谈性能。

---

## 四、这一栏在材料里怎么读

任何时候看到「跨设备」的说法，请按下面的顺序核：

1. **链路上跑的是什么？**（TCP 桥 / DSoftBus / loopback）
2. **两端是什么？**（原生 App / 兼容栈节点 / 主机进程）
3. **它支持的是上面第 1 条还是第 2 条？**

**只要第 1 项的答案与第 2 项不匹配，就不是「原生 App 的 DSoftBus 闭环」。**
`tools/check_cross_device_claims.py` 会在文档里把这种「拼起来写」拦下来。

---

## 五、要破这一条，需要什么

| 需要 | 说明 |
| --- | --- |
| **两台真机**，`deviceId` 不同 | 破 ④，这是最关键的一步 |
| 或者：模拟器支持桥接网络 + 本机 ≥ 12 GB | 破 ①②③，但 ④ 仍在 |

**⇒ 这不是「以后补一句」，是要换硬件。** 材料里写的是这个意思，不是拖延。

---

## 六、**DSoftBus 网关那一段：代码在，但它走不到成功分支**

> 这一节是 2026-10-29 补的。**代码里一直写着，文档里一直没说。**
> 外部评审第 7 条把它挑出来了 —— 挑得对。

`ohos-app/ohcobid-framework/src/main/ets/DSoftBusGateway.ets:505-528` 里存的是：

```typescript
this.agentDevice.set(nodeId, '');       // 存空串
```

而 `:692` 处是：

```typescript
if (targetDevice !== undefined && this.hub.hasSession(targetDevice)) { ... }
```

**⇒ `hub.hasSession('')` → `false` → `ok = false`。
也就是说：这条 DSoftBus 路径永远走不到成功分支。**

### 为什么是空串，而不是「随便填个值让它跑起来」

`:508-523` 的注释把原因写得很清楚，这里转述：

- `agentDevice` 这个 Map 的用途是 **`targetDevice`**（**对端**的 device id），不是本机；
- 而对端发来的 `hello` 帧（Python 侧 `dsoftbus.py:240`）**只有 node_id，没有 device id 字段**；
- 所以这个 Map **无从填起真实值**；
- **存假值会让 `hasSession` 静默返回 `true`，从而伪造出「发成功了」。**

**⇒ 这是「如实失败」，不是 bug。**
一个永远返回 false 的网关，比一个永远返回 true 的网关诚实。

### 那真正的跨设备是怎么走通的

**TCP 桥**（`results/device-initiated-p2p.json`，`diff_count = 0`）——
它不经过 `hub`，也不依赖这个 Map。这就是 [`../docs/architecture/CROSS-DEVICE-CLAIMS.md`] 第一条证据。

### 所以这一栏的正确说法

| 不能说 | 能说 |
| --- | --- |
| 「DSoftBus 网关跑通了」 | 「网关的**编译与装机**跑通了（L3），**会话路径在代码里是刻意失败的**」 |
| 「跨设备走软总线」 | 「跨设备走 **TCP 桥**；DSoftBus 会话**没有建立过**」 |

**⇒ 这一条我们已经写进 `docs/DEVICE-GAP-LEDGER.md` 第 3 条（真机会改变结论）。
现在再在跨设备这篇里单列一节 —— 因为它是**最容易被误读**的一处。**
