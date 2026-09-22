# OpenHarmony 侧适配层（DSoftBus 网关）

这里放**跑在 OpenHarmony 设备上**的那一半：一个 ArkTS 网关，把
[`ohcobid.transport.dsoftbus`](../../src/ohcobid/transport/dsoftbus.py) 定义的桥接协议
接到 OpenHarmony 的分布式软总线上。

## 一、为什么拆成两半

OpenHarmony 的分布式能力通过 **ArkTS** API 暴露，**没有 Python 绑定**。所以：

```
Python 侧（协议、实验、指标）  ── TCP 桥接协议 ──▶  ArkTS 网关  ──▶  DSoftBus
```

这样拆不是为了好看，而是为了让**没有设备时进度不被卡住**：

| 拆分带来的好处 | 具体收益 |
|---|---|
| 桥接协议可以离线完整验证 | Python 侧的全部分帧/路由/ACK/广播/降级逻辑已被 8 项离线测试覆盖，**不需要任何设备** |
| 必须等设备的部分被压到最小 | 只剩"ArkTS 网关把同一套协议接到 DSoftBus"这一件事 |
| 协议层零改动 | 换传输后端时，Bid/Calibration/Allocation/Cross-check/Lock 一行都不用改 |

## 二、桥接协议（Python ↔ ArkTS 的**契约**）

**分帧**：`[4 字节大端长度][UTF-8 JSON]`。

TCP 是字节流、没有消息边界，必须显式分帧——否则长消息必然被截断。
参考实现见 `ohcobid/transport/dsoftbus.py::encode_frame` / `decode_frame`，
以及测试里的 `FakeGatewayServer`（**它就是本协议的参考实现**）。

| 方向 | `kind` | 字段 |
|---|---|---|
| Py → GW | `hello` | `node_id` |
| Py → GW | `send` | `to`（接收方 agent_id）、`message`（完整消息对象） |
| Py → GW | `discover` | — |
| GW → Py | `recv` | `from`、`message` |
| GW → Py | `send_ok` | `message_id`、`ok`（bool） |
| GW → Py | `devices` | `devices`：`[{device_id, device_name, device_type, network_id, trusted}]` |

两条容易做错的约定：

1. **`send_ok.ok = false` 必须如实回**。Python 侧靠它统计 `broadcast_drops`；
   如果不管成功与否都回 `true`，链路劣化在实验里就完全不可见了。
2. **`devices[].trusted` 必须区分两条链路**（见下）。把"看得见"当成"能通信"，
   是这套 API 上最常见的坑。

## 三、设备侧要做的三件事（对应官方 API）

### 1. 设备发现

```ts
import { distributedDeviceManager } from '@kit.DistributedServiceKit';

const dm = distributedDeviceManager.createDeviceManager('com.example.ohcobid');
dm.on('discoverSuccess', (data) => { /* data.device: DeviceBasicInfo */ });
dm.on('deviceStateChange', (data) => { /* data.action / data.device */ });
dm.startDiscovering({ discoverTargetType: 1 });
// 退出页面时务必 stopDiscovering() + off(...)
```

### 2. 信任绑定（**能通信的前提**）

```ts
// bindType: 1 = PIN 码方式；会弹系统 UI 让用户确认
dm.bindTarget(deviceId, { bindType: 1 }, (err, data) => { /* ... */ });
```

> ⚠️ **发现链路 ≠ 可信设备链路。** `startDiscovering` 成功只说明"看得见"；
> 真正能发消息必须 `bindTarget` 成功（设备进入 DDS 已同步状态）。
> Python 侧的 `DeviceInfo.trusted` 就是为这个区分存在的。

### 3. 数据传输

API 18 起官方推荐同 Kit 的 `abilityConnectionManager`：

```ts
const sessionId = abilityConnectionManager.createAbilityConnectionSession(
  'ohcobid-session', context, peerInfo, connectOptions
);
abilityConnectionManager.connect(sessionId);
abilityConnectionManager.on('receiveData', sessionId, (data) => { /* ArrayBuffer */ });
abilityConnectionManager.sendData(sessionId, buffer);
```

**注意 `sendMessage` 的文本上限是 1KB**，更大的必须走 `sendData`（ArrayBuffer）。
Python 侧统一走**字节通道**，正是为了不为大小分叉。

## 四、权限与部署前提

