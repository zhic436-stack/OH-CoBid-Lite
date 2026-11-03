# ohos-app：HarmonyOS 交互终端（原生 ArkTS 工程）

## 这是什么

一个**原生 HarmonyOS 应用**（ArkUI + `@ohos.net.http`，**不使用 Web 组件**）：
它连到主机侧运行的只读控制台（`tools/dashboard_v2_server.py`），用原生 UI 显示
Transport、Agent 拓扑、Consensus/Lock 状态，并可一键拉取**服务端访问记录**（取证）。

口径（与仓库一致）：**协商与实验运行在主机侧**；本终端只做交互与展示，不承担 Agent 计算，
不声称 native OpenHarmony 端到端执行已验证。

## 工程结构

```
ohos-app/
├── build-profile.json5          ← 工程级构建配置（Stage 模型）
├── oh-package.json5             ← 工程级依赖
├── hvigorfile.ts
├── hvigor/hvigor-config.json5
├── AppScope/
│   ├── app.json5                ← bundleName / 版本 / 图标 / 名称
│   └── resources/base/media/app_icon.png
└── entry/
    ├── build-profile.json5
    ├── oh-package.json5
    ├── hvigorfile.ts
    └── src/main/
        ├── module.json5         ← 模块声明（tablet/phone/2in1 + INTERNET 权限）
        ├── ets/entryability/EntryAbility.ets
        ├── ets/pages/Index.ets  ← 原生交互页（HTTP 调 /api/overview 与 /api/access-log）
        └── resources/base/{element,media,profile}
```

## 三步装到鸿蒙

**第 1 步（主机侧）**：起控制台，必须监听所有网卡
```bash
cd OH-CoBid-Lite
python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001
```
记下主机局域网 IP（例如 `192.168.43.236`）。

**第 2 步（你的电脑，需华为账号）**：DevEco Studio 5.0+
1. `File > Open` → 选本目录 `ohos-app/`
2. `File > Project Structure > Signing Configs` → 勾 **Automatically generate signature**（此处必须登录华为开发者账号，**这一步我无法代做**）
3. 打开 `entry/src/main/ets/pages/Index.ets`，把 `DEFAULT_HOST` 改成你的主机 IP

**第 3 步**：连鸿蒙（USB，开启开发者模式 + USB 调试）→ 点运行；或命令行：
```bash
cd ohos-app
hvigorw assembleHap --mode module -p product=default
hdc install entry/build/default/outputs/default/entry-default-signed.hap
```

## 工具链：实测结论（2026-10-07）

- **OpenHarmony SDK 可公开下载（无需登录）**：
  `https://repo.huaweicloud.com/openharmony/os/5.0.0-Release/ohos-sdk-windows_linux-public.tar.gz`（HTTP 200，约 **2.48 GB**）
  备用版本目录：`https://repo.huaweicloud.com/openharmony/os/4.1-Release/`
- **DevEco Studio 官网对直连返回 403**（需浏览器/登录），ohpm 仓库返回 401（需认证）⇒
  `hvigorw` / `ohpm` / `hdc` 与**签名**仍走 DevEco + 华为账号那条路。
- 本机已开始下载上述 SDK 到 `D:\ohos-sdk\`；落地后会核对其中是否自带命令行构建链，能编就编、编不了如实写。

## 当前状态（如实写）

- 工程结构与编译必需文件**已齐备**（AppScope / module.json5 / oh-package.json5 / hvigorfile / hvigor-config / 图标）。
 - 本机**已就位**：SDK 已下载解包（2.48 GB）、`hdc.exe` 已取出；HAP 于 2026-10-21 装机成功。仍缺 DevEco / `hvigorw`，所以 HAP 走 `ohos-app/build-hap.ps1` 的手工链（详见 `docs/evidence/ADAPTATION-EVIDENCE.md`）。
  HAP 构建日志与产物哈希待你在装好 DevEco 后补（或允许我装命令行工具链后再补）。
- 签名与设备安装必须用你的华为开发者账号完成；这是平台限制，不是工程缺失。

## 不需要 App 的临时验证路径（仅用于排查网络）

鸿蒙浏览器打开 `http://<主机IP>:8001` 即可看到同一份控制台数据，但**这不是本工程的目标**，
本工程的目标是让它在鸿蒙设备上作为原生应用运行。见 [`../docs/guide/DEVICE-RUNBOOK.md`](../docs/guide/DEVICE-RUNBOOK.md)。

## 关于 hvigorw（包装脚本）

本工程**未提交** `hvigorw` / `hvigorw.bat` / `hvigor/hvigor-wrapper.js` ， 这三个是 DevEco 按本机 SDK 版本生成的包装脚本，版本相关，不适合跨机提交。
首次用 DevEco Studio 打开 `ohos-app/` 时，它会自动 Sync 并生成；若提示缺失，点一次 Sync 或从任一新建工程复制即可。
构建命令按 `hvigorw assembleHap ...` 执行（见上文）。

## 本目录的其它文档

| 文档 | 内容 |
|---|---|
| [`BUILD-TOOLCHAIN.md`](BUILD-TOOLCHAIN.md) | 到 HAP 的完整流程（工具链 + 签名） |
| [`MANUAL-BUILD-CHAIN.md`](MANUAL-BUILD-CHAIN.md) | 不依赖 DevEco 的手工编译链（实测接口记录） |
| [`MANUAL-BUILD-PATH-ROLLUP.md`](MANUAL-BUILD-PATH-ROLLUP.md) | 手工编译链最后一段的确切路径 |
| [`BUILD-RECORD-FIRST-SUCCESS.md`](BUILD-RECORD-FIRST-SUCCESS.md) | 首次真实构建记录 |
| [`HAP-BUILD-OPEN-ITEMS.md`](HAP-BUILD-OPEN-ITEMS.md) | HAP 构建的未完成项与排障记录 |
| [`TABLET-RUNBOOK.md`](TABLET-RUNBOOK.md) | 无线调试（TCP），绕开 USB HDB 驱动 |
| [`SIGNATURE.md`](SIGNATURE.md) | 签名材料说明（已移出公开仓库） |

