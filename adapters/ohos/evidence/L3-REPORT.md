# QEMU 双节点 L3 证据报告

日期：2026-09-15
环境：Windows 11 + QEMU 11.1.0（`-M virt`，TCG）
镜像：openEuler Embedded 22.03-LTS-SP4 `qemu-aarch64`，内核 5.10.0，DSoftBus 3.1
内核 SHA256：`ba606c44c543bdb93dd5654b42af3d26042668943635f36534ed0132aec37d1a`
rootfs SHA256：`194690ee4df41e72d436fcaefaf7cdaddc513da037cb48ff0ff3e8e03ecc5fae`

## 一、结论

| 验收项 | 结果 | 证据 |
|---|---|---|
| hichain P2P 可信群组加入（设备信任） | ✅ 通过 | `l3-node2-join-fixedjson.log`、`l3-node1-host-after-join.log` |
| JoinLNN 组网 | ✅ 通过（`result=0`） | `l3-node2-active-server.log` |
| DSoftBus session 建立（两端） | ✅ 通过（`result=0`） | 同上 + `l3-node1-server-log.log` |
| 定向消息完整到达（双向） | ✅ 通过 | 同上（payload `OHCOBID_L3_PROBE`） |

机器可读验收报告：`qemu-runs/l3-report.json`（`ok: true`，其中 `discovery.ok: false` 单独列出）。

> **本表是 2026-09-15 当时的状态快照，不是 L3 的现行口径。**
> 两项已在 **【十四】L3 结案**（2026-09-16）被取代：垫片接入编排脚本后三段全绿且证据同源，
> `discovery.ok = True`。**引用 L3 状态时以【十四】的《L3 验收口径（现行）》表为准**，
> 本表只用于说明当时的进展与当时的判断。

### 边界声明（必须随结论一起引用）

1. 这是 **openEuler Embedded 的 DSoftBus 兼容栈**，**不是 OpenHarmony 兼容栈验证（非真机）**。
2. 组网用的是**定向地址** `JoinLNN(192.168.10.2:42817)`，不是 CoAP 发现。
3. 群组数据存在 `/data/data/deviceauth`（initramfs），**重启即失效**，每次验证都要重跑信任建立。

## 二、根因：8193 不是"缺回调"，是 JSON 非法

上一轮卡在 `addMemberToGroup` 返回 `8193`（`HC_ERR_JSON_FAIL`）。
真正原因是 `connectParams` 作为 JSON **字符串值**嵌入时没有转义内层引号：

```text
# 修复前（非法 JSON）：
...,"connectParams":"{"ETH_IP":"192.168.10.2","ETH_PORT":5684}"}
# 修复后（合法 JSON）：
...,"connectParams":"{\"ETH_IP\":\"192.168.10.2\",\"ETH_PORT\":42817}"}
```

服务端 cJSON 解析在建立任何网络连接之前就失败了，所以**换端口不可能成功**，
这也解释了上一轮"试了 5684 和 45449 都不行"的现象。

修复位于 `adapters/ohos/hichain_pair.c::JoinGroup`。同一次修复还包含：

* 探针新增 `MEMBER_JOIN_PARAMS` 输出，参数错误不再只能靠猜。
* `build_pair_zig.ps1` / `build_probe_zig.ps1`：Zig 的编译警告走 stderr，
  在 `$ErrorActionPreference='Stop'` 下会被 PowerShell 当成失败；脚本改为按退出码判定。
* `provision_qemu_node.ps1`：busybox `ps` 截断命令名导致 `SOFTBUS_STARTED` 误报 False，
  改为整体 grep 日志中的 `softbus framework init success`。

## 三、复现步骤（本机实跑序列）

```powershell
# 0) 启动双节点（socket 二层网络）
.\adapters\ohos\run_qemu_pair.ps1 -ImageDir D:\oee-img `
  -Kernel D:\oee-img\zImage-20240807202916 `
  -Rootfs D:\oee-img\openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz `
  -NetworkMode Socket

# 1) 配置 IP / SN 并拉起 softbus 服务（两个节点各一次）
.\adapters\ohos\provision_qemu_node.ps1 -Port 12346 -IpAddress 192.168.10.2 -Sn OHCOBID-NODE-1
.\adapters\ohos\provision_qemu_node.ps1 -Port 12347 -IpAddress 192.168.10.3 -Sn OHCOBID-NODE-2

# 2) 部署交叉编译产物（SHA256 校验）
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12346 -Binary .\adapters\ohos\bin\hichain_pair -RemoteName hichain_pair
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12347 -Binary .\adapters\ohos\bin\hichain_pair -RemoteName hichain_pair
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12346 -Binary .\adapters\ohos\bin\softbus_probe -RemoteName softbus_probe
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12347 -Binary .\adapters\ohos\bin\softbus_probe -RemoteName softbus_probe

# 3) 建立设备信任：node1 建群（host），node2 用同一 PIN 加入（target）
#    node1: /root/hichain_pair host > /tmp/hichain_host.log 2>&1 &
#    node2: /root/hichain_pair join <groupId> 192.168.10.2 <node1 认证端口>

# 4) 定向流程：node1 做被动 session server，node2 主动 JoinLNN + OpenSession + SendBytes
#    node1: /root/softbus_probe server > /tmp/probe1.log 2>&1 &
#    node2: /root/softbus_probe 192.168.10.2 42817

# 5) 验收
python .\adapters\ohos\verify_qemu_l3.py `
  --join-log  .\adapters\ohos\evidence\qemu-runs\l3-node2-join-fixedjson.log `
  --host-log  .\adapters\ohos\evidence\qemu-runs\l3-node1-host-after-join.log `
  --active-log .\adapters\ohos\evidence\qemu-runs\l3-node2-active-server.log `
  --server-log .\adapters\ohos\evidence\qemu-runs\l3-node1-server-log.log `
  --out .\adapters\ohos\evidence\qemu-runs\l3-report.json
```

## 四、关键证据

信任建立（互认对方的 UDID，这一条排除了"两端各做了一次本地操作"的假成功）：

```text
# node2（target）
MEMBER_JOIN_REQUEST result=0
PAIR_FINISH requestId=2 operation=3 data={"groupId":"CE12E0CB...D70F","addId":"F675676D...13BD"}
PAIR_JOIN_RESULT operation=3 result=0

# node1（host）
PAIR_REQUEST requestId=2
PAIR_FINISH requestId=2 operation=3 data={"groupId":"CE12E0CB...D70F","addId":"0AA77018...984F"}
PAIR_HOST_RESULT operation=3 result=0
```

