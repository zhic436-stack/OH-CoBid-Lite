# 环境自检（一页看清所有前置条件）
Write-Host "==== OH-CoBid-Lite 鸿蒙侧环境自检 ====" -ForegroundColor Cyan
function Chk($name, $ok, $hint) {
  $mark = if ($ok) { "[OK]  " } else { "[!!]  " }
  $color = if ($ok) { "Green" } else { "Yellow" }
  Write-Host ($mark + $name) -ForegroundColor $color
  if (-not $ok -and $hint) { Write-Host ("        -> " + $hint) -ForegroundColor DarkGray }
}
$hdc = 'D:\ohos-sdk\sdk\toolchains\toolchains\hdc.exe'
Chk "hdc 存在" (Test-Path $hdc) "从 repo.huaweicloud.com 下 ohos-sdk tar 并解包"
$dev = @('C:\Program Files\Huawei\DevEco Studio','C:\Program Files (x86)\Huawei\DevEco Studio',"$env:LOCALAPPDATA\Huawei\DevEco Studio",'D:\Huawei\DevEco Studio') | Where-Object { Test-Path $_ } | Select-Object -First 1
Chk "DevEco Studio 已安装" ($null -ne $dev) "去 developer.huawei.com/consumer/cn/download 下载安装（需登录）"
$hdb = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.FriendlyName -match 'HDB' }
Chk "HDB 调试接口正常" ($hdb -and $hdb.Status -eq 'OK') "装 DevEco 会带来 HDB 驱动；或改用无线调试 hdc tconn"
if (Test-Path $hdc) {
  $tg = (& $hdc list targets) -join ' '
  Chk "hdc 看得到设备" ($tg -notmatch '\[Empty\]') "USB 驱动未就位时：平板开无线调试后执行 hdc tconn <ip:port>"
  Write-Host ("        targets: " + $tg)
}
Chk "工程结构校验脚本" (Test-Path (Join-Path $PSScriptRoot 'verify-structure.py')) ""
Chk "接口契约脚本" (Test-Path (Join-Path $PSScriptRoot 'contract-test.py')) ""
Chk "逻辑测试" (Test-Path (Join-Path $PSScriptRoot 'logic-test.mjs')) ""
Chk "一键装机脚本" (Test-Path (Join-Path $PSScriptRoot 'build-install-all.ps1')) ""
Chk "主机控制台脚本" (Test-Path (Join-Path $PSScriptRoot 'demo-tablet.ps1')) ""
Write-Host "==== 结论 ====" -ForegroundColor Cyan
Write-Host "  两项都 OK 时执行： powershell -File ohos-app\build-install-all.ps1 [-Wireless ip:port]"