# adapters/ 目录说明

> 适配层：把同一套协商协议接到不同承载与不同平台上。**协议本身在 `src/ohcobid/`，这里只做适配。**

## 两个子目录

| 目录 | 作用 | 文件数 |
|---|---|---|
- `oh-build/`：OpenHarmony 侧构建辅助（含一次性的镜像/网络配置脚本）| **2** |
- `ohos/`：OpenHarmony / HarmonyOS 适配层，含 `DSoftBusGateway.ets`（463 行：帧编解码 / 设备名册 / 会话 / 接收端）、QEMU 证据、L3/桥接报告与 `bin/` 下的 aarch64 探针程序 | **360** |

## 从哪里开始读

| 想看什么 | 去哪里 |
|---|---|
| 软总线网关怎么写 | [`ohos/DSoftBusGateway.ets`](ohos/DSoftBusGateway.ets) |
| 设备侧跑过什么 | [`ohos/evidence/`](ohos/evidence)（L3 报告、桥接报告、qemu-runs 保留清单）|
| 为什么 App 不直接调分布式能力 | [`../docs/process/prep/DISTRIBUTED-DEMO-PLAN.md`](../docs/process/prep/DISTRIBUTED-DEMO-PLAN.md) |

## 口径

- 本目录的 `bin/` 是 **aarch64 探针程序**，被 `ohos/evidence/` 的报告逐条引用 ⇒ **不删**（删了证据断链）。
- QEMU 运行日志只保留**被证据文档点名**的轮次，其余已清理；保留清单见 [`ohos/evidence/qemu-runs-KEPT.md`](ohos/evidence/qemu-runs-KEPT.md)。