定向流程：

```text
# node2（active）
JOIN_DONE networkId=1ae099572fd1c4c0d8995ae6f73d7c628c51543692d2b3e2258b7e1ba34af07c result=0
SESSION_OPENED id=1 result=0
SEND_OK id=1 len=17 result=0
RECEIVED id=1 len=17 payload=OHCOBID_L3_PROBE

# node1（passive）
SESSION_OPENED id=1 result=0
RECEIVED id=1 len=17 payload=OHCOBID_L3_PROBE
```

其它事实：

* 认证端口：node1 的 `softbus_server` 监听 `192.168.10.2:42817 / 37571 / 42441`，
  其中 **42817**（`StartBaseListener ... module = 1`）是 hichain 认证会话端口。
* 网卡名必须是 `eth0`（openEuler 文档 FAQ 3）；本环境满足，日志可见
  `[LNN]GetNetworkIfIp ifName:eth0 ok!`。

## 五、未完成与下一步

1. **CoAP 发现未通**：服务端日志显示 `coap discovery init success`、
   `coap start passive publish` / `active discovery`，但客户端 `found=0`。
   需要确认广播是否真的跨越了 QEMU `-netdev socket` 流程。
2. **Python `discover()`** 依赖第 1 项。
3. **L4 最小端到端**随后已在 `20260921-223749-l4` 完成：3 tasks × 6 组别，宿主 Python
   mock 决策经双 QEMU DSoftBus 兼容栈转发。真实 DeepSeek、ArkTS 与 OpenHarmony 真机仍未验证。
4. 信任状态不持久：`/data/data` 在 initramfs 中，重启需重跑第 3 步。
   若要减少重复劳动，应把"建群 + 加入"固化进 `run_qemu_l3.ps1`。


## 六、CoAP 发现排查进展（2026-09-15 晚，第 51 次会话）

**结论：QEMU 网络不是原因，缺口在 DSoftBus/nStackX 的 CoAP 路径内部。**

### 已排除：广播本身是通的

新增 `adapters/ohos/bcast_probe.c`（`listen` / `send` / `sniff` 三个模式，
用 `build_probe_zig.ps1 -Standalone` 编译），实测 node2 → node1：

| 目标 | 发送结果 | node1 是否收到 |
|---|---|---|
| 单播 `192.168.10.2:37000` | `result=16 errno=0` | ✅ 收到 |
| 子网广播 `192.168.10.255:37000` | `result=13 errno=0` | ✅ **收到** |

所以 `-netdev socket` 二层流程**能转发 UDP 广播**，发现失败不是流程问题。
另外记住：本环境上 `255.255.255.255` 没有路由，别拿它当广播地址用。

### 计数器证据：DSoftBus 的发现报文没有到达对端

用 `/proc/net/snmp` 的 `Udp: InDatagrams / OutDatagrams` 做前后对照：

| 时点 | node2 OutDatagrams | node1 InDatagrams |
|---|---|---|
| 空闲 5 分钟 | 39 → 39（不变） | 2 |
| node2 客户端 `StartDiscovery` 后 20 秒 | 39 → **51**（+12） | 2（**不变**） |
| node1 自身（整轮启动至今累计发出 25 个） | 1 | 25 → 对端同样收不到 |

两个方向都收不到；而同一对节点上我们自己发的 UDP 广播能收到。
日志里**没有任何发送侧错误**：没有 `failed to post service discover`、
没有 `coap send failed`、没有 `can't get target context/IP`，
只有正常的 `the N times for device discover` 与 `device discover stopped`。

### 已构建但**不可信**的工具（下一轮先修它）

`bcast_probe sniff <seconds>`（`AF_PACKET` + `SOCK_RAW`，绑 `eth0`）在客体内
**看不到应当看到的流量**：node1 抓 22 秒只看到 3 个 IP 包、0 个 UDP，
而同期 node2 对它发了 2 次 ping 和 1 次 UDP 广播。
→ **它的空结果不能当证据用**，先做阳性对照（ping 必须可见）再采信。

### 下一轮建议的探测顺序

1. 先用 **`/proc/net/dev` 的 eth0 rx/tx 包计数**（不需要 raw socket、更可靠）确认
   发现报文到底有没有离开发送方的网卡、有没有到达接收方的网卡。
2. 用源码里的 `COAP_DEFAULT_PORT`（`coap_discover.c:215`）确认目标端口，
   并检查该端口上对端是否真的有 socket。
3. 读 `CoapPostServiceDiscover` → `GetIfBroadcastIp` → `CoapSendRequest`
   （`coap_discover.c:588/248/…`）这条链，确认实际使用的目的地址与接口名。
4. 注意：`IsWifiApConnected()`（`nstackx_device.c:914`）**不是** WiFi 专用判断，
   它只检查本机是否有 IP，因此不是失败原因（曾被怀疑过）。

### 为什么可以暂时不动它

L3 的验收口径（交接文档第四.5 节）是设备信任 + 会话 + 定向消息，这三项已通过；
CoAP 发现只影响 Python 侧 `discover()` 的设备列表，**不影响"消息确实走软总线"这一条主张**。
在提交时间（10/31）之前，它值得继续查，但不应该挤掉 L4。

## 七、CoAP 发现：根因已定位（2026-09-15 晚，第 51 次会话续）

**一句话：DSoftBus 的 CoAP socket 被绑到了 loopback 网卡上，发现广播永远出不了 eth0。**

### 决定性测量（node2 触发一次真实 StartDiscovery，20 秒窗口）

| 计数器 | 之前 | 之后 | 差值 |
|---|---|---|---|
| `lo` rx / tx 包 | 36 / 36 | **48 / 48** | **+12 / +12** |
| `eth0` tx 包 | 11 | 11 | **0** |
| `Udp: OutDatagrams` | 25 | **37** | **+12** |
| `Udp: InDatagrams`（node2 自己） | 1 | 1 | 0 |

12 个发现报文**全部走 loopback**：UDP 层报告发送成功，lo 收发各 +12，
而 eth0 一个包都没出去；对端 eth0 rx 自启动以来始终是 0。

**反向验证**：在 node2 上执行 `ip link set lo down` 后重启 softbus，再触发同样的发现：
OutDatagrams 不再增长（37 → 37），而 `Udp: SndbufErrors` 从 11 涨到 24（**+13**），
发送直接在 socket 层失败。这反证了 socket 绑定的就是 loopback。

