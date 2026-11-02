# 新构建的实机证据（2026-10-25 16:52-16:54）

> **这份记录对应的是 2026-10-25 凌晨的 141.7 KB 构建，已被后续构建取代。**
> **（历史记录）** 那次检查时交付包是 **217.9 KB**，sha256 `932ba8685a44c6a11155863f66d9501217c4aa0a65ce24996a535ed13424985f`，见 `docs/DELIVERABLE-HAP-SYNCED.md`。
> 本文保留作那一次构建的记录。

> 这一页记的是**新 HAP**（141.7 KB，含框架网关）装上设备后的真实输出。

## 一、构建

```
> hvigor BUILD SUCCESSFUL in 5 s 753 ms
COMPILE RESULT: 0 errors
```

HAP: `entry-default-unsigned.hap` **141.7 KB**（旧包 89.3 KB）
sha256: `73da70669aff8401d2c96ab1169457a3641deab9c874521c4b6d6009c00eddda`

## 二、安装与启动

```
[Info]App uninstall path: msg:uninstall bundle successfully.
[Info]App install path:...msg:install bundle successfully.
AppMod finish
start ability successfully.
```

## 三、前台确认

```
Mission ID #42  mission name #[#com.ohcobid.lite.terminal:entry:EntryAbility]
state #FOREGROUND  start time [61019142]
app state #FOREGROUND
```

**无崩溃**（hilog 里没有我们包名的 crash / ForceExit）。

## 四、新页面真的打开了

点击 Index 页的「端侧分布式」按钮（`origBounds [1704,1316][1909,1396]`），
导航到 `DistributedDemo`，`uitest dumpLayout` 读到的页面文字：

```
端侧分布式协商（实验页）
未连接
启接收端
发一帧
停止
已发 0
已收 0
```

**这个页面此前从未注册进 `main_pages.json`、从未被编译、从未被打开过。**
本轮补齐后，它真的渲染在设备上了。

## 五、还没验证的（如实写）

| 想验什么 | 现状 |
| --- | --- |
| 点「启接收端」起 `BridgeServer` | **点了但坐标算错没命中**（我的正则匹配到了 `hierarchy` 字段而非 `origBounds`） |
| 网关 TCP 服务端在 9527 监听 | **未验证** |
| DSoftBus 会话建立 | **未验证** —— 需要第二台设备 |
| 「发一帧」真发出去 | **未验证** |

原始布局 dump：`uitest-distributed-demo-20261025.json`

## 六、复算

```powershell
$hdc='D:\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe'
& $hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
Start-Sleep 3
& $hdc shell "uitest dumpLayout -p /data/local/tmp/l.json"
& $hdc file recv /data/local/tmp/l.json .
# 在 json 里找 "text":"端侧分布式" 附近、**紧邻的 origBounds**（注意别匹配 hierarchy 字段）
```
