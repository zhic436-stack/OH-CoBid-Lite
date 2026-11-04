# HAP 构建：卡点在哪、哪些路已排除

这份文档记录「构建并安装一个已签名 HAP」还差什么，以及**已经试过并排除的路径** ——
目的是让后来者不必重走。

## 一、当前状态

**能做到**：从源码构建出 unsigned HAP，内容可验证。
**还差的**：一个能用的 `default.p7b` profile（需要在 DevEco 内用华为账号自动签名生成）。

签名本身的三步（生成密钥、签 profile、签应用）都已跑通，
见 [`../docs/device/HAP-SIGNING.md`](../docs/device/HAP-SIGNING.md)。

## 二、为什么卡在签名这一步

HarmonyOS NEXT 真机只认**华为签发的证书 + 绑定设备 UDID 的 profile**。
OpenHarmony 的 `hap-sign-tool.jar` + `OpenHarmony.p12` 只能签 OpenHarmony 模拟器，
签出来的包在 NEXT 真机上装不上。

这一步绕不过去，也不是工程缺失 —— 是平台要求。

## 三、已排除的路径（都实测过）

### 3.1 USB 驱动这条路

想用 `hdc` 直连设备，先得让 Windows 认出 HDB 接口。试过：

| 尝试 | 结果 |
| --- | --- |
| 系统驱动库里找基驱动 | 只有扩展驱动 `hdbusext.inf`，**没有基驱动** |
| DevEco 安装目录找 `.inf/.sys/.cat` | **一个都没有** |
| 两版 `hdc` 自带驱动安装命令 | 均无此命令 |
| `pnputil /restart-device` | 非管理员失败 |

**结论**：这条路在无管理员权限的机器上走不通。改用无线调试（TCP），
见 [`TABLET-RUNBOOK.md`](TABLET-RUNBOOK.md)。

### 3.2 绕开 DevEco 找命令行工具链

想不装 DevEco、直接用命令行构建。逐个源站试下来：

| 源站 | 结果 |
| --- | --- |
| 华为云 harmonyos 镜像 | 404 |
| npmjs / npmmirror / 华为云 npm | 404 |
| `repo.harmonyos.com` | 401（需认证） |
| `ohpm` 仓库 | 401（需认证） |
| `developer.huawei.com` | 403（需浏览器登录） |
| OpenHarmony `developtools_hdc` | 无 Windows 驱动目录 |

**结论**：`hvigorw` / `ohpm` / `hdc` 与签名仍须走 DevEco + 华为账号那条路。

### 3.3 一个反例：OpenHarmony SDK 是可以公开下载的

`https://repo.huaweicloud.com/openharmony/os/5.0.0-Release/ohos-sdk-windows_linux-public.tar.gz`
（备用版本目录 `https://repo.huaweicloud.com/openharmony/os/4.1-Release/`）

**SDK 能下，编译器能跑** —— 缺的只是签名链上的凭据。

## 四、下一步

1. DevEco Studio 打开 `ohos-app/`
2. `File → Project Structure → Signing Configs` → 勾 **Automatically generate signature**
3. 之后同一条 `assembleHap` 命令就会产出已签名 HAP

完整步骤见 [`README.md`](README.md) 的「三步装到鸿蒙」与
[`BUILD-TOOLCHAIN.md`](BUILD-TOOLCHAIN.md)。
