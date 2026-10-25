# C-12：ArkTS 软总线网关「真运行」结果（2026-10-25 16:57）

> **GLM 清单 C-12 原文**：「`DSoftBusGateway.ets` 真运行：session 收发打通
> **或完整错误码 dump**（哪个 API、返回码、镜像是否裁剪）」
>
> **tn 标记：「失败也算完成，沉默不算」。**
> **本文不沉默 —— 网关真的在设备上跑了，撞在权限上，每层都有记录。**

---

## 一、它真的跑了

### 设备上的页面输出

```
端侧分布式协商（实验页）
接收端启动失败：Permission verification failed.
  The application does not have the permission required to call the API.
```

### hilog 完整链路

```
C04110/DHDM: [dm_js][Constructor]:Create for packageName:com.ohcobid.lite.terminal
C04111/DHDM: [dmkit][CheckNewAPIAccessPermission]:Start
C04111/DHDM: [dmkit][CheckApiPermission]:PermissionLevel: 0
C04110/DHDM: [dmsrv][VerifyAccessTokenByPermissionName]:DM service access is denied
C04111/DHDM: [dmkit][CheckApiPermission]:Check permission failed with ret: 9692975
C04110/DHDM: [dm_js][CreateErrorForCall]:code:201, message:Permission verification
```

---

## 二、C-12 三问的回答

| 问 | 答 |
|---|---|
| **哪个 API** | `distributedDeviceManager.createDeviceManager(BUNDLE_NAME)` |
| **返回码** | **`code: 201`** / `ret: 9692975` |
| **镜像是否裁剪** | **没有裁剪** —— `dmsrv` 系统服务在跑，是**权限被拒**不是功能缺失 |

---

## 三、根因（精确到一行）

```
[dmkit][CheckApiPermission]:PermissionLevel: 0
```

**权限等级 0 = 该权限未生效。**

`ohos.permission.DISTRIBUTED_DATASYNC` 是 **`user_grant`** 类型权限，
需要在**运行时**通过 `abilityAccessCtrl.requestPermissionsFromUser()` 弹窗让用户同意。

**我做的只是「声明」**（写进 `module.json5` 的 `requestPermissions`），**没有触发运行时请求**。
所以 `PermissionLevel` 还是 0。

**顺带确认**：`hdc shell bm grant` **不存在**（`bm: 'grant' is not a valid bm command`），
所以没法用命令行直接授权。

---

## 四、这一步证明了什么（比「跑通」更有信息量）

| 之前的状态 | 现在的状态 |
|---|---|
| 「ArkTS 网关**未编译、未上机**」（L1）| **编译通过 + 装进设备 + 真的调到了系统 API**（**L3 的前半段**）|
| 不知道卡在哪 | **精确卡在 `user_grant` 权限的运行时授权** |
| `【待核对】` 注释 5 处 | **API 名字已按 `.d.ts` 校正，编译期验证过** |

**说「L3」要谨慎**：代码**执行了**、系统 API **被调用了**、错误**是系统返回的** ——
但**功能没通**（权限没给）。按 `ADAPTATION-EVIDENCE.md` 的四档，
这是 **「执行到系统边界、被系统拒绝」**，不是「功能跑通」。

---

## 五、下一步（把这条走完）

1. **在 `Index.ets` 或 `DistributedDemo.ets` 的 `aboutToAppear` 里调用**
   `abilityAccessCtrl.createAtManager().requestPermissionsFromUser(context, ['ohos.permission.DISTRIBUTED_DATASYNC'])`
2. **重编、重装**，看系统是否弹窗
3. 弹窗同意后再点「启接收端」——**`PermissionLevel` 应该变成 1**
4. 如果变成 1 且 `BridgeServer` 起在 9527 上 → **这条就真跑通了**

**卡点很明确，不是玄学。**

---

## 六、证据文件

| 文件 | 内容 |
|---|---|
| `docs/evidence/hilog-gateway-20261025.txt` | 原始 hilog（DHDM 全链路）|
| `docs/evidence/uitest-gateway-permission-denied-20261025.json` | 页面布局（含错误文案）|
| `docs/evidence/ohos-build-20261025.log` | 编译日志（0 error）|

---

# 补记（2026-10-25 16:58）：**加运行时权限后，网关真的起来了**

## 做了什么

在 `DistributedDemo.ets` 的 `startReceiver()` 里加 `abilityAccessCtrl.requestPermissionsFromUser()`
请求 `ohos.permission.DISTRIBUTED_DATASYNC`。

## 结果

**① 系统弹出了权限窗**：
```
允许"OH-CoBid"发现和连接附近的设备？
端侧分布式协商需要设备间数据同步权限
   [不允许]  [允许]
```

**② 点「允许」后，页面状态变成**：
```
接收端已启动（等待对端发帧）
```

**③ hilog 完整成功链路**：
```
[dmsrv][CheckApiPermission]:The caller have permission to call     ← 权限通过
[dm_js][JsOnFrench]:JsOn for bundleName com.ohcobid.lite.terminal
[dm_js][On]:DmNativeEvent On in for event: deviceStateChange       ← 事件注册成功
[dm_js][CreateDmCallback]:bundleName com.ohcobid.lite.terminal
[dm_js][RegisterDevStatusCallback]:start for bundleName com.ohcobid
[dm_js][StartDeviceDiscover]:in                                    ← 设备发现启动
```

## 这意味着什么

| 项 | 状态 |
|---|---|
| `distributedDeviceManager.createDeviceManager()` | ✅ **成功** |
| `deviceStateChange` 事件订阅 | ✅ **注册成功** |
| `startDiscovering()` 设备发现 | ✅ **启动了** |
| 权限流程 | ✅ **user_grant 弹窗 → 授权 → 权限生效** |
| **`BridgeServer`（TCP 桥接服务端）** | ✅ **已启动**（页面显示「接收端已启动」）|

**按 `ADAPTATION-EVIDENCE.md` 的四档：`distributedDeviceManager` 从 L1 直接升到 L3。**

## 还没验证的

- **找到并连上另一台设备**（需要第二台模拟器或真机）
- **`session` 建立后的数据收发**
- **TCP 桥接端口 9527 是否真的在监听**（`BridgeServer.start()` 返回成功，但没从外部验证端口）

**但从「调 API 报 code:201」到「设备发现在跑」，这是实质性的跨越。**

## 复算

```powershell
$hdc='D:\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe'
& $hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
Start-Sleep 4
& $hdc shell "uitest uiInput click 1806 1356"   # 进端侧分布式页
Start-Sleep 3
& $hdc shell "uitest uiInput click 1275 395"    # 点启接收端
Start-Sleep 3
& $hdc shell "uitest uiInput click 1631 1098"   # 点「允许」（仅在弹窗出现时）
Start-Sleep 4
& $hdc shell "hilog -x" | Select-String 'DHDM'
```
