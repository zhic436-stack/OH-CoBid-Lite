# OpenHarmony 上机验证清单

> **用途**：设备条件具备后照此逐项执行。每一步都写明**应该看到什么**，
> 所以它同时是验收标准与排错索引。
>
> **当前状态：QEMU 双节点的 L3 信任、CoAP 发现与定向链路已通过。**
> 两个 QEMU 节点可以启动、互 ping、各自拉起 DSoftBus 3.1；
> hichain P2P 群组加入两端 `result=0` 且互认对端 UDID；`JoinLNN` 返回 0，
> session 双端建立，定向消息完整到达（`OHCOBID_L3_PROBE`）。
> 但 `DEVICE_FOUND` 仍为 `found=0`，所以**不要把"定向链路通过"写成"发现也通过"**。
> 证据与复现序列见 [`evidence/L3-REPORT.md`](evidence/L3-REPORT.md)。

---

## 零、先把"验证通过"定义清楚

含糊的验证标准等于没有标准。本项目把验证分成四级，**能到哪级就报哪级**：

| 级别 | 内容 | 状态 |
|---|---|---|
| **L1 桩验证** | 假网关 + Python 侧全链路 | ✅ **已通过**（8 项测试） |
| **L2 单机验证** | ArkTS 网关能编译、能起、能连本机 Python | ⚠️ QEMU 环境与 DSoftBus 服务已启动；ArkTS 网关仍未验证 |
| **L3 双机验证** | 两台设备发现 → 绑定 → 传一条消息 | ✅ **已通过（QEMU 兼容栈）**：同一运行中的信任、CoAP `DEVICE_FOUND` 与定向消息均已验证；ArkTS / OpenHarmony 真机仍未验证 |
| **L4 端到端** | 2–3 台设备跑通一次完整协商（G3 全流程） | ✅ **已通过（双 QEMU DSoftBus 兼容栈、宿主 Python mock 决策）**：18 个 task/group 单元，跨设备收发 76/76；真机、ArkTS 与真实模型尚未验证 |

**答辩时请如实报告到哪一级。** 把 L1 说成 L4 是最容易翻车的地方。

---

## 一、环境前提（缺一不可）

| 项 | 要求 | 不满足时会发生什么 |
|---|---|---|
| 设备 | **OpenHarmony 6.0.0.1 Release**（商用 HarmonyOS 不算） | DSoftBus API 不可用 |
| DevEco | 能编译并安装 HAP 到真机 | 无法验证 |
| 权限 | `ohos.permission.DISTRIBUTED_DATASYNC` 已声明 | 发现/绑定被拒 |
| 账号 | 参与协作的设备**登录同一账号** | 设备互相看不见 |
| 网络 | **同一局域网**（DSoftBus 不支持跨子网） | `discoverSuccess` 不触发 |
| 组网 | 已完成设备绑定认证 | 只能发现、不能通信 |
| 签名 | 部分版本要求**系统应用签名** | `reason=1008 DM_NOT_SYSTEM_APP` |

> ⚠️ **发现链路 ≠ 可信设备链路**。`startDiscovering` 成功只说明"看得见"；
> 真正能发消息必须 `bindTarget` 成功。这是本项目在 `DeviceInfo.trusted` 上
> 显式建模的原因，也是上机时最容易误判的一点。

---

## 二、L2 单机验证（不需要第二台设备）

**目的**：确认 ArkTS 代码能编译、网关能起、能跟本机 Python 说上话。
这一步就能排掉绝大部分 API 用法错误。

### 步骤

1. **建 DevEco 工程**，把 `DSoftBusGateway.ets` 放进 `entry/src/main/ets/`
2. **补齐 `【待核对】` 标记处**——它们是文档没说清、必须对着 API 声明文件确认的字段。
   建议直接在 IDE 里让类型检查报错，逐个改到不报错为止
3. **在 `module.json5` 声明权限**：
   ```json
   "requestPermissions": [
     { "name": "ohos.permission.DISTRIBUTED_DATASYNC",
       "reason": "$string:reason_datasync",
       "usedScene": { "abilities": ["EntryAbility"], "when": "always" } }
   ]
   ```
4. **在 `EntryAbility.onWindowStageCreate` 里启动网关**：
   ```ts
   const server = new BridgeServer(this.context);
   server.start();
   ```
5. **编译并安装到设备**，启动应用

