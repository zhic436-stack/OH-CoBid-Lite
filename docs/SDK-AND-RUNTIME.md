# 编译 SDK 与运行时镜像：**这是三组数字，不是一组**

> 外部评审第 10 条：「构建配置和宣称的平台对不上 —— 包里写着 HarmonyOS，
> 而 README 到处写 OpenHarmony 7.0.0.105 / API 26。评委会问『你到底跑在哪个系统、用哪个 SDK 编的』。」
>
> **这个问法是对的，而且应该由我们主动回答。** 下面把三组数字摊开，
> 每组说清是什么、从哪读出来的、是不是矛盾。

---

## 一、三组数字

| 数字 | 值 | 它是什么 | 从哪读 |
| --- | --- | --- | --- |
| **磁盘上的 SDK** | `26.0.0.105` / **apiVersion 26** | **编译**用的 SDK。目录是 `sdk/default/openharmony/` | `sdk/default/openharmony/ets/oh-uni-package.json` |
| `compatibleSdkVersion` | `5.0.0(12)` | **兼容下限**（最小可运行的 API 等级），不是编译版本 | `ohos-app/build-profile.json5` |
| `runtimeOS` | `HarmonyOS` | **构建管线走哪一条**（DevEco 的字段），不是「目标操作系统」 | 同上 |
| HAP 里的 `minAPIVersion` | `50000012`（= API 12） | 由 `compatibleSdkVersion` 决定 | 解包 `module.json` |
| HAP 里的 `targetAPIVersion` | `260000026`（= API 26） | 目标 API，与磁盘 SDK 一致 | 同上 |
| HAP 里的 `compileSdkVersion` | `26.0.0.105` | **实际编译用的 SDK 版本** | 同上 |
| **运行它的设备** | **OpenHarmony 7.0.0.105 / API 26** | 模拟器的系统镜像 | `const.ohos.fullname` |

**⇒ 所以「包里写着 HarmonyOS」指的是 `runtimeOS` 这个**构建管线字段**，
而真正的编译 SDK 是 `sdk/default/openharmony` 的 API 26 —— 这一条 HAP 里自己写着（`compileSdkVersion: 26.0.0.105`）。**

---

## 二、试过改成 `runtimeOS: "OpenHarmony"`，走不通

2026-10-29 实测（改完 `runtimeOS` + 补 `compileSdkVersion: "26.0.0(26)"` 再构建）：

```text
ERROR: 00303208 Configuration Error
Error Message: Unable to find 'sdk.dir' in 'local.properties'
              or 'OHOS_BASE_SDK_HOME' in the system environment path
```

补上 `OHOS_BASE_SDK_HOME=D:\DevEco Studio\sdk\default\openharmony` 之后变成：

```text
ERROR: Error Code: 00308018 Unknown Error
（详见 .hvigor/outputs/build-logs）
```

**⇒ `runtimeOS: OpenHarmony` 走的是另一条 SDK 查找与工程配置路径，
不是改一个字段就能切过去。** 本机没有那套 `local.properties` 配置。

**所以这一条我没有改成 `OpenHarmony`** —— 改了构建就断，
而**一个编不出来的 HAP 比一个字段写错的 HAP 更糟**。改动已还原。

---

## 三、评委会问的那句话，答案在这里

> **「你跑在哪个系统、用哪个 SDK 编的？」**
>
> **编译**：DevEco 自带 SDK `sdk/default/openharmony`，**API 26（26.0.0.105）**。
> HAP 的 `module.json` 里 `compileSdkVersion = 26.0.0.105`、`targetAPIVersion = 26`，可直接解包核对。
>
> **运行**：OpenHarmony **7.0.0.105 / API 26** 模拟器（x86_64）。
> 设备上 `const.ohos.fullname` 报的就是这个值。
>
> **`runtimeOS: "HarmonyOS"` 是构建管线字段**，不是目标系统声明。
> 我们**试过把它改成 `OpenHarmony`**，那会切到另一套 SDK 查找路径，本机配不起来（错误码与完整信息见上）。

---

## 四、这一条我们不应该再含糊

| 不能写 | 应该写 |
| --- | --- |
| 「OpenHarmony 应用」（不说编译 SDK） | 「用 OpenHarmony API 26 的 SDK 编的，跑在 OpenHarmony 7.0.0.105 上」 |
| 「兼容 HarmonyOS」 | 「兼容下限 API 12，目标 API 26」（`minAPIVersion` / `targetAPIVersion` 可核） |

**⇒ 三组数字**（编译 SDK / 兼容下限 / 运行时镜像）**分开写，比合成一句「鸿蒙应用」更可信** ——
因为合成一句之后，任何一个数字被追问都会显得像在遮掩。
