# 命题底座（OpenHarmony 6.0.0.1）可行性评估与本机构建机方案

日期：2026-09-16　交接人：dsh

## 一、要回答的问题

赛题底座是 **OpenHarmony 6.0.0.1 Release**，且「需使用 OH 设备或 QEMU 环境」。
此前项目跑的是 **openEuler Embedded 22.03-LTS-SP4 + 同源 DSoftBus 兼容栈**——
"用了 QEMU" 和 "用了 OH 的 QEMU" 不是一回事，这是能否算合题的关键风险。

## 二、结论（含一手证据）

1. **OpenHarmony 官方确实支持标准系统跑在 QEMU 上。**
   `device_qemu/arm_virt/linux` 的标题就是「Qemu ARM Virt 标准系统教程」，构建命令：

       ./build.sh --product-name qemu-arm-linux-min --ccache --jobs 4
       ./build.sh --product-name qemu-arm-linux-headless --ccache --jobs 4

   产物在 `out/qemu-arm-linux/packages/phone/images/`（zImage-dtb / ramdisk.img / system.img /
   vendor.img / userdata.img），并附 `qemu_run.sh`（支持 `-i` **多实例**，每实例自动分配 MAC 与序列号，
   正是双节点软总线测试所需）。目标机 `qemu-system-arm` 的 virt 板，Cortex-A7 / 1 CPU / 1G 内存。

2. **该 QEMU 产品同时含我们需要的两个关键部件**（`vendor_ohemu/qemu_arm_linux_min/config.json` 实测）：

   | 部件 | 位置 | 对我们的意义 |
   |---|---|---|
   | `communication/dsoftbus` | 是 | 分布式软总线（发现 / 组网 / 会话） |
   | `security/device_auth` | 是 | 设备认证（hichain），L3 的「设备信任」段 |
   | `distributedhardware`、`systemabilitymgr/samgr` | 是 | 分布式硬件与 SA 框架 |

   即 L3 三段（设备信任 / 定向链路 / 发现）理论上**都能搬到命题底座上复现**。

3. **没有现成预编译镜像。** 6.0.0.1 Release 说明只提供「源码获取」（repo 拉源码）；
   官方每日构建站从本机访问返回 502（外部平台问题，不追）；社区路径一致是**从源码构建**。

4. **本机可以构建 —— 但必须先解决「没有 Linux 环境」这个前置**：
   * WSL 未安装，且本机**非管理员**（`wsl --install` 需要提权）→ 走不通；
   * Docker Desktop 需要 WSL2/Hyper-V 后端 → 同样走不通；
   * **但 QEMU 支持 `whpx`**（`-accel help` 列出 whpx，且 `-accel whpx -S` 实测可启动）→ 免管理员硬件加速。

## 三、本机构建机方案（已跑通）

用**官方 Ubuntu 云镜像 + cloud-init 种子盘**在 QEMU/WHPX 上搭一台无人值守的构建机：

| 项 | 值 |
|---|---|
| 基础镜像 | `jammy-server-cloudimg-amd64.img`（735388672 字节，官方站点，已核对尺寸） |
| 加速 | `-accel whpx`（**必须 `-cpu qemu64`**；`-cpu host` 会触发 `WHPX: Unexpected VP exit code 4` 且控制台零输出） |
| 机型 | `-M q35` |
| 根盘 | `root.qcow2`：基础镜像的**写时复制覆盖层**（基础镜像保持原样，随时可 `-Fresh` 重来），已扩到 60G |
| 构建卷 | `build.qcow2` 200G，挂 `/build`（已写 fstab 持久化） |
| 登录 | cloud-init 种子盘（卷标 **CIDATA**）+ 宿主 SSH 密钥；宿主经 `hostfwd tcp:2222-:22` 免密登录 |
| 资源 | 8 vCPU / 7.9G 内存（宿主 18 核 / 15.4G） |
| 位置 | 全部在 `D:\oh-vm`（不占 C 盘） |

脚本：`adapters/oh-build/make_seed.py`（生成种子 ISO）、`adapters/oh-build/start_vm.ps1`（建盘 + 启动/停止）。

实测：cloud-init 在 **19.15 秒**完成，`DataSource DataSourceNoCloud [seed=/dev/sr0]`；
SSH 免密登录通过；`df` 显示 `/ 58G`、`/build 196G` 可用。

