# ohos-app：HarmonyOS 交互终端（可构建工程）

## 这是什么

HarmonyOS 侧的一个**交互终端**：把主机上运行的只读控制台（`tools/dashboard_v2_server.py`）显示出来。
口径不变：**协商与实验跑在主机侧**，此终端只做交互与展示，不承担 Agent 计算，也不声称 Agent 在平板上执行。

## 需要什么

- DevEco Studio 5.0 及以上（含 HarmonyOS SDK）
- 一台开启了开发者模式的 HarmonyOS 设备（华为 MatePad 11 可用）
- 一个华为开发者账号（用于**自动签名**；没有账号则只能看代码、出不了可安装包）

## 构建与安装

1. DevEco Studio → `File > Open` → 选本目录 `ohos-app/`（会按 `build-profile.json5` 导入工程）。
2. 首次打开后进 `File > Project Structure > Signing Configs`，勾选 **Automatically generate signature**（登录华为账号）。
3. 打开 `entry/src/main/ets/pages/Index.ets`，把 `DEFAULT_URL` 改成你主机的局域网地址，例如
   `http://192.168.43.236:8001`（主机上先执行 `python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001`）。
4. 连接平板（USB），点运行；或在命令行：

```bash
cd ohos-app
hvigorw assembleHap --mode module -p product=default
# 产物：entry/build/default/outputs/default/entry-default-signed.hap
hdc install entry/build/default/outputs/default/entry-default-signed.hap
```

## 真实状态（写在前面）

- 本工程按 Stage 模型标准结构提供四件配置（`build-profile.json5` / `module.json5` / `oh-package.json5` / `hvigorfile.ts`）。
- **尚未在本机编译过**（本机没有 DevEco/HarmonyOS SDK）；编译日志与 HAP 哈希待补。
- 若只想**立刻在平板上看到系统**，不需要本工程：见 [`docs/TABLET-RUNBOOK.md`](../docs/TABLET-RUNBOOK.md) 的零签名路径。