| 项 | 内容 |
|---|---|
| 权限 | `ohos.permission.DISTRIBUTED_DATASYNC`（在 `module.json5` 的 `requestPermissions` 声明） |
| 账号 | 参与协作的设备**登录同一账号** |
| 网络 | Wi-Fi 场景要求**同一局域网**（DSoftBus 不支持跨子网） |
| 组网 | 必须已完成设备绑定认证 |
| 签名 | OpenHarmony 某些版本要求**系统应用签名**，否则发现失败（`reason=1008 DM_NOT_SYSTEM_APP`） |
| 发现限制 | 单次发现持续 **2 分钟**、最多 **99 台**——所以 `discover()` 返回的是**快照**，不是实时视图 |

## 五、Python 侧的环境变量

| 变量 | 含义 |
|---|---|
| `OHCOBID_DSOFTBUS_HOST` | 网关地址。**未设置时 `build_gateway_from_env` 返回 `None`**，实验干净地退回离线 loopback |
| `OHCOBID_DSOFTBUS_PORT` | 网关端口，默认 `9527` |

### L4 每 Agent 端点配置

`l4_transport.json` 是 L4 的公开拓扑：Agent A 接到 `qemu_node_1`，Agent B/C 接到
`qemu_node_2`。传入 `--transport dsoftbus --transport-config adapters/ohos/l4_transport.json`
时，配置必须恰好覆盖本轮全部 Agent；缺失、未知 Agent 或非法端口会在实验开始前失败，
不会退回 loopback。全局环境变量仅保留给旧的单端点命令。

这里的 Agent 决策进程运行在宿主 Python；QEMU 节点提供 DSoftBus 消息跨设备转发。
因此 L4 运行证据只能支持“跨设备通信参与协商”，不能支持“Agent 在 OpenHarmony 设备侧运行”。

## 六、QEMU 双节点 L3 验证入口

| 脚本 | 用途 |
|---|---|
| `run_qemu_l3.ps1` | **一条命令跑完 L3**：启动双节点 → 配置 → 部署 → 建群+加入 → 定向链路 → 验收。支持 `-DryRun` / `-KeepRunning` / `-SkipProvision` / `-SkipDeploy` / `-Stop` |
| `run_l4_cross_device.ps1` | 在已完成 L3 信任的双节点上启动 L4 relay、G3 和证据校验；不清理全局进程 |
| `run_qemu_pair.ps1` | 校验镜像、启动两个 QEMU 节点、记录 PID/串口端口/日志路径，可用 `-Stop` 只停止本脚本启动的实例。`-NetworkMode Socket` 是本机唯一可用的二层模式（Multicast 会 `can't bind 230.0.0.1`）；`-VirtioSerialHostPortN` + `-BridgeHostListen` 给每节点挂一个 pci-serial 通道（客户机侧就是 `/dev/ttyS0`，ttyS1..3 是无驱动的空节点） |
| `send_qemu_serial.ps1` | 连接一个 QEMU 串口，执行初始化命令并保存完整回显 |
| `expect_qemu_serial.ps1` | 按"看到什么再发什么"的方式驱动串口，供下面两个脚本使用 |
| `provision_qemu_node.ps1` | 设置 IP/SN、拉起 `softbus_server_main`，并**校验日志里的初始化横幅**（不再靠被截断的 `ps` 输出） |
| `deploy_qemu_probe.ps1` | base64 分块把二进制推入客户机，回读 SHA256 校验 |
| `build_pair_zig.ps1` / `build_probe_zig.ps1` | Zig 交叉编译（后者带 `-Standalone`，用于不需要 DSoftBus 客户端的探针） |
| `bridge_host.py` | **宿主侧通道**：监听 QEMU pci-serial chardev 的反连（宿主持有监听、QEMU 反连）。帧格式 `[4 字节大端长度][UTF-8 JSON]`；`--go-file` 保证客户机桥就绪前一个字节都不发（早发会滞留 tty 缓冲、让桥读到错位半帧）；`--raw` 是原始字节探针，发 `[无换行, 带换行, 无换行]` 三变体，一次运行即可判别「行规约缓冲」类假设 |
| `run_bridge_channel.ps1` | **一键判定宿主↔客户机字节通道**：停旧对 → 等端口真可绑 → 宿主监听 → 起 QEMU（Socket + 反向 chardev）→ provision → 部署桥 → `/dev/ttyS0` 起桥 → 见到 `BRIDGE_CHANNEL` 才放行 → 写 `verdict.txt` |
| `diagnose_serial_channel.ps1` | **方向性诊断**：同一次运行读三个互相独立的计数器（宿主原始字节数、客户机 UART `rx`/`tx`、桥日志），用来区分「字节没过通道」「过了但没人读」「读了但解析失败」 |
| `verify_qemu_l3.py` | 三段判定（设备信任 / 定向链路 / CoAP 发现），生成可审计的 `l3-report.json` |
| `hichain_pair.c` | 非交互版 hichain 建群/加入（`host` / `join`），用于建立设备信任 |
| `softbus_probe.c` | DSoftBus 探针：`server` 被动模式、以及主动 JoinLNN+OpenSession+SendBytes |
| `bcast_probe.c` | 网络排查探针：`listen` / `send` / `sniff`，用于判断广播是否跨越 QEMU 链路 |
| `softbus_bridge.c` | **设备侧桥**：把 DSoftBus 接到 Python 的桥接协议（`hello` / `discover`→`devices`；`send` 暂回 `ok:false`）。用法 `softbus_bridge <tcp端口或字符设备> <秒数>`。字符设备模式（`/dev/ttyS0`，QEMU pci-serial）会设 raw 并**回读 termios 自证**（`BRIDGE_TERMIOS icanon=…`）。帧读写统一用 `read`/`write`：`recv`/`send` 在字符设备上必然失败（ENOTSOCK），这个坑曾让「字节到了 UART 而桥零日志」持续一整轮 |

