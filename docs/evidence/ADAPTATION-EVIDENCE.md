# OpenHarmony 适配证据表

> 按评审要求整理成五列证据表。**每项都标了状态；没做的就是「未验证」，不用架构图代替运行证据。**
> 最后更新：2026-10-24（含当日模拟器实测）

## 〇、先说清两件不同的事（这是最容易混淆的地方）

本项目有 **两条独立的运行环境**，不能混为一谈：

| | **A. 模拟器环境**（跑 App） | **B. QEMU 兼容栈环境**（跑 DSoftBus 桥） |
| --- | --- | --- |
| 系统 | **OpenHarmony 7.0.0.105**（API 26） | openEuler Embedded 22.03-LTS-SP4 + DSoftBus 兼容栈 |
| 架构 | x86_64 | aarch64 |
| 跑什么 | ArkTS 应用（`ohos-app/`） | C 语言软总线桥（`adapters/ohos/`） |
| 证据 | 见第一、五节 | 见第二、三节 |
| 两者关系 | **互不相干**——模拟器上的 App 走 HTTP，不走 DSoftBus | 同上 |

**评审如果问「你的多 Agent 通信经过哪一层」，答案是**：
**Agent 之间的消息全部在主机侧（loopback）；DSoftBus 只在 B 环境做过传输验证；App 与主机走 HTTP。**

---

## 一、技术能力 → 证据（五列主表）

**验证深度三档**（评审要求区分「编译 / 运行 / 集成」）：

- **L1 声明**：代码里写了，**从未被编译**
- **L2 编译**：通过 hvigor 类型检查
- **L3 运行**：在模拟器 / QEMU / 真机上实际执行过
- **L4 集成**：与另一个真实组件端到端跑通

