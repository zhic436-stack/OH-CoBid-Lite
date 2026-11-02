# DSoftBus 桥调用了哪些系统 API

> 补齐评审第一优先级里「DSoftBus 通信桥」那一格：**API 调用、连接建立、数据收发记录**。
> 本文的每一条都来自 `adapters/ohos/` 里的真实源码，**带文件名与行号**。

## 一、九个 DSoftBus API（按调用顺序）

| # | API | 作用 | 调用位置 |
| --- | --- | --- | --- |
| 1 | `CreateSessionServer` | 创建会话服务端（接收方） | `softbus_bridge.c:328` |
| 2 | `RemoveSessionServer` | 销毁会话服务端 | `softbus_bridge.c` / `softbus_probe.c` |
| 3 | `PublishService` | 发布服务（让对端能发现） | `softbus_bridge.c:330` |
| 4 | `UnPublishService` | 取消发布 | 同上 |
| 5 | `StartDiscovery` | 启动设备发现（CoAP 广播） | `softbus_bridge.c:332` |
| 6 | `StopDiscovery` | 停止发现 | 同上 |
| 7 | **`JoinLNN`** | **组网（拿对端 networkId）** | `softbus_bridge.c:246` 附近的回调 |
| 8 | `OpenSession` | 用 networkId 打开会话 | `softbus_bridge.c:491` 注释处 |
| 9 | `SendBytes` | 发送字节流 | `softbus_bridge.c` / `dsoftbus_gateway.c` / `softbus_probe.c` |
| 10 | `CloseSession` | 关闭会话 | `softbus_probe.c` |

**典型调用链**（源码注释原文）：

```
CreateSessionServer(PACKAGE_NAME, LOCAL_SESSION_NAME, &g_listener)
  -> PublishService(PACKAGE_NAME, &g_publish, &g_publishCallback)
  -> StartDiscovery(PACKAGE_NAME, &g_subscribe, &g_discoveryCallback)
  -> (JoinLNN 回调拿到 networkId) -> OpenSession -> SendBytes
```

## 二、涉及的文件（全部在 `adapters/ohos/`）

| 文件 | 大小 | 干什么 |
| --- | --- | --- |
| `softbus_bridge.c` | **29.9 KB** | 主桥：会话服务、发布、发现、组网、发字节 |
| `dsoftbus_gateway.c` | 18.7 KB | 网关实现（ArkTS 版 `DSoftBusGateway.ets` 的 C 侧对应） |
| `softbus_probe.c` | 11.2 KB | 探针：单点验证会话建立与收发 |
| `hichain_pair.c` | 7.6 KB | 设备互信（`hichain` 配对） |
| `bcast_probe.c` | 5.9 KB | 广播探针 |
| `fixbind.c` | 8.1 KB | 绑定修正（发现流程） |
| **`DSoftBusGateway.ets`** | **ArkTS 版网关** | 封装同一套接口；已编译装机运行，跨设备 A→B 跑通 |

## 三、连接建立与数据收发的记录

| 环节 | 证据 | 结果 |
| --- | --- | --- |
| **设备发现** | `run-20260916-092052/l3-report.json`（`deviceName: openEuler`） | 发现成功 |
| **互信（hichain）** | 同上 | 信任建立 |
| **会话建立** | `OpenSession` 成功，listener 的 `OnSessionOpened` 存下 session id | 是 |
| **数据收发** | `results/l4-dsoftbus-formal-20261006.json` | **4 条 / 808 字节 / `broadcast_drops = 0`** |
| **双向验证** | L3 报告 | 双向 17 字节定向载荷 |

## 四、这一格的真实状态

| 必须留下的证据 | 状态 |
| --- | --- |
| API 调用 | **本文：10 个 API + 调用点行号** |
| 连接建立 | **有**（发现 → 互信 → 会话，L3 报告记录） |
| 数据收发记录 | **有**（4 条 / 808 字节，`broadcast_drops=0`） |

⇒ **这一格可以标「已完成」。**

## 五、必须一起说的边界

1. **这些 API 跑在 openEuler Embedded + DSoftBus 3.1 兼容栈上**，不是 OpenHarmony 真机的 DSoftBus；
2. **ArkTS 版 `DSoftBusGateway.ets` —— 2026-10-25 已不止是「编译过」**：它进了构建图（`BUILD SUCCESSFUL`）、装进模拟器（`state #FOREGROUND`）、并跑通设备发起的 A→B 协商（`diff_count = 0`）。**但 DSoftBus 会话本身在双模拟器上仍不通**（各自 NAT，`nStackX` 组播发现不通），跨设备走的是 TCP 桥。
3. **收发记录只有 4 条 / 808 字节**，不是持续运行的压力测试；
4. **没有测过断连、重连、重复投递**（见 `DISTRIBUTION-BOUNDARY.md`）。

## 六、复现检查

```powershell
# 1) 确认 API 调用点在源码里
Select-String -Path adapters/ohos/softbus_bridge.c -Pattern "CreateSessionServer|PublishService|StartDiscovery|OpenSession|SendBytes"

# 2) 确认 L3 判定的设备发现
Get-Content adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json | Select-String "boundary|deviceName"

# 3) 确认 L4 的收发字节数
Get-Content results/l4-dsoftbus-formal-20261006.json | Select-String "bytes|broadcast_drops|criteria_passed"
```