### 预期结果

| 检查点 | 期望 |
|---|---|
| 编译 | 无错误（`【待核对】` 处全部落实） |
| 应用启动 | 无崩溃 |
| 端口监听 | `hdc shell netstat -an \| grep 9527` 能看到监听 |
| 本机 Python 连接 | Python 侧 `TcpGatewayClient.connect()` 成功，不抛 `GatewayUnavailable` |
| `discover` 往返 | Python 调 `discover()` 能拿到设备列表（可能为空，但不该超时） |

**L2 通过 = ArkTS 代码至少是"能跑起来"的**，这已经比"只有骨架"强很多。

---

## 三、L3 双机验证

### 步骤

1. 两台设备各装一份应用、登录同一账号、连同一 Wi-Fi
2. 都启动网关
3. 设备 A 的 Python 侧调 `discover()` → 应能看到设备 B
4. 在 A 上触发 `bindTarget(B)` → 两台设备都会弹 PIN 确认框，两边都要点确认
5. 绑定成功后，A 的 Python 侧发一条消息给 B 上的 agent → B 的 Python 侧应收到

### 预期结果

| 检查点 | 期望 |
|---|---|
| 互相发现 | 两边 `discover()` 都能看到对端 |
| 绑定 | `bindTarget` 回调无错误；`DeviceInfo.trusted` 变 `true` |
| 定向发送 | B 收到消息，`payload` 完整（含中文不乱码） |
| 发送回执 | A 收到 `send_ok: ok=true` |
| 未绑定就发 | `send_ok: ok=false`（**必须如实回 false**，这是丢包可见性的来源） |

---

## 四、L4 端到端（一次完整协商）

已完成的最小 L4 运行采用两台 QEMU 节点承载 DSoftBus 网关，三个 Agent 决策进程在宿主 Python 运行，并使用 mock 模型跑完 3 个任务 × 6 个实验组别。可复查的命令、桥日志、relay 摘要和机读判定在 `evidence/qemu-runs/20260921-223749-l4/`；验收脚本为 `tools/check_l4_evidence.py`。

下列 `--real` 命令保留为**真实模型复验入口**，不是已经完成的真机结论：

**关键观测点**（用本项目已有的指标口径）：

```bash
# 在每台设备上跑一个 agent，Python 侧指向各自本机网关
OHCOBID_DSOFTBUS_HOST=127.0.0.1 OHCOBID_DSOFTBUS_PORT=9527 \
PYTHONPATH=src python -m ohcobid.experiments --real --seeds 0 --limit 6 --name oh_e2e
```

| 指标 | 期望 |
|---|---|
| `messages_sent` | > 0（真的跨了设备） |
| `broadcast_drops` | 记录到实际丢包（不再恒为 0） |
| `undetected_error_rate` | 与 loopback 下同量级 |
| `task_success_rate` | 与 loopback 下同量级 |

这一步可将当前“QEMU DSoftBus 兼容栈 + 宿主 Agent”的运输层实证，进一步扩展为真实模型复验；仍不能替代 OpenHarmony 真机与 ArkTS Agent 的验证。

---

## 五、失败排查表

| 现象 | 可能原因 | 处理 |
|---|---|---|
| `reason=1008 DM_NOT_SYSTEM_APP` | 非系统应用签名 | 换系统签名或改调试方案 |
| `discoverSuccess` 不触发 | 不在同一局域网 / 未登录同账号 / 发现窗口已过（2 分钟） | 核对网络与账号，重新 `startDiscovering` |
| 看得见但 `bindTarget` 失败 | 用户拒绝 PIN / 认证服务未开 | 重试并确认两端都点确认 |
| 发现到 99 台后不再更新 | 单次发现上限 99 台 | 重开发现 |
| `sendData` 抛错 | 会话未建立 / 对端断开 | 检查 `SessionHub.hasSession`，重开会话 |
| 消息能发但 Python 收不到 | 分帧对不上（字节序/长度含义） | 跑 `tests/test_dsoftbus_framing.py` 定位 |
| 中文乱码 | 长度按字符数而非字节数算 | 同上 |
| 小消息正常、大消息偶挂 | 半包处理缺失 | 同上（`test_one_byte_at_a_time_never_loses_a_frame`） |

---

## 六、当前可离线验证的部分

上机之前，这些**已经**被验证过（跑 `python -m pytest -q` 可复现）：