### 已排除的项

* 路由正确：`ip route get 192.168.10.255` → `broadcast 192.168.10.255 dev eth0 src 192.168.10.3`。
* 客户机只有 lo 与 eth0 两个网卡，且只有一个 UDP socket：`0.0.0.0:1634`（= 5684）。
* 我们自己的探针用普通 socket 发 192.168.10.255 **能**到达对端（第六节），
  所以不是流程、不是防火墙、也不是广播本身的问题。

### 代码层面的成因（components/nstackx/nstackx_util/platform/unix/sys_dev.c）

`BindToDevice()` 有两种选路：

* `localAddr == NULL`（第 230-238 行）：按“以太网优先”策略挑接口，并且第 214 行会跳过
  名字太短的接口（lo），这条路是对的，日志里也确实出现过 binding interface eth0 success。
* `localAddr != NULL`（第 224-229 行）：**按 IP 精确匹配接口，没有长度过滤**。
  若传入的 localAddr 是 127.0.0.1，就会命中 lo，随后 setsockopt(SO_BINDTODEVICE)
  把 socket 钉死在 loopback 上。

而 `GetLocalIp()` 取的是 g_interfaceList[] 里的地址，该表由
`UpdateLocalNetworkInterface()` 用**前缀比较**填入；若 ETH 槽位的期望名字是空串，
任何接口名（包括 lo）都会“前缀匹配”成功，于是 lo 的 127.0.0.1 落进了 ETH 槽位。
这与启动日志的顺序吻合：device name: lo → device name: eth0。

### 下一轮建议的修法（按性价比排序）

1. **LD_PRELOAD 垫片（推荐，成本最低）**：写一个几十行的 .so，拦截
   setsockopt(fd, SOL_SOCKET, SO_BINDTODEVICE, ...)，把 "lo" 改写成 "eth0"，
   然后用 LD_PRELOAD=/root/fixbind.so softbus_server_main ... 启动。
   不改 DSoftBus 源码、不需要 yocto 全量重编，改的正是我们测出来的那一处。
   验证：再跑一次发现，看 lo 计数是否不再增长、eth0 tx 是否增长、对端是否出现 DEVICE_FOUND。
2. 改 DSoftBus 源码（openEuler 文档支持全量编译），正确但需要 yocto 构建环境，代价大。
3. **不要**用 ip link set lo down 绕过：实测只会让发送直接失败。

### 与 L3 结论的关系

这一项**不影响**已经通过的 L3（设备信任 + 定向会话 + 定向消息），因为那条路径走 TCP；
它只影响 CoAP 服务发现，也就是 Python 侧 discover() 的设备列表。

## 八、CoAP 发现的真实根因与垫片修复（2026-09-15 深夜）

第七节的推断（socket 绑到 loopback）**方向对、机制错**。用 LD_PRELOAD 追踪垫片
把 softbus_server 进程内所有 bind / setsockopt / connect / sendto 打出来后，真正的原因是一行：

```text
[fixbind] bind       fd=19 inet 192.168.10.3:5684      ← 客户端端点绑对了
[fixbind] setsockopt fd=19 SO_BINDTODEVICE=eth0        ← 设备也绑对了
[fixbind] connect    fd=19 inet 0.0.0.0:5684           ← 但目的地是 0.0.0.0
```

**发现请求被 connect 到 `0.0.0.0:5684`。** 目的地址 0.0.0.0 在 Linux 上表示“本机”，
内核只能把它送去 loopback，所以这些报文永远出不了 eth0。每组发现会重复
bind → setsockopt → connect → send 十二次，正好等于之前测到的 lo +12。

### 修复：LD_PRELOAD 垫片（`adapters/ohos/fixbind.c`）

拦截 `connect()` / `sendto()`，把 IPv4 目的地址 `0.0.0.0` 改写为子网广播
（默认 `192.168.10.255`，可用 `FIXBIND_BCAST` 覆盖），并顺手打开 `SO_BROADCAST`。
每次改写都写一行日志，日志本身就是“垫片确实生效”的证据。

```bash
LD_PRELOAD=/root/fixbind.so softbus_server_main > /tmp/softbus_server.log 2>&1 &
```

构建：`adapters/ohos/build_shim_zig.ps1`（Zig，`-shared -fPIC`，产物 `bin/fixbind.so`，5.8 KB）。

### 效果（部分成功）

改写生效后，三件事同时变了：

| 项 | 结果 |
|---|---|
| 垫片日志 | `[fixbind] connect-rewrite fd=18 inet 192.168.10.255:5684` 反复出现 |
| node2 的 eth0 | rx 57 → 81（+24）、tx 58 → 88（+30）：**报文终于上网线** |
| node2 的 UDP InDatagrams | 0 → **73**：开始真的**收到**对端 CoAP 流量 |
| 发现结果（其中一次） | node1 打印出完整对端身份：<br>`DEVICE_FOUND networkId=0AA77018…984F deviceName=openEuler deviceTypeId=175 addrs=1`<br>`DEVICE_ADDR index=0 type=3 ip=192.168.10.3 port=33895` |

**但是：三次尝试里只有一次拿到 `DEVICE_FOUND`**（另两次 `found=0`，含一次双端同时发现）。
所以当前正确的表述是：

> 垫片消除了结构性阻塞（报文不再死在 loopback），并且至少一次完整走通了
> “广播发现 → 对端应答 → 客户端拿到 networkId/deviceName/deviceTypeId + ETH 地址”。
> **但发现还不可稳定复现**，不能写成“CoAP 发现已通过”。

### 顺带解决的一个老问题

`DEVICE_ADDR ... port=33895` 正是官方文档里 `connectParams` 需要的那个端口
（文档示例中的 `addr1:type=3,ip=192.168.10.3,port=44749`）。
以前 L3 建信任时只能拿监听表里的 `module = 1` 端口去试，属于猜测；
发现一旦稳定，`connectParams` 就可以由发现结果直接给出，不必再猜。

### 下一步（按优先级）

1. 查清发现的**复现率**：固定等待时长、记录每次 `found` 结果与时间戳，跑 10 轮统计；
   重点看“应答方是否已经 publish”“发现重试间隔”“请求发出时对端 CoAP server 是否就绪”。
2. 稳定之后，把 `connectParams` 的来源从“猜端口”改成“取发现结果里的 ETH 地址”。
3. 再考虑把垫片逻辑固化（或在 openEuler 镜像里打补丁），并写进答辩的“已知问题与绕过方案”。

