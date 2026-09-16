# OH-CoBid Lite OpenHarmony 侧交接说明

交接对象：下一个接手的 agent/人

最后一次更新：2026-09-15（第 50 次会话，dsh）

> 本文只描述**当前真实状态**。历史排查过程在 `WORKLOG.md`，
> L3 的证据与完整复现序列在 [`adapters/ohos/evidence/L3-REPORT.md`](../adapters/ohos/evidence/L3-REPORT.md)，
> 本轮的经验教训在 [`docs/retrospective-l3.md`](retrospective-l3.md)。

## 一、当前结论（可信级别）

| 级别 | 状态 | 依据 |
|---|---|---|
| L1 Python/桥接层 | ✅ 通过 | 离线测试覆盖分帧/路由/ACK/广播/降级 |
| L2 QEMU 基础设施 | ✅ 通过 | 双节点启动、独立 IP/SN、双向 ping、两端 DSoftBus 3.1 服务 |
| L3 设备信任（绑定） | ✅ **通过** | hichain P2P 群组加入双端 `result=0`，两端互认对端 UDID（`mutual_add_id`） |
| L3 定向链路 | ✅ **通过** | `JOIN_DONE result=0`、双端 `SESSION_OPENED result=0`、`OHCOBID_L3_PROBE` 完整到达 |
| L3 CoAP 发现 | ✅ **通过** | 双端 `DEVICE_FOUND` 互认对端 UDID；**需 `fixbind.so` 垫片**（`-NoShim` 可复现失败） |
| L4 最小端到端（G3） | ❌ 未开始 | 无跨设备运行产物 |

验收报告：`adapters/ohos/evidence/qemu-runs/l3-report.json`（`ok: true`，`discovery.ok: false` 单列）。
离线测试基线：**260 passed**。

### 结论边界（引用时不能丢）

1. 以上 L2/L3 全部来自 **openEuler Embedded 22.03-LTS-SP4 的 DSoftBus 兼容栈跑在 QEMU 上**，
   **不是 OpenHarmony 兼容栈验证（非真机）**，也不能写成真机。
2. 组网走的是**定向地址** `JoinLNN(192.168.10.2:42817)`，不是 CoAP 发现。
3. 信任状态存在 `/data/data/deviceauth`（initramfs），**每次重启 QEMU 都要重跑建群+加入**。

## 二、第 50 次会话做了什么

### 1. 找到并修复了真正的阻塞原因（本轮最大产出）

上一轮把 `addMemberToGroup` 的 `8193`（`HC_ERR_JSON_FAIL`）理解为“JSON 参数不符合预期”，
然后去猜认证端口。真正原因是 **`connectParams` 作为 JSON 字符串值嵌入时没有转义内层引号**，
请求体根本不是合法 JSON，服务端在建任何连接之前就解析失败：

```text
修复前 ...,"connectParams":"{"ETH_IP":"192.168.10.2","ETH_PORT":5684}"}   ← 非法 JSON
修复后 ...,"connectParams":"{\"ETH_IP\":\"192.168.10.2\",\"ETH_PORT\":42817}"}
```

修复位置：`adapters/ohos/hichain_pair.c::JoinGroup`。
官方 openEuler 示例用 `cJSON_AddStringToObject(msg, FIELD_CONNECT_PARAMS, param)`，由库负责转义——同一个道理。

**推论**：既然解析在连接之前就失败，换端口（5684/45449）不可能成功。这也解释了上一轮的现象。

### 2. 打通 L3 定向链路

修复后：设备信任 → `JoinLNN result=0` → 双端 session → 定向消息双向完整到达。
关键改动是 `softbus_probe` 增加 `server` 被动模式：上一轮被动端 20 秒就退出并注销了
session server，这才是 `SESSION_OPENED result=-1` 的直接原因。

### 3. 重写验收脚本（口径变严，不是变松）

`adapters/ohos/verify_qemu_l3.py` 现在分三段判定：

* `device_trust`：join 被接受、host 收到 `PAIR_REQUEST`、双端 operation 3 完成，
  且**两端各自看到对方的 UDID**（`mutual_add_id`）。这一条专门用来否掉
  “两端各做了一次本地操作”的假成功。
* `directed_chain`：`JOIN_DONE result=0`（64 位十六进制 networkId）、双端 session、
  `SEND_OK`、17 字节 payload 双端完整收到。
* `discovery`：CoAP 发现是否出现对端身份。**单独列出，永远不并入 `ok`**。

配套测试 `tests/test_qemu_l3_evidence.py` 从 2 项扩到 4 项（含假成功与截断 payload 的反例）。