| 能力 | 覆盖 |
|---|---|
| Python 侧桥接（TCP、路由、ACK、广播语义、降级） | 8 项测试 |
| 分帧规格（大端 / 半包 / 粘包 / 中文 / 超长） | 9 项测试 |
| ArkTS 算法与 Python 实现的**行为一致性** | 同上（逐行转写交叉验证） |
| 断包恢复 | 9 项测试 |

**未验证的**：ArkTS 能否编译、真机上的发现/绑定/传输，以及真实模型下的 L4 复验。
已验证的是 QEMU 侧设备绑定（信任）、CoAP 发现、定向传输，以及通过 DSoftBus 运输层的 L4 mock 协商；
见 [`evidence/L3-REPORT.md`](evidence/L3-REPORT.md) 与 `evidence/qemu-runs/20260921-223749-l4/`。

---

## 七、QEMU 路径（**已确认可行，优先级高于等真机**）

> **执行入口（2026-09-15 实测通过的那一条路）**：
> `run_qemu_pair.ps1` → `provision_qemu_node.ps1`（IP/SN/服务）→
> `deploy_qemu_probe.ps1`（SHA256 校验部署）→ `hichain_pair host` + `join`（设备信任）→
> `softbus_probe server` + `softbus_probe <ip> <port>`（定向链路）→
> `verify_qemu_l3.py`（验收）。
> 完整序列与证据索引见 [`evidence/L3-REPORT.md`](evidence/L3-REPORT.md)。

### 可重复执行命令（Windows PowerShell）

```powershell
# 1) 放置官方 zImage + rootfs 后启动双节点（二层用 -netdev socket，Windows 上 mcast 会 bind 失败）
.\adapters\ohos\run_qemu_pair.ps1 -ImageDir D:\oee-img `
  -Kernel D:\oee-img\zImage-20240807202916 `
  -Rootfs D:\oee-img\openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz `
  -NetworkMode Socket

# 2) 配置 IP / SN 并拉起 DSoftBus 服务（脚本会等日志里的 init 横幅，避免误报）
.\adapters\ohos\provision_qemu_node.ps1 -Port 12346 -IpAddress 192.168.10.2 -Sn OHCOBID-NODE-1
.\adapters\ohos\provision_qemu_node.ps1 -Port 12347 -IpAddress 192.168.10.3 -Sn OHCOBID-NODE-2

# 3) 部署交叉编译产物（每个文件都做 SHA256 回读校验）
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12346 -Binary .\adapters\ohos\bin\hichain_pair -RemoteName hichain_pair
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12347 -Binary .\adapters\ohos\bin\hichain_pair -RemoteName hichain_pair
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12346 -Binary .\adapters\ohos\bin\softbus_probe -RemoteName softbus_probe
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12347 -Binary .\adapters\ohos\bin\softbus_probe -RemoteName softbus_probe

# 4) 设备信任（节点内执行）：
#    node1: /root/hichain_pair host > /tmp/hichain_host.log 2>&1 &     → 读 GROUP_ID
#    node2: /root/hichain_pair join <groupId> 192.168.10.2 <node1 认证端口>
#    认证端口从 node1 的日志取：[CONN]StartBaseListener ... module = 1（实测 42817）

# 5) 定向链路（节点内执行）：
#    node1: /root/softbus_probe server > /tmp/probe1.log 2>&1 &
#    node2: /root/softbus_probe 192.168.10.2 42817

# 6) 生成 L3 报告；没有报告就不允许把文档状态改为“L3 已通过”
python .\adapters\ohos\verify_qemu_l3.py `
  --join-log   .\adapters\ohos\evidence\qemu-runs\l3-node2-join-fixedjson.log `
  --host-log   .\adapters\ohos\evidence\qemu-runs\l3-node1-host-after-join.log `
  --active-log .\adapters\ohos\evidence\qemu-runs\l3-node2-active-server.log `
  --server-log .\adapters\ohos\evidence\qemu-runs\l3-node1-server-log.log `
  --out        .\adapters\ohos\evidence\qemu-runs\l3-report.json
```

> **信任状态不持久**：群组数据落在 `/data/data/deviceauth`（initramfs），
> 每次重启 QEMU 都要重跑第 4 步。CoAP `DEVICE_FOUND` 已在
> `run-20260916-092052/l3-report.json` 的同一运行中通过；Python `discover()`
> 尚未直接接入该探针路径。

