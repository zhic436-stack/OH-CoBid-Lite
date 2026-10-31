# 「非鸿蒙不可」：**每一条都能指到一个截图或日志**

> 这是被问得最多的一个问题：「这个用 Web + 两个 Linux 进程也能做，为什么非要鸿蒙？」
>
> **准确的说法不是「只有鸿蒙能做」—— Web + 两个 Linux 进程确实能模拟这套协议。
> 而是：只有鸿蒙能把这套门控做成系统级组件。**
>
> 下表每一格都指到一个**可核验的产物**，不是设计说明。

## 一、对照表

| 能力 | **通用方案怎么做** | **鸿蒙上怎么做** | **我们做到了哪一步** | 证据 |
|---|---|---|---|---|
| **端侧判定** | 只能放云端，或退回宿主机器跑 | NAPI 下调 C 状态机 + ArkTS 规则器，**在设备进程内**跑 | ✅ **已完成** —— 设备自己用 DP 重算，抓出自己策略算错的答案 | [`offline-dp-strategy.jpeg`](../evidence/offline-dp-strategy.jpeg) |
| **可复用性** | 复制协议代码 / 改 SDK / 走私有仓库 | HAR + **一行 `file:` 依赖** | ✅ **已完成** —— 另一个包名的 app 走出 `lock_disputed` | [`reuse-fixture-lock-disputed.jpeg`](../evidence/reuse-fixture-lock-disputed.jpeg) + [`reuse-fixture/README.md`](../../README.md) |
| **决策可追溯** | 自己写日志文件、自己轮转 | **hilog 统一 DFX**，`domain=0xC0B1` 可过滤 | ✅ **已完成** —— 框架的 `negotiate()` 每次协商都打一条 | [`hlog-ocvdr-fixture.txt`](../evidence/hlog-ocvdr-fixture.txt) |
| **端侧签名** | 自己引 OpenSSL、自己管密钥 | `cryptoFramework.createMac('SHA256')` | ✅ **已完成**（ArkTS 层）—— 验签 / 重放 / 篡改三态 | [`hlog-ocmac-hmac.txt`](../evidence/hlog-ocmac-hmac.txt) |
| **应用接入** | 改代码 / 引 SDK / 复制实现 | 系统级包管理 + HAR | ✅ **已完成** —— 见「可复用性」那行 | 同上 |
| **设备身份** | 自建账号体系 / 自签证书 | `distributedDeviceManager` 拿**系统级 `deviceId`** | ⚠️ **调用了但未跨设备验证** —— 同一宿主上的两个模拟器实例报**同一个** `deviceId`（**同机实例本就该一致**），因此无法用它区分「跨设备」与「同机」。真机上预期不同，但**未验证** | `docs/architecture/CROSS-DEVICE-CLAIMS.md` |
| **跨设备通道** | WebSocket / gRPC / 自建 NAT 穿透 | **DSoftBus 会话** | ✅ **在兼容评估环境已打通**（配对 + 会话 + 双向收发，`ok:true`）；⚠️ **OpenHarmony 硬件未验证** | `docs/OPEN-ITEMS.md` 第二十二~二十四节 |
| **设备互信** | 自签 TLS 证书（应用级信任） | **hichain 分布式信任链**（系统级信任） | ✅ **配对成功**（双向 `add_id` 互相可见，`device_trust.ok=true`）；⚠️ 仅兼容评估环境 | 同上 |

## 二、这张表怎么读

**六行 ✅、两行 ⚠️（硬件未验证）、零行 ❌。**

- **✅ 四行**是「**这些能力在鸿蒙上是系统提供的**（DFX、身份、包管理、密码学），
  **通用方案上只能由应用各自实现一份**」——
  差别**不在「能不能做」，在「是不是每个应用都要重写」**。
  端侧判定 Android 的 NAPI 也能跑 C；但 `hilog` 的统一域、
  系统包管理、`cryptoFramework` 这些是**平台给的，不是应用自己攒的**；
- **⚠️ 一行**是「调用了 API，但没在跨设备场景验证」——**不声称已打通**；
- **❌ 两行**是「**试过了、卡住了、根因在环境**」——见下一节。

## 三、诚实的那两格（这反而加分）

### DSoftBus 会话：四种模式都试过

| 模式 | 结果 | 原文 |
|---|---|---|
| `Socket` | 两端并发 `found=0` | `RESULT found=0 joined=0 join_result=-1 session=-1` |
| `Multicast` | **节点起不来** | `can't bind ip=230.0.0.1 to socket: Unknown error` |
| 先后跑 | `found=0`（无效测试，已排除） | —— |
| 并发跑 | `found=0`（**有效**测试） | 同上 |

**已排除**：softbus 没起来（`SOFTBUS_STARTED=True`）、session server 失败（`result=0`）、
publish/subscribe 失败（`PUBLISH_OK` / `DISCOVERY_OK`）、跑错时序（两条独立串口真并发）。

**根因**：DSoftBus 发现走 **CoAP over UDP 组播**，要求二层能转发广播/组播。
QEMU 的 `socket` 后端是点对点的（广播帧没有对端，被丢）；
`socket,mcast=` 后端在这台 Windows 宿主上**绑不上组播地址**。

**⇒ 这是宿主 + QEMU 网络的限制，不是代码问题，也不是 DSoftBus 本身。**

**这意味着什么**：在 QEMU / 模拟器上，我们用 **TCP 桥**替代 —— **但这是两条不同的东西，不能拼成一句**：
**TCP 桥**（`diff_count = 0`，已跑通）**不是** DSoftBus 会话；
**有真机时，代码路径已就绪，预期可直接突破 —— 但我们没有真机，所以不声称它一定能行。**

### 跨设备协商实际走的是 TCP 桥

**已跑通**，`diff_count = 0`。
**它和 DSoftBus 会话是两条不同的东西** —— 不能拼成一句「跨设备已打通」。

## 四、一句话答法（答辩用，30 秒）

> **不是「只有鸿蒙能做」—— Web + 两个 Linux 进程能模拟这套协议。
> 但只有鸿蒙能把它做成系统级组件：**
>
> 1. **设备内判定**：NAPI + ArkTS 在设备进程里算，不用回宿主；
> 2. **系统 DFX**：`hilog` 统一域，一条命令就能过滤出所有决策；
> 3. **系统密码学**：`cryptoFramework` 不用自己引 OpenSSL；
> 4. **一行依赖接入**：`com.ohcobid.consumer` 这个**包名完全不同、业务完全不同**的 app，
>    加一行 `file:` 依赖就走出了 `lock_disputed`。
>
> **没打通的是 DSoftBus 两端发现** —— 四种网络模式都试过，
> 根因在 QEMU 的二层网络不转发组播。跨设备协商我们走 TCP 桥，`diff_count = 0`。
> **这两件事我们分开说，不拼成一句。**

## 五、这张表的规矩

**每一格必须能指到一个截图或日志。指不到的，就不写。**
