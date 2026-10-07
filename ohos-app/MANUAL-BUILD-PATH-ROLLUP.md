# 手工编译链：最后一段的确切路径（已定位，未执行完）

2026-10-07 实测定位。承接 [`MANUAL-BUILD-CHAIN.md`](MANUAL-BUILD-CHAIN.md)。

## 已完成（都跑过，exit code 为准）

| 步骤 | 命令 | 结果 |
|---|---|---|
| 资源编译 | `restool -i entry/src/main/resources -p com.ohcobid.lite.terminal -o build/res -r build/ResourceTable.js -j build/fa-config.json -m entry -f` | ✅ `resources.index`(136B) + `config.json`(539B) |
| ArkTS 编译（无装饰器） | `es2abc --extension ts --module --output build/x.abc x.ets` | ✅ `contract.abc`(2.7KB)、`EntryAbility.abc`(1.1KB) |

## 最后一段：`Index.ets` 的 ArkUI 装饰器变换（路径已确定，未执行）

`Index.ets` 直接交给 `es2abc` 会报 `SyntaxError: Decorators are not valid here.`。
原因：ArkUI 装饰器必须先经 **ets-loader 的 rollup 插件链** 变换。

已确认的入口（`D:\ohos-sdk\sdk\ets\ets\build-tools\ets-loader\`）：

| 文件 | 作用 |
|---|---|
| `compile_plugin.js` | **真正的编译插件**，内部 require 了下面这些 |
| `lib/fast_build/ets_ui/rollup-plugin-ets-typescript.js` | 导出 `etsTransform`、`createProgramPlugin` |
| `lib/fast_build/ets_ui/rollup-plugin-ets-checker.js` | 导出 `etsChecker` |
| `lib/fast_build/system_api/rollup-plugin-system-api.js` | 导出 `apiTransform` |
| `lib/fast_build/ark_compiler/process_decorator.js` | **装饰器变换本体** |
| `lib/fast_build/ark_compiler/rollup-plugin-gen-abc.js` | 由 rollup 产物生成 `.abc` |
| `bin/ark/ts2abc.js` | 只是 `es2abc` 的 CLI 包装（`es2abc=<path> <in> <out>`） |

⇒ 复现方式：写一份**rollup 配置**，把上述插件按 `compile_plugin.js` 的顺序挂上，输入 `entry/src/main/ets/**/*.ets`，
输出 `.abc`；再交给 `app_packing_tool.jar` 打包、`hap-sign-tool.jar`（配合 `OpenHarmony.p12` +
`UnsgnedDebugProfileTemplate.json` + `OpenHarmonyProfileDebug.pem`）签名。

**工作量评估**：这是"按 hvigor 内部顺序重建一条构建流水线"，属于**实打实的工程活**（数小时级），
且**不改变装机结论**（见下）。

## 为什么停在这里（诚实结论）

即使这条流水线全部跑通、产出一个**用 OpenHarmony 调试证书签名**的 HAP：

1. **装不进华为商用平板**：华为设备要求**华为签发的证书与 profile**；
2. **设备通道本身还没通**：`hdc list targets` = `[Empty]`、`HDB Interface` = `Error`——
   HDB 驱动**只随 DevEco Studio 分发**（本机驱动库只有扩展驱动 `hdbusext.inf`，实测被绑到 Intel PCI 设备
   `PCI\VEN_8086&DEV_7F50`；OpenHarmony 官方 `developtools_hdc` 仓库无 Windows 驱动目录，gitee API 实测 `[]`）。

⇒ **最短且唯一可行的路径仍是装一次 DevEco Studio**（一并带来 HDB 驱动、hvigor、自动签名），
随后用 [`build-install-all.ps1`](build-install-all.ps1) 一条命令完成构建→装机→拉起。

## 3/4 步的最后卡点（2026-10-07 实测，已定位到确切行）

要编译带 ArkUI 装饰器的 `Index.ets`，必须调用 ets-loader 的变换函数：

- 目标函数：`lib/fast_build/ets_ui/rollup-plugin-ets-typescript.js` → **`exports.etsTransform`** ✓ 存在；
- 单独 `require` 该模块会失败：**`_utils.FileLog is not a constructor`** ✗
  ⇒ 原因：该模块依赖 loader 的**运行时上下文**，必须先执行 **`compile_plugin.js` 的 `initConfig(projectConfig)`**（hvigor 平时喂入的就是这个 `projectConfig`）；
- 也就是说，复现 3/4 步 = **按 hvigor 的 schema 造一份 `projectConfig`**（字段定义见 `lib/fast_build/common/init_config.js`），
  再依 `sdkPlugins(projectConfig)` 的顺序驱动打包器（ets-loader 的 `node_modules` 里带 `webpack` ✓ 与 `@rollup/*` ✓）。

**结论**：手工链的 3/4 与 4/4 步属于**"重建 hvigor 内部构建流程"**，是数小时级的工程活；
即使完成，产物用 OpenHarmony 调试证书签名，**在华为商用平板上大概率被拒装**。
⇒ 因此本仓库把这条线**停在 2/4（已产出 `resources.index` 与两个 `.abc`）**并完整记录，不继续投入。
真正解锁"平板上运行"的仍是**一次 DevEco Studio 安装**（HDB 驱动 + hvigor + 华为签名，三样都只随它分发）。
