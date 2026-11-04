# 模拟器实测记录（2026-10-24 23:11~23:15）

> 这份记录里每个数字都是从运行中的模拟器上现场取的，不是文档转述。

## 一、设备与系统（hdc shell param get 原样输出）

| 参数 | 值 |
| --- | --- |
| `const.ohos.fullname` | **OpenHarmony-7.0.0.105** |
| `const.ohos.apiversion` | **26** |
| `const.product.software.version` | emulator 7.0.0.107(SP8DEVC00E16R1P1) |
> `7.0.0.107` 是**模拟器产品软件版本**（`const.product.software.version`），与 **OpenHarmony OS 版本 `7.0.0.105`**（`const.ohos.fullname`）是两个不同字段。同一台设备上两个值就是这样。详见 `docs/evidence/ADAPTATION-EVIDENCE.md` 的版本澄清段。
| `const.product.brand` | HUAWEI |
| `const.product.cpu.abilist` | **x86_64** |
| `const.ohos.version.security_patch` | 2026/07/01 |
| `uname -a` | Linux localhost 5.10.210 #1 SMP Sat Sep 12 12:29:57 CST 2026 x86_64 Toybox |

**关键更正**：此前我们在 `ADAPTATION-EVIDENCE.md` 里写「HarmonyOS 模拟器」。
实测 `const.ohos.fullname` 自报 **OpenHarmony-7.0.0.105**——这个镜像的系统标识是 OpenHarmony，不是 HarmonyOS 商用版。

## 二、启动方式（可复现）

```bash
# 实例名必须是 MatePad Pro 13（Mate 90 Pro 实例起不来，见第五节）
Emulator.exe -start "MatePad Pro 13"
# 约 50 秒后
hdc list targets     # -> 127.0.0.1:5555
```

## 三、安装与运行

```
hdc install -r ohos-app/entry/build/default/outputs/default/entry-default-unsigned.hap
-> msg:install bundle successfully.  AppMod finish

hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
-> start ability successfully.

hdc shell aa dump -a
-> Mission ID #36  mission name #[#com.ohcobid.lite.terminal:entry:EntryAbility]
-> app name [com.ohcobid.lite.terminal]
-> main name [EntryAbility]
-> state #FOREGROUND  start time [92128]
```

HAP：**217.9 KB**（223,120 字节）**（当时那次构建的包；当前包见 `deliverables/HAP-INSTALL.md`）**，sha256 `932ba8685a44c6a11155863f66d9501217c4aa0a65ce24996a535ed13424985f`
> 本节记录的是 **2026-10-24 23:11** 那次运行，当时包是 89.3 KB。
> **交付包已更新到 2026-10-25 构建的 217.9 KB 版**（含 VDR 状态机 / MT19937 / 跨设备协商 / F5），
> 见 `docs/device/DELIVERABLE-HAP-SYNCED.md`。HAP 的当前 sha256 以它为准。
包信息（`bm dump -n`）：`cpuAbi=x86_64`、`compileSdkVersion=26.0.0.105`、`compileSdkType=HarmonyOS`、`appProvisionType=debug`

## 四、App 与主机通信（端到端）

**App 真的向主机发了 HTTP 请求，服务端有记录：**

```json
{"path": "/api/overview", "remote": "127.0.0.1",
 "user_agent": "libcurl-agent/1.0", "client_kind": "未知终端"}
```

`libcurl-agent/1.0` 是 `@ohos.net.http` 的 UA——**不是 PowerShell、不是浏览器**。
（`remote` 显示 `127.0.0.1` 是因为模拟器走 NAT，主机看到的是本机地址，所以 **UA 才是判据**。）

点击「连接」「刷新」各触发一次请求，日志里累计 **3 条** `libcurl /api/overview`。

## 五、已知缺陷（如实登记）

### 5.1 App 的「状态」标签不刷新

请求**成功到达**主机（服务端有记录），但界面「状态」仍显示 **未连接**。
`Index.ets:61-88` 的 `refresh()` 里，成功分支应设 `status = '已连接 · N 字节'`，
实测无论点「连接」还是「刷新」，标签都不变。