启动前在 `D:\oee-img` 放置镜像，并可选地按
`qemu_image_manifest.example.json` 建立 `qemu_image_manifest.json` 记录
官方来源与 SHA256。脚本不会使用来源不明的镜像替代该步骤。

## 七、当前状态（如实标注）

| 项 | 状态 |
|---|---|
| Python 侧桥接客户端 + Transport 适配 | ✅ 已实现，**8 项离线测试全通过** |
| 桥接协议规格（本文档第二节） | ✅ 已冻结 |
| 参考实现（假网关） | ✅ `tests/test_dsoftbus_transport.py::FakeGatewayServer` |
| **ArkTS 侧网关 `DSoftBusGateway.ets`** | ⚠️ **已写出骨架，但未在设备上编译或运行** |
| 端到端设备验证 | ❌ 未做——缺一台运行 **OpenHarmony 6.0.0.1** 的设备与 DevEco 工程 |
| **C 侧 QEMU 网关、L3/L4 证据脚本** | ✅ 已在双 QEMU 兼容栈编译、部署并运行；L4 通过 DSoftBus 传输完成 3 任务 × 6 组别的 mock 协商验收，详见 `evidence/qemu-runs/20260921-223749-l4/`。Agent 决策仍在宿主 Python，非 OpenHarmony 兼容栈验证（非真机） |
| **QEMU 双节点运行环境** | ✅ QEMU 11.1.0 + 官方 SP4 镜像；双节点启动、互 ping、DSoftBus 3.1 服务启动 |
| **QEMU L3 device trust** | ✅ 已通过——hichain P2P 群组加入双端 `result=0`，互认对端 UDID |
| **QEMU L3 定向链路** | ✅ 已通过——`JoinLNN result=0`、双端 `SESSION_OPENED result=0`、`OHCOBID_L3_PROBE` 完整到达 |
| **QEMU L3 CoAP 发现** | ✅ 已通过——双端 `DEVICE_FOUND` 互认对端 UDID；**依赖 `fixbind.so` 垫片**（`-NoShim` 可复现失败） |
| **Python ↔ 设备桥（宿主侧 TCP）** | ❌ **未打通**——`-netdev user` 的 hostfwd 在这套配置下不可用（客户机与 slirp 网关连 ARP 都不通）。设备侧桥本身正常（`BRIDGE_LISTEN` + 客户机内 `netstat` 可见），Python 客户端也正常，缺的只是这一段链路；见 `evidence/L3-REPORT.md` 第十七节 |
| **L3 证据报告** | `evidence/L3-REPORT.md`，机器可读 `evidence/qemu-runs/l3-report.json` |

> **诚实声明**：`DSoftBusGateway.ets` 目前是**依据官方 API 文档写出的骨架**，
> 没有经过 DevEco 编译，也没有在真机/模拟器上跑过。它可作为实现的起点与规格参照，
> **但不能当作"已在 OpenHarmony 上验证通过"的证据**。
> 端到端验证需要设备条件具备后才可能完成。