### 4. 修掉的三个“工具链假失败”

| 问题 | 现象 | 修复 |
|---|---|---|
| Zig 警告走 stderr | `$ErrorActionPreference='Stop'` 下 PowerShell 把警告当失败，编译其实成功 | `build_pair_zig.ps1` / `build_probe_zig.ps1` 改为按退出码判定 |
| busybox `ps` 截断命令名到 15 字符 | `grep softbus_server_main` 永远匹配不到 → `SOFTBUS_STARTED=False` 误报 | `provision_qemu_node.ps1` 改为整体 grep 初始化横幅 |
| 被动端 20 秒退出 | 对端 `OpenSession` 时 session server 已注销 → `result=-1` | `softbus_probe` 增加 `server` 模式（停留 120s） |

### 5. 新增的上游依据（下次别再从零找）

已克隆到 `.codex-build/reference/`（该目录在 `.gitignore` 内）：

| 目录 | 用途 |
|---|---|
| `yocto-meta-openeuler-sp4/` | openEuler 22.03-LTS-SP4 的构建配方；`meta-openeuler/recipes-core/dsoftbus/dsoftbus_1.0.bb` 指明镜像内 deviceauth 是 `security_device_auth-OpenHarmony-v3.1.2-Release`；`docs/source/features/distributed_softbus.rst` 是**可信设备添加的官方文档与示例代码** |
| `security_device_auth-v3.1/` | OpenHarmony v3.1-Release 的 deviceauth 源码 |
| `src-openeuler-dsoftbus/` | openEuler 的 dsoftbus 打包补丁 |
| `softbus_client_app/` | openEuler 官方样例客户端（`hichain_sample/hichain_main.c`） |
| `security_device_auth/` | ⚠️ 社区 master（2025-09）。**不是镜像里那份代码**：其中没有镜像二进制里的 `HichainServiceInit`、`hichain transmit invalid parameter` 等字符串。按它找契约会被带偏 |

## 三、环境事实清单

| 项 | 值 |
|---|---|
| QEMU | `C:\Program Files\qemu\qemu-system-aarch64.exe`（11.1.0，不在 PATH） |
| 内核 | `D:\oee-img\zImage-20240807202916`，SHA256 `ba606c44…7d1a` |
| rootfs | `D:\oee-img\openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz`，SHA256 `194690ee…5fae` |
| ⚠️ 陷阱 | `D:\oee-img\zImage` 是旧文件、哈希不匹配 SP4，**运行脚本必须显式传 `zImage-20240807202916`** |
| 网络 | `-netdev socket`（Windows 上 `mcast` 会 bind 失败）；node1 `192.168.10.2/24`、node2 `192.168.10.3/24` |
| 网卡名 | 必须是 `eth0`（openEuler 文档 FAQ 3：只认 `eth0`/`wlan0`）；本环境已满足 |
| DSoftBus | 3.1；启动命令 `softbus_server_main > /tmp/softbus_server.log 2>&1 &`（**不是** `/system/bin/start_services.sh`） |
| 认证端口 | node1 的 `[CONN]StartBaseListener ... module = 1` → 实测 `42817`（另有 37571/42441 为其它模块） |
| 交叉编译 | Zig `.codex-build\zig\zig-x86_64-windows-0.16.0\zig.exe` + sysroot `.codex-build\oee-toolchain\sysroots\aarch64-openeuler-linux` |
| 串口 | TCP `127.0.0.1:12346`(node1) / `12347`(node2)，由 `session.json` 记录 |
| **一条命令复现 L3** | `adapters/ohos/run_qemu_l3.ps1`（`-DryRun` / `-KeepRunning` / `-SkipProvision` / `-SkipDeploy` / `-Stop`），第 51 次会话实测一次通过 |
| 网络探针 | `adapters/ohos/bcast_probe.c` → `bin/bcast_probe`（`listen` / `send` / `sniff`），用 `build_probe_zig.ps1 -Standalone` 编译 |
| 本轮新增证据目录 | `evidence/qemu-runs/run-20260915-124932/`（一条命令跑出来的完整一轮） |

## 四、下一步（按优先级）