| # | 技术能力 | 必须留下的证据 | 我们的状态 | **深度** | 证据在哪 |
| --- | --- | --- | --- | --- | --- |
| **1** | **QEMU / 模拟器运行环境** | 镜像版本、启动命令、运行日志 | **已完成**（模拟器）； **QEMU 部分见第二行** | **L3** | `docs/process/EMULATOR-RUN-RECORD.md`、`docs/evidence/emulator-verify-*.txt` |
| **2** | **DSoftBus 通信桥（C 语言）** | API 调用、连接建立、数据收发记录 | **已完成**：本文 + `DSOFTBUS-API-USAGE.md`（10 个 API 带行号） | **L4** | `adapters/ohos/`、`results/l4-dsoftbus-formal-20261006.json` |
| **2b** | **ArkTS 软总线网关**（`DSoftBusGateway.ets`） | ArkTS 侧调用 deviceManager / session 的编译与运行记录 | **2026-10-25 17:16 已从 L1 升到 L3**：`ohcobid-framework` 首次进入构建图 → 14 个类型错误清到 **0** → **`BUILD SUCCESSFUL`** → 装进模拟器 → **`BridgeServer started` + `StartDeviceDiscover` 真的跑起来**，权限走完 `user_grant` 弹窗授权流程。 **DSoftBus session 收发仍未验证**（双模拟器各自 NAT，`nStackX` 组播发现不通），**但设备发起的 TCP A→B 已跑通**：A 主动 `connect` B 的 9527 桥，B 用本地 `proposeBid`（MT19937）算 Bid 回传，跨设备 VDR 闭环判出 `lock_disputed`，与 Python 独立验算 `diff_count=0`（见第 3b 行） | **L3（单机 + 设备发起跨设备）** | `docs/process/C12-GATEWAY-RUN-RESULT.md`、`docs/evidence/hilog-gateway-started-20261025.txt`、`evidence/ohos-build-20261025.log` ** 但会话路径走不到成功分支（代码里刻意存空串，见 `CROSS-DEVICE-CLAIMS.md` 第六节）。** |
| **3a** | **跨节点传输（桥级）** | 节点标识、消息追踪 ID、收发日志 | **已完成（单会话级）**：两节点双向 17 字节、sessionId=1 | **L4** | `docs/evidence/CROSS-NODE-EVIDENCE.md`、`run-20260916-092052/` 的 14 个日志文件 |
| **3b** | **Agent 级跨节点通信** | Agent 在两节点上各自运行并互发消息 | **2026-10-25 升级：真实两台设备**。两台模拟器（MatePad Pro 13 @5555 / Mate X7 @5557）各自跑 App；**2026-10-26 03:31 再次实测**（双设备，具体数值）：A 本地 Bid **0.977282** → 经 `10.0.2.2:29527` **设备发起**连到 B → B 本地 MT19937 算 **0.934738** → 选 winner=agent_A → 输家异议 severity **0.7347** → **`lock_disputed`**；回帧 `ok:true`。同一套代码把 `session_port` 改成 `1` 后探测重试 3 次耗尽 ⇒ `peerBid=-1` ⇒ `unverifiable`（**不伪造 lock**）。证据 `docs/evidence/dual-device-vdr-d24-20261026.txt`。**设备 A 主动发起连接**（`socket.constructTCPSocketInstance().connect('10.0.2.2', port)` → `hdc fport` → B 的 `127.0.0.1:9527` 桥），B 收到 `deliver` 帧后**用本地 `proposeBid`（MT19937）算 Bid 回传**。**跨设备 VDR 闭环**：A 算自己的 Bid → 连 B 拿 B 的 Bid → `allocate` 选赢家 → 输家按状态机提异议 → `lock_disputed`。两例（seed=7/11）的 `myBid`/`peerBid`/`winner`/`severity`/`decision` **与 Python 独立验算全部相同，`diff_count=0`**；两端 hilog 互相印证。** 传输层是 `hdc fport`+TCP，不是 DSoftBus**（双模拟器各自 NAT、组播发现不通，见 `C14-C15-DUAL-EMULATOR-RESULT.md`） | **L3（真实双设备 + 设备发起）/ 传输层非 DSoftBus** | `results/cross-device-vdr.json`、`results/device-initiated-p2p.json`、`results/cross-node-agent-result.json`、`docs/evidence/hilog-cross-device-vdr-20261025.txt` |
| **4** | **异常与恢复** | 断连、超时、重连及最终状态 | **Python 侧已完成**（**L3**）； **设备侧（ArkTS）2026-10-25 实测**：对端 `force-stop` → 本机重试 3 次全失败 → 返回 `ok:false` + `decision=unverifiable`（**不再误判 lock**）；对端恢复后**同一个进程**从 `unverifiable` 恢复成 `lock_disputed`（winner 从 A 变 B）。这条修掉了一个「网络故障伪造一致同意」的隐患； **C 桥侧未做**：`TcpGatewayClient` 支持断线自动重连（重发 hello、重连计数、可关闭），3 项测试覆盖（`tests/test_dsoftbus_reconnect.py`）；链路故障扫描 20 格（丢包 0–1.0 × 延迟 0–5s）**静默成功 0**。 **C 桥侧未做**：`aarch64-linux-gnu-gcc` 与 `zig` 均不在 PATH，无法重新编译软总线桥 | **L3（Python + 设备侧）/ C 桥侧未做** | `tests/test_dsoftbus_reconnect.py`、`results/transport_fault_sweep/sweep.json`、**设备侧断连/重连**：`results/disconnect-reconnect.json`、`docs/evidence/hilog-disconnect-reconnect-20261025.txt` |
| **5** | **OpenHarmony 版本适配** | 对应版本、编译记录、兼容差异说明 | **已在模拟器实跑**（7.0.0.105 / API 26）； **6.0.0.1 未验证**（本机只有 7.0.0.105 镜像） | **L3 / 6.0 未验证** | 本文第三、四节 |
| **6** | **DFX（HiLog / HiTraceChain / HiTraceMeter / hiAppEvent）** | 日志可检索、链路可追、耗时可测 | **2026-10-25 三条 L3**（hilog / hiTraceChain / hiTraceMeter）；**hiAppEvent 2026-10-26 L3**（设备实测 `A0c0b1/appevent: reported OHCOBID_APP_START`） —— 真因是前四次看了旧版 d.ts，新版 `write(info: AppEventInfo)` 且 `params: object`（不是具体类）：`hilog` 日志域 `0xC0B1` 可 grep（`A0c0b1/demo` / `A0c0b1/gateway`）；`hiTraceChain` 的 `chainId` 从 begin 贯穿到 end；`hiTraceMeter` 实测 `stage=bridge ms=131`。 **`hiAppEvent` 未实现**（三次尝试失败，见 `D22-HISYSEVENT-FINDING.md`） | **L3 / 部分未做** | `docs/process/D20-HILOG-MIGRATION.md`、`evidence/hilog-c0b1-business-logs-20261025.txt`、`evidence/hilog-stage-timing-20261025.txt` |

