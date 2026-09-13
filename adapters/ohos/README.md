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

## 六、当前状态（如实标注）

| 项 | 状态 |
|---|---|
| Python 侧桥接客户端 + Transport 适配 | ✅ 已实现，**8 项离线测试全通过** |
| 桥接协议规格（本文档第二节） | ✅ 已冻结 |
| 参考实现（假网关） | ✅ `tests/test_dsoftbus_transport.py::FakeGatewayServer` |
| **ArkTS 侧网关 `DSoftBusGateway.ets`** | ⚠️ **已写出骨架，但未在设备上编译或运行** |
| 端到端设备验证 | ❌ 未做——缺一台运行 **OpenHarmony 6.0.0.1** 的设备与 DevEco 工程 |

> **诚实声明**：`DSoftBusGateway.ets` 目前是**依据官方 API 文档写出的骨架**，
> 没有经过 DevEco 编译，也没有在真机/模拟器上跑过。它可作为实现的起点与规格参照，
> **但不能当作"已在 OpenHarmony 上验证通过"的证据**。
> 端到端验证需要设备条件具备后才可能完成。
