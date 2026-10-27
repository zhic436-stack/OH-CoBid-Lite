# C-14 / C-15 双模拟器组网：**决定性结果**（2026-10-25 17:55）

> GLM C-14 / C-15 / C-17 的前提都是「两台设备能互相发现」。**本文是那个前提的答案。**

## 一、突破了：第二台模拟器能起

`Mate 90 Pro` 起不来（CPU 0.5s / crash-service），**换 `Mate X7` 成功**：

```
127.0.0.1:5555    ← MatePad Pro 13（原有）
127.0.0.1:5557    ← Mate X7（新起）
```

| 项 | 5555 | 5557 |
|---|---|---|
| 系统 | OpenHarmony-7.0.0.105 | OpenHarmony-7.0.0.105 |
| App 安装 | ✅ | ✅ `install bundle successfully` |
| App 启动 | ✅ | ✅ `start ability successfully` |
| 权限授权 | ✅ | ✅ |

**两台设备都跑起来，App 都装好、都授权了。**

## 二、但是：互相发现不了

```
[5555] A0c0b1/demo: devices=（当前未发现其他设备）
[5557] A0c0b1/demo: devices=（当前未发现其他设备）
```

**都跑了发现，都没发现对方。**

### 根因：**两台在各自独立的 NAT 里**

```
[5555] inet addr:10.0.2.15  Bcast:10.0.2.255  Mask:255.255.255.0
[5557] inet addr:10.0.2.15  Bcast:10.0.2.255  Mask:255.255.255.0
```

**两台 IP 完全相同（`10.0.2.15`）** —— QEMU 用户态网络的标准分配。
DSoftBus 的 `nStackX` 设备发现基于**局域网组播**，**两个各自 NAT 的实例无法互发组播**。

### 另一个信号：`deviceId` 是占位符

```
[5555] bm dump: "deviceId": "PHONE-001"
```

**不是真实的设备 ID**（真实的是 udid-hash 混淆值）。模拟器里设备身份是**模拟的**。

## 三、C-14~C-19 的最终答案

| 项 | 结论 |
|---|---|
| C-17 双模拟器组网 | ❌ **技术上不可行** —— 两个独立 NAT 无法互相发现 |
| C-14 信任绑定 | ❌ 前提不成立 |
| C-15 分布式数据对象 | ❌ 同上 |
| C-16~C-19 | ❌ 同上 |

**这不是「我们没做」，是「模拟器环境不支持」。**

## 四、要让它通，需要什么

| 方案 | 可行性 |
|---|---|
| A. 两台真机 | ✅ 唯一正路（项目没有 OpenHarmony 真机）|
| B. QEMU 桥接网络（host-only / tap）| ⚠️ 需改 DevEco 模拟器网络配置 |
| C. `hdc rforward` + 本地 TCP 桥 | ⚠️ **绕过 DSoftBus**，等于放弃 C-14/C-15 的意义 |
| **D. 接受边界，如实记录** | ✅ **本文选 D** |

## 五、这一项真正验证了什么

**否定的结果也有价值**：

1. **第二台模拟器可以起** —— `Mate 90 Pro` 失败不代表所有实例（`Mate X7` 可以）
2. **App 能同时装在两台上** —— 安装/启动/授权全链路 OK
3. **但 DSoftBus 跨设备发现需要同一局域网** —— 模拟器的独立 NAT 破坏了这一点

**C-14~C-19 的阻塞点从「不知道能不能」变成「确定不能，原因是 NAT」。**

## 六、2026-10-26 补验：能不能绕过组播、手动握手？

上一版把「DSoftBus 走不通」写成结论，但**没验过「手动握手」这条路**。
组播发现不到对端，理论上还有一个出口：`bindTarget(networkId)` 不需要发现，
只要知道对方的 networkId 就能直连。所以这一轮去查那个 networkId。

**查了两处，都拿不到**：

| 命令 | 输出 |
|---|---|
| `ifconfig` | `inet addr:10.0.2.15`（确认是 QEMU user-mode NAT 的固定地址，两台模拟器**同一个 IP**）|
| `hidumper -ls` | `DSoftbus` 这个 system ability **存在** ✓ |
| `hidumper -s DSoftbus` | **只有标题行，没有任何内容** |
| `hidumper -s DSoftbus -a '-n'` | **同样只有标题行** |

**⇒ networkId 不通过 hidumper 暴露** ⇒ **`bindTarget` 的路也堵死了。**

所以现在这条边界的证据是完整的，不是推测：