> ⚠️ **本节修正了先前的一个错误判断。** 我曾认为"模拟器触发不了软总线、必须真机"——
> 更准确的说法是：**DevEco 应用模拟器**确实不行，但
> **openEuler Embedded + QEMU 这条路官方已实测跑通设备发现**。两者是不同的东西。

### 依据

openEuler Embedded SIG 的 DSoftBus 文档给出了完整的 QEMU 部署示例与实测结果：
**两个 QEMU 实例成功互相发现**，各自输出了对端的 `networkId` / `deviceName` /
`deviceTypeId`。

- DSoftBus：
  `https://pages.openeuler.openatom.cn/embedded/docs/build/html/openEuler-26.03/features/distributed/distributed_softbus.html`
- QEMU 运行：
  `https://pages.openeuler.openatom.cn/embedded/docs/build/html/openEuler-26.03/developer_guide/debug/qemu/qemu_start.html`

> **版本硬约束（官方文档原文）**：DSoftBus 3.2 支持 5.10 内核，暂不支持 6.6
> 内核；3.2 起不再运行 `softbus_server_main`，而是执行
> `/system/bin/start_services.sh softbus`。选镜像时必须同时核对内核版本和
> DSoftBus 版本，不能把旧示例命令直接照搬。

**当前实际选择**：官方 `openEuler 22.03 LTS SP4` 的
`aarch64/qemu-aarch64` 镜像。镜像内 `/usr/lib/os-release` 为
`22.03-LTS-SP4`，内核模块目录为 `5.10.0`，软总线二进制为
`usr/bin/softbus_server_main`，二进制内版本字符串为 `3.1`。
因此当前 L3 使用 3.1 启动命令；若换到 3.2 镜像，再切换到
`/system/bin/start_services.sh softbus`。

根本原因：**DSoftBus 的 CoAP 发现既可跑 WLAN，也可直接跑以太网**，
而以太网正是 QEMU 能完整模拟的（`virtio-net`）。openEuler Embedded 甚至
南向优先支持标准以太网通信。

### 环境区分（最容易混淆的一点）

| 环境 | 能否触发软总线发现 |
|---|---|
| DevEco Studio 应用模拟器（HarmonyOS 应用层） | ❌ 不能 |
| **OpenHarmony / openEuler Embedded + QEMU** | ✅ **能**（官方实测） |

### 步骤摘要

```bash
# 宿主机建网桥
sudo ip link add br0 type bridge && sudo ip link set br0 up

# 两个 QEMU 实例，各挂 virtio-net 并桥接到 br0（MAC 必须不同）
qemu-system-aarch64 -M virt-4.0 -m 1G -cpu cortex-a57 -nographic \
  -kernel zImage -initrd <cpio.gz> \
  -device virtio-net-device,netdev=tap0,mac=52:54:00:12:34:56 \
  -netdev bridge,id=tap0
```

1. 两实例配 IP（如 `192.168.10.2` / `.3`）并互相 ping 通
2. 两端执行：`softbus_server_main > /tmp/softbus_server.log 2>&1 &`
3. 两端跑客户端程序，调用 `GetAllNodeDeviceInfo()` 取组网内设备信息

若镜像仍是 DSoftBus 3.1/旧内核，才使用旧命令 `softbus_server_main`；
新旧命令不可混用。

### 已知限制（决定能演示到什么程度）

| 限制 | 对本项目的影响 |
|---|---|
| 只支持局域网 **CoAP** 发现（Wi-Fi / BLE 留待后续版本） | **不构成影响**——命题本就要求同一局域网 |
| 官方模板只支持**双节点 client-server** | **主要约束**：三 Agent 的完整 G3 可能需多实例，或先做双节点演示 |
| 无射频硬件 | 蓝牙 / Wi-Fi P2P 路径不可用，本项目也用不到 |

### 对项目的意义

**这已把项目从“设计完成”推进到有跨设备运输层实证。**
L3 与 L4 的 QEMU 兼容栈验收均已完成；下一阶段是以真机/ArkTS 消除运行边界。

**建议优先级：在提交前优先补强真机/ArkTS 边界证据。**

**仍保留止损线**：若真机环境在限定时间内无法打通，应保持当前的诚实定位（QEMU DSoftBus 兼容栈已验证、真机待验证），不要将兼容栈结果表述为真机结果。