### 边界

垫片是**绕过**上游 bug 的运行时补丁（`LD_PRELOAD`，不改磁盘上的任何文件），
不是修复 DSoftBus 本身；一切结论仍然只属于 openEuler Embedded 的 DSoftBus 兼容栈。

## 九、复现率测试：垫片有效，但“发现”仍未完成（自我反对）

第八节只凭**一次**成功就写下“垫片消除了结构性阻塞”。按本项目的原则，单次观测不是结论。
这里把判据**预先登记**在脚本里（`adapters/ohos/coap_discovery_rounds.ps1` 头部），
跑 2 臂 × 5 轮，每轮独立取证。

**预登记判据**：每轮成功 ⟺ 该轮窗口内至少一端打印 `DEVICE_FOUND`。
交叉检查项：`eth0 tx` 增量、`Udp InDatagrams` 增量、垫片 rewrite 增量（分别对应“有没有发出去/有没有收到/垫片有没有生效”）。

两臂定义：A = 双端都跑主动探针（对称）；B = node1 跑 `server` 被动模式、node2 主动。

### 原始数据（`rounds.csv`，逐轮）

```text
arm,round,n1_tx_pre,n1_tx_post,n1_udp_pre,n1_udp_post,n1_rw,n1_found,n2_tx_pre,n2_tx_post,n2_udp_pre,n2_udp_post,n2_rw,n2_found
A,1,67,111,46,94,24,0,67,115,44,92,24,0
A,2,111,149,94,142,36,0,115,153,92,140,36,0
A,3,149,187,142,190,48,0,153,191,140,188,48,0
A,4,187,225,190,238,60,0,191,229,188,236,60,0
A,5,225,263,238,286,72,0,229,267,236,284,72,0
B,1,263,301,286,334,84,1,267,305,284,332,84,0
B,2,301,301,334,335,84,0,305,317,332,344,96,0
B,3,301,301,335,335,84,0,317,329,344,356,108,0
B,4,301,301,335,335,84,0,329,341,356,368,120,0
B,5,301,301,335,335,84,0,341,353,368,380,132,0
```

### 结果

| 臂 | 成功轮数 | 说明 |
|---|---|---|
| A（对称，5 轮） | **0 / 5** | 每轮两端都在发（tx +38~44）、都在收（udp_in +48）、垫片每轮改写 12 次，**但两端都没有 `DEVICE_FOUND`** |
| B（被动+主动，5 轮） | 1 / 5 | 只有 B1 成功；**B2–B5 的 node1 计数完全冻结（tx 301→301、udp 334→335）**，即 node1 那一侧根本没发东西 |

### 自我反对（必须写下来的结论）

1. **推翻“垫片修好了发现”**：A 臂 5 轮全部失败，且失败时数据面是健康的，
   报文确实出去了、也确实收到了，只是没有转化成设备发现结果。
   所以第八节那句“至少一次完整走通”只是**一次性的观测**，不能当作可用性证据。
2. **推翻 B 臂的可比性**：B2–B5 的 node1 全静默，说明该臂的失败是**测试装置缺陷**（很可能是
   上一轮 `server` 探针（120 秒窗口）未退出、新一轮 `killall` 与新进程抢占 session server 名），
   不能用来支持或否定任何关于 DSoftBus 的假设。B 臂只有 B1 一轮有效。
3. **保留下来的、被交叉检查支持的事实**：垫片确实生效（每轮 rewrite +12、
   `eth0 tx` 增长、`Udp InDatagrams` 双向增长）。网络路径不再是阻塞点。

### 当前最可信的表述

> 垫片把发现请求从 `0.0.0.0`（只能走 loopback）改写为子网广播之后，
> 两个 QEMU 节点之间**确实开始互相收发 CoAP 报文**；
> 但在对称配置下（A 臂 5/5 轮）**没有一轮产生 `DEVICE_FOUND`**，
> 因此“CoAP 发现可用”**尚未成立**。剩余缺口在 CoAP 交互/解析一侧，不在网络层。

### 下一步要问的问题（按可验证性排序）

1. 应答方到底有没有回包？用垫片在应答方统计 `sendto` 次数与目的地址（垫片已具备该能力，
   只需在发现窗口内计数），与请求方的收包数对照。
2. 回答是否被解析？抓请求方 `HndPostServiceDiscover` 之后的处理路径（`coap_discover.c` 的
   `AddDevice`/设备表更新），看 device 表是否被写入但没有回调。
3. 装置缺陷先修：`server` 探针要能被可靠终止（`killall -9` + 等待退出），否则任何 B 臂数据都无效。

## 十、CoAP 发现结论收敛：垫片 + 足够的存活窗口（2026-09-16）

第九节的 A 臂 0/5 与“server + 主动”1/1 的矛盾，用一个**单变量对照臂 C** 解决了：

| 臂 | 配置 | 唯一差别 | 轮数 | 双端 DEVICE_FOUND |
|---|---|---|---|---|
| A | 双端主动探针 | 探针存活 20 秒 | **8**（首轮 5 + 复测 3） | **0 / 8** |
| C | 双端 `server` 模式 | 探针存活 120 秒 | 2 | **2 / 2** |
| B（第九节） | node1 `server` + node2 主动 | — | 1（有效轮） | 1 / 1（双向） |

代码上三个臂调用的是**同一段** `PublishProbe()` + `DiscoverProbe()`，
唯一差别就是等待循环长度，所以“存活窗口”是这组对照里唯一的自变量。

数据面在两侧完全一致（A 与 C 每轮都是：`eth0 tx` +40~48、`Udp InDatagrams` +48、垫片每轮改写 24 次），
**说明失败不是网络问题**，而是 20 秒窗口内 CoAP 发现握手来不及落到设备表/回调。

### 因此，当前可下的结论（含残留反对）

> 在 LD_PRELOAD 垫片把发现请求的目的地址从 `0.0.0.0` 改写为子网广播之后，
> **CoAP 发现可以复现**：两端都以长驻方式运行时，两端都能拿到对端
> `networkId / deviceName / deviceTypeId` 与 `DEVICE_ADDR`（含端口），2/2 与 1/1 两次独立观测一致。
> 使用 20 秒的短命探针时 0/8 全部失败。

**残留反对（尚未排除，必须一并引用）**：

1. **顺序效应**：C 臂在本轮排在 A 臂之后执行，因此“C 成功”也可能来自该次启动内 CoAP 设备库已被预热。
   要排除它，需要 A/C **交替**执行（A,C,A,C,A,C）或让 C 先跑。