### 三个已踩过的坑（都留在脚本注释里）

1. **PowerShell 5.1 的 `Set-Content -Encoding utf8` 会写 BOM**，而 BOM 会让 cloud-init 认不出
   首行 `#cloud-config` → 种子文件必须用「UTF-8 无 BOM + LF」写。
2. **ISO 只给 Joliet 不够**：Linux 默认按 ISO9660 名读到 `USERDATA.;1`，而 cloud-init 找的是
   `user-data` → 必须同时加 **Rock Ridge**（pycdlib 里参数名是 `rr_name`，不是 `rr_path`）。
3. **QEMU 会随启动它的进程结束被回收** → 在后台任务里必须让 QEMU **前台阻塞运行**（`start_vm.ps1 -Foreground`），
   否则「启动成功」只是假象（本机双节点 QEMU 也踩过同一个坑）。

## 四、下一步（按顺序）

1. 装构建依赖（进行中）→ `repo` 拉 OpenHarmony 6.0.0.1 源码到 `/build`。
2. `./build.sh --product-name qemu-arm-linux-headless`（先 headless，部件更全）；
   内存吃紧时用 `--jobs 4` 并给 `/build` 加 swap。
3. 拿产物跑**两个实例**，先验证 `softbus_server` / `device_auth` 是否真的起来，
   再决定是否把 L3 三段与桥通道迁到 OH 上重跑。
4. 迁移评估要点：我们现有的 OH 侧产物（`softbus_bridge`、`hichain_pair`、`softbus_probe`、`fixbind`）
   是针对 openEuler 的 sysroot 交叉编译的；OH 标准系统有自己的 SDK 与 `softbus_client.z.so`，
   需要按 OH 的 SDK 重新编译（源码同一血统，接口预期一致，但要实测）。

## 五、残留反对与边界

* 本方案只解决了「**能否**在命题底座上跑」，尚未证明「**跑得起来**」——镜像还没构建出来。
* 构建机内存 7.9G，低于 OH 官方建议的 16G，可能需要在 `--jobs` 与 swap 上做取舍。
* 即使 OH 镜像跑起来，**L3/L4 仍需在 OH 上重新验证**，现有 openEuler 结论不可直接平移。
* OH 侧是否需要 `LD_PRELOAD` 垫片修 `0.0.0.0` 发现问题，**未验证**（那是本镜像 openEuler 侧的缺陷）。

## 六、后续与结论（2026-09-16 晚补记，撰写本文档之后）

**第四节「下一步」已经执行过，并按结论中止。** 补记于此，避免读者把它当成一份仍在进行中的计划：

1. **构建机跑通了，源码构建没有继续。** 按第四节顺序执行到「拉源码 + `build.sh`」时，
   构建卷 `build.qcow2` 涨到 **187.9 GB**，把 D 盘可用从 284 GB 打到 94.5 GB —— 属事故，
   随即中止，并立规矩「凡可能吃掉几十 GB 磁盘的动作先问再动」。
2. **决策：不再在命题底座上重建。** 剩余工期与资源（1 人、非管理员、单机）不支持
   「从源码构建 OH 标准系统镜像 → 在 OH 上重跑 L3/L4」这条路。项目口径维持在
   **openEuler Embedded 22.03-LTS-SP4 + 同源 DSoftBus 兼容栈 + QEMU**，并在所有对外材料中
   **明示这不是 OpenHarmony 真机**（见 `docs/openharmony关联证据.md` 的「五条禁止表述」
   与 `docs/README.md` 的口径边界段）。
3. **本文档仍然有用的部分**：它记录了「命题底座合题性」这个风险是被**认真评估过**的，
   以及官方确实提供 `qemu-arm-linux-min` / `qemu-arm-linux-headless` 标准系统 QEMU 目标
   （含 `communication/dsoftbus` 与 `security/device_auth`）。答辩被问「为什么不用 OH 的 QEMU」时，
   用第二节的一手证据回答「能用，但我们选择不在剩余工期里重建」，而不是回答「不知道有」。
4. **构建机本身是有效工具**（`adapters/oh-build/`，已入库）：只要将来需要一台 Linux 环境，
   它随时可用；本次中止的是**它的用途**，不是它的正确性。
