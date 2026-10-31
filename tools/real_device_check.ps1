#!/usr/bin/env pwsh
# -*- coding: utf-8 -*-
# 「真机插上之后，第一件事跑这个」
#
# 它做三件事：
#   1. 确认 hdc 看得到设备
#   2. 读设备的真实身份（型号 / API 版本 / 是否 HarmonyOS NEXT）
#   3. 判断我们的 HAP 能不能装 —— **大概率不能，因为签名不匹配**
#
# 用法：
#   pwsh -File tools\real_device_check.ps1

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$HDC_CANDIDATES = @(
    'D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe',
    'D:\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe'
)

Write-Host ''
Write-Host ('=' * 70)
Write-Host '真机就绪检查'
Write-Host ('=' * 70)

# ── 1. 找 hdc ────────────────────────────────────────────────
$hdc = $null
foreach ($c in $HDC_CANDIDATES) {
    if (Test-Path $c) { $hdc = $c; break }
}
if (-not $hdc) {
    $cmd = Get-Command hdc -ErrorAction SilentlyContinue
    if ($cmd) { $hdc = $cmd.Source }
}
if (-not $hdc) {
    Write-Host '  ✗ 找不到 hdc.exe' -ForegroundColor Red
    exit 2
}
Write-Host "  hdc : $hdc"

# ── 2. 设备列表 ──────────────────────────────────────────────
$targets = & $hdc list targets 2>&1 | Where-Object { $_ -and $_ -notmatch 'Empty' -and $_ -notmatch '^\s*$' }
if (-not $targets) {
    Write-Host ''
    Write-Host '  ✗ 没有设备。检查这三件事：' -ForegroundColor Yellow
    Write-Host '    1. 数据线是**数据线**不是充电线'
    Write-Host '    2. 设备上：设置 → 系统 → 开发者选项 → USB 调试 = 开'
    Write-Host '    3. 插上后设备弹「是否允许 USB 调试」→ 允许'
    Write-Host ''
    Write-Host '  设备就绪后重跑本脚本。'
    exit 1
}

Write-Host "  设备: $($targets -join ', ')"
$dev = $targets[0].Trim()

function Dev-Param([string]$key) {
    $v = & $hdc -t $dev shell param get $key 2>&1
    if ($LASTEXITCODE -ne 0) { return '' }
    return ($v | Out-String).Trim()
}

# ── 3. 设备身份 ──────────────────────────────────────────────
Write-Host ''
Write-Host '  ── 设备身份 ──────────────────────────────'
$model    = Dev-Param 'const.product.model'
$brand    = Dev-Param 'const.product.brand'
$apiVer   = Dev-Param 'const.ohos.apiversion'
$osVer    = Dev-Param 'const.ohos.fullname'
$udid     = Dev-Param 'const.product.devUdid'

foreach ($pair in @(
    @('型号', $model), @('品牌', $brand),
    @('API 版本', $apiVer), @('系统版本', $osVer), @('设备 UDID', $udid)
)) {
    $label = $pair[0]; $value = $pair[1]
    if (-not $value) { $value = '(读不到)' }
    Write-Host ("    {0,-10} {1}" -f $label, $value)
}

# ── 4. 判断能力 ──────────────────────────────────────────────
Write-Host ''
Write-Host '  ── 能力判定 ──────────────────────────────'

$apiNum = 0
if ($apiVer -match '^(\d+)$') { $apiNum = [int]$Matches[1] }

if ($apiNum -ge 12) {
    Write-Host "    ✓ API $apiNum ≥ 12 —— abilityConnectionManager（跨设备连接）可用" -ForegroundColor Green
} elseif ($apiNum -gt 0) {
    Write-Host "    ✗ API $apiNum < 12 —— abilityConnectionManager 不可用" -ForegroundColor Red
    Write-Host '      我们的 DSoftBusGateway.ets 依赖它，真机上也跑不起来跨设备那段。'
} else {
    Write-Host '    ? 读不到 API 版本'
}

if ($udid -and $udid -notmatch '^\(读不到\)$') {
    Write-Host "    ✓ 读到设备 UDID —— 可用来在 AGC 注册调试 profile"
    Write-Host "      UDID = $udid"
} else {
    Write-Host '    ? 读不到 UDID（部分设备需要先 `hdc shell bm get -u`）'
}

# ── 5. 已有 HAP 能不能装 ─────────────────────────────────────
Write-Host ''
Write-Host '  ── 现有 HAP 能装吗 ──────────────────────'

$root = Split-Path -Parent $PSScriptRoot
$hap = Join-Path $root 'deliverables\OH-CoBid-Lite-terminal-signed.hap'
if (-not (Test-Path $hap)) {
    Write-Host "    ? 找不到 $hap" -ForegroundColor Yellow
} else {
    Write-Host "    待装: $(Split-Path -Leaf $hap)  $((Get-Item $hap).Length) 字节"
    Write-Host ''
    Write-Host '    **预计装不上。** 原因不是代码，是签名：' -ForegroundColor Yellow
    Write-Host '      现在这份是用 OpenHarmony 的 hap-sign-tool + OpenHarmony.p12 签的，'
    Write-Host '      只能签 OpenHarmony 模拟器。HarmonyOS NEXT 真机要求：'
    Write-Host '        ① 华为开发者账号签发的证书（.cer）'
    Write-Host '        ② 绑定本机 UDID 的调试 profile（.p7b）'
    Write-Host '      这两样必须从 AGC / DevEco 自动签名拿到。'
    Write-Host ''
    $ans = Read-Host '    要现在试装一次、把真实报错记下来吗？(y/N)'
    if ($ans -match '^[Yy]') {
        $out = & $hdc -t $dev install -r $hap 2>&1
        Write-Host ''
        Write-Host '    装的结果：'
        $out | ForEach-Object { Write-Host "      $_" }
        Write-Host ''
        Write-Host '    ⇒ 把上面这段原样记下来。**这就是真机签名不匹配的原始证据**，'
        Write-Host '      比我们说一百遍「需要华为证书」都有用。'
    }
}

# ── 6. 下一步 ────────────────────────────────────────────────
Write-Host ''
Write-Host ('=' * 70)
Write-Host '下一步：让 DevEco 自动签名'
Write-Host ('=' * 70)
Write-Host @'
  1. DevEco Studio 打开  D:\OH-CoBid-Lite\ohos-app
  2. 右上角登录**华为开发者账号**（没有就注册，个人开发者即可）
  3. File → Project Structure → Signing Configs
  4. 勾选 **Automatically generate signature**
     → 它会自动申请证书、把你的设备 UDID 注册进 profile
  5. 完成后，把生成的 .cer / .p7b 路径记下来
     （一般在 ~/.ohos/config/ 或项目 signing/ 下）

  **关键**：自动签名生成的 profile 是**绑死这台设备 UDID** 的。
  换设备要重新生成 —— 这也说明它没法拿去做跨设备验证。
'@
Write-Host ''