2. **装置**：本轮的 `run_qemu_pair.ps1` 因上一会话未停止而**没有重启 QEMU**（日志里有 `PAIR-FAIL`），
   所以 A/C 是在与第十节之前同一个客户机启动里跑的；跨启动的复现性尚未测。
3. 端口数值每次不同（`33291` / `39699` / `33895`），说明 `DEVICE_ADDR` 里的端口是动态分配的，
   代码里不要把它写死。

### 仍未解决的老问题（与本结论无关）

`connectParams` 需要的端口此前来自“猜 `module = 1` 的监听端口”。现在发现结果直接给出了
对端的 ETH ip:port，做 L3 建信任时可以改成由发现结果驱动，去掉这个猜测。

## 十一、交替对照 + 跨启动复现：反对被逐一解决（2026-09-16）

第十节留了两个反对：**顺序效应**（C 排在 A 之后）与**跨启动未测**（那一轮 QEMU 没重启）。
本轮用一次全新启动 + **交替执行** A,C,A,C,A 同时处理这两条。

```text
arm,round,n1_tx_pre,post,n1_udp_pre,post,rewrite,n1_found,n2_tx_pre,post,n2_udp_pre,post,rewrite,n2_found
A,1,  70,114,  49, 97, 24, 0,   70,118,  48, 96, 24, 0
C,1, 167,209, 145,193, 24, 1,  169,213, 144,192, 24, 1
A,1, 263,307, 241,289, 24, 0,  265,313, 240,288, 24, 0
C,1, 360,402, 337,385, 24, 1,  364,408, 336,384, 24, 1
A,1, 455,499, 433,481, 24, 0,  459,507, 432,480, 24, 0
```

（全新启动：`pair-pids 2`，两端 `LOGIN_OK/ROOT_OK/IP_OK/SN_OK` 全 True，
每组软总线都带垫片重启）

### 反对解决情况

| 反对 | 状态 | 依据 |
|---|---|---|
| 顺序效应（C 因预热而成功） | **已解决** | C 成功紧接在 A 失败之后，且其后的 A 再次失败；交替两次都成立 |
| 跨启动不可复现 | **已解决** | 本轮是全新 QEMU 启动 + 全新配置，A/C 结果与上一启动一致 |
| 数据面差异导致 | 早已排除 | A 与 C 每轮指标一致（tx +44、udp_in +48、rewrite 24） |
| 两端互相“自报” | 已排除 | 逐轮证据里两端 networkId 互为对方 UDID（0AA77018… / F675676D…） |

### 累计证据

| 臂 | 探针存活 | 轮数 | 双端 DEVICE_FOUND |
|---|---|---|---|
| A | 20 秒 | **11** | **0 / 11** |
| C | 120 秒 | **4** | **4 / 4**（全部双向） |
| B | node1 120 秒 + node2 20 秒 | 1（有效轮） | 1 / 1（双向） |

### 当前结论

> 装上 LD_PRELOAD 垫片（把发现请求的目的地址从 `0.0.0.0` 改写为子网广播）**并且探针存活足够长**时，
> 两个 QEMU 节点能稳定互相发现，双向拿到 `networkId / deviceName / deviceTypeId` 与 `DEVICE_ADDR`。
> 20 秒存活窗口下 **0/11** 全败，而三个臂跑的是同一段发现代码，唯一变量是等待窗口。

### 仍未解决的（留给下一轮）

1. **边界在哪**：20 秒不够、120 秒够，中间是 30 / 45 / 60 / 90 秒？这决定了 L3 验收脚本该给多长窗口。
2. **垫片仍是绕过**：没有改上游代码，交付时要明确写成“已知上游 bug + 运行时绕过方案”。
3. **Python `discover()`** 还没接：验收脚本的 `discovery` 段现在可以喂真实证据了，应当把
   `l3-report.json` 的 `discovery.ok` 变成 true（用发现轮的探针日志 + 建链轮的定向日志，分段标注来源）。

## 十二、「存活窗口」被推翻：剩下的相关量是「探针模式」（2026-09-16）

第十/十一节把结论写成「垫片 + 足够存活窗口」。为了找边界，先做了窗口扫描（同一启动，每轮重置软总线）：

| 轮 | 模式 | 存活 | 双端 DEVICE_FOUND |
|---|---|---|---|
| C | `server` | 120 s | **1 / 1** ✅ |

**W120 与 C 的存活时长完全相同，结果相反** → 「窗口不够长」这个解释被推翻。

累计到本轮：`server` 模式 **6/6 成功**（C×4、B×1、trace 轮×1），非 server 模式 **0/14 全败**（A×11、W45、W60、W90、W120）。
数据面在三臂之间一致（每轮 `eth0 tx` +44、`Udp InDatagrams` +48、垫片改写 24 次），所以差别不在网络。

### 源码层面查到的反证

`coap_discover.c` 里发现重试的参数是：

```text
COAP_DEFAULT_DISCOVER_COUNT      = 12     // 每轮最多发 12 次
COAP_FIRST/SECOND/LAST_INTERVAL  = 100 / 200 / 500 ms
```

整段发现突发大约 **8 秒**就结束了。所以「20 秒 / 45 秒窗口太短、来不及完成发现」在数量级上根本站不住。

### 机制目前未知（这是本轮最重要的诚实结论）

两条路径的代码差异**只有等待循环那一处**：

* `server` 模式：`for (waited < 120) { sleep(1); }`
* 普通模式：`while (waited < N && !session) { if (有设备) JoinLNN(...); ... sleep(1); }`

而失败轮的 `RESULT` 显示 `found=0`，意味着**那个 `JoinLNN` 分支根本没被触发**（它要求先发现设备）。
所以现有代码无法解释观测到的差异 ， 我不知道为什么 `server` 模式能发现、普通模式不能。

**据此撤回第十、十一节的措辞**：正确的表述是

> 垫片让发现报文真正上网线；在此之上，**只有 `server` 模式（至今 6/6）观测到 `DEVICE_FOUND`**，
> 普通模式在 20–120 秒的全部 14 轮里都没有成功。机制未查明，
> 「存活窗口」作为解释已被 W120 证伪。

### 装置备注（必须一起读）