---

## 二、第 1 行：运行环境（逐项）

### 2.1 模拟器环境（A）

| 项 | 值 | 来源 |
| --- | --- | --- |
| 系统全名 | **OpenHarmony-7.0.0.105** | `hdc shell param get const.ohos.fullname` |
| API 级别 | **26** | `const.ohos.apiversion` |
| 软件版本 | emulator 7.0.0.107(SP8DEVC00E16R1P1) | `const.product.software.version` |
| 架构 | **x86_64** | `const.product.cpu.abilist` / `uname -a` |
| 安全补丁 | 2026/07/01 | `const.ohos.version.security_patch` |
| 内核 | Linux 5.10.210 x86_64 Toybox | `uname -a` |
| 连接方式 | `hdc list targets` → `127.0.0.1:5555` | 实测 |
| 启动命令 | `Emulator.exe -start "MatePad Pro 13"` | 实测，约 50 秒连上 |

原始日志：`docs/evidence/emulator-verify-20261024-231117.txt`（完整参数 dump）

### 2.2 QEMU 环境（B）

| 项 | 值 | 来源 |
| --- | --- | --- |
| 系统 | openEuler Embedded 22.03-LTS-SP4 | `src/ohcobid/experiments/configs/frozen_v1.json` 的 `claim_boundary` |
| DSoftBus | 兼容栈 + LD_PRELOAD shim | 同上 |
| 架构 | aarch64 | 同上 |
| 启动命令 | **已整理** | `docs/device/QEMU-ENVIRONMENT.md`（三组 PowerShell 命令） |
| 运行日志 | **串口 + stderr 日志 + 会话元信息** | `adapters/ohos/evidence/qemu-runs/`（保留批次） |

**已补齐**：见 [`docs/device/QEMU-ENVIRONMENT.md`](../device/QEMU-ENVIRONMENT.md)（镜像版本 + 三条启动命令 + 串口日志路径 + rootfs sha256）。

---

## 三、第 5 行：OpenHarmony 版本适配（逐项）

| 项 | 内容 |
| --- | --- |
| **实测系统版本** | OpenHarmony **7.0.0.105**（API 26） |
| **编译记录** | HAP 2877.9 KB，sha256 `9fa23afbed2c…6f9ba5`；`es2abc` 把框架层两个 `.ets` 编成 `.abc`（exit=0） |
| **包内声明的编译 SDK** | `compileSdkVersion=26.0.0.105`、`compileSdkType=HarmonyOS`（`bm dump -n` 读出） |
| **安装结果** | `msg:install bundle successfully. AppMod finish` |
| **启动结果** | `start ability successfully.` |
| **运行态** | `Mission ID #36 state #FOREGROUND start time [92128]` |
| **架构差异** | 包 `cpuAbi=x86_64`；**arm64 真机未验证** |

### 两个版本号不是矛盾 —— 是两个不同字段

