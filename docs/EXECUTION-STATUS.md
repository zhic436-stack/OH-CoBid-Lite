# 五阶段状态

每个阶段的完成情况，以及每条结论对应的证据文件。
**把「已验证的工程事实」和「尚未验证的环境主张」分开列** —— 这张表的存在意义就是这个。

最后更新：2026-11-04。

| 阶段 | 状态 | 权威证据 | 下一步的闸门 |
| --- | --- | --- | --- |
| 1. QEMU 环境 | **完成** | QEMU 11.1.0；官方 openEuler Embedded 22.03 LTS SP4 镜像 SHA256 校验通过；两节点启动并互通 | 保持环境可复现 |
| 2. L3 双节点 DSoftBus | **通过 —— 信任 + 发现 + 定向链路** | `adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json` 的 `ok=true`：hichain 信任、双向 `DEVICE_FOUND`、会话打开、定向载荷，**四段来自同一次运行** | 重启后需要重新建立信任再做 L4 |
| 3. 桥接与可观测 | **L4 mock 通过** | `qemu-runs/20260921-223749-l4/l4-verdict.json` 为 `ok=true`；设备桥在并发回调写进入 virtio 流之前做了串行化 | 运行产物与其源码/二进制版本要一起保存 |
| 4. L4 最小 G3 | **通过 —— QEMU 兼容栈（mock 决策）** | `results/l4-dsoftbus-mock-20260921-223749.json`：18 次运行，`transport=dsoftbus`，`criteria_passed=true`；中继记录 76 次跨设备发送、76 次接收，零拒绝、零非法帧 | 可选：另跑真实模型闸门；不要覆盖这份产物 |
| 5. 提交材料 | **已完成** | 作品简介 / 项目文档 / 答辩 PPT + 展示 PPT / 四份 HAP；文档与证据检查全过；干净 clone 已演练 | 等评审（11/27） |

## 2026-10-06 之后做成的（原表没覆盖）

上面那张表停在 10-06，之后三周的进展单独列在这里 —— 否则读者会以为项目还停在「QEMU mock 决策」那一步。

| 时间 | 做成什么 | 证据 |
| --- | --- | --- |
| 10-21 | HAP 首次装进 OpenHarmony 模拟器并以前台运行 | `hdc install` 返回 `install bundle successfully`，`aa dump` 显示 `state #FOREGROUND`；截图 `docs/assets/emulator-ohcobid.jpg` |
| 10-25 | `ohcobid-framework` 首次进入构建图；ArkTS 14 个类型错误清到 0；网关装机并真调到系统 API | `BUILD SUCCESSFUL`；`docs/process/C12-GATEWAY-RUN-RESULT.md` |
| 10-25 | **修掉「假共识」bug**：对端 `force-stop` 后旧代码仍返回 `ok:true / lock` | 加 F5（对端不可达，无条件阻断）+ 哨兵 `peerBid = -1` + `unverifiable`；见 [`PROTOCOL`](PROTOCOL.md) |
| 10-26 | 两台模拟器跑通设备发起的 A→B 协商，跨设备 VDR 闭环 | `diff_count = 0`；[`CROSS-DEVICE-VDR-LOOP`](device/CROSS-DEVICE-VDR-LOOP.md) |
| 10-26 | D-22 `hiAppEvent` 上机跑通（L3） | `A0c0b1/appevent: reported OHCOBID_APP_START` |
| 10-26 | D-24 四条业务事件全部在设备上验证 | APP_START / OBJECTION / LOCK_DISPUTED / DISCONNECT |
| 10-26 | A-1 hypium 单测设备实测 | `aa test` 16 / 16 Pass，`ResultCode: 0` |
| 11-04 | 端侧校验器「不读标准答案」实测 | 易集覆盖 99.6%、难集 39.4%，**两个数据集假杀都是 0**；见 [`NO-EXPECTED-VALIDATION`](safety/NO-EXPECTED-VALIDATION.md) |

## 当前能声称到哪一步