* 第十一轮之后的 `pair` 是再用的（`run_qemu_pair.ps1` 报 `PAIR-FAIL` 因为上一会话未停），
  所以 C 与 W120 是**同一个客户机启动**内的对照，这让结论更强（排除跨启动差异），
  但 `rounds5` 那一次只写出 1 行 CSV：该轮的 C 控制组在启动时被串口异常打断
  （`ROUNDS-FAIL ... 无法将数据写入传输连接：An existing connection was forcibly closed`），
  所以决定性对照取自 `rounds4` 的 C 行与 `rounds5` 的 W120 行。
  **待修的装置问题**：`coap_discovery_rounds.ps1` 遇到串口连接被强制关闭时会整轮中止，
  应当加重连重试，否则会像第九节 B 臂那样产出“看似结论、实为装置”的数据。
* 期间修掉一个自伤：`server` 的存活时长此前硬编码 120 秒，导致「模式」与「时长」两个变量纠缠在一起。
  现在 `softbus_probe server <秒数>` 可指定，下一轮就能做唯一变量对照。

### 下一轮（工具已就位）

1. **决定性对照**：同一 20 秒存活下比较 `server 20` vs `wait 20`。
   若 `server 20` 成功、`wait 20` 失败 → 确定是**模式**而非时长；反之则时长仍然成立但阈值高于 120 秒。
2. 若确认是模式：逐行对照两条路径对 nstackx 的调用差异（唯一可疑点是普通模式会在发现后调 `JoinLNN`，
   但失败轮并未触发；需要给探针加上带时间戳的回调日志才能看清）。
3. `verify_qemu_l3.py` 已支持分段引用证据（`--discovery-active-log/--discovery-server-log`，
   报告里带 `sources` 与 `sources_differ`），一旦发现可稳定复现即可让 `discovery.ok` 变 true。

## 十三、真因：我自己的探针 bug（2026-09-16，结案）

第十二节把机制标为「未知」，并计划用 `server 20` 与 `wait 20` 做决定性对照。这一轮做完了，结果是：

```text
arm,round,  n1_found, n2_found
C,1        1  1     (server 120s)
S20,1      1  1     (server 20s)   <- 20 秒也能成功
W20,1      0  0     (plain 20s)    <- 同样 20 秒却失败
S20,1      1  1     (重复)
W20,1      0  0     (重复)
```

**同样 20 秒，server 成功、plain 失败** → 变量是模式，不是时长。但代码上两条路径对 nstackx 的调用**完全相同**，这个矛盾逼我去读自己的代码，于是找到了它：

```c
/* softbus_probe.c 修复前 */
static volatile int g_session_id = -1;              // 初值是 -1
while (waited < g_client_wait_seconds && !g_session_id) {   // !(-1) == 0 -> 假
```

`!g_session_id` 在 `g_session_id == 0` 时为真，而它初值是 **-1**，所以这个循环**一次都不执行**：
探针发起 `StartDiscovery` 之后立刻走到 `RESULT`，然后 `StopDiscovery` → `UnPublishService` →
`RemoveSessionServer` 并退出。**它根本没有等待过，也没有保持订阅。**

修复为 `g_session_id < 0` 后复测（同一启动、交替执行）：

```text
arm,round,  n1_found, n2_found
W20,1      1  1     <- 普通模式 20 秒，成功后 joined=1（循环体确实执行了）
S20,1      1  1     (对照)
W20,1      1  1     (重复)
```

**独立佐证**：修复前普通模式的 `RESULT` 是 `joined=0`（`JoinLNN` 分支从未到达）；
修复后变成 `joined=1 join_result=-8993`（发现了设备才去 join，因本轮未建信任而失败）。
这个字段的变化与「循环体开始执行」完全吻合，说明改动确实生效、而不是巧合。

### 结案陈述（替换第十、十一、十二节的措辞）

> **CoAP 发现是可用的。** 在 LD_PRELOAD 垫片把发现请求的目的地址从 `0.0.0.0` 改写为子网广播之后，
> 两个 QEMU 节点互相发现成功（双向拿到 `networkId / deviceName / deviceTypeId` 与 `DEVICE_ADDR`），
> 在普通模式与 server 模式、20 秒与 120 秒窗口下均复现。
> 此前记录的 15 轮「普通模式全败」**测的是探针自身秒退的 bug，不是 DSoftBus 行为**。

### 过程教训（与本项目原则直接相关）

三次「可疑现象」里有两次最后指向装置而不是被测对象：

| 现象 | 当时结论 | 真相 |
|---|---|---|
| 第九节 B 臂整臂失效 | 差点当成 DSoftBus 不稳定 | 上一轮探针未退出，抢占 session server 名 |
| 第十一、十二节「只有 server 模式能发现」 | 一度写成结论 | 普通模式的等待循环写错，秒退 |
| 第七节「socket 绑到 loopback」 | 写成结论 | 被追踪垫片推翻，真因是目的地址 0.0.0.0 |

**规则**：当一次对照给出「机制未知」时，下一次的第一件事应当是**重读自己的测量装置**，
而不是继续增加对照臂。本次是加了三轮对照臂之后才回头读代码，代价约 5 轮 QEMU 时间。

### 尚未测的部分（下一轮）

* 最小窗口：本轮 `W5` 那一臂没跑出来（CSV 只有 3 行），发现所需的最短存活时间**未测**。
* 把发现证据喂给 `verify_qemu_l3.py`（`--discovery-active-log/--discovery-server-log`），
  让 `l3-report.json` 的 `discovery.ok` 变 true，L3 报告三段全绿。
* 垫片仍是运行时绕过，不是上游修复。

## 十四、L3 结案：三段全绿，且证据来自同一次运行（2026-09-16）

把垫片接入编排脚本后（`run_qemu_l3.ps1` 新增步骤 3b：用 `LD_PRELOAD=/root/fixbind.so` 重启软总线，
`-NoShim` 可关闭用于 A/B），**一条命令**跑出：

```text
run-20260916-092052/l3-report.json
  ok               = True
  sources_differ   = False      <- 三段证据来自同一批日志，不是拼凑
  device_trust.ok  = True
  directed_chain.ok= True
  discovery.ok     = True
  discovery.active.networkId = F675676D…13BD   (node2 看到的是 node1 的 UDID)
  discovery.server.networkId = 0AA77018…984F   (node1 看到的是 node2 的 UDID)
```

两端的 `networkId` 互为对方 UDID，说明是**双向真实发现**，不是自报。

### 这条路径现在是什么