材料里会出现 `7.0.0.105` 和 `7.0.0.107` 两个数字，**它们来自同一台设备的两个不同字段**：

```
$ hdc shell param get const.ohos.fullname
OpenHarmony-7.0.0.105                              ← ① OpenHarmony OS 版本

$ hdc shell param get const.product.software.version
emulator 7.0.0.107(SP8DEVC00E16R1P1)               ← ② 模拟器"产品软件版本"

$ hdc shell param get const.ohos.apiversion
26                                                 ← ③ API 版本
```

**① 是我们一直在说的「OpenHarmony 7.0.0.105 / API 26」；
② 是 DevEco 模拟器自己的产品版本号，它与 OS 版本不是同一个东西。**

### 两台设备的 build ID 不同 —— 这说明它们是两个独立实例

```
5555: emulator 7.0.0.107(SP8DEVC00E16R1P1)
5557: emulator 7.0.0.107(SP8DEVC00E999R4P11)
```

**`E16R1P1` vs `E999R4P11`** —— 两个不同的镜像 build。
**这是「两台设备真的是两台」的旁证**，比「端口不同」更有力。

### 复算

```powershell
$hdc='D:\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe'
foreach($t in @('127.0.0.1:5555','127.0.0.1:5557')){
  & $hdc -t $t shell "param get const.ohos.fullname"
  & $hdc -t $t shell "param get const.product.software.version"
}
```

### 与比赛要求的兼容差异（必须讲清）

| 项 | 比赛要求 | 我们实测 | 差异性质 |
| --- | --- | --- | --- |
| 系统版本 | OpenHarmony **6.0.0.1 Release** | OpenHarmony **7.0.0.105** | **主版本不同**（6 → 7） |
| API 级别 | 目标版本对应 | **26** | 未核对 6.0.0.1 的 API 集 |
| 架构 | arm64 真机 | **x86_64 模拟器** | **架构不同** |
| 设备类型 | 真机 | 模拟器镜像 | **非真机** |

⇒ **结论：不能主张「已在 OpenHarmony 6.0.0.1 Release 上完成适配」。**
⇒ **能主张**：同一份 ArkTS 源码在 OpenHarmony 7.0.0.105 / API 26（x86_64）上真编、真装、前台运行，且与主机 HTTP 通信打通。

---

## 四、第 3 行：跨节点通信到底走哪一层

**这是评审第一个会问的问题，直接回答：**

| 通信类型 | 实际经过的层 | 证据 |
| --- | --- | --- |
| **900 次主实验里三个 Agent 互相发消息** | **loopback**（同进程同机） | `network.transport = "loopback"`（每个 `e2e.json` 里都有） |
| **鸿蒙 App → 主机** | **HTTP**（`@ohos.net.http` → uvicorn/`dashboard_v2_server.py`） | 服务端 access-log 里 `libcurl-agent/1.0` |
| **两个 QEMU 节点之间** | **DSoftBus 兼容栈** | `results/l4-dsoftbus-formal-20261006.json`（4 条 / 808 字节 / `broadcast_drops=0`） |
| **鸿蒙 App → 鸿蒙 App** | **设备发起的 TCP 直连（真实双设备，2026-10-25）**：A 用 `socket.constructTCPSocketInstance()` 主动 connect `10.0.2.2:<hdc fport>` → B 的 9527 桥；B 用本地 `proposeBid` 算 Bid 回传；跨设备 VDR 闭环（Bid→allocate→异议→`lock_disputed`）；与 Python 独立验算 `diff_count=0` | `results/device-initiated-p2p.json`、`results/cross-device-vdr.json`、`docs/evidence/hilog-cross-device-vdr-20261025.txt` |
| **鸿蒙 App → DSoftBus** | **没做**（两件事都没成：①App 之间不走 DSoftBus，走 TCP 桥；②双模拟器各自 NAT（都是 `10.0.2.15`），`nStackX` 组播发现不通，`devices=` 恒为空） | `docs/process/C14-C15-DUAL-EMULATOR-RESULT.md` |

