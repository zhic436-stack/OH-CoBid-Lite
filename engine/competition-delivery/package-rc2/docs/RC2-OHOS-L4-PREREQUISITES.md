# RC2 · OpenHarmony / L4 正式运行前置清单（可执行）

> 本文档记录"保留的唯一一次正式 L4 运行"当前的前置条件与执行步骤。**当前状态：环境重建未完成，
> 正式运行未启动**（这属于环境问题，不是判据或代码问题）。重建完成后按 §3 顺序执行**一次**。

## 1. 当前环境实况（2026-10-06 09:56 只读核实）

| 项 | 实况 |
|---|---|
| guest 镜像目录 `D:\oee-img` | 存在，文件 [{'name': 'openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz', 'mb': 40.2}, {'name': 'openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz.sha256sum', 'mb': 0.0}, {'name': 'openeuler-image-qemu-aarch64-20260416170019.rootfs.cpio.gz', 'mb': 108.8}, {'name': 'qemu_image_manifest.json', 'mb': 0.0}, {'name': 'zImage', 'mb': 2.9}, {'name': 'zImage-20240807202916', 'mb': 2.9}, {'name': 'zImage.sha256sum', 'mb': 0.0}] |
| `qemu-system-aarch64` | NOT_FOUND |
| `qemu-img` | NOT_FOUND |
| 证据里记录的 guest 组合 | kernel `D:\oee-img\zImage`；rootfs `openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz` |
| 两个节点的适配二进制 | `adapters/ohos/bin/`：`softbus_probe`、`softbus_bridge`、`hichain_pair`、`bcast_probe`、`fixbind.so`（均在） |

## 2. 重建步骤（顺序执行，每步留痕）

1. **安装 QEMU**（需你授权；本机无 `qemu-system-aarch64`）：安装 aarch64 system emulator 后确认
   `qemu-system-aarch64 --version` 可用。
2. **取回 guest 镜像**到 `D:\oee-img\`：kernel `zImage` + rootfs
   `openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz`（openEuler Embedded 官方镜像；
   以 **SHA256 校验**并与 `adapters/ohos/qemu_image_manifest.example.json` 的字段统一后落一份**填好**的 manifest）。
3. **起两节点**：`adapters/ohos/run_qemu_pair.ps1`（两节点各自唯一 SN、同一虚拟 LAN、可互 ping，
   DSoftBus 3.1 起来）。
4. **重建信任**：`provision_qemu_node.ps1` + `hichain_pair`（信任状态在 initramfs 的
   `/data/data/deviceauth`，**不跨重启**，每次启动都要重做）。
5. **L3 自检**（确认环境回到已验证状态）：`run_qemu_l3.ps1`，要求 `l3-report.json` 的
   `ok=true`（hichain 信任 + 双向 `DEVICE_FOUND` + session open + 定向载荷；CoAP 发现需
   `LD_PRELOAD=fixbind.so`）。
6. **正式 L4（唯一一次）**：`adapters/ohos/run_l4_cross_device.ps1` → 产出
   `adapters/ohos/evidence/qemu-runs/<ts>-l4/l4-verdict.json` 与 `results/l4-*.json`；
   **无论成败如实落档**：成功则把 raw chain 闭合证据入档并在提交材料中更新；失败则记"未通过 + 现象 +
   未消费第二次配额"。
7. **收尾**：把 6 的产物 `git add/commit`（分支 `codex/l4-submission-hardening`），再跑一次干净 clone 复现。

## 3. 不得越界（与提交口径一致）

- L4 通过也**只**证明"QEMU 兼容栈上的 DSoftBus 双端跑通"，**不**证明 native OpenHarmony 执行；
- MatePad 11 仍是**演示/交互终端**，不得表述为参与分布式协商的鸿蒙节点；
- 不提供 token 百分比；不使用 forbidden-claims 清单里的 14 条表述。
