# ⚠️ 归档说明

**这个目录是 10 月 8 日的 rc2 归档提交，不是当前交付物。**
里面的 HAP 是 89.3 KB 的旧包。

**当前交付包**：[`../OH-CoBid-Lite-terminal-unsigned.hap`](../OH-CoBid-Lite-terminal-unsigned.hap)（217.9 KB，sha256 `932ba8685a44c6a11155863f66d9501217c4aa0a65ce24996a535ed13424985f`），说明见 [`../HAP-INSTALL.md`](../HAP-INSTALL.md)。

> 这是 rc2 归档，保留下来是为了可追溯，不要拿它当当前状态。

---

# 鸿蒙设备运行证据（鸿蒙设备）

**设备身份**：HarmonyOS 7.0.0 设备 · **HarmonyOS 7.0.0(26.0.0)** x86_64 · 经 `hdc` 连接（`127.0.0.1:5555`）。
> 本项目**不主张** Agent 运行在设备上；设备只做交互与展示（界面上亦如此标注）。

## 1. 编译（真编，非预置产物）

- 命令：`hvigorw assembleHap --mode module -p product=default`
- 结果：`BUILD SUCCESSFUL`（全量 36 s 29 ms，33 任务；增量 1 s 306 ms）
- 产物：`entry-default-unsigned.hap` · **89.3 KB** · sha256[:16]=`7095d28b2c6ff685`

## 2. 安装与运行

- `hdc list targets` → `127.0.0.1:5555`
- `hdc install -r entry-default-unsigned.hap` → `msg:install bundle successfully.`
- `aa start -a EntryAbility -b com.ohcobid.lite.terminal` → `start ability successfully.`
- `aa dump -l`：
`
Mission ID #55  mission name #[#com.ohcobid.lite.terminal:entry:EntryAbility]  lockedState #0  mission affinity #[]
app name [com.ohcobid.lite.terminal]
bundle name [com.ohcobid.lite.terminal]
state #FOREGROUND  start time [1317741]
app state #FOREGROUND
`
- `ps -ef`：
`
20020059      20162    148 0 22:59:58 ?     00:00:00 com.ohcobid.lite.terminal
shell         21908    986 0 23:02:07 ?     00:00:00 sh -c ps -ef | grep -i ohcobid
`

## 3. 界面证据（截图）

- `evidence/harmonyos-app-home.png` ， App 图标出现在鸿蒙桌面
- `evidence/harmonyos-offline-demo.png` ， **离线演示**：头条数字（24/24 · 900 · 1 对 6 · 170.0 对 1413.4）+ **真实对比条**（G0_single 1.00 次 / G1_independent 3.00 次 / G2_debate 6.00 次 / G3_ohcobid_full 1.00 次 / G3_no_calibration 1.00 次 / G3_no_cross_check 1.00 次）+ 任务清单；并标注「随包快照 · phase2A 管线复现轮，非效果对照」

## 4. 服务端（取证，硬证据口径）

控制台以 `--allow-run` 启动（`0.0.0.0:8001`），其 stdout 记录到由**设备**发起的请求：

`
[access] 127.0.0.1 /api/overview      未知终端
[access] 127.0.0.1 /api/access-log    未知终端
[access] 127.0.0.1 /api/overview      未知终端
[access] 127.0.0.1 /api/overview      未知终端
`

> 说明：设备经 QEMU NAT（设备 `eth0=10.0.2.15`，主机别名 `10.0.2.2`）访问主机，故服务端看到来源为 `127.0.0.1`。
> 按项目取证原则，**必须**以服务端记录（路径 + 来源 + UA）为准，界面自述不作为"设备接入"的依据。

## 5. 已知限制（如实记录）

1. **鸿蒙设备输入注入不可靠**：`uitest uiInput click` 与 Windows 侧鼠标点击均未能稳定触发 ArkUI 按钮回调（App 代码 `onClick` 绑定经核对无误）；因此本节界面证据以**启动态截图**与**服务端访问记录**为准。
2. **设备坐标随布局漂移**：`uitest dumpLayout` 给出的按钮 device 坐标会随页面内容变化（y 在 1164 与 1356 之间跳动），任何自动化点击都必须在**同一时刻**重新 dump。
