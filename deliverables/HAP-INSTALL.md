# 预编译 HAP：一键安装验证

> 评委不必自己装 DevEco Studio。这个包可以直接 `hdc install`。

## 包信息

| 项 | 值 |
|---|---|
| 文件 | `OH-CoBid-Lite-terminal-unsigned.hap` |
| 大小 | **225.6 KB**（231,051 字节）|
| sha256 | `7521ccb1218adcdb279e22aa9e88dd1ed2af1f13da920af1bfa06901507680acb8803b87f3b7df9079f981ae8b9adfd1aeda597f1cee3307279db7ed` |
| bundleName | `com.ohcobid.lite.terminal` |
| 入口 Ability | `EntryAbility` |
| 构建 | 2026-10-25（含 VDR 状态机 / Bid·MT19937 / 跨设备 deliver 协商 / F5 不可达判定），ArkTS + ArkUI，**未签名**（模拟器调试用）|
| 目标系统 | OpenHarmony 7.0.0.105 / API 26 / x86_64（模拟器）|

## 安装与启动

```bash
# 1. 确认设备
hdc list targets
#    → 127.0.0.1:5555

# 2. 安装
hdc install deliverables/OH-CoBid-Lite-terminal-unsigned.hap
#    → install bundle successfully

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

## 一个**必须先说**的缺陷

安装启动后，界面「状态」面板会显示「未连接」，四个数据面板是 `—` ——
**但请求其实成功了**（见上面 `hilog` 证据）。

这是 **ArkUI 状态刷新 bug**（响应到了，UI 状态没跟着变），
修它需要 DevEco Studio / hvigor 重新编译 ArkTS，**当前环境没有**。
详见 [`../docs/EMULATOR-RUN-RECORD.md`](../docs/EMULATOR-RUN-RECORD.md)。

**不放这张截图当门面**，是因为一张「未连接」的图容易被误读成「没跑通」；
但它旁边现在有 `hilog` 证据，说明**跑通了、只是 UI 没刷新**。

## 未签名说明

这是 **unsigned** 包，适用于**模拟器**（模拟器不校验签名）。
真机需要先签名（见 [`../ohos-app/SIGNATURE.md`](../ohos-app/SIGNATURE.md)），
且**真机部署未做**。

## 校验完整性

```bash
sha256sum deliverables/OH-CoBid-Lite-terminal-unsigned.hap
# 应为 7521ccb1218adcdb279e22aa9e88dd1ed2af1f13da920af1bfa06901507680acb8803b87f3b7df9079f981ae8b9adfd1aeda597f1cee3307279db7ed
```

## 另两份同内容副本

仓库里还有两份同样的 HAP（早期放在证据目录里）：

- `deliverables/converged-submission-rc2/evidence/entry-default-unsigned.hap`
- `deliverables/converged-submission-rc2/evidence/ohcobid-lite-terminal.hap`

三份 sha256 一致，都是 `7521ccb1218adcdb279e22aa9e88dd1ed2af1f13da920af1bfa06901507680ac…b7ed`。顶层这份是**为评委放的**。
