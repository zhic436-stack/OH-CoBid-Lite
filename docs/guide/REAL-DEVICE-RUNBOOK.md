# 真机验证 runbook（HarmonyOS NEXT 5.0 / 单台设备）

> **设备要求：**需要 HarmonyOS NEXT 5.0 设备（API 12+）。手上这台是 HarmonyOS 4.2 / API 11，
> 装不了 API 26 的包，所以本文的步骤保留给拿到 NEXT 设备时用。
>
> 可用设备是 **华为 MatePad 11 (2021)，型号 `DBY-W09`，系统 HarmonyOS 4.2**。
>
> | 检查项 | 结果 |
> |---|---|
> | Windows 认出设备 |  `VID_12D1&PID_107D`，ADB Interface 正常 |
> | **HDB Interface** |  **Problem Code 28（驱动未安装）** —— hdc 因此看不到设备 |
> | 系统版本 | **HarmonyOS 4.2 ⇒ API 11** |
> | 我们的构建目标 | **API 26**（OpenHarmony 7.0.0.105）|
> | **能不能装我们的 HAP** |  API 11 装不了 API 26 的包 |
> | **`abilityConnectionManager`** |  **需要 API 12+**，4.2 没有 |
>
> **⇒ 这台设备无法用于本项目的真机验证。下面的步骤保留，供拿到 NEXT 设备时使用。**
>
> **需要的是**：HarmonyOS NEXT 5.0 设备（麒麟 9000s 及之后，如 Mate 60 / Mate 70 /
> MatePad Pro 13.2）。**而且跨设备那一格仍然需要两台同账号设备。**

> **前提**：一台 HarmonyOS NEXT 5.0 设备（API 12+），可登录华为开发者账号。
> **目标**：把「全部实测在模拟器」这句话去掉，并验证端侧能力在真实鸿蒙上成立。
>
> ** 先说不能做的**：**一台设备验证不了跨设备连接**。
> 那份证据需要两台同账号设备，现在没有。**不要在答辩里把真机验证说成分布式已打通。**

---

## 一、三步（你来做）

### 第 1 步：连设备 + 开调试

1. 数据线（**数据线，不是充电线**）连电脑
2. 设备：设置 → 系统 → **开发者选项** → **USB 调试 = 开**
   （开发者选项要连点 7 次版本号才会出现）
3. 插上后设备弹「是否允许 USB 调试」→ **允许**

### 第 2 步：跑检查脚本

```powershell
pwsh -File tools\real_device_check.ps1
```

它会读出：型号 / API 版本 / **设备 UDID** / 系统版本，并判断
`abilityConnectionManager`（跨设备连接 API）能不能用。

**记下输出** —— 特别是 **UDID** 和 **API 版本**，后面签名要用。

### 第 3 步：DevEco 自动签名

1. DevEco Studio 打开 `D:\OH-CoBid-Lite\ohos-app`
2. 右上角**登录华为开发者账号**（个人开发者即可，不用企业）
3. `File → Project Structure → Signing Configs`
4. 勾选 **Automatically generate signature**
   → 它会自动申请证书、把你的设备 UDID 注册进 profile
5. 完成后进入下一节，构建并安装

**为什么必须走这一步**：现在这份 HAP 是用 OpenHarmony 的 `hap-sign-tool.jar`
+ `OpenHarmony.p12` 签的，**只能签 OpenHarmony 模拟器**。
HarmonyOS NEXT 真机只认**华为签发的证书 + 绑定 UDID 的 profile**。

---

## 二、签名配好之后的构建与安装

```powershell
# 1. 构建（signingConfigs 被 DevEco 填好后，这一步直接产出可装真机的 HAP）
cd D:\OH-CoBid-Lite\ohos-app
$env:DEVECO_SDK_HOME='D:\DevEco Studio\sdk'
& 'D:\DevEco Studio\tools\node\node.exe' 'D:\DevEco Studio\tools\hvigor\bin\hvigorw.js' `
    assembleHap --mode module -p product=default --no-daemon

# 2. 装
hdc install -r <产物.hap>

# 3. 起
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal

# 4. 点「在设备上跑一次完整协商」
hdc shell uitest uiInput click 636 1494

# 5. 取证
#    先建目录 —— `deliverables/evidence/` 不在仓库里（真机证据要靠这一步产出），
#    不建的话 `hdc file recv` 会直接失败。
New-Item -ItemType Directory -Force deliverables/evidence | Out-Null

hdc shell snapshot_display -f /data/local/tmp/real.jpeg
hdc file recv /data/local/tmp/real.jpeg deliverables/evidence/real-device-dp.jpeg
hdc shell "hilog -x | grep OCVDR" > deliverables/evidence/hlog-real-device.txt
```

---

## 三、这一台设备能把哪些格子从「模拟器」升级成「真机」

| 能力 | 现在 | 真机之后 |
| --- | --- | --- |
| 原生 App 编译 / 安装 / 前台 | 模拟器 | **真机** |
| **端侧 DP 自证**（设备自己算、自己判） | 模拟器 | **真机** |
| **端侧密码学**（`cryptoFramework` 验签） | 模拟器 | **真机** |
| **决策可追溯**（`hilog`） | 模拟器 | **真机** |
| **系统级 `deviceId`**（`distributedDeviceManager`） | **调用了但未验证** | **真机拿到**（`getLocalDeviceNetworkId()`） |
| **设备发现**（`startDiscovering`） | 模拟器恒为空 | **真机会真的去发现** —— 结果取决于你账号下有没有第二台设备 |
| **跨设备连接** | 否 | **仍然做不到**（需要两台） |

**⇒ 净收益：把 一行变成 ，把「模拟器」这个前缀去掉。**
**跨设备那一行补不上 —— 而它恰好是「分布式」的全部内容。**

---

## 四、一个可能有意外的点

`startDiscovering()` 在**真机**上会真的发起发现。
如果你的华为账号下**还有任何第二台 HarmonyOS 设备**（平板 / 另一台手机 / 鸿蒙 PC），
哪怕那台不在你手上，**它可能会出现在发现列表里**。

**⇒ 那会是这条链路价值最高的一条证据**（判据见 `docs/OPEN-ITEMS.md` 第二十二~二十四节的四种模式原始日志）：证明「发现」在真实鸿蒙上成立，
**QEMU 里失败确实是环境问题，不是代码问题** ——
这正是我们 `WHY-HARMONY.md` 的根因判断。

**如果真机上也发现不到**，那说明根因判断要修订。**两个结果都有价值。**

---

## 五、如果真机这条路走不通

按顺序退，每级都有已提交的产物：

1. **退到模拟器**：现有全部证据仍然成立，只是带「模拟器」前缀；
2. **退到截图 + hilog**：`docs/evidence/` 已有；
3. **退到命令**：评委自己跑 `python tools/presubmit.py`（54 项，零 API）。

**⇒ 真机是加分项，不是交付前提。** 但它可能是决定「能不能冲第一」的那一格。
