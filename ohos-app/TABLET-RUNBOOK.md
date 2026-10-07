
## 无线调试（TCP）—— 绕开 USB HDB 驱动

USB 通道在本机受阻（`HDB Interface` 状态 `Error`；驱动只随 DevEco 分发）。但 `hdc` 支持**无线调试**，
这条路不需要任何 Windows 驱动：

1. 平板：**设置 → 系统 → 开发者选项 → 无线调试**（开启；HarmonyOS 4/5 均有）；
2. 平板上会显示 **IP 地址与端口**（形如 `192.168.43.236:xxxxx`）——把它记下；
3. 主机上执行（`hdc` 用已就位那份）：

```powershell
D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe tconn 192.168.43.236:xxxxx
D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe list targets
```

成功即列出平板（`DBY-W09`）。之后 `hdc install -r <hap>` 与 `hdc shell aa start` 均可走这条无线通道。

**注意**：无线调试只解决"主机能否看见设备"；**安装仍需华为签发的 HAP**（签名材料同样随 DevEco 分发）。
因此无线调试可与 DevEco 安装并行准备，但不能互相替代。
