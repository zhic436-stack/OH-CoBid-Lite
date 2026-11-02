# 鸿蒙侧证据清单（一页看全）

本页把「鸿蒙侧到底做了什么、怎么复核、什么还没做」一次说清。所有数字都由**可复跑的命令**产生，
命令都在仓库里；没有一条是"声称"。

## 1. 30 秒复核（无需连接设备、不需要 DevEco）

```bash
python ohos-app/verify-structure.py    # 工程完整性：87 项
python ohos-app/contract-test.py       # App 与主机的接口契约：15 项（含端点两态 + 审计落盘）
```

当前结果：**87 / 87 通过**、**87 / 87 通过**。

## 2. 工程实体（`ohos-app/`，Stage 模型）

| 必需件 | 文件 |
| --- | --- |
| 工程级 | `build-profile.json5`、`oh-package.json5`、`hvigorfile.ts`、`hvigor/hvigor-config.json5` |
| 应用级 | `AppScope/app.json5`（bundleName / 版本 / 图标 / 名称）、`AppScope/resources/base/media/app_icon.png` |
| 模块级 | `entry/build-profile.json5`、`entry/oh-package.json5`、`entry/hvigorfile.ts` |
| 清单 | `entry/src/main/module.json5`（`type=entry`、**deviceTypes 含 tablet**、**INTERNET 权限**） |
| 代码 | `entry/src/main/ets/entryability/EntryAbility.ets`、`entry/src/main/ets/pages/Index.ets` |
| 资源 | `element/string.json`、`element/color.json`、`profile/main_pages.json`、`media/icon.png`、`media/startIcon.png`、`rawfile/*.json` |
| 测试 | `entry/src/ohosTest/module.json5`、`ets/test/List.test.ets`、`ets/test/Ability.test.ets`（hypium 4 条） |

## 3. App 是什么（原生，不是 WebView）

`Index.ets` 使用 **ArkUI 原生组件 + `@ohos.net.http`**，校验器**断言**了它不含 `Web(` 组件。五个能力：

| 能力 | 说明 |
| --- | --- |
| 连接主机 | 输入主机 IP/端口，拉 `/api/overview`，原生渲染 Transport / Agent 拓扑 / Consensus·Lock |
| 刷新 | 重新拉取 |
| **访问留证** | 拉 `/api/access-log`，显示服务端记录的访问者（服务端证据，不靠前端自述） |
| **离线演示** | 读随包 `rawfile/overview-snapshot.json`（**真实数据快照**：`transport=loopback`、`agents=[agent_A,agent_B,agent_C]`、`consensus={decision:lock,…}`），设备无网也能展示 |
| **发起协商** | 二次确认后调 `/api/run-once?confirm=yes`；主机侧执行**固定命令**（`tools/demo_g3.py`，离线、零模型调用）并回显 `exit_code` |

## 4. 主机侧受控端点（安全设计）

| 项 | 事实 |
| --- | --- |
| 默认状态 | **关闭**：未加 `--allow-run` 启动 ⇒ `403 {"error":"run endpoint disabled"}`（有测试断言） |
| 开启方式 | `python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001 --allow-run` |
| 二次确认 | 缺 `?confirm=yes` ⇒ `400` |
| 命令注入面 | **无**：接受 0 个外部参数，只跑固定的 `["python", "tools/demo_g3.py"]` |
| 服务端审计 | 每次调用追加写 `logs/run-once-audit.jsonl`：`started_at / remote / user_agent / path / command / exit_code / output_tail` |

## 5. 到 HAP 的路

| 步骤 | 状态 |
| --- | --- |
| 构建脚本 | `ohos-app/build-hap.ps1`：有工具链就 `hvigorw assembleHap` 并落 `BUILD.log` + 打印 HAP 的 sha256；没有就打印精确指引 |
| SDK 来源（实测） | **公开可下、无需登录**：`https://repo.huaweicloud.com/openharmony/os/5.0.0-Release/ohos-sdk-windows_linux-public.tar.gz`（HTTP 200，约 2.48 GB） |
| DevEco / 命令行工具 | `developer.huawei.com` 直连 **403**（需浏览器/登录）、ohpm 仓库 **401** ⇒ `hvigorw`/`ohpm`/`hdc` 走 DevEco |
| 签名 | **必须有华为开发者账号**（DevEco 自动签名）；无账号出不了可安装包 |
| 本机已就位 | SDK 已下载解包（2.48 GB）；`hdc.exe` 已取出 ⇒ **设备安装本机可做**（`ohos-app/install-hap.ps1`） |
| 本机编译状态 | **已编过**：框架层两个 `.ets` 用 SDK 自带 `es2abc` 编成 `.abc`（exit=0）；HAP 于 2026-10-21 装机成功（`install bundle successfully`）。本机仍无 DevEco，`hvigorw` 不可用，HAP 走 `ohos-app/build-hap.ps1` 的手工链 |


## 实测结论（2026-10-07，SDK 已下载并解包）

- 下载：`ohos-sdk-windows_linux-public.tar.gz` **2,666,450,421 字节（2.48 GB）**，从华为云镜像取得（HTTP 200，无需登录）。
- tar 内顶层结构（实测）：`windows/` 与 `linux/` 各五件 ，
  `{ets,js,native,previewer,toolchains}-{windows,linux}-x64-5.0.0.71-Release.zip`。
- **`hvigor` / `ohpm` 不在 SDK 内**（正则探测 VERDICT: `hvigor=False, ohpm=False, hdc=False, toolchains=True`）⇒
  构建器仍属 **DevEco 命令行工具**（需登录）。
- **`hdc` 在 SDK 内**：解包 `windows/toolchains-…zip` 得到
  `D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe`（4,555 KB）⇒ **设备安装这一步本机就能做**，
  用 [`ohos-app/install-hap.ps1`](../ohos-app/install-hap.ps1)（自动 `list targets` → `install` → `aa start`）。
- 因此到设备的最短路径 = **DevEco 出签名 HAP** + **本机 hdc 安装**；缺的只剩"出签名 HAP"这半步（需你的华为账号）。

## 6. 鸿蒙运行手册

```powershell
# 一条命令：取局域网 IP、放行防火墙 8001、起控制台（含 --allow-run）
powershell -ExecutionPolicy Bypass -File ohos-app\demo-tablet.ps1
```
然后：DevEco 打开 `ohos-app/` → 自动签名 → 运行；App 里主机地址填脚本打印的那个 IP。
详见 [`DEVICE-RUNBOOK.md`](guide/DEVICE-RUNBOOK.md) 与 [`../ohos-app/README-BUILD.md`](../ohos-app/README-BUILD.md)。


- 本项目使用 HarmonyOS 终端作为**用户侧交互入口**，展示分布式 Agent 协商过程；
- **未在 OpenHarmony 真机部署**；不声称 native OpenHarmony 端到端执行已验证；不声称 Agent 在鸿蒙上执行。
- L4 的 agent 决策为 **mock**；缓存命中率因供应商未返回而记为 `unknown`；不提供 token 百分比。
- 访问记录（UA / 来源 IP）**只能**证明该终端访问过控制台，不作为 Agent 在该设备上运行的证据。
