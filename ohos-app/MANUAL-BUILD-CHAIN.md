# 不依赖 DevEco 的手工编译链（实测接口记录）

2026-10-07 实测。目的：**即使不装 DevEco，也把"HAP 能不能编出来"这件事做到可执行**。
工具全部来自已下载解包的 OpenHarmony SDK（`D:\ohos-sdk\sdk\`，来源见 `BUILD-TOOLCHAIN.md`）。

## 1. 已确认可用的工具（都跑过）

| 工具 | 路径 | 实测结果 |
|---|---|---|
| Java 运行时 | `java` | **java 25.0.3 LTS** ✓ |
| 资源编译 | `toolchains/toolchains/restool.exe` | ✓ 打印完整 usage（见下） |
| HAP 打包 | `toolchains/toolchains/lib/app_packing_tool.jar` | ✓ 可运行（需正确的 `--mode`） |
| HAP 签名 | `toolchains/toolchains/lib/hap-sign-tool.jar` | ✓ 可运行（需正确的子命令与参数） |
| 签名材料 | `OpenHarmony.p12` · `OpenHarmonyProfileDebug.pem` · `OpenHarmonyProfileRelease.pem` · `UnsgnedDebugProfileTemplate.json` | ✓ 均在 `toolchains/toolchains/lib/` |
| ArkTS 编译器 | `ets/ets/build-tools/ets-loader/bin/ark/build-win/bin/es2abc.exe` | ✓ 存在 |
| ArkTS 构建脚本 | `ets/ets/build-tools/ets-loader/`（`bin` / `codegen` / `components` / `lib` / `node_modules`） | ✓ 完整 |

## 2. `restool` 的真实用法（实测输出）

```
restool [arguments] Package the OHOS resources.
    -i/--inputPath      input resource path, can add more.
    -p/--packageName    package name.
    -o/--outputPath     output path.
    -r/--resHeader      resource header file path(like ./ResourceTable.js, ./ResrouceTable.h).
    -f/--forceWrite     if output path exists,force delete it.
    -m/--modules        module name, can add more, split by ','(like entry1,entry2,...).
    -j/--json           config.json path.
    -e/--startId        start id mask, e.g 0x01000000, in [0x01000000,0x06FFFFFF),[0x08000000,0xFFFFFFFF)
    -x/--append         resources folder path
