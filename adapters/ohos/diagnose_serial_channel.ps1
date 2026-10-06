# 判定「宿主 <-> 客户机 pci-serial」到底是哪个方向不通。
#
# 上一轮（run_bridge_channel.ps1）已经证明：宿主监听被 QEMU 反连成功、两节点桥都在
# /dev/ttyS0 上跑起来（BRIDGE_RAW_MODE + BRIDGE_CHANNEL），provision/部署全绿，但
# 宿主发出的协议帧一条都没到桥里。协议层看不出「没到」和「到了但解析失败」的区别，
# 所以这里换两把互相独立的尺子：
#   尺子 1：宿主发固定 64 字节图案，报告**收回来的原始字节数**（raw_rx_len / hex）。
#   尺子 2：客户机 /proc/tty/driver/serial 里 UART 的 rx 计数器（硬件层，与桥无关）。
#   尺子 3（旁证）：桥自己的日志——任何到达它 read() 的字节都会留下 BRIDGE_* 行或
#                   错帧行，哪怕内容是垃圾。
# 三个计数器同时读，才能区分「字节没过通道」「过了但没人读」「读了但解析失败」。
[CmdletBinding()]
param(
    [int]$BridgePort1 = 19627,
    [int]$BridgePort2 = 19628,
    [int]$SerialPort1 = 12346,
    [int]$SerialPort2 = 12347,
    [string]$Ip1 = '192.168.10.2',
    [string]$Ip2 = '192.168.10.3',
    [string]$Sn1 = '2',
    [string]$Sn2 = '3',
    [int]$BootWaitSec = 35,
    [int]$BridgeSeconds = 240,
    [int]$ProbeWindowSec = 200,
    [string]$Tty = '/dev/ttyS0',
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
$listener = $null

function Clear-HostListener {
    if ($listener) {
        Stop-Process -Id $listener.Id -Force -ErrorAction SilentlyContinue
        $script:listener = $null
    }
    try {
        Get-CimInstance Win32_Process -Filter "Name like '%python%'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine -like '*bridge_host.py*' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    } catch { }
}

trap {
    Write-Host "ABORTED: $_" -ForegroundColor Red
    Clear-HostListener
    exit 1
}

$runStamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$runDir = Join-Path (Join-Path (Join-Path $PSScriptRoot 'evidence') 'qemu-runs') "$runStamp-serial-diag"
New-Item -ItemType Directory -Force -Path $runDir | Out-Null
Write-Host "Evidence directory: $runDir" -ForegroundColor Cyan

$goFile = Join-Path $runDir 'go'
$pairScript = Join-Path $PSScriptRoot 'run_qemu_pair.ps1'
$provisionScript = Join-Path $PSScriptRoot 'provision_qemu_node.ps1'
$deployScript = Join-Path $PSScriptRoot 'deploy_qemu_probe.ps1'
$serialScript = Join-Path $PSScriptRoot 'send_qemu_serial.ps1'
$hostScript = Join-Path $PSScriptRoot 'bridge_host.py'
$bridgeBin = Join-Path (Join-Path $PSScriptRoot 'bin') 'softbus_bridge'
$hostLog = Join-Path $runDir 'host-bridge.log'
$hostErr = Join-Path $runDir 'host-bridge.err.log'
$hostResult = Join-Path $runDir 'host-bridge.json'

function Test-TcpPortFree([int]$Port) {
    $probe = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port)
    try { $probe.Start(); return $true } catch { return $false } finally { $probe.Stop() }
}

Write-Host '[1/6] clearing leftovers' -ForegroundColor Cyan
Clear-HostListener
try { & $pairScript -Stop 2>$null | Out-Null } catch { }
Get-Process qemu-system-aarch64 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 3
foreach ($port in @($BridgePort1, $BridgePort2)) {
    $limit = (Get-Date).AddSeconds(25)
    while (-not (Test-TcpPortFree $port)) {
        if ((Get-Date) -gt $limit) { throw "bridge port $port still not bindable" }
        Start-Sleep -Seconds 1
    }
}

Write-Host '[2/6] host listener in raw-probe mode' -ForegroundColor Cyan
# --- 2026-10-06 H2 修复：PS 5.1 的 Start-Process 在环境里同时存在大小写变体键（NO_PROXY / no_proxy）
# 时会抛 ArgumentException（Item has already been added），QEMU/桥接进程因此永远起不来。
# 这里只在本进程内移除重复的小写变体（这些子进程不需要代理变量），不改其它行为。
try { [Environment]::SetEnvironmentVariable('no_proxy', $null, 'Process') } catch { }
try { [Environment]::SetEnvironmentVariable('no_proxy_upper', $null, 'Process') } catch { }
$listener = Start-Process -FilePath $Python -PassThru -WindowStyle Hidden -ArgumentList @(
    $hostScript, '--port', $BridgePort1, '--port', $BridgePort2, '--raw',
    '--go-file', $goFile, '--seconds', $ProbeWindowSec, '--out', $hostResult
) -RedirectStandardOutput $hostLog -RedirectStandardError $hostErr
Start-Sleep -Seconds 3
if ($listener.HasExited) { throw "host listener exited early; see $hostErr" }

Write-Host '[3/6] QEMU pair (Socket + reversed chardev)' -ForegroundColor Cyan
& $pairScript -SerialPort1 $SerialPort1 -SerialPort2 $SerialPort2 -VirtioSerialHostPort1 $BridgePort1 -VirtioSerialHostPort2 $BridgePort2 -BridgeHostListen -NetworkMode Socket | Out-Null
Start-Sleep -Seconds $BootWaitSec

Write-Host '[4/6] provision + deploy' -ForegroundColor Cyan
& $provisionScript -Port $SerialPort1 -IpAddress $Ip1 -Sn $Sn1 -OutputFile (Join-Path $runDir 'provision-node1.txt') | Write-Host
& $provisionScript -Port $SerialPort2 -IpAddress $Ip2 -Sn $Sn2 -OutputFile (Join-Path $runDir 'provision-node2.txt') | Write-Host
& $deployScript -Port $SerialPort1 -Binary $bridgeBin -RemoteName 'softbus_bridge' | Write-Host
& $deployScript -Port $SerialPort2 -Binary $bridgeBin -RemoteName 'softbus_bridge' | Write-Host

Write-Host '[5/6] UART baseline, then bridge on ttyS0' -ForegroundColor Cyan
$baseline = & $serialScript -Port $SerialPort1 -Command 'cat /proc/tty/driver/serial; echo ---STTY---; stty -F /dev/ttyS0 -a 2>&1 | head -4' -CommandDelayMs 1500 -ReadTimeoutSec 20 | Out-String
Set-Content -LiteralPath (Join-Path $runDir 'uart-before.txt') -Value $baseline -Encoding utf8
($baseline -split "`n" | Where-Object { $_ -match '^s*0:' }) | ForEach-Object { Write-Host "  before: $($_.Trim())" }

$remote = 'killall -9 softbus_bridge 2>/dev/null; sleep 1; rm -f /tmp/br.log; (/root/softbus_bridge ' +
    $Tty + ' ' + $BridgeSeconds + ' > /tmp/br.log 2>&1 &); sleep 3; cat /tmp/br.log'
$startOut = & $serialScript -Port $SerialPort1 -Command $remote -CommandDelayMs 2500 -ReadTimeoutSec 45 | Out-String
Set-Content -LiteralPath (Join-Path $runDir 'bridge-start-node1.log') -Value $startOut -Encoding utf8
($startOut -split "`n" | Where-Object { $_ -match 'BRIDGE_|SESSION_' }) | ForEach-Object { Write-Host "  $($_.Trim())" }
if ($startOut -notmatch 'BRIDGE_CHANNEL') { throw "bridge did not reach BRIDGE_CHANNEL on node1" }

Write-Host '[6/6] release the host, then drive the guest -> host direction' -ForegroundColor Cyan
Set-Content -LiteralPath $goFile -Value 'go' -Encoding ascii
Start-Sleep -Seconds 12
$guestOut = & $serialScript -Port $SerialPort1 -Command "printf 'GUEST_TO_HOST_A
' > $Tty; sleep 3; printf 'GUEST_TO_HOST_B
' > $Tty; sleep 1; echo GUEST_WROTE" -CommandDelayMs 1500 -ReadTimeoutSec 25 | Out-String
Set-Content -LiteralPath (Join-Path $runDir 'guest-write.log') -Value $guestOut -Encoding utf8

$waitLimit = (Get-Date).AddSeconds($ProbeWindowSec + 60)
while (-not $listener.HasExited -and (Get-Date) -lt $waitLimit) { Start-Sleep -Seconds 5 }
if (-not $listener.HasExited) { Stop-Process -Id $listener.Id -Force -ErrorAction SilentlyContinue }

Write-Host '--- host side ---' -ForegroundColor Cyan
Get-Content -LiteralPath $hostLog -Raw | Write-Host
if (Test-Path -LiteralPath $hostResult) { Get-Content -LiteralPath $hostResult -Raw | Write-Host }

$after = & $serialScript -Port $SerialPort1 -Command 'cat /proc/tty/driver/serial; echo ---STTY---; stty -F /dev/ttyS0 -a 2>&1 | head -4; echo ---BRLOG---; cat /tmp/br.log' -CommandDelayMs 1500 -ReadTimeoutSec 25 | Out-String
Set-Content -LiteralPath (Join-Path $runDir 'uart-after.txt') -Value $after -Encoding utf8
Write-Host '=== guest node1 after the probe ===' -ForegroundColor Cyan
($after -split "`n" | Where-Object { $_ -match '^s*0:|BRIDGE_|SESSION_|BRLOG' }) | ForEach-Object { Write-Host "  $($_.Trim())" }

$rx = $null
if (Test-Path -LiteralPath $hostResult) {
    $rx = (Get-Content -LiteralPath $hostResult -Raw | ConvertFrom-Json) | Select-Object -First 1
}
$h2g = if ($rx -and $after -match 'BRIDGE_') { 'guest-bridge-log-changed' } else { 'unknown' }
Set-Content -LiteralPath (Join-Path $runDir 'verdict.txt') -Encoding utf8 -Value @(
    "HOST_RAW_RX_LEN=$($rx.raw_rx_len)",
    "HOST_RAW_RX_ASCII=$($rx.raw_rx_ascii)",
    "GUEST_UART_BEFORE=[$(($baseline -split "`n" | Where-Object { $_ -match '^s*0:' }) -join ' ')]",
    "GUEST_UART_AFTER=[$(($after -split "`n" | Where-Object { $_ -match '^s*0:' }) -join ' ')]"
)
Write-Host "HOST_RAW_RX_LEN=$($rx.raw_rx_len) ascii=[$($rx.raw_rx_ascii)]" -ForegroundColor Yellow
