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


## 实测结论（2026-10-07，SDK 已下载并解包）

- 下载：`ohos-sdk-windows_linux-public.tar.gz` **2,666,450,421 字节（2.48 GB）**，从华为云镜像取得（HTTP 200，无需登录）。
- tar 内顶层结构（实测）：`windows/` 与 `linux/` 各五件 ——
  `{ets,js,native,previewer,toolchains}-{windows,linux}-x64-5.0.0.71-Release.zip`。
- **`hvigor` / `ohpm` 不在 SDK 内**（正则探测 VERDICT: `hvigor=False, ohpm=False, hdc=False, toolchains=True`）⇒
  构建器仍属 **DevEco 命令行工具**（需登录）。
- **`hdc` 在 SDK 内**：解包 `windows/toolchains-…zip` 得到
  `D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe`（4,555 KB）⇒ **设备安装这一步本机就能做**，
  用 [`ohos-app/install-hap.ps1`](../ohos-app/install-hap.ps1)（自动 `list targets` → `install` → `aa start`）。
- 因此到设备的最短路径 = **DevEco 出签名 HAP** + **本机 hdc 安装**；缺的只剩"出签名 HAP"这半步（需你的华为账号）。

## 4. 口径（不得改写）

- 本终端只做交互与展示；协商与实验运行在主机侧。
- 不声称 native OpenHarmony 端到端执行已验证；不声称 Agent 在平板上执行。
- 访问记录（UA/来源 IP）只能证明该终端访问过控制台，不作为 Agent 在设备上运行的证据。

## 附：`hvigor` 公开源穷尽记录（2026-10-07 实测，HTTP 状态码为准）

| 源 | 结果 | 说明 |
|---|---|---|
| `registry.npmjs.org/@ohos%2Fhvigor` | **404** | 不在 npmjs |
| `registry.npmmirror.com/@ohos%2Fhvigor` | **404** | 不在 npmmirror |
| `repo.huaweicloud.com/repository/npm/@ohos/hvigor` | **404** | 华为云 npm 镜像**有** `@ohos/hypium`（200）但**没有** hvigor |
| `repo.harmonyos.com/npm/@ohos/hvigor` | **401** | 需认证 |
| `ohpm.openharmony.cn/ohpm/@ohos/hypium` | **401** | 需认证 |
| `developer.huawei.com/consumer/cn/deveco-studio/` | **403** | 需浏览器/登录 |
| OpenHarmony SDK（华为云镜像 tar） | **200**（2.48 GB 已下载解包） | 内含 `toolchains`（**hdc.exe 可取**）、`ets/js/native/previewer`；**不含 hvigor/ohpm** |

**结论**：`hvigor`（构建器）与 `ohpm` 属 **DevEco 命令行工具**，公开生态无法获取 ⇒
"本机不装 DevEco 就编不出 HAP"是**被证实的平台限制**，不是工程缺失。
可以本机完成的部分已全部完成：SDK、`hdc`（Ver 3.1.0b）、工程、契约测试、安装脚本、演示脚本。