```

## 3. 管线草图（四步）

1. **资源编译**：`restool -i entry/src/main/resources -p com.ohcobid.lite.terminal -o build/res -j entry/src/main/module.json5 -m entry`；
2. **ArkTS 编译**：`es2abc` 逐文件编译 `.ets → .abc`（`ets-loader` 期望 hvigor 生成的 `loader.json`/`build_config.json`，需按其 schema 手工造一份）；
3. **打包**：`java -jar app_packing_tool.jar --mode hap --json-path <module.json> --ets-path <abc 目录> --resources-path <res> --out-path out.hap`；
4. **签名**：先用 `hap-sign-tool.jar sign-profile` 以 `OpenHarmonyProfileDebug.pem` + `UnsgnedDebugProfileTemplate.json` + `OpenHarmony.p12` 签出调试 profile（`.p7b`），再 `sign-app` 签 HAP。

## 4. 诚实结论（必须与上面同时读）

- **"能编出 HAP"与"能装到设备"是两件事**：
  - 编包：本条链在**原理上可完成**（工具齐备、接口已确认），但第 2 步需要按 `ets-loader` 的 schema 手工构造构建配置，是**实打实的工程活**；
  - 装机：华为商用平板（MatePad 11 / DBY-W09）要求**华为签发的证书与 profile**，OpenHarmony 调试证书签出的包**大概率被拒**；
- **设备通道本身仍缺 HDB 驱动**（`hdc list targets` = `[Empty]`，`HDB Interface` 状态 `Error`）：
  该驱动**只随 DevEco Studio 分发**——本机驱动库里只有扩展驱动 `hdbusext.inf`（实测被绑到 Intel PCI 设备 `PCI\VEN_8086&DEV_7F50`，不是平板 USB 接口），
  OpenHarmony 官方仓库 `developtools_hdc` 中**没有** Windows 驱动目录（gitee API 实测返回 `[]`）。
- ⇒ **最短路径仍是：装一次 DevEco Studio**（同时带来 HDB 驱动、hvigor、自动签名），随后用
  [`build-install-all.ps1`](build-install-all.ps1) 一条命令完成构建→装机→拉起。

## 5. 当日实测进展（2026-10-07 21:38，全部为真实执行结果）

### ✅ 已跑通：ArkTS → Ark 字节码（不需要 DevEco）

```powershell
$ES = "D:\ohos-sdk\sdk\ets\ets\build-tools\ets-loader\bin\ark\build-win\bin\es2abc.exe"
& $ES --extension ts --module --output build\contract.abc      ohos-app\entry\src\main\ets\common\contract.ets
& $ES --extension ts --module --output build\EntryAbility.abc ohos-app\entry\src\main\ets\entryability\EntryAbility.ets
```

| 输入 | 结果 |
|---|---|
| `common/contract.ets` | **✓ exit=0，产出 `contract.abc`（2.7 KB）** |
| `entryability/EntryAbility.ets` | **✓ exit=0，产出 `EntryAbility.abc`（1.1 KB）** |
| `pages/Index.ets` | ✗ `SyntaxError: Decorators are not valid here. [Index.ets:28:1]` |

⇒ **结论：SDK 自带工具链能编译 ArkTS/TS**（两个文件已出字节码）；带 **ArkUI 装饰器**（`@Entry/@Component/@State/@Builder`）
的页面必须**先经 ets-loader 的 UI 变换**再交给 `es2abc`——这是与 hvigor 等价的最后一段。

### ⛔ 两个卡点的确切原因（都拿到原始报错，不再猜）

| 步骤 | 原始报错 | 含义 | 下一步 |
|---|---|---|---|
| `restool` 编译资源 | `Error: 'distro' not object.` at `module.json5` | 这份 `restool` 是 **FA 模型**接口，要求配置里有 `distro` 字段；Stage 模型的 `module.json5` 需先包一层 hvigor 会生成的**临时 config.json**（含 `distro`/`app`/`module`） | 合成该包装配置后重试 |
| `es2abc` 编译 `Index.ets` | `SyntaxError: Decorators are not valid here.` | ArkUI 装饰器需 **ets-loader UI 变换**（`uiTransform`）预处理 | 调 `ets-loader` 的 `bin` 入口（`node`） |

### 与 DevEco 路径的关系（重要）

- 本条链能证明**"HAP 编得出来"在原理与实际执行上都在推进**（已经产出 2 个 `.abc`），
  但**装机仍需要 DevEco**：平板接口的 **HDB 驱动**与**华为签发的证书/profile**都只随 DevEco 分发（见第 4 节）。
- 因此对外表述必须分开：**"手工链已能编译部分 ArkTS"**（本条）与 **"尚未产出可安装 HAP、平板尚未运行本项目 App"**（事实）。

### ✅ 又跑通一步：资源编译（2026-10-07 21:40）

```powershell
# 包装配置（Stage 工程的 module.json5 需包一层含 distro 的 FA 风格 config.json，hvigor 内部也这么做）
& restool.exe -i ohos-app\entry\src\main\resources -p com.ohcobid.lite.terminal `
              -o ohos-app\build\res -r ohos-app\build\ResourceTable.js `
              -j ohos-app\build\fa-config.json -m entry -f
```

实测输出：**`Info: restool resources compile success.`（exit=0）**，产物 `config.json`(539B) + **`resources.index`(136B)**。

踩过的两个错（都记下来，下次直接跳过）：
1. `Error: 'distro' not object.` ⇒ 这份 `restool` 走 **FA 模型**配置，Stage 的 `module.json5` 必须先包一层含 `module.distro` 的 config.json；
2. `Error: ref '$media:icon' don't be defined.` ⇒ 包装配置里**不要**写 `icon`/`label` 这类 `$media:` / `$string:` 引用（资源编译本身不需要它们）。

⇒ **手工链已完成 2/4 步**：资源编译 ✅（`resources.index`）、ArkTS 编译 ✅ 2 个文件（`contract.abc` / `EntryAbility.abc`）；
剩余：带装饰器的 `Index.ets` 需 ets-loader UI 变换；以及打包 + 签名。
