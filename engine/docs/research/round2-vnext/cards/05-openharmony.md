# 卡 05 · OpenHarmony 官方源码 ， 从「兼容」走向真正一等架构

**证据等级**：分条标注（`session.h` / `softbus_bus_center.h` / `*.d.ts` / 官方 sample 源码 = **SOURCE VERIFIED**；`communication_dsoftbus` / `device_qemu` / `device_manager` README = **README ONLY**）

## 0. 事实边界（不得含糊）

- **已证** = QEMU 双节点 + DSoftBus 兼容桥（openEuler Embedded 栈，六判据 PASS）；
- 华为 MatePad 11 = HarmonyOS 商用平板 **≠ OH 真机**，已冻结的 aarch64 C 桥**无法部署**；
- ArkTS 网关**未编译、未上机**。

以下不改变这三条。

## 1. 真正解决什么问题

把 OH 从「兼容管道」变成受控的**终端 + 证据执行器**，并把它钉死在**传输层**。

## 2. 核心机制（均 SOURCE VERIFIED）

1. `interfaces/kits/transport/session.h`：`CreateSessionServer(pkgName, sessionName, const ISessionListener*)` / `OpenSession` / `SendBytes` / `SendMessage` / `SendStream` / `SendFile` / `CloseSession`；`SessionType = TYPE_MESSAGE | TYPE_BYTES | TYPE_FILE | TYPE_STREAM`；`ISessionListener` 回调 `OnSessionOpened` / `OnBytesReceived` / `OnMessageReceived` / `OnStreamReceived` / `OnSessionClosed`。
2. `interfaces/kits/bus_center/softbus_bus_center.h`：`JoinLNN` / `LeaveLNN` / `RegNodeDeviceStateCb` / `PublishLNN` / `RefreshLNN` / `GetLocalNodeDeviceInfo` / `GetNodeKeyInfo(NODE_KEY_UDID|UUID|IP_ADDRESS|DEV_NAME…)` / `SetNodeDataChangeFlag(pkgName, networkId, uint16_t)` / `ShiftLNNGear(GearMode 心跳)` / `MAX_PUSH_MSG_SIZE=4096` / `ActiveMetaNode(MetaNodeConfigInfo{udid, deviceName, deviceTypeId, addr[], bypassInfo})` / `GetAllMetaNodeInfo`。
3. **本轮最大发现（直接纠正我们 `DSoftBusGateway.ets` 的「API 名待核对」）**：ArkTS 真通道有两个，**都是字节通道** ，
   - `@ohos.distributedsched.abilityConnectionManager`（**since 18**）：`connect / acceptConnect / reject / sendData / sendMessage / disconnect / on / off`，权限 `INTERNET + GET/SET_NETWORK_INFO + DISTRIBUTED_DATASYNC`；
   - `@ohos.distributedsched.proxyChannelManager`（**since 20**）：`openProxyChannel(ChannelInfo{linkType, peerDevAddr, peerUuid})` / `sendData(ArrayBuffer)` / `closeProxyChannel` / `on / off`，权限 `ohos.permission.ACCESS_BLUETOOTH`，syscap `SystemCapability.DistributedSched.AppCollaboration`。
   - **注意**：两者是**应用层协作通道**（蓝牙 BR / 分布式调度），**不是原生 `session.h`**。
4. 官方 sample `code/SuperFeature/DistributedAppDev/ArkTSDistributedCalc`：`RemoteDeviceModel.ets` 用 `deviceManager.createDeviceManager(bundleName)` + `SUBSCRIBE_ID` 搜索（`DeviceBasicInfo`）；`KvStoreModel.ets` 用 `distributedData.createKVManager` + `getKVStore(STORE_ID, options)` → `SingleKVStore`；README 说明远端拉起是 `startAbility(deviceId)`、跨端同步靠订阅数据变化；`signature/` 目录含 `Calc_Demo.p7b` + `UnsgnedReleasedProfileTemplate.json`。
5. `@ohos.data.distributedKVStore.d.ts`：`KVManager` / `SingleKVStore` / `DeviceKVStore` + `sync / enableSync / setSyncParam / onSyncComplete`，权限 `ohos.permission.DISTRIBUTED_DATASYNC`。