```text
adapters/ohos/run_qemu_l3.ps1
  1    启双节点（-netdev socket）
  2    配置 IP/SN 并拉起 DSoftBus
  3    SHA256 校验部署 hichain_pair / softbus_probe / fixbind.so
  3b   用 LD_PRELOAD 垫片重启 DSoftBus      <- 新增；发现能上网线的前提
  4    建群 + 加入（hichain P2P PIN 认证）-> 互认 UDID
  5    定向流程：JoinLNN / session / 双向定向消息
  6    verify_qemu_l3.py 三段判定 -> l3-report.json
```

### L3 验收口径（现行）

| 段 | 判据 | 状态 |
|---|---|---|
| `device_trust` | join 被接受、host 收到 PAIR_REQUEST、双端 operation 3 完成、**互认 addId** | ✅ |
| `directed_chain` | `JOIN_DONE result=0`、双端 `SESSION_OPENED result=0`、`SEND_OK`、17 字节 payload 双端完整到达 | ✅ |
| `discovery` | 双端 `DEVICE_FOUND` 带 `networkId/deviceName/deviceTypeId`，且两端 networkId 不同（不是同一台的重复） | ✅ |

### 边界（引用时必须一起写）

1. 仍是 **openEuler Embedded 22.03-LTS-SP4 的 DSoftBus 兼容栈跑在 QEMU 上**，不是 OpenHarmony 真机。
2. 发现依赖 **LD_PRELOAD 垫片**：这是对上游「发现请求目的地址为 `0.0.0.0`」的运行时绕过，
   没有改 DSoftBus 源码。`-NoShim` 跑同一条命令，发现段会失败，这本身就是垫片必要性的对照。
3. 信任状态不持久（`/data/data/deviceauth` 在 initramfs），每次重启都要重跑第 4 步；编排脚本已把它自动化。

### 仍未做（留给下一轮）

* 最小发现窗口未测（本轮工具已支持 `softbus_probe wait <秒>`／`server <秒>`，`W5` 那臂当时未跑出）。
* Python 侧 `discover()` 尚未接到这条流程（本次验收是 C 探针级别的证明）。
* L4 最小端到端已在后续 `20260921-223749-l4` 以 mock 决策完成；真实 DeepSeek、ArkTS 与
  OpenHarmony 真机仍未开始。

## 十五、Python ↔ 设备桥：通道打通、桥已写出、卡在 -998（2026-09-16）

### 为什么要先修通道

Python 跑在 Windows 上，桥要跑在 QEMU 客户机里，而 `-netdev socket` **只把两台客户机连在一起**，
宿主机根本进不去。所以第一件事是给 QEMU 加一条 host→guest 的 TCP 通路。

`run_qemu_pair.ps1` 新增参数：`-BridgeGuestPort <guest端口>` + `-BridgeHostPort1/2 <宿主端口>`，
为每台客户机追加一张 user 网卡（`-netdev user,hostfwd=tcp:127.0.0.1:HOST-:GUEST`）。

已验证（同一次启动内）：

* 客户机出现 **eth1**（第二张网卡），eth0 仍是 192.168.10.2/24，DSoftBus 照旧绑 eth0；
* 宿主机 `TcpClient('127.0.0.1', 19527)` **连接成功**。

### 设备侧桥（新增 `adapters/ohos/softbus_bridge.c`）

为什么新写而不是继续用 `dsoftbus_gateway.c`：后者是一份**骨架**（`handle_discover` 直接回空列表，
还有一堆 `【待核对】` 的猜测头文件路径），而 `softbus_probe.c` 里的 DSoftBus 调用链**在本镜像上已被证明可用**，
照它写才对得上 SDK。

桥实现了：`hello`（记录 node_id）、`discover` → `devices`（真实 DSoftBus 发现结果 + 对端 ETH ip/port）、
`send` → **故意回 `send_ok{ok:false}`**（会话还没接，宁可让 Python 侧记一次丢包，也不谎报投递成功）。

`trusted` 目前**恒为 false**：CoAP 发现只能证明"看得见"，没有做 deviceauth 群组校验就不敢写 true，
这正是 `dsoftbus.py` 里写明的那个坑，桥选择站在安全的一侧。

### 当前卡点：`CreateSessionServer` 返回 -998

```text
SESSION_SERVER result=-998      <- -998 = SOFTBUS_INVALID_PARAM
（SOFTBUS_COMMOM_ERR_BASE = -1000；-999 是 TIMEOUT，-998 是 INVALID_PARAM）
```

同一个调用在 `softbus_probe` 里返回 0，桥里返回 -998。已知的差异与排查记录：

* 探针的包名是 `ohcobid_probe`，桥是 `ohcobid_bridge`；两处 session 名都是 `ohcobid_session`。
  社区源码的 `CheckPackageName()` 只认已注册的包名，**但镜像是打过补丁的 fork，不能直接套用**。
* 本轮修掉过一个自伤：桥最初把 `ISessionListener` / `IPublishCallback` 写成**全零结构体**，
  DSoftBus 解引用空回调，探针里本来有真回调，我照抄时漏了。补齐后仍是 -998，故不是这个原因。
* 对照实验**没做成功**：本轮两次尝试都被串口问题打断（一次是探针根本没部署到这台机器上 → `Exit 127`；
  一次是两边日志都为空），所以"包名差异是否是原因"**尚无证据**。

### 下一轮的第一件事（已界定清楚）

1. 把探针与桥部署到**同一台**客户机（同一启动），各自启动一次，对照 `SESSION_SERVER result`：
   * 若探针 0 / 桥 -998 → 变量在包名或结构体内容，把桥的包名临时改成 `ohcobid_probe` 复测；
   * 若两者都 -998 → 是环境（例如残留注册或软总线状态），与包名无关。
2. 串口是当前最不稳的一环：`send_qemu_serial.ps1` 没有重连重试（只有 `coap_discovery_rounds.ps1` 有），
   应把重试下沉到 `send_qemu_serial.ps1` 或所有调用点，否则对照实验会持续被装置噪声淹没。
3. Python 侧流程本身已验证可用：`TcpGatewayClient.connect()` 能连上宿主端口并发出 `discover`
   （超时后返回空列表，而不是异常），**缺的只是设备侧那把桥**。

### 当前诚实表述

> host→guest TCP 通路已建立并验证；设备侧桥已写出并部署，但它的 `CreateSessionServer` 返回 -998，
> 因此 **Python `discover()` 还没有拿到过真实设备列表**。这一步没完成之前，不要写"Python 侧已接入 DSoftBus"。

