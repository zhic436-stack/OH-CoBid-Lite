# 端到端截图证据：真实点击 → 请求 → 界面更新（2026-10-26）

> **这三张图不是画出来的，也不是用 `uitest` 那种不可信的通道拍的。**
> 每一步都是：`Emulator.exe -uiLayout` 读控件 → `Emulator.exe -click <id>` 真实点击
> → `Emulator.exe -screenshot` 截图 → 再读一次控件树核对文本。
>
> 环境：Mate X7 模拟器（OpenHarmony 7.0.0.105 / API 26 / x86_64），
> App `com.ohcobid.lite.terminal`，主机服务 `python dashboard_v2_server.py`（`10.0.2.2:8001`）。

---

## ① 初始态：`未连接`

![初始态](screens/01-initial-unconnected.png)

控件树核对：`Text 未连接 [id:27]`

## ② 真实点击「刷新」之后：`已连接 · 469 字节`

![点击刷新后](screens/02-after-refresh-connected.png)

**操作**：`Emulator.exe -instance "Mate X7" -click 38`（38 = 「刷新」按钮的 widget id）
**输出**：`Click performed successfully`
**控件树核对**：`Text 未连接` → `Text 已连接 · 469 字节`
**同时**：`hilog | grep -c NETSTACK` = **2**（请求真的发出去了）

**这一张图就是 gemini 第 3 条要的答案**：点下去 → 发请求 → 解析 → 界面更新，整条链路通了。
`469` 这个数与 gemini 当时描述的「响应 469 字节」一致。

## ③ 再点「离线演示」：`方法对比` 与 `任务清单` 出现

![离线演示后](screens/03-after-offline-demo.png)

**操作**：`Emulator.exe -instance "Mate X7" -click 40`（40 = 「离线演示」）
**控件树核对**：点击前没有 `方法对比`；点击后出现
`Text 方法对比（随包快照 · phase2A 管线复现轮，非效果对照）：调用次数 / 平均 tokens [id:46]`
与 `Text 任务清单 [id:72]`。

**这一张才是 `bars()` 那个 `@Builder` 修复的设备证据** ——
`costRows` 从 `@State` 变化到 `bars()` 重新渲染，实测通过。

---

## 这组图顺带证伪了一件事

三张图里，`连接 / 刷新 / 发起协商 / 离线演示 / 访问留证 / 端侧分布式`
**六个按钮都是正常的百来像素大小**。

而 `uitest dumpLayout` 在第 58–60 轮把这个界面报成「连接按钮 2816×1352 / 2110×1535、
几乎覆盖整屏」。**那是 `uitest` 在这台机器上报错了**，不是布局缺陷。
（第 60 轮我据此加过 `width(96)`，第 62 轮已撤回那个判断。）

**真实控件树**（`Emulator.exe -uiLayout`）：

```
Button 连接      [id:22] [top: 601,  left: 1860, width: 300, height: 125]
Button 刷新      [id:38] [top: 1758, left: 376,  width: 188, height: 125]
Button 发起协商  [id:39] [top: 1758, left: 595,  width: 276, height: 125]
Button 离线演示  [id:40] [top: 1758, left: 902,  width: 276, height: 125]
Button 访问留证  [id:41] [top: 1758, left: 1209, width: 276, height: 125]
Button 端侧分布式 [id:42] [top: 1758, left: 1516, width: 319, height: 125]
```

## 复现步骤

```bat
:: 起模拟器
Emulator.exe -start "Mate X7"

:: 装包（装包走 hdc，这条通）
hdc -t 127.0.0.1:5555 install -r deliverables\OH-CoBid-Lite-terminal-unsigned.hap
hdc -t 127.0.0.1:5555 shell "aa start -a EntryAbility -b com.ohcobid.lite.terminal"

:: ① 初始态
Emulator.exe -instance "Mate X7" -uiLayout
Emulator.exe -instance "Mate X7" -screenshot -screenshotPath docs\evidence\screens

:: ② 点刷新（id 38），再读、再拍
Emulator.exe -instance "Mate X7" -click 38
Emulator.exe -instance "Mate X7" -uiLayout

:: ③ 点离线演示（id 40）
Emulator.exe -instance "Mate X7" -click 40
Emulator.exe -instance "Mate X7" -uiLayout
```

**注意**：`-screenshotPath` 要传**已存在的目录**，传文件路径会警告并改存到
`C:\Users\<user>\Pictures`。

## 边界

- **不是真机**：x86_64 模拟器，OpenHarmony 7.0.0.105 / API 26；
- **主机在同一个 QEMU 用户态网络里**（`10.0.2.2` 是宿主），所以**这一段网络路径没有任何失败**，
  不能代表真实局域网；
- **只验证了 `refresh()` / `loadOffline()` / `loadOfflineData()` 这三条**，
  「发起协商」「访问留证」「端侧分布式」三个按钮没点（前两个要主机侧配合，
  第三个跳转页有自己的边界说明）。
