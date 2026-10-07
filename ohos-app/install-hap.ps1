# 用 SDK 里的 hdc.exe 把签名 HAP 装到鸿蒙设备
# 用法：powershell -ExecutionPolicy Bypass -File ohos-app\install-hap.ps1 -Hap <路径>
param([Parameter(Mandatory=$true)][string]$Hap)
$ErrorActionPreference = 'Stop'
$hdc = 'D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe'
if (-not (Test-Path $hdc)) { $hdc = 'hdc' }   # 回退到 PATH 里的 hdc
if (-not (Test-Path $Hap)) { throw "HAP 不存在：$Hap" }

Write-Host "== 1/3 设备列表（需已开启开发者模式 + USB 调试）==" -ForegroundColor Cyan
& $hdc list targets
Write-Host "== 2/3 安装 ==" -ForegroundColor Cyan
& $hdc install $Hap
Write-Host "== 3/3 拉起应用 ==" -ForegroundColor Cyan
& $hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
