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
