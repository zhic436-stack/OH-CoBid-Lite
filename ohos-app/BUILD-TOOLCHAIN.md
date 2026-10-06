# 到 HAP 的完整链路（工具链 + 签名）

## 1. 已核实可达的下载源（2026-10-07 实测）

| 源 | 状态 | 用途 |
|---|---|---|
| `https://repo.huaweicloud.com/openharmony/os/5.0.0-Release/` | **200** ✅ | OpenHarmony SDK（编译目标） |
| `https://repo.huaweicloud.com/openharmony/os/` | **200** ✅ | 版本目录 |
| `https://developer.huawei.com/consumer/cn/deveco-studio/` | 403（需浏览器/登录）| DevEco Studio 与命令行工具（含 `hvigorw`/`ohpm`/`hdc`）|
| `https://ohpm.openharmony.cn/ohpm/...` | 401（需认证）| ohpm 包 |
| `https://registry.npmjs.org/@ohos/hvigor` | 404 | 不在 npm 上 |

### 镜像目录里实测存在的文件（部分）

- `L2-SDK-MAC-M1-PUBLIC.tar.gz`
- `code-v5.0.0-Release.tar.gz`
- `dayu200_standard_arm32.tar.gz`
- `dayu200_standard_arm32_20240929.tar.gz`
- `hispark_pegasus.tar.gz`
- `hispark_taurus_Linux.tar.gz`
- `hispark_taurus_LiteOS.tar.gz`
- `ohos-sdk-mac-public.tar.gz`
- `ohos-sdk-windows_linux-public.tar.gz`

## 2. 为什么本机现在编不出来

本机探测：`hvigorw` / `hdc` / `ohpm` **均不存在**，无 DevEco、无 SDK 目录。
`hvigorw` 属于 DevEco 命令行工具（登录后下载），**不在** OpenHarmony SDK 里；
HAP 安装还必须有**华为开发者账号**产生的签名。

## 3. 两步到位

**第 1 步（你执行，需账号）**：装 DevEco Studio 5.0+ → 打开 `ohos-app/` → `Project Structure > Signing Configs` 勾自动签名（登录）→ 连接平板点运行。

**第 2 步（或命令行走完剩余的）**：
```bash
cd ohos-app
powershell -File build-hap.ps1      # 无工具链会给精确指引；有则构建并落 BUILD.log
python verify-structure.py           # 结构化就绪校验（不编译也能自证工程完整）
hdc install entry/build/default/outputs/default/entry-default-signed.hap
```

## 4. 口径（不得改写）

- 本终端只做交互与展示；协商与实验运行在主机侧。
- 不声称 native OpenHarmony 端到端执行已验证；不声称 Agent 在平板上执行。
- 访问记录（UA/来源 IP）只能证明该终端访问过控制台，不作为 Agent 在设备上运行的证据。
