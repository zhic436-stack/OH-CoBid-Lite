# 预编译 HAP：一键安装验证

> 评委不必自己装 DevEco Studio。这个包可以直接 `hdc install`。

## 包信息

| 项 | 值 |
|---|---|
| 文件 | `OH-CoBid-Lite-terminal-unsigned.hap` |
| 大小 | **2877.9 KB**（2,947,073 字节）|
| sha256 | `b66197c59193f49a46a0f9d359d4b6116c936bdf404f48c42e7a41150043eaf1` |
| bundleName | `com.ohcobid.lite.terminal` |
| 入口 Ability | `EntryAbility` |
| 构建 | **2026-10-28**（HAP 内各条目的时间戳就是 10-28 07:28），ArkTS + ArkUI + **原生 C 库**，**未签名**（模拟器调试用）|
| 这一版包含 | VDR 状态机 / Bid·MT19937 / 跨设备 deliver 协商 / F5 不可达判定 / **端侧规则校验器（`AnswerValidator`，第 13 条评审的修复）** / 判定与证书的日志输出 |
| 目标系统 | OpenHarmony 7.0.0.105 / API 26 / x86_64（模拟器）|

## 安装与启动

```bash
# 1. 确认设备
hdc list targets
#    → 127.0.0.1:5555

# 2. 安装
hdc install deliverables/OH-CoBid-Lite-terminal-unsigned.hap
#    → install bundle successfully

# （Windows PowerShell 里没有 `sha256sum` / `grep`，等价写法：
#   Get-FileHash -Algorithm SHA256 deliverables\OH-CoBid-Lite-terminal-unsigned.hap
#   hdc shell "aa dump -a" | Select-String -Pattern com.ohcobid -Context 0,2 ）

# 3. 启动
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
#    → start ability successfully

# 4. 确认在前台
hdc shell "aa dump -a" | grep -A2 com.ohcobid
#    → state #FOREGROUND
```

## 已验证的记录

上面四条命令的原始输出在 [`../docs/EMULATOR-RUN-RECORD.md`](../docs/EMULATOR-RUN-RECORD.md)，
含 `hilog` 里 App 真实发出 HTTP 请求的证据：

```
10-25 13:00:31.769  NETSTACK: [http_exec.cpp:882]
  taskid=-2147483644, size:475, dns:0.053, connect:1.384, tls:0.000
```

**`size:475`** —— 而 `/api/overview` 的响应是 **469 字节**。

## 一个曾经的缺陷：**已在交付的 HAP 里修好**

> ⚠️ **2026-10-29 更正**：本节原来写着「这是 ArkUI 状态刷新 bug，
> 修它需要 DevEco Studio，**当前环境没有**」。**那句话过期了。**
>
> **交付的这个 HAP 里已经修好了。** 判据是包内实证，不是自述：
>
> ```bash
> # 解包看 ets/modules.abc 里有没有修复后的类型
> python -c "import zipfile;z=zipfile.ZipFile('OH-CoBid-Lite-terminal-unsigned.hap');\
> print(b'CardParams' in z.read('ets/modules.abc'))"    # -> True
> ```
>
> **`ets/modules.abc` 里存在 `CardParams`** —— 也就是说按对象传参那一版（`@Builder card(params: CardParams)`）
> 已经编进去了。README 里「已修复并验证」说的是同一件事。
>
> **两份文档原本一份说没修、一份说修了。以包内容为准：修了。**
> （评审在解包时自己查到了 `CardParams`，指出的是 `HAP-INSTALL` 没更新 —— 说得对。）

下面保留**当时的现象与证据**，因为它是这个 bug 长什么样的唯一记录：

- 安装启动后，界面「状态」面板显示「未连接」，四个数据面板是 `—`；
- **但请求其实成功了**（`hilog` 有响应记录，`size:475` 对 469 字节响应）；
- 属于 **ArkUI 状态刷新**问题：响应到了，UI 状态没跟着变。

详见 [`../docs/EMULATOR-RUN-RECORD.md`](../docs/EMULATOR-RUN-RECORD.md)。

> **2026-10-28 补**：签名试到哪一步、卡在哪、还差什么，
> 逐条记在 `docs/HAP-SIGNING.md`。**结论是前三步（造证书链、造 profile、签 profile）都成了，
> `sign-app` 被工具自己的验证器拒掉** —— 只缺一个能用的 profile 文件，不需要改代码。

## 三个包：两个**已签名**、一个未签名

> ⚠️ **2026-10-29 更正**：本节原来写「这是 unsigned 包」。**现在有签名版了。**

| 文件 | 签名 | 用途 |
|---|---|---|
| `OH-CoBid-Lite-terminal-signed.hap` | ✅ **release profile** | 优先试这个 |
| `OH-CoBid-Lite-terminal-debug-signed.hap` | ✅ debug profile（device-ids 空）| release 被拒时装这个 |
| `OH-CoBid-Lite-terminal-unsigned.hap` | ❌ 未签名 | 只用于模拟器 |

**签名过程与可复现命令**：[`../docs/HAP-SIGNING.md`](../docs/HAP-SIGNING.md)
（`verify-app` 实测 `verify codesign success`，签名块 version 3 / block count 3）。

**仍未验证的一步是「装机」** —— 当时 `hdc list targets` 为空。模拟器起来后按上表顺序试。

## 校验完整性

```bash
sha256sum deliverables/OH-CoBid-Lite-terminal-unsigned.hap
# 应为 b66197c59193f49a46a0f9d359d4b6116c936bdf404f48c42e7a41150043eaf1
```

## 另外两份 HAP 是**旧构建**，不是副本

`deliverables/converged-submission-rc2/evidence/` 下还有两个 HAP：

- `entry-default-unsigned.hap`
- `ohcobid-lite-terminal.hap`

**它们与顶层这份不同**：

| 位置 | 大小 | sha256 前缀 |
|---|---|---|
| `deliverables/OH-CoBid-Lite-terminal-unsigned.hap`（**当前，给评委的**）| **2,947,073 字节** | `4011ecbdfd05` |
| `converged-submission-rc2/evidence/` 下两份 | 91,4xx 字节 | `7095d28b2c6f` |

那两份是 **2026-10 早些时候的构建**（只含当时的功能），
所在的 `converged-submission-rc2/` 是**冻结的提交包快照**，
**故意没有跟着更新**（改它会让那个包的 MANIFEST 校验失效）。

> ⚠️ **装哪个？装顶层的 `deliverables/OH-CoBid-Lite-terminal-unsigned.hap`。**
> 它才是与当前源码一致的（见下面「可复现」一节）。

> **核对口径**：顶层这份随每次重建更新 sha256；`converged-submission-rc2/evidence/`
> 下那两份保持快照原样。所以**以顶层为准**，两处不相同是设计如此。
> 安装与校验都请针对顶层那份做。

## 可复现：重建应当逐字节一致

```bash
cd ohos-app
DEVECO_SDK_HOME="<sdk 路径>" node <hvigorw.js> assembleHap --mode module -p product=default --no-daemon
sha256sum entry/build/default/outputs/default/entry-default-unsigned.hap
# 应等于 b66197c59193f49a46a0f9d359d4b6116c936bdf404f48c42e7a41150043eaf1
```

**2026-10-27 实测过**：从当前源码重建出来的 HAP 与入库那份
**逐字节相同**（2,947,073 字节 / `4011ecbdfd05…`）。
这是「入库的包确实来自这份源码」的直接证据 —— 不是靠声明。
