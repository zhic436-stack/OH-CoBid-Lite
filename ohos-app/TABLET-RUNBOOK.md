
## 无线调试（TCP）， 绕开 USB HDB 驱动

USB 通道在本机受阻（`HDB Interface` 状态 `Error`；驱动只随 DevEco 分发）。但 `hdc` 支持**无线调试**，
这条路不需要任何 Windows 驱动：

1. 鸿蒙：**设置 → 系统 → 开发者选项 → 无线调试**（开启；HarmonyOS 4/5 均有）；
2. 鸿蒙上会显示 **IP 地址与端口**（形如 `192.168.43.236:（待填具体值）xx`），把它记下；
3. 主机上执行（`hdc` 用已就位那份）：

```powershell
D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe tconn 192.168.43.236:（待填具体值）xx
D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe list targets
```

成功即列出鸿蒙（`DBY-W09`）。之后 `hdc install -r <hap>` 与 `hdc shell aa start` 均可走这条无线通道。

**注意**：无线调试只解决"主机能否看见设备"；**安装仍需华为签发的 HAP**（签名材料同样随 DevEco 分发）。
因此无线调试可与 DevEco 安装并行准备，但不能互相替代。

## 唯一剩余路径：用 DevEco 的 GUI 完成「驱动 + 签名 + 安装」

鸿蒙**没有无线调试功能**（用户实测确认），USB 通道又缺 HDB 基驱动。实测排查结果（2026-10-07 23:34）：

| 排查项 | 结果 |
|---|---|
| 系统驱动库 `pnputil /enum-drivers` | 只有扩展驱动 `hdbusext.inf`，**无基驱动** |
| DevEco 安装目录内 `.inf` / `.sys` / `.cat` | **一个都没有**（5.x 不再随包分发驱动） |
| 两个版本 `hdc` 的 help | **无**任何驱动安装命令 |
| `pnputil /restart-device <鸿蒙设备>` | 失败（需管理员） |

⇒ **HDB 基驱动由 DevEco 在「连接设备」时按需在线安装**。所以最后一段只能在 DevEco 图形界面里走完（4 步、约 2 分钟）：

1. DevEco 打开工程：`File → Open → D:\OH-CoBid-Lite\ohos-app`；
2. 勾选自动签名：`File → Project Structure → Signing Configs → ✔ Automatically generate signature`（用你的华为账号）→ OK；
3. 鸿蒙保持 USB 连接，点右上角 **▶ Run**（首次会提示安装 HDB 驱动，允许即可；DevEco 会同时完成签名与安装）；
4. 看到鸿蒙上出现 **OH-CoBid** 即成功。

之后交给我：`hdc list targets` 应列出 `DBY-W09`，我用 `logs/run-once-audit.jsonl` 与 `hdc` 输出取证，
并按 `docs/process/prep/DEVICE-DEMO-SCRIPT.md` 走 5 步演示；也可用 `ohos-app/demo-tablet.ps1` 起主机控制台。
