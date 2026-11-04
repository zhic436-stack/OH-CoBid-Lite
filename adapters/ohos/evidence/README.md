# QEMU L3 证据

本目录存放 openEuler Embedded + QEMU + DSoftBus 双节点验证的**可复现证据**。

**当前状态：L3 已闭合** —— 三段全绿，且每一段的证据都来自同一次运行。
先读 `L3-REPORT.md`：**第十四节是当前的验收口径**，一到十三节是走到这里的带日期的过程记录
（其中包含本项目后来推翻过的判断）。机器可读的判定在 `qemu-runs/l3-report.json`。

## 不声称什么

- Python 的 `discover()` 路径**仍未接到这条链路上**。发现能力是在 C 探针层面闭合的
  （双端 `DEVICE_FOUND`，各带 `networkId` / `deviceName` / `deviceTypeId`，两端互相报出对方 UDID），
  **不是**通过 `ohcobid.transport.dsoftbus.discover()` 实现的。
- 发现依赖 `LD_PRELOAD` 垫片（`adapters/ohos/fixbind.c`）：同一条编排命令加 `-NoShim` 会让
  发现段失败 —— 这是垫片必要性的对照实验。
- L4 有一份**单独的、已验证的 mock 决策** QEMU 运行产物：
  `qemu-runs/20260921-223749-l4/l4-verdict.json` 为 `ok=true`，配对
  `results/l4-dsoftbus-mock-20260921-223749.json`。记录 76 次跨设备发送、76 次接收，
  零拒绝发送、零非法运行时帧。**Python Agent 仍跑在主机侧** ——
  这是通信参与证据，不是端侧 Agent 执行。
- 这里的一切都是 QEMU 上的 openEuler Embedded DSoftBus 兼容栈，**从未涉及 OpenHarmony 硬件**。

## 证据引用登记

上面每条主张都登记在 `citations.json` 里（`主张 -> 运行目录 -> 期望判定`），
由下面这条命令对着磁盘上的文件核对：

    python tools/check_evidence_citations.py

**被提交面文档引用的运行目录必须登记在那里，且登记目录里的每个文件都必须提交** ——
否则任何 clone 仓库的人点进去都是断的。

目录命名 `qemu-runs/<YYYYMMDD-HHMMSS>-<kind>/` 是编排脚本产生的单次运行。
**失败的运行是故意保留的** —— 它们是「被推翻的假设」那几节的原始记录，
其中有几个登记为明确的**反例**。某次运行到底是成功还是失败，只看该目录内的
`verdict.txt` / `l3-report.json`。

## 必需的产物

| 产物 | 由谁产生 |
|---|---|
| `qemu-runs/session.json` | `run_qemu_pair.ps1` |
| `qemu-runs/<stamp>/node{1,2}.serial.log` | QEMU 串口 chardev |
| `qemu-runs/l3-node{1,2}-provision.log` | `provision_qemu_node.ps1` |
| `qemu-runs/l3-node{1,2}-*-deploy*.log` | `deploy_qemu_probe.ps1`（SHA256 校验）|
| `qemu-runs/l3-node2-join-fixedjson.log` | 在目标节点上跑 `hichain_pair join` |
| `qemu-runs/l3-node1-host-after-join.log` | 在群组所有者上跑 `hichain_pair host` |
| `qemu-runs/l3-node2-active-server.log` | `softbus_probe <ip> <port>`（主动侧）|
| `qemu-runs/l3-node1-server-log.log` | `softbus_probe server`（被动侧）|
| `qemu-runs/send-ok.json` | Python DSoftBus 网关集成（仍未做）|
| `qemu-runs/l3-report.json` | `verify_qemu_l3.py` |

## 校验器的契约

```console
python adapters/ohos/verify_qemu_l3.py \
  --join-log   evidence/qemu-runs/l3-node2-join-fixedjson.log \
  --host-log   evidence/qemu-runs/l3-node1-host-after-join.log \
  --active-log evidence/qemu-runs/l3-node2-active-server.log \
  --server-log evidence/qemu-runs/l3-node1-server-log.log \
  --out        evidence/qemu-runs/l3-report.json
```

报告分三段，而 `ok` **只覆盖前两段**：

| 段 | 含义 |
|---|---|
| `device_trust` | Join 被接受、宿主侧看到配对请求、两端都以操作 3 结束，且**各自报出对方的 UDID**（`mutual_add_id`）。最后这条是用来否决「两次本地操作拼出来的假成功」的。 |
| `directed_chain` | `JOIN_DONE result=0` 且带 64 位十六进制 network id、两端会话打开、`SEND_OK`，17 字节载荷（`OHCOBID_L3_PROBE` 加 NUL）在两端完整收到。 |
| `discovery` | 对端是否通过 `StartDiscovery` 出现，带 networkId / deviceName / deviceTypeId。**单独报告，不并入 `ok`**。 |

`send-ok.json` 必须包含：

```json
{
  "message_id": "m-1",
  "ok": true,
  "payload_hex": "7b2e2e2e7d",
  "payload_sha256": "<解码后载荷的 sha256>"
}
```