**同机多 Agent 的消息标识是齐的**（`transport/base.py:52`）：

```python
_REQUIRED_FIELDS = ("kind", "sender", "receiver", "task_id", "message_id", "payload")
message_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
```

但**跨节点**的那一份，只有 4 条消息的收发记录，**没有节点状态机、没有重连、没有去重**（见 `docs/architecture/DISTRIBUTION-BOUNDARY.md`）。

---

## 五、第 4 行：异常与恢复（老实说，这块最弱）

| 场景 | 状态 | 说明 |
| --- | --- | --- |
| **超时** | 有实现 | `recv(timeout)` 返回 `None` → `CheckStatus.DISPUTED` + trace「未收到结果（F3）」 |
| **断连** | **2026-10-25 真实设备实测**：`force-stop` 对端 → A 的重试 3 次全失败 → 回 `ok:false` + `decision=unverifiable`（**不再误判 lock**） | `results/disconnect-reconnect.json`、`docs/evidence/hilog-disconnect-reconnect-20261025.txt` |
| **重连** | **已实现并实测**：探测失败重试 3 次（间隔 800ms）；对端恢复后 **同一个 A 进程**（pid 32324）从 `unverifiable` 恢复成 `lock_disputed` | 同上 |
| **延迟响应** | 部分 | 有 `latency_seconds` 参数（`network` 字段），但没跑过延迟实验 |
| **节点退出** | **已实测**：`aa force-stop` 后对端桥随进程消失（`netstat` 无 9527）；A 侧降级为 `unverifiable` | 同上 |
| **断连（丢包 100%）** | **离线验证**：`drop=1.0` → `DISPUTED(F3)`，静默成功 **0 格** | `results/transport_fault_sweep/` |
| **延迟响应（>timeout）** | **离线验证**：`latency≥2s` 且 `timeout=2s` → `DISPUTED(F3)` | `results/transport_fault_sweep/` |
| **验证器误判** | 有 | A3 实验：弱校验器放行 2/3 错误（`validator_strength_v1`） |
| **多 Agent 同时出错** | 有 | 五种方法错误分布完全相同（30 个约束错 + 6 个格式错），说明同源错误确实同时发生 |
| **信息不完备** | 部分 | `ill_posed` 任务集模拟了不完备输入 |

⇒ **评审如果追问「断开通信/延迟/节点退出会怎样」，我们的诚实答案是：**
**超时路径有实现并在代码里有明确状态迁移；断连、重连、节点退出没有测试，也没有重连状态机。这是未验证，不是已验证。**

---

## 六、这张表怎么用

**评委问「适配是不是挂名」** → 翻第一、三节：有系统参数、有安装日志、有前台状态、有版本差异对照。
**评委问「通信走哪一层」** → 翻第四节：四行表格，一目了然。
**评委问「异常怎么办」** → 翻第五节：**三行是 **，我们主动标出来。

**我们宁可让这张表上有三个 ，也不愿意在答辩时被问倒。**

## 七、原始文件索引

| 文件 | 内容 |
| --- | --- |
| `docs/process/EMULATOR-RUN-RECORD.md` | 模拟器实测全过程（含三处已知缺陷） |
| `docs/evidence/emulator-verify-20261024-231117.txt` | 系统参数全集 |
| `docs/evidence/emulator-run-20261024-231148.txt` | 安装 / 启动 / aa dump |
| `docs/evidence/emulator-screen-20261024-231148.jpeg` | App 界面实截 |
| `results/l4-dsoftbus-formal-20261006.json` | 跨节点收发记录 |
| `results/validator_strength_v1/verdict.json` | A3 验证器强度实验 |
| `src/ohcobid/experiments/configs/frozen_v1.json` | QEMU 环境的边界声明 |
| `docs/architecture/DISTRIBUTION-BOUNDARY.md` | 跨节点能力边界（五步补做顺序） |