## 3. 实际访问过的 URL + 文件

1. https://github.com/openharmony/communication_dsoftbus（README ONLY）
2. https://cdn.jsdelivr.net/gh/openharmony/communication_dsoftbus@master/interfaces/kits/transport/session.h（SOURCE VERIFIED）
3. .../interfaces/kits/bus_center/softbus_bus_center.h（SOURCE VERIFIED）
4. https://gitee.com/api/v5/repos/openharmony/interface_sdk-js/contents/api/@ohos.distributedsched.proxyChannelManager.d.ts（SOURCE VERIFIED）
5. .../@ohos.distributedsched.abilityConnectionManager.d.ts（SOURCE VERIFIED）
6. .../@ohos.data.distributedKVStore.d.ts（SOURCE VERIFIED）
7. https://gitee.com/api/v5/repos/openharmony/applications_app_samples/contents/code/SuperFeature/DistributedAppDev/ArkTSDistributedCalc/entry/src/main/ets/model/{RemoteDeviceModel.ets, KvStoreModel.ets} + README_zh.md（SOURCE VERIFIED）
8. https://github.com/openharmony/device_qemu 、 https://github.com/openharmony/device_manager（README ONLY）

## 4. 可借机制（只列同时满足更强 / 更省 token / 更稳 + 不破坏异质）

1. **`SetNodeDataChangeFlag` 的 16-bit dirty flag**：板子变了只广播 1 个 u16，节点按需回拉切片 → 补「设备侧无增量同步、只能整包重传」→ `workboard.py`（新增 `board_epoch`）+ 新增 `node_sync.py`。
2. **`MAX_PUSH_MSG_SIZE=4096` 的硬上限控制帧**：控制面必须小、大对象走工件引用 → 补「控制帧无大小契约、容易把上下文塞进通道」→ 新增 `node_contract.py`（帧白名单 + kind 枚举 + ≤4096）。
3. **`MetaNodeConfigInfo.bypassInfo` 的不透明小卡片**：节点只公告「能力 + 端点 + family 配额」→ 补「设备发现与任务载荷混在一起」→ `node_contract.py` 的 `node_card`。
4. **`CreateSessionServer` 收 `const ISessionListener*` 的注册即长期持有语义**：官方头文件确认回调结构由常驻组件持有 → 正是我们踩过的栈帧事故的通用不变式 → `resource_locks.py` / `worker_runtime.py` 回调注册规范（**0 token**）。
5. **`ShiftLNNGear` 的心跳参数显式可调** → lease / 心跳与模型轮次解耦 → 补「存活判定只能靠 Agent 轮次」→ `resource_locks.py`。

## 5. 不借机制

1. `distributedKVStore` 自动同步 + `on('dataChange')`：跨设备共享**可写**状态 → 所有节点看到同一份最新结论 → **直接破坏 I4 盲审**，并让「谁是真相」含糊（I6 风险）。只允许 **pull 式只读切片 + 哈希引用**。
2. `startAbility(deviceId)` 远端拉起：对端被远端启动、失去自身执行控制权 → 与「执行必须由程序门控（I3）」冲突。
3. 把 DSoftBus / DDS 当裁决者：官方栈**根本没有 verdict / consensus 概念**（这是优点）→ 禁止在其上盖 judge / reducer 语义，否则违反 I6。

## 6. 与当前状态的差距（只写本题相关）

