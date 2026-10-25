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