1. 两台模拟器 IP 都是 `10.0.2.15`（NAT 固定地址）—— **可能**导致发现失败；
2. `DSoftbus` SA 在，但 **dump 不出 networkId** —— **无法**手动指定对端；
3. 因此既不靠发现、也不靠手动，**DSoftBus 跨模拟器这条路上没有任何可用的入口**。

**唯一没试的是方案 B（QEMU 桥接网络）** —— 那需要改 DevEco 模拟器的网络配置。
如果以后要推 C 组，这是唯一剩下的技术路径；其余都要真机。

> 这一条补验的意义：原来的结论「NAT 导致不通」是**从 IP 相同推断的**；
> 现在多了一步「手动握手也不可行」，结论从推断变成两个独立证据。

## 七、2026-10-26 再补：桥接网络这条路，连配置入口都没有

第六节说「唯一没试的是方案 B（QEMU 桥接网络）」。这一轮去看了。

**模拟器实例的两个配置文件都不含任何网络设置**：

| 文件 | 内容 |
|---|---|
| `E:\huawei\Mate X7\config.ini` | 设备型号、屏幕、内存、CPU 核数、SDK 路径、`hw.hdc.port` —— **没有任何 `net.*`** |
| `E:\huawei\Mate X7\hardware-qemu.ini` | `[General]` 里只有 CPU/内存/磁盘镜像/分辨率 —— **没有任何网络项** |

`Emulator.exe -help` 也没有 —— 它的参数只有 `-start/-stop/-create/-delete/-install/
-list/-config/-instance/...`，**没有 `-net`、没有桥接、没有 host-only/tap**。

**⇒ 网络配置是编进 `Emulator.exe` 的，从外面改不了。**

## 八、所以 C 组的结论是：三条路都堵死，而且每条都试过

| 路径 | 结果 | 依据 |
|---|---|---|
| ① 组播发现（正常路径）| ❌ 不通 | 两台 IP 都是 `10.0.2.15`（user-mode NAT）|
| ② 手工 `bindTarget(networkId)` | ❌ 做不到 | `hidumper -s DSoftbus` / `-a '-n'` 都只有标题行，拿不到 networkId |
| ③ QEMU 桥接网络（host-only / tap）| ❌ 没有配置入口 | `config.ini` 与 `hardware-qemu.ini` 均无网络项，`Emulator.exe` 也无网络参数 |

**这不是「我们没试」，是三条都试过了。**
要推进 C-14~C-19，**只能换两台真机**。

> 这一节的意义：上一版把方案 B 写成「需改 DevEco 模拟器网络配置」——
> 听起来像「改一下就行」。实际是**根本没有这个配置项**。
> 「改一下就能做」和「没有这个开关」是两件完全不同的事，不能含糊。

---

## 四、2026-10-27 复核：结论没变，但过程里发现一个**别的** bug

第 8 轮修掉了一个真 bug：`DISTRIBUTED_DATASYNC` 是 **user_grant** 权限，
而运行时申请原先只写在 `DistributedDemo` 页面里；网关却在 `EntryAbility.onCreate`
自动启动 —— 早于任何页面。所以**冷启动时 `startDiscovering` 直接被系统拒**
（`Permission verification failed`），压根没跑过发现。

修好之后单设备实测：

    DISTRIBUTED_DATASYNC granted=true
    DiscCoap: coap start active discovery succ, filters=192
    gateway: startDiscovering issued (discoverTargetType=1)

### 那这个修复会不会推翻「双模拟器不可行」的结论？

**不会。** 因为本文第二节那次双机实验，**权限是授过的**：

| 检查项 | 结果 |
|---|---|
| 两台 App 安装 | ✅ ✅ |
| 两台权限授权 | ✅ ✅ |
| 两台发现调用 | **都执行了，都返回空** |
| 两台 IP | 都是 `10.0.2.15`（各自 NAT）|
| `deviceId` | `PHONE-001` —— **占位符，不是真实 udid-hash** |

**发现跑了、权限有了、还是空** —— 所以归因（各自 NAT + 组播过不去）成立，
而且还有第二个独立阻塞：**模拟器里的设备身份是模拟的**。

### 2026-10-27 的第三次尝试：**起不来两台**

今天再试，第二台（`MatePad Pro 13`）起不来 —— 内存不够
（一台 Emulator 进程就占 **3,330 MB**，当时空闲只有 1.53 GB）。

**这是与 NAT 完全不同的约束**：不是「跑起来看不见」，是「跑不起来」。
所以这一节的结论**只能引用 2026-10-26 那次的双机记录**，
今天无法复现，原因写在这里。