1. **CoAP 发现**——**结案：已通过，且与信任/定向链路在同一次运行中全绿（第十四节）**。
   验证记录：`adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json`
   （`ok=true`、`sources_differ=false`、三段全 True）。命令：`adapters/ohos/run_qemu_l3.ps1`（步骤 3b 会用垫片重启软总线）。垫片修好目的地址后，两种模式、20/120 秒窗口均双向发现成功；此前 15 轮「普通模式全败」是我自己的探针等待循环写错（`!g_session_id` 而初值 -1，循环从不执行、发起发现后立刻退订），已修复并复测通过。
   真因不是网卡绑定（第七节那个推断被自己推翻），而是发现请求被 `connect()` 到
   **`0.0.0.0:5684`**——目的地址 0.0.0.0 在内核里等于“本机”，只能走 loopback，
   所以报文永远出不了 eth0。
   绕过方案：`adapters/ohos/fixbind.c`（LD_PRELOAD 垫片）把目的地址 0.0.0.0 改写为子网广播，
   用 `LD_PRELOAD=/root/fixbind.so softbus_server_main ...` 启动。效果：垫片日志出现改写、
   eth0 开始收发（+24/+30）、UDP InDatagrams 0 → 73，并**有一次**拿到完整 `DEVICE_FOUND`
   （networkId/deviceName/deviceTypeId + ETH 地址端口）。
   **当前正确表述（第十二节）**：垫片让发现报文真正上网线；在此之上**只有 `server` 模式观测到 `DEVICE_FOUND`**
   （累计 6/6），普通模式在 20/45/60/90/**120** 秒的全部 14 轮里全败。W120（普通模式活 120 秒）与 C
   （server 模式活 120 秒）**时长相同、结果相反**，因此"窗口不够长"作为解释**已被证伪**；
   `coap_discover.c` 里发现突发本身只有约 8 秒（12 次 × 100/200/500 ms），量级上也不支持该解释。
   **机制目前未知**：两条路径的代码差异只有等待循环，且失败轮里那个分支根本没触发（`found=0`）。
   下一轮的决定性对照：同一 20 秒下比较 `softbus_probe server 20` 与 `wait 20`（工具已就位）。详见
   [`adapters/ohos/evidence/L3-REPORT.md`](../adapters/ohos/evidence/L3-REPORT.md) 第六节。要点：
   * **已排除 QEMU 网络**：自建探针 `bcast_probe` 证明单播与 `192.168.10.255` 子网广播都能到达对端
     （`255.255.255.255` 在本环境 ENETUNREACH，不要用）。
   * **计数器证据**：客户端 `StartDiscovery` 的 20 秒窗口内 node2 `OutDatagrams` +12，
     而 node1 `InDatagrams` 纹丝不动；反方向同样。日志里**没有任何发送侧错误**。
   * **下一轮先做**：用 `/proc/net/dev` 的 eth0 rx/tx 包计数复核（比 raw socket 可靠），
     再做阳性对照；已写好的 `bcast_probe sniff` 目前**不可信**（22 秒只看到 3 个包，
     连 ping 都抓不到），不要拿它的空结果当证据。
   * 干扰项：`IsWifiApConnected()`（`nstackx_device.c:914`）只检查本机是否有 IP，**不是**原因。
2. **L4 最小端到端**（3 tasks × 1 seed × G3，真实 DeepSeek）。L3 边界已经写清楚，可以开始；
   不要把结论混进 900-run 主实验。
3. 提交包与文档收口（`deliverables/` 的 PPT/视频仍按 owner 决定冻结）。
4. 可选：把 CoAP 发现做成“已知边界”写进答辩材料，而不是等它通过。

## 五、不要做的事

* 不要把 QEMU 的 DSoftBus 结果写成 OpenHarmony 兼容栈验证（非真机）。
* 不要把 CoAP 发现算作已通过（`l3-report.json` 里 `discovery.ok` 是 `false`）。
* 不要重跑或改动现有 900-run 主实验（G0/G1/G2/G3 + 消融）。
* 不要用 `git reset --hard` / `git checkout --` / `git clean` 清场：工作区有大量未提交改动。
* 不要提交 `.env`、令牌、私钥；`deliverables/*-答辩草稿-v*.pptx` 是内部沙箱产物，不要提交。

## 六、附录：历史（已解决，仅供追溯）

上一轮（第 49 次会话）的结论曾经是“L3 阻塞在设备信任”，典型症状：

```text
JoinLNN(192.168.10.x, 5684) → -8997（SOFTBUS_AUTH_SYNC_DEVID_FAILED）
addMemberToGroup 返回 8193，host 未收到 PAIR_REQUEST
尝试端口 5684 / 45449 均失败
```

这些症状的原因就是第二节第 1 点那个未转义的 `connectParams`；
修好之后 `-8997` 与 `8193` 同时消失。
更早的镜像准备、Zig 交叉编译、串口自动化脚本等工程工作在 `WORKLOG.md` 第 48–49 次会话里。