**影响**：通信链路是通的，但界面上看不出。这是 UI 状态更新的缺陷，不是网络问题。
**未修**：修它需要重新构建 HAP，而本机没有 DevEco / hvigor（HAP 走手工链），风险高于收益。

### 5.2 `Mate 90 Pro` 实例起不来

`Emulator.exe -list` 列出 4 个实例，`Mate 90 Pro` 启动后进程在 105 秒左右退出、从未出现在 `hdc`。
`MatePad Pro 13` 正常（约 50 秒连上）。**这不是环境问题，是该实例的配置问题。**

### 5.3 `aa start -a entry` 会失败

必须用 `-a EntryAbility`。`entry` 是 module 名不是 ability 名，报错为
`Error Code:10104001 The specified ability does not exist`。

## 六、与比赛目标版本的差距

| 项 | 比赛要求 | 我们实测 | 结论 |
| --- | --- | --- | --- |
| 系统 | OpenHarmony 6.0.0.1 Release | **OpenHarmony 7.0.0.105** | **版本不同** |
| API | 目标版本 API | **26** | 未在 6.0.0.1 对应 API 上验证 |
| 架构 | arm64 真机 | **x86_64 模拟器** | 未验证 |
| 设备 | 真机 | 模拟器镜像 | 未验证 |

⇒ **不能主张「已在 OpenHarmony 6.0.0.1 Release 上完成适配」**。
**能主张**：同一份 ArkTS 源码在 **OpenHarmony 7.0.0.105 / API 26（x86_64 模拟器）** 上真编、真装、前台运行，
且 App 与主机 HTTP 通信已打通。

## 七、原始文件

| 文件 | 内容 |
| --- | --- |
| `docs/evidence/emulator-verify-20261024-231117.txt` | 系统参数全集 |
| `docs/evidence/emulator-run-20261024-231148.txt` | 安装 / 启动 / aa dump |
| `docs/evidence/emulator-screen-20261024-231148.jpeg` | App 界面实截（初始） |
| `docs/evidence/emulator-connect2-231537.jpeg` | 点击「连接」后的界面 |
| `docs/evidence/emulator-refresh-231452.jpeg` | 点击「刷新」后的界面 |

---

## 补记（2026-10-25 13:00）：App 真的发请求了，只是 UI 不刷新

**新增证据**：[`evidence/emulator-live-20261025-1300.txt`](../evidence/emulator-live-20261025-1300.txt) · 截图 [`emulator-live-1.jpeg`](../evidence/emulator-live-1.jpeg) / `emulator-live-2/3.jpeg`

### 关键日志

```
10-25 13:00:31.769  NETSTACK: [http_exec.cpp:882]
  taskid=-2147483644, size:475, dns:0.053, connect:1.384, tls:0.000
```

**`size:475`** —— 而 `/api/overview` 的响应是 **469 字节**。
⇒ **App 不仅发出了请求，还收到了响应。**

### 但界面还是「未连接」

`uitest dumpLayout` 确认「连接」按钮真实存在且 `enabled: true`（`origBounds [2727,388][2848,468]`），
点击返回 `No Error`，请求也发出去了 —— **但 `状态` 面板仍显示「未连接」，四个数据面板全是 `—`**。

⇒ **这是 UI 状态更新的 bug**（ArkUI 侧状态没有跟着响应刷新），**不是网络失败**。

### 当时为什么修不了（**已过期，2026-10-29 更正**）

> **这一节描述的是当时的状态，现在已经不成立。**
>
> 当时：需要 DevEco Studio / hvigor 重编 ArkTS 才能改 UI 逻辑，本机 hvigor 不可用，
> 所以登记为已知缺陷，不做假装修好。
>
> **后来本机有 hvigor 了，bug 也修了。** 判据是**包内实证**：
> 交付的 HAP 里 `ets/modules.abc` **含 `CardParams`** ——
> 也就是按对象传参那一版（`@Builder card(params: CardParams)`）已经编进去了。
>
> **⇒ 这一节保留原文，是因为它记录了「当时判断为什么修不了」；
> 但读者不要把它当成现状。现状见 `deliverables/HAP-INSTALL.md`。**
