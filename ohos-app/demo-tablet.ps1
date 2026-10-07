# 一键：让鸿蒙平板连上本机控制台
# 用法：powershell -ExecutionPolicy Bypass -File ohos-app\demo-tablet.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

Write-Host "== 1/3 取本机局域网地址 ==" -ForegroundColor Cyan
$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
  Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254*' } |
  Select-Object -ExpandProperty IPAddress
$ip = $ips | Where-Object { $_ -like '192.168.*' } | Select-Object -First 1
if (-not $ip) { $ip = $ips | Select-Object -First 1 }
Write-Host "  主机地址：$ip"

Write-Host "== 2/3 放行防火墙端口 8001（需要管理员权限；失败请手工放行）==" -ForegroundColor Cyan
try {
  netsh advfirewall firewall add rule name="ohcobid-8001" dir=in action=allow protocol=TCP localport=8001 | Out-Null
  Write-Host "  已放行 TCP 8001"
} catch { Write-Host "  未能自动放行，请手工允许 Python 的专用网络访问" -ForegroundColor Yellow }

Write-Host "== 3/3 启动控制台（--allow-run 允许平板发起协商）==" -ForegroundColor Cyan
Write-Host ""
Write-Host "  平板（App 或浏览器）地址： http://$ip:8001" -ForegroundColor Green
Write-Host "  App：DevEco 打开 ohos-app/ → 自动签名 → 运行；Index.ets 里 DEFAULT_HOST 填 $ip"
Write-Host "  按 Ctrl+C 结束服务"
Write-Host ""
python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001 --allow-run
