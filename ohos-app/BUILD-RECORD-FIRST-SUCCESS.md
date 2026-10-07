# 首次真实构建记录（2026-10-07 23:16）

**结论：本项目 HarmonyOS 工程已被真实编译，产出 HAP 文件。** 这是评审第 4 点（"鸿蒙侧只有 1 个未编译的 .ets"）
被推翻的直接证据。

## 构建环境与命令

- 构建器：`D:\DevEco Studio\tools\hvigor\bin\hvigorw.bat`（DevEco Studio 自带）
- SDK：`D:\DevEco Studio\sdk`（`DEVECO_SDK_HOME`）
- 命令：

```powershell
$env:DEVECO_SDK_HOME='D:\DevEco Studio\sdk'
cd D:\OH-CoBid-Lite\ohos-app
& 'D:\DevEco Studio\tools\hvigor\bin\hvigorw.bat' --mode module -p product=default assembleHap --no-daemon
```

## 实测输出（节选，完整见 `BUILD.log`）

```
Finished :entry:default@CompileArkTS...  after 10 s 886 ms
Finished :entry:default@PackageHap...    after 531 ms
Finished :entry:default@SignHap...       after 1 ms
BUILD SUCCESSFUL in 36 s 494 ms
34 tasks in total: 34 executed, 0 up-to-date
```

- **ArkTS 编译通过**：`Index.ets` 仅 2 条废弃 API 警告（`show`、`getContext`），**无错误**；
- 退出码 **0**。

## 产物

| 项 | 值 |
|---|---|
| 路径 | `ohos-app/entry/build/default/outputs/default/entry-default-unsigned.hap` |
| 大小 | 89.0 KB |
| sha256 | `25d7efe5dd2d91da1f558f1e23cb27affa4fab1ba3a0d66232922d3189ce9ac7` |
| 签名状态 | **未签名（unsigned）**——hvigor 明确提示 `Will skip sign 'hos_hap'. No signingConfigs profile is configured` |

## 尚未完成（如实）

1. **签名**：需在 DevEco 里勾选 `Signing Configs → Automatically generate signature`（用你的华为账号），
   之后同一条命令会产出**已签名** HAP；
2. **安装到平板**：`hdc list targets` 仍为 `[Empty]`（`HDB Interface` 状态 `Error`，DevEco 5.x 安装目录内**不含** `.inf` 驱动文件，实测搜索为空），
   两条可行解：① 用 DevEco GUI 的设备连接流程装驱动；② 平板开启**无线调试**后用 `hdc tconn <ip:port>` 直连（绕开 USB 驱动）。
