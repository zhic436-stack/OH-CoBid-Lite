# QEMU 环境三件套：镜像版本 / 启动命令 / 运行日志

> 补齐评审第一优先级里「QEMU 运行环境」那一格：**镜像版本、启动命令、运行日志**三样都要能查。
> 本文的每条命令都来自仓库里真实存在的脚本，**不是事后补写的**。

## 一、镜像版本

| 项 | 值 | 出处 |
| --- | --- | --- |
| 发行版 | **openEuler Embedded 22.03-LTS-SP4** | `adapters/ohos/evidence/L3-REPORT.md:5` |
| 内核 | **5.10.0** | 同上 |
| DSoftBus | **3.1** | 同上 |
| 架构 | **aarch64** | `qemu-aarch64` 镜像 |
| 内核文件 | `D:\oee-img\zImage-20240807202916`（另一次跑用 `D:\oee-img\zImage`） | `L3-REPORT.md:59`、`qemu-session.json` |
| 根文件系统 | `openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz` | 同上 |
| **rootfs SHA256** | **`194690ee4df41e72d436fcaefaf7cdaddc513da037cb48ff0ff3e8e03ecc5fae`** | `qemu-session.json` |

## 二、启动命令（可直接复现）

### 2.1 起两个节点（socket 二层网络）

```powershell
.\adapters\ohos
un_qemu_pair.ps1 -ImageDir D:\oee-img `
  -Kernel D:\oee-img\zImage-20240807202916 `
  -Rootfs D:\oee-img\openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz `
  -NetworkMode Socket
```

### 2.2 给两个节点配 IP 与 SN，拉起 softbus 服务

```powershell
.\adapters\ohos\provision_qemu_node.ps1 -Port 12346 -IpAddress 192.168.10.2 -Sn OHCOBID-NODE-1
.\adapters\ohos\provision_qemu_node.ps1 -Port 12347 -IpAddress 192.168.10.3 -Sn OHCOBID-NODE-2
```

### 2.3 部署交叉编译产物（带 SHA256 校验）

```powershell
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12346 -Binary .\adapters\ohos\bin\hichain_pair   -RemoteName hichain_pair
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12347 -Binary .\adapters\ohos\bin\hichain_pair   -RemoteName hichain_pair
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12346 -Binary .\adapters\ohos\bin\softbus_probe  -RemoteName softbus_probe
.\adapters\ohos\deploy_qemu_probe.ps1 -Port 12347 -Binary .\adapters\ohos\bin\softbus_probe  -RemoteName softbus_probe
```

**脚本位置**：`adapters/ohos/run_qemu_pair.ps1`、`provision_qemu_node.ps1`、`deploy_qemu_probe.ps1`（均已核实存在）

## 三、运行日志

### 3.1 一次真实会话的元信息（`qemu-session.json`，2026-09-21）

```json
{
  "started_at": "2026-09-21T22:37:55.2886857+08:00",
  "kernel":  "D:\\oee-img\\zImage",
  "rootfs":  "D:\\oee-img\\openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz",
  "rootfs_sha256": "194690ee4df41e72d436fcaefaf7cdaddc513da037cb48ff0ff3e8e03ecc5fae",
  "node1": { "pid": 50976, "serial_port": 12346, "serial_log": "...node1.serial.log", "stderr_log": "...node1.stderr.log" },
  "node2": { "pid": 35596, "serial_port": 12347, "serial_log": "...node2.serial.log", "stderr_log": "...node2.stderr.log" }
}
```

**这份元信息本身就把「镜像版本 + 启动时间 + 进程号 + 串口 + 日志路径」全固定了**——任何人拿到它都能对上是哪一次运行。

### 3.2 日志文件位置

```
adapters/ohos/evidence/qemu-runs/<时间戳>/node1.serial.log
adapters/ohos/evidence/qemu-runs/<时间戳>/node1.stderr.log
adapters/ohos/evidence/qemu-runs/<时间戳>/node2.serial.log
adapters/ohos/evidence/qemu-runs/<时间戳>/node2.stderr.log
```

**保留批次**见 `adapters/ohos/evidence/qemu-runs-KEPT.md`（已按 KEPT 清单清理过，清单本身在仓库里）。

### 3.3 判定产物

| 文件 | 内容 |
| --- | --- |
| `run-20260916-092052/l3-report.json` | L3 判定（`boundary`: openEuler Embedded 22.03 LTS SP4 / DSoftBus 3.1 / 两 QEMU 节点） |
| `20260921-223749-l4/l4-relay.json` | L4 转述记录（`scope`: Python Agents 在主机、QEMU + DSoftBus 桥只承载报文） |
| `results/l4-dsoftbus-formal-20261006.json` | 正式 L4 判定（4 条 / 808 字节 / `broadcast_drops=0`） |

## 四、这一格的真实状态

| 必须留下的证据 | 状态 |
| --- | --- |
| 镜像版本 | **有**（发行版 + 内核 + DSoftBus 版本 + rootfs sha256） |
| 启动命令 | **有**（三组 PowerShell 命令，脚本在仓库里） |
| 运行日志 | **有**（串口日志 + stderr 日志 + 会话元信息） |

⇒ **这一格可以标「已完成」。**

## 五、必须一起说的边界

**openEuler Embedded + QEMU ≠ OpenHarmony 真机。**
它是**兼容栈**：用来验证 DSoftBus 协议能不能跑通，不能用来主张「已适配 OpenHarmony 6.0.0.1」。

这条边界在 `src/ohcobid/experiments/configs/frozen_v1.json` 的 `claim_boundary` 字段里写着：

> openEuler Embedded 22.03-LTS-SP4 + DSoftBus 兼容栈 + QEMU + LD_PRELOAD shim；**不是 OpenHarmony 真机**

## 六、复现检查

```powershell
# 1) 三个脚本在不在
Test-Path adapters/ohos/run_qemu_pair.ps1, adapters/ohos/provision_qemu_node.ps1, adapters/ohos/deploy_qemu_probe.ps1

# 2) 会话元信息里有没有 sha256
Get-Content adapters/ohos/evidence/qemu-runs/20260921-223749-l4/qemu-session.json | Select-String rootfs_sha256

# 3) 保留批次的清单
Get-Content adapters/ohos/evidence/qemu-runs-KEPT.md | Select-Object -First 5
```