- **已验证**：L1 桥接验证；QEMU L2 基础设施；L3 设备信任 / 发现 / 定向链路；L4 mock 决策下的 G3 通信参与；
  原生 ArkTS 应用在 OpenHarmony 7.0.0.105 模拟器上**真编、真装、真前台运行**；
  两台模拟器之间的设备发起协商（走 TCP 桥，非 DSoftBus 会话）。
- **QEMU L2**：两节点启动、SN 唯一、加入同一虚拟局域网、互相 ping 通、启动 DSoftBus 3.1。
- **L3 设备信任**：hichain P2P 群组加入完成，对端 UDID 双向确认。
  早先的 `HC_ERR_JSON_FAIL (8193)` 是 `connectParams` 字符串没转义导致 JSON 非法，
  **不是回调缺失**。详见 [`../adapters/ohos/evidence/L3-REPORT.md`](../adapters/ohos/evidence/L3-REPORT.md)。
- **L3 定向链路**：`JoinLNN result=0`，两端会话打开，17 字节载荷双向完整到达。
- **L3 CoAP 发现通过**：同一轮里两节点都报 `DEVICE_FOUND`，带对端的
  `networkId` / `deviceName` / `deviceTypeId`，两个 network id 互为对方 UDID。
  它依赖 `LD_PRELOAD` 垫片（`fixbind.so`），因为该镜像把发现请求发到 `0.0.0.0`；
  `run_qemu_l3.ps1 -NoShim` 能复现失败，是这个依赖的对照实验。
- 信任状态存在 initramfs 的 `/data/data/deviceauth` 里，**不跨重启存活**，每次启动都要重新 join。
- **L4 运行时证据**：`qemu-runs/20260921-223749-l4/l4-verdict.json` 为 `ok=true`，
  配对结果 `results/l4-dsoftbus-mock-20260921-223749.json`；记录 76 次跨设备收发、
  零拒绝发送、零非法帧。**该产物里的 Agent 决策是 mock 决策。**
- 每次分支交接前跑离线回归与 L4 中继集成。
- **QEMU / openEuler Embedded 是 DSoftBus 兼容评估环境，不能替代「OpenHarmony 硬件已验证」。**

## 尚未验证的

| 项 | 现状 |
| --- | --- |
| OpenHarmony **真机** | 没有可用真机。全部实测在 x86_64 模拟器上完成 |
| 原生 App ↔ 原生 App 走 **DSoftBus 会话** | 两条路各自成立，缺这个交叉点。双模拟器各自 NAT，`nStackX` 组播发现不通 |
| 跨两台**物理主机** | 未做 |
| 端侧**模型推理** | 未做。端侧答案由规则策略生成（贪心），不是模型推理 |

## 版本约束

下载的官方镜像是 openEuler Embedded 22.03 LTS SP4，内核 5.10.0，DSoftBus 3.1。
当前镜像通过下面这条启动 DSoftBus：

```bash
softbus_server_main > /tmp/softbus_server.log 2>&1 &
```

如果之后换到 DSoftBus 3.2，启动命令变成 `/system/bin/start_services.sh softbus`。

## 正式 L4 G3（2026-10-06 保留单次运行）

- 命令：`adapters/ohos/run_l4_cross_device.ps1 -StartQemuPair -ResultName l4-dsoftbus-formal-20261006`（mock 决策，未用 `-Real`）。
- 结果：`results/l4-dsoftbus-formal-20261006.json` —— `criteria_passed = true`，`problems = []`；
  runner 打印 `ok: true` 与 `L4 evidence verified`；消融检查 `full = 1.0 >= no_calibration = 0.333`。
- 同日前置复检：**L3 复现并验证**（`verified = true`；
  `found=1 joined=1 join_result=0 session=1 sent=1 received=1`；17 字节载荷双向）。
- 边界不变：这证明的是 **QEMU / openEuler 兼容栈**的 DSoftBus 双端 G3 闭环，
  **不证明原生 OpenHarmony 执行**，也不涉及设备硬件。
