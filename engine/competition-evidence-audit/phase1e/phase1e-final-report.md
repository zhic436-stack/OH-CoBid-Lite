# Phase 1E — Runtime Bootstrap Feasibility（只读）

> `read_only=True`｜`installs=0`｜`downloads=0`｜`builds=0`｜`boots=0`｜`formal_runs=0`｜
> `OH_repo_writes=0`。耗时 0.4s。

## 分类：**D_LARGE_ENVIRONMENT_REBUILD_REQUIRED**

| 组件 | 状态 | 恢复成本 |
|---|---|---|
| QEMU runtime | `AVAILABLE` | ZERO |
| bootable guest image | `NOT_FOUND` | LARGE |
| DSoftBus/shim/bridge 已编译件 | `NOT_FOUND` | MEDIUM |
| historical sysroot | `NOT_FOUND` | — |

## Harness 的真实要求（从源码机械提取）

- 引用的 qemu 二进制：`["qemu-aarch64-20240807202916", "qemu-runs", "qemu-session", "qemu-system-aarch64"]`
- 环境变量：`["QEMU_SYSTEM_AARCH64"]`
- 期望 image 路径：`["args.raw"]`

## 环境探测

- Windows PATH + 常见安装位置：`找到`（扫描 9 处）
- WSL：`present=True`｜qemu：`{"qemu-system-aarch64": "*g�[ň\u0002�(u�N \u0000L\u0000i\u0000n\u0000u\u0000x\u0000 \u0000�v \u0000W\u0000i\u0000n\u0000d\u0000o\u0000w\u0000s\u0000 \u0000P[�|�~\u00020�S\u001a�ǏЏL� \u0000\u001c w\u0000s\u0000l\u0000.\u0000e\u0000x\u0000e\u0000 \u0000-\u0000-\u0000i\u0000n\u0000s\u0000t\u0000a\u0000l\u0000l\u0000\u001d  \u0000ۏL��[ň\u00020\n\u0000\n\u0000\n\u0000\tgsQ��~�Oo`\f������ \u0000h\u0000t\u0000t\u0000p\u0000s\u0000:\u0000/\u0000/\u0000a\u0000k\u0000a\u0000.\u0000m\u0000s\u0000/\u0000w\u0000s\u0000l\u0000i\u0000n\u0000s\u0000t\u0000a\u0000l\u0000l\u0000\n\u0000\n\u0000\n\u0000", "qemu-system-x86_64": "*g�[ň\u0002�(u�N \u0000L\u0000i\u0000n\u0000u\u0000x\u0000 \u0000�v \u0000W\u0000i\u0000n\u0000d\u0000o\u0000w\u0000s\u0000 \u0000P[�|�~\u00020�S\u001a�ǏЏL� \u0000\u001c w\u0000s\u0000l\u0000.\u0000e\u0000x\u0000e\u0000 \u0000-\u0000-\u0000i\u0000n\u0000s\u0000t\u0000a\u0000l\u0000l\u0000\u001d  \u0000ۏL��[ň\u00020\n\u0000\n\u0000\n\u0000\tgsQ��~�Oo`\f������ \u0000h\u0000t\u0000t\u0000p\u0000s\u0000:\u0000/\u0000/\u0000a\u0000k\u0000a\u0000.\u0000m\u0000s\u0000/\u0000w\u0000s\u0000l\u0000i\u0000n\u0000s\u0000t\u0000a\u0000l\u0000l\u0000\n\u0000\n\u0000\n\u0000", "qemu-img": "*g�[ň\u0002�(u�N \u0000L\u0000i\u0000n\u0000u\u0000x\u0000 \u0000�v \u0000W\u0000i\u0000n\u0000d\u0000o\u0000w\u0000s\u0000 \u0000P[�|�~\u00020�S\u001a�ǏЏL� \u0000\u001c w\u0000s\u0000l\u0000.\u0000e\u0000x\u0000e\u0000 \u0000-\u0000-\u0000i\u0000n\u0000s\u0000t\u0000a\u0000l\u0000l\u0000\u001d  \u0000ۏL��[ň\u00020\n\u0000\n\u0000\n\u0000\tgsQ��~�Oo`\f������ \u0000h\u0000t\u0000t\u0000p\u0000s\u0000:\u0000/\u0000/\u0000a\u0000k\u0000a\u0000.\u0000m\u0000s\u0000/\u0000w\u0000s\u0000l\u0000i\u0000n\u0000s\u0000t\u0000a\u0000l\u0000l\u0000\n\u0000\n\u0000\n\u0000"}`｜images:10
- Docker：`present=False`
- 扫描根（有界深度）：`["D:\\OH-CoBid-Lite", "D:\\", "E:\\", "C:\\Users\\21828\\Downloads", "C:\\Users\\21828\\scoop", "C:\\ProgramData\\chocolatey", "C:\\Users\\21828\\AppData\\Local\\Microsoft\\WinGet\\Packages"]`
- 找到 image：**2** 个（其中名称相关 **0**）
- sysroot 候选：**0**｜兼容件：**0**

## 纪律

Phase 1D 产物未修改（`formal-run-result.status == FORMAL_RUN_NOT_STARTED` ⇒ True）；
Phase 1C bundle 未触碰；OH-CoBid-Lite 未写；**未消费 formal run quota**（仍为 0）。
`SYSROOT_FOUND ≠ BOOTABLE_IMAGE_FOUND` —— 若只找到 sysroot，**不得**推断为可启动 image。
**STOP。**
