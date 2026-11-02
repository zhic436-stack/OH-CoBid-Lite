# 端侧分布式行为：现状、方案与阻塞（如实说明）

> 这一页回答评委最可能问的那句话：**「你的 App 到底用了鸿蒙的分布式能力吗？」**
>
> **2026-10-26 的答案**：
> - **接线做了、也跑通了**：两台模拟器上，设备 A 主动发起 TCP 连接、设备 B 用本地
> MT19937 算出 Bid 回传，跨设备 VDR 闭环判出 `lock_disputed`，与 Python 独立验算 `diff_count = 0`
> （`docs/evidence/dual-device-vdr-d24-20261026.txt`）。
> - **但用的不是 DSoftBus**：双模拟器各自 NAT（都 `10.0.2.15`），`nStackX` 组播发现不通，
> DSoftBus 会话建立不起来、hichain 也无从绑定。**跨设备实际走 TCP 桥**（`hdc fport` + 设备发起连接）。
> - **仍未做到**：真机（只有 x86_64 模拟器）、跨两台物理主机、DSoftBus 会话本身。
>
> 下面是完整细节。**第二~七节保留的是 2026-10-21 的状态**（那时确实还没接线），
> 读的时候请以本节为准；第八节之后是实测记录。

## 一、已经有的东西（可核验）

`ohos-app/ohcobid-framework/src/main/ets/DSoftBusGateway.ets` —— 四个可直接用的部件：
> 2026-10-26 更正：原指向 `adapters/ohos/DSoftBusGateway.ets`（469 行，早期版本，**不是实际编译的那个**）。真正进构建图、装机运行、并跑通跨设备 A→B 的是 framework 里这份。

| 部件 | 作用 |
| --- | --- |
| `encodeFrame(payload)` / `FrameReader` | 帧编解码（带长度前缀，流式拼包） |
| `DeviceRoster` | 可信设备名单与在线状态 |
| `SessionHub.open(deviceId, context)` / `send(deviceId, frame)` | 按 deviceId 打开会话、发帧 |
| `BridgeServer.start()` / `handleFrame()` | 接收端：收帧 → 回调 → 回执 |

⇒ 也就是说：**协议层、帧层、会话层、设备名册都在仓库里**，缺的是把它接到 App 的 UI 上。

## 二、接线做到哪一步了（2026-10-21 更新）

**已完成（静态可核验，全部检查通过）**：

1. **补上了真正的断点**：`DSoftBusGateway.ets` 原来在 `adapters/ohos/`，**在 App 模块之外** —— ArkTS 不能跨模块 import，这才是"就差接线"的字面意思。现已复制一份到
   `ohos-app/entry/src/main/ets/common/DSoftBusGateway.ets`（当时放进 app 模块）。
   ** 2026-10-28 更正**：后来它被**移进框架模块** ——
   `ohos-app/ohcobid-framework/src/main/ets/DSoftBusGateway.ets`，
   app 侧改为 `import ... from '@ohcobid/framework'`。
   现在 `entry/src/main/ets/common/` 里只剩 `contract.ets`；
   上面那一行的路径**已经不存在**。
2. **写好了演示页** `ohos-app/entry/src/main/ets/pages/DistributedDemo.ets`：
   - 接收端：`new BridgeServer()` → `start()`，收帧后回执；
   - 发送端：`new SessionHub()` → `open(peerDeviceId, ctx)` → `encodeFrame({...})` → `send(peer, frame)`；
   - 页面自带状态（已发/已收帧数），并明确标注「未在双机环境验证」。
3. **没有动 `Index.ets`**，所以现有构建不受影响；演示时把本页加进路由即可。

**验证结果**（本机实测）：

| 检查 | 结果 |
| --- | --- |
| `python ohos-app/verify-structure.py` | **87 项 / 0 失败**（原 87 项，逐步增加到 87 项） |
| `python ohos-app/contract-test.py` | **15 项 / 0 失败** |
| `python tools/check_links.py` | 死链 **0**，结论 △ 通过 |

**仍未完成**：双机联调（需要两台设备 + 设备互信）。这一项**只能在有硬件时做**。

## 三、缺口到底在哪（2026-10-21 的状态，已过时——见开头）

现在的 App（`ohos-app/entry/.../Index.ets`，287 行）是一个 **HTTP 只读客户端**：
连主机的 `/api/overview` 看板、刷新、留证、离线演示。

**没有用到**：软总线（`@ohos.distributedHardware`）、分布式数据服务（`distributedDataObject`）。

## 四、两个补法（按性价比）

### 方案 A：设备 A 经软总线发帧、设备 B 收到并回执

- **要做什么**：App 里加一个页面，用 `SessionHub.open(deviceB, ctx)` 建会话 → `send(peer, encodeFrame(bidFrame))`；B 端用 `BridgeServer.start()` 收帧并回执。
- **改动量**：约 1 天（接线 + 双机联调）。**决策仍是 mock**，但性质从「传输通道验证」变成「端侧分布式收发演示」。
- **代价/风险**：需要**两台鸿蒙设备**在同一分布式网络下，且都完成设备互信授权。

### 方案 B：用 `distributedDataObject` 同步协商状态到第二台设备

- **要做什么**：把协商状态放进 `distributedDataObject`，两台设备共享同一对象，B 端实时看到 A 端的状态变化。
- **改动量**：约 1–2 天，API 面更浅。
- **代价/风险**：同样需要两台设备 + 互信；只能证明「状态同步」，不证明「协商帧收发」。

