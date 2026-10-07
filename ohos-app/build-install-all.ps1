# 一键：构建 → 找 HAP → 装机 → 拉起（DevEco 装好后运行这一条）
# 用法：powershell -ExecutionPolicy Bypass -File ohos-app\build-install-all.ps1
# 说明：自动定位 DevEco 的 hvigorw 与 hdc，无需手工配置 PATH。

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$app  = Join-Path $root 'ohos-app'

Write-Host "== 0/5 环境自检 ==" -ForegroundColor Cyan

# --- 找 hdc：优先 SDK 里已就位的那份 ---
$hdcCandidates = @(
  'D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe',
  (Join-Path $env:LOCALAPPDATA 'Huawei\Sdk\openharmony\toolchains\hdc.exe')
)
$hdc = $hdcCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $hdc) { $hdc = 'hdc' }
Write-Host ("  hdc = " + $hdc)

# --- 找 DevEco 安装目录与 hvigorw ---
$deveco = @(
  'C:\Program Files\Huawei\DevEco Studio',
  'C:\Program Files (x86)\Huawei\DevEco Studio',
  (Join-Path $env:LOCALAPPDATA 'Huawei\DevEco Studio'),
  (Join-Path $env:LOCALAPPDATA 'Programs\Huawei\DevEco Studio'),
  'D:\Huawei\DevEco Studio', 'D:\DevEco Studio'
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $deveco) {
  Write-Host "  未找到 DevEco Studio —— 请先安装（只需点下载+安装，装完再运行本脚本）" -ForegroundColor Yellow
  Write-Host "  下载页：https://developer.huawei.com/consumer/cn/download/  （登录后选 DevEco Studio · Windows）"
  exit 2
}
Write-Host ("  DevEco = " + $deveco)

$hvigorw = Get-ChildItem $deveco -Recurse -File -Filter 'hvigorw.bat' -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $hvigorw) {
  Write-Host "  未找到 hvigorw.bat（DevEco 内）；请先在 DevEco 里打开 ohos-app 并 Sync 一次" -ForegroundColor Yellow
  exit 3
}
Write-Host ("  hvigorw = " + $hvigorw.FullName)

Write-Host "== 1/5 设备检查 ==" -ForegroundColor Cyan
if ($Wireless) { Write-Host "  无线直连 $Wireless"; & $hdc tconn $Wireless; Start-Sleep -Seconds 2 }
& $hdc list targets
$targets = (& $hdc list targets) -join "`n"
if ($targets -notmatch 'DBY|^\w{6,}$' -or $targets -match '\[Empty\]') {
  Write-Host "  未列出设备。请在平板上确认「USB 调试」弹窗已允许；DevEco 装好后 HDB 驱动会自动就位。" -ForegroundColor Yellow
}

Write-Host "== 2/5 构建 HAP ==" -ForegroundColor Cyan
Push-Location $hvigorw.DirectoryName
try {
  & $hvigorw.FullName --mode module -p product=default assembleHap --no-daemon 2>&1 |
    Tee-Object -FilePath (Join-Path $app 'BUILD.log') | Select-Object -Last 12
} finally { Pop-Location }

Write-Host "== 3/5 查找产物 HAP ==" -ForegroundColor Cyan
$hap = Get-ChildItem $app -Recurse -File -Filter '*.hap' -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $hap) {
  Write-Host "  未找到 .hap。若报签名相关错误，请在 DevEco 里对本工程勾选「Signing Configs → Automatically generate signature」（需登录账号）后重试。" -ForegroundColor Yellow
  exit 4
}
Write-Host ("  HAP = " + $hap.FullName)
Write-Host ("  sha256 = " + (Get-FileHash $hap.FullName -Algorithm SHA256).Hash)

Write-Host "== 4/5 安装到平板 ==" -ForegroundColor Cyan
& $hdc install -r $hap.FullName

Write-Host "== 5/5 拉起应用 ==" -ForegroundColor Cyan
& $hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal

Write-Host ""
Write-Host "完成。若 App 里连不上主机：先在主机上运行 ohos-app\demo-tablet.ps1，把打印的 IP 填进 App。" -ForegroundColor Green