QEMU C 桥走 softbus session + TCP；ArkTS 真通道走 `abilityConnectionManager` / `proxyChannelManager`（BR / 分布式调度）→ **两条流程不同**，transport seam 必须再加一档 `mode="oh-arkts"`。部署链未证：官方样例也带 `signature/{*.p7b, UnsgnedReleasedProfileTemplate.json}`，我们**无 DevEco、无 OH 真机**。

### (a) CoBid OpenHarmony Node 职责

承担 **Human Interaction Terminal**（渲染已锁定方案 + 异议供人读 / 裁）+ **Evidence Executor**（只执行 Evidence Gate 已登记命令，回传哈希与结果）+ **Artifact Receiver**（只收工件元数据，正文按需拉取）。
**不承担**：不持 Objection Ledger、不判 LOCK、不跑模型、不持 API key、不做 Workboard 可写副本（只读镜像）。

### (b) PC ↔ OH 数据契约

**走通道（≤4096 控制帧）**：task 租约、claim、status / heartbeat、evidence metadata（kind + sha256 + 结果）、objection 指针（仅 id）、artifact metadata（名 / sha256 / 大小 / 取件句柄）。
**不走通道**：大模型完整上下文、API key、整个 event log、整个 Objection Ledger、工件正文（一律哈希引用按需取）。

### (c) 分阶段路线

- **P0 已证** = QEMU 双节点 DSoftBus 兼容桥六判据 PASS（冻结）。
- **P1**：已证 `transports.py` 接缝与 loopback 两臂不变性；**待证** dsoftbus 臂实际运行 3 任务 × 1 seed（当前 `l4_cross_device.json` 是 loopback，**不得当跨设备引用**）。
- **P2 待证**：ArkTS 网关改用 `abilityConnectionManager` 或 `proxyChannelManager`，在 OH 标准系统鸿蒙设备 / QEMU 编译上机，判据 OPEN / SEND / RECV / HEARTBEAT 四元组。
- **P3 待证**：真机需 OH 设备（**非 HarmonyOS 商用机**）+ DevEco 签名 HAP；MatePad 11 只能另走华为签名，**不构成 OH 真机证据**。
- **P4 待证**：只读 board 镜像 + Evidence Executor 上机，**最终裁决仍在 PC 侧程序**（I6）。

## 7. token 影响

**低**。DSoftBus / DDS 自身 0 次模型调用，不增加 LLM 调用次数。唯一省 token 点是「工件与 event log 留在 PC，设备只拿 ≤4KB 控制帧」。**注意 P1-C Worker 12288 input 的根因是「整段消息历史重发」，跨设备不会自动修好。**

## 8. 异构性影响

不破坏，但有一条硬前提 ， **禁止共享可写状态**。DDS 自动同步会让不同 family 的 Agent 看到同一份最新结论，等于消灭盲审；只允许 **pull 式只读 + 哈希引用**。

## 9. 落到 CoBid 模块

现有 `adapters/ohos/*`、`src/ohcobid/experiments/transports.py`（加 `mode=oh-arkts`）；新增模块：`node_contract.py`（帧白名单 / kind 枚举 / ≤4096 + node_card）、`node_sync.py`（16-bit dirty flag → 拉取式 board 切片）；借①落到 `workboard.py`（board_epoch），借④⑤落到 `resource_locks.py` / `worker_runtime.py`。

## 10. UNVERIFIED 清单

- (a) `proxyChannelManager` / `abilityConnectionManager` 的权限等级与三方应用可申请性（只读到 `@permission` 名，未读到分级）；
- (b) HarmonyOS 商用设备能否安装 OH 自签名 HAP；
- (c) `relationalStore` 跨设备 sync 的具体方法名（只核到 `DistributedConfig` / `DistributedInfo` / `SyncResult` 类型与 `*Sync` 系列 helper）；
- (d) `device_manager` 仓 PIN 认证实现细节与 DSoftBus CoAP 发现实现（只读 README 目录结构）；
- (e) **OH 6.0.0.1 Release ↔ API 20 的官方版本映射表（未核）**。