## 五、为什么双机联调还没做（**2026-10-21 的阻塞，2026-10-26 已解除**）

> 下面这张表记录的是当时的阻塞。**其中「没有第二台设备」与「hdc 不可用」都已经解除** ——
> 2026-10-25/26 起了两台模拟器（MatePad Pro 13 @5555 + Mate X7 @5557），
> 装了两份 App，并跑通了设备发起的 A→B 协商。保留原文是为了说明当时的判断依据。

| 阻塞 | 证据 |
| --- | --- |
| **没有第二台设备** | 项目里唯一真机是华为 MatePad 11（HarmonyOS 商业版） |
| **当前环境没有设备连接** | `hdc` 不在 PATH，`hdc list targets` 无从执行 |
| **设备是 HarmonyOS 商用版，不是 OpenHarmony** | 项目 aarch64 C 桥依赖 openEuler Embedded 的 libsoftbus 与 root shell，无法部署在该平板上 |
| 冻结边界 | 项目已进入维护阶段，不在真机跑 Agent、不改 ArkUI/HAP 的大改 |

⇒ **在没有两台设备的环境里写 ArkTS 接线代码并提交，是无法验证的**——我们不提交跑不通的代码，所以这一项**停下来如实登记**。

## 六、如果给两台设备，这是最快的路径

1. 两台设备都开「开发者模式 + 同一局域网 + 设备互信授权」；
2. 用一个页面调 `SessionHub.open(otherDeviceId, getContext(this))`，成功后 `send()` 一帧；
3. 对端 `BridgeServer.start()` 收到帧后回一帧；
4. 录屏 + `hdc hilog` 抓取收发日志，作为「端侧分布式收发」的硬证据。

## 七、答辩时的口径（**2026-10-21 版，已不适用**）

> 下面这段里「双机接线因为手上只有一台设备还没完成」**已经不成立**。
> 现在的口径请用开头那三条（接线做了、用的不是 DSoftBus、真机与 DSoftBus 会话仍未做到）。

> 「鸿蒙的分布式能力只经 ArkTS 暴露、没有 Python 绑定。我们把**协议与传输解耦**：
> 协议层在主机侧完整实现并跑完 900 次实验，传输层已经把软总线网关写完，
> 端到端的双机接线因为**手上只有一台设备**还没完成，这一项我们不主张已实现。」

⇒ 这条口径的好处：**主动说出没做完的部分**，比被问出来强；而且代码在仓库里，评委可以自己核验到「不是空口」。

## 八、模拟器实测记录（2026-10-21 03:16）

之前的阻塞条件「`hdc` 不可用、无设备」**已解除**：本机装有 DevEco Studio（含 OpenHarmony 7.0.0.105 / API 26 模拟器镜像），已实测跑通：

```
# 启动模拟器（注意：不要传 -instancePath，工具自己会拼实例名）
D:\DevEco Studio\tools\emulator\Emulator.exe -start "MatePad Pro 13"

# 设备
hdc list targets        →  127.0.0.1:5555   TCP Connected

# 装机（未签名 HAP 被模拟器接受）
hdc install -r ohos-app/entry/build/default/outputs/default/entry-default-unsigned.hap
                        →  install bundle successfully

# 启动
hdc shell aa start -a entry -b com.ohcobid.lite.terminal
                        →  start ability successfully

# 留证
hdc shell snapshot_display -f /data/local/tmp/ohcobid.jpeg
hdc file recv /data/local/tmp/ohcobid.jpeg docs/assets/emulator-ohcobid.jpg
```

**截图**：[`assets/emulator-ohcobid.jpg`](../../assets/emulator-ohcobid.jpg) —— 首屏可看到四张硬数字卡片（24/24 · 900 · 1 对 6 · 170.0 对 1413.4）与「刷新 / 发起协商 / 离线演示 / 访问留证」四个操作。

⇒ 现在可以主张的事实：**App 在 OpenHarmony 7.0.0.105 模拟器（API 26.0.0，x86_64，平板镜像）上真编、真装、真运行**。

**运行态证据**（`docs/evidence/emulator-run-20261021.txt`）：

```
机型: emulator           API: 26
软件版本: emulator 7.0.0.107(SP8DEVC00E16R1P1)
com.ohcobid.lite.terminal / entry / EntryAbility   state #FOREGROUND   #ACTIVE
```

**仍未完成**：**双设备**软总线收发。（注意：下面「宿主是单例」这个结论**2026-10-26 已被推翻**——
同一天先后起 MatePad Pro 13 与 Mate X7 两台，`hdc list targets` 同时看到 5555 与 5557。
当时失败可能是启动参数或实例名冲突，不是单例限制。）实测过程：`Emulator.exe` 宿主是**单例**——先后试过 `-avd`、`-instancePath` 的父/子目录两种写法、并给第二台单独设置 `hw.hdc.port=5557`，`-start` 第二次均被忽略，`hdc list targets` 始终只有 `127.0.0.1:5555` 一台、监听端口也只有 5555。**需要第二台真机**（或在 DevEco Studio 的 Device Manager 里能同时拉起两台时的环境）。

另注：用 `hdc shell uinput -T -c 1082 1736` 点击「离线演示」后截图无变化——因为**离线演示的内容就是默认首屏**（四张数字卡片），这一步不构成新的证据，如实记录。