## 十六、装置债清偿 + 自我纠正：-998 是脏环境，不是代码缺陷（2026-09-16）

### 1. 串口重试下沉（第 5 次会话两次实验都死在这里）

`send_qemu_serial.ps1` 现在自带 3 次重试（`-Attempts` / `-RetryDelaySec` / `-QuietRetries`），
所有调用点一起受益；`coap_discovery_rounds.ps1` 里的重复重试已删除（避免双层放大等待）。

### 2. 找到并修掉一个长期在偷走证据的 bug

完成标记原来是 `echo OHCOBID_CMD_DONE`，而**终端会把这条命令本身回显出来**，
读取循环一看到回显就以为"命令执行完了"，于是真正的输出根本没被读回来：
现象就是日志忽空忽有、`head` 结果丢失。改为

```bash
printf 'OHCOBID_%s\n' CMD_DONE      # 回显里不含标记字面量，只有真正输出才是标记
```

修完之后同类抓取立刻正常，**此前多轮里"拷不到输出"的怪象有了统一解释**。

### 3. 自我纠正：上一轮的 -998 不是代码缺陷

干净启动下做同机对照（探针与桥各跑一次，同一台客户机、同一启动）：

```text
PROBE  => SESSION_SERVER result=0 | PUBLISH_REQUEST result=0 | DISCOVERY_REQUEST result=0
BRIDGE => SESSION_SERVER result=0 | PUBLISH_REQUEST result=0 | DISCOVERY_REQUEST result=0 | BRIDGE_LISTEN port=9527
```

**桥与探针三个 DSoftBus 调用的返回值完全一致。** 所以第十五节把 -998 归因于"包名差异"是错的：
真正原因是**脏环境**。

### 4. 脏环境是怎么造出来的（新的装置规则）

反再用 `killall -9 <客户端>` 时，DSoftBus **服务端的会话注册会留成悬空状态**，
之后新客户端的 `CreateSessionServer` 会**直接挂住不返回**（不是报错）。
本轮复现过两次：同一次启动里，先 `-9` 杀掉上一个客户端，下一个客户端就再也出不来任何输出。

**规则**：

* 客户端（`softbus_probe` / `softbus_bridge`）本身会在存活期结束时自己清理
  （`StopDiscovery` → `UnPublishService` → `RemoveSessionServer`），**应让它自然退出，不要 `-9`**。
* 必须在客户端存活期内中止时，配套重启 `softbus_server_main`，否则后续实验全废。

### 5. Python 侧还没拿到设备（待办）

`TcpGatewayClient` 能连上宿主转发端口并完成一次调用（返回空列表而不是异常），但仍是 `n=0`。
已知两个坑：

* QEMU 的 `hostfwd` **先接受宿主机连接**，客户机没在监听时宿主机侧也显示"连接成功"，
  所以"CONNECTED"不能当作客户机在监听的证据（`nc` 那次也是这个陷阱）。
* 桥要等 `PublishService` + `StartDiscovery` 之后才 `listen`；这期间宿主机连进来只会白连。

**下一轮**：桥起来后先在客户机内确认 `netstat -lnt | grep 9527` 有监听，再跑 Python；
并在 Python 之前等待 `BRIDGE_LISTEN` 出现在日志里（而不是拍脑袋 sleep）。

## 十七、否定结果：QEMU slirp 的 hostfwd 在这套配置下不可用（2026-09-16）

### 结论先说

**第 5 轮写的"host→guest TCP 通道已验证"不成立。** 当时的验证方法（宿主机 TCP connect 成功）是**不够的**：
QEMU 的 `hostfwd` 会**先接受宿主机的连接**，然后再尝试连客户机；客户机没监听时，宿主机侧同样显示"连接成功"。
同一个陷阱在本会话里骗过我两次（先骗了 `nc`，又骗了 Python 客户端）。

### 证据

在客户机内（node1，eth1 = slirp 网卡，已手工配置 `10.0.2.15/24` 与默认路由 `10.0.2.2`）：

```text
ping -c 2 -W 2 10.0.2.2   ->  2 packets transmitted, 0 received, 100% packet loss
ip neigh                  ->  10.0.2.2 dev eth1  INCOMPLETE
```

宿主机 `TcpClient('127.0.0.1', 19527)` 连接成功，而客户机内 `grep -c BRIDGE_CLIENT /tmp/b2.log` = **0**：
连接被 QEMU 接受，**从未送达客户机的监听 socket**。

根因方向：客户机与 slirp 网关之间**连 ARP 都不通**（`INCOMPLETE`），所以两个方向都不通，
不只是 host→guest，guest→host 也一样（`10.0.2.2` 不可达）。

### 目前已知的、与这个失败无关的事实

* 设备侧桥本身**是好的**：干净启动下 `SESSION_SERVER=0 / PUBLISH_REQUEST=0 / DISCOVERY_REQUEST=0 /
  `BRIDGE_LISTEN port=9527`，客户机 `netstat -lnt` 里能看到 9527 在监听（第十六节已确认）。
* Python 侧客户端也是好的：能连、能发 `discover`、超时后返回空列表而不是异常。
* 缺的只是"宿主机的 Python 怎么把帧送进客户机"这一段流程。

### 下一轮的候选方案（已按可行性排序）

1. **`-netdev` 顺序 vs `-device` 顺序**：网卡编号（eth0/eth1）由 `-device` 顺序决定，与 `-netdev` 顺序无关。
   可以**让 user 网卡排在 netdev 列表最前、但 device 仍排在 socket 之后**，这样 eth0 仍是 DSoftBus 用的那张，
   同时满足 slirp 可能要求的"第一个 netdev"假设。成本低，先试这个。
2. 单独起一个只有 user 网卡的 QEMU，验证 slirp 在这个 QEMU 构建里能否工作，用来区分
   "slirp 坏了"与"两张网卡组合才坏"。
3. 宿主机侧 TAP/bridge 网卡（Windows 需要额外驱动与管理员权限，成本最高）。
4. 换传输：不依赖 host↔guest 的 TCP，而是让 Python 通过**已经在用的串口通道**或
   "gateway 主动外连"的方式与设备侧通信（需要改协议角色，代价中等）。

### 教训（本轮第二条）

**"连接成功"不是"送达"。** 任何跨虚拟化的通道验证，都必须以**对端应用层收到**为准
（本轮是客户机日志里出现 `BRIDGE_CLIENT_CONNECTED`），不能用"客户端 TCP 握手成功"代替。
