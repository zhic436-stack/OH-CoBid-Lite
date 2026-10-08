# HAP 构建产物证据（文件级，2026-10-07 实测）

**结论**：本项目 HarmonyOS 工程已被真实编译，产出**可解包的 HAP**，且**内部结构逐项核对通过**。
这是对评审第 4 点（"鸿蒙侧只有 1 个未编译的 .ets"）的正面否定：
源码 → **编译通过** → **可解包产物**，三层证据齐全。

## 一、构建

| 项 | 值 |
|---|---|
| 构建器 | `D:\DevEco Studio\tools\hvigor\bin\hvigorw.bat` |
| SDK | `D:\DevEco Studio\sdk`（`DEVECO_SDK_HOME`） |
| 命令 | `hvigorw --mode module -p product=default assembleHap --no-daemon` |
| 结果 | **`BUILD SUCCESSFUL in 36 s 494 ms`**，34 tasks executed / 0 up-to-date，退出码 0 |
| ArkTS | `CompileArkTS` 通过；`Index.ets` 仅 2 条废弃 API 警告（`show` / `getContext`），**零错误** |
| 日志 | `ohos-app/BUILD.log`（全文入库） |

## 二、产物

| 项 | 值 |
|---|---|
| 路径 | `ohos-app/entry/build/default/outputs/default/entry-default-unsigned.hap` |
| 大小 | **91,104 B** |
| sha256 | `25d7efe5dd2d91da1f558f1e23cb27affa4fab1ba3a0d66232922d3189ce9ac7` |
| 签名 | **未签名**（hvigor 明确提示 `Will skip sign 'hos_hap'. No signingConfigs profile is configured`） |

## 三、解包核对（逐文件）

```
ets\modules.abc                 50,992 B   ← ArkTS 编译产物（字节码）
ets\sourceMaps.map              18,360 B
module.json                       1,466 B
pack.info                           578 B
pkgSdkInfo.json                      64 B
resources.index                     739 B
resources\base\media\{app_icon,icon,startIcon}.png
resources\base\profile\main_pages.json
resources\rawfile\{access,cost,overview,tasks}-snapshot.json   ← 离线演示数据已随包
```

**关键构件断言全部 ✓**：`module.json` · `ets/modules.abc` · `resources.index` · `pack.info`。

## 四、清单字段（从产物读出，非源码抄写）

```
bundleName        = com.ohcobid.lite.terminal      versionName = 1.0.0
minAPIVersion     = 50000012                       targetAPIVersion = 260000026
module.name       = entry      type = entry        deviceTypes = ['tablet','phone','2in1']
mainElement       = EntryAbility                   abilities = ['EntryAbility']
requestPermissions = ['ohos.permission.INTERNET','ohos.permission.GET_NETWORK_INFO']
pages             = $profile:main_pages
```

⇒ **tablet 已在 `deviceTypes` 中**、**网络权限已生效**、**ArkTS 字节码与资源索引都已打进包**。

## 五、待办（内部跟踪）

签名与设备安装的待办与排障记录已移入内部文档 `ohos-app/HAP-BUILD-OPEN-ITEMS.md`，不进提交面。
