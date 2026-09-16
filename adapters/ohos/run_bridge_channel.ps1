# 打通「宿主 Python <-> 客户机 softbus_bridge」的字节通道，并把判定写进证据目录。
#
# 顺序是被真实失败逼出来的，不是随手排的：
#   1 先停掉上一对 QEMU：chardev 的 socket 由 QEMU 独占监听，旧对不退，
#     宿主 bind 19627 直接 WinError 10013（2026-09-16 09:58 实测，脚本因此在第 1 步中止）。
#   2 等端口真的可绑，而不是 sleep 猜。
#   3 宿主先监听，并确认它确实报了 HOST_LISTEN。
#   4 再起 QEMU，chardev 用 client 模式 reconnect=5 反向连出，连接生命周期归宿主。
#   5 provision 两个节点，再部署桥（base64 分块 + SHA256 回读校验）。
#   6 客户机在 /dev/ttyS0（真 16550；ttyS1..3 是 uart:unknown 死节点）起桥；
#     控制台看到 BRIDGE_CHANNEL 才 touch go 文件放行宿主发帧——早发的字节会滞留在
#     tty 输入缓冲里没有读者，桥起来后读到的就是错位半帧，整条流永远对不齐。
#   7 判定：宿主收到应答 = 通道双向可用；收不到即失败，绝不写成「空的成功」。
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
    [string]$Tty = '/dev/ttyS0',
    [string]$Python = 'python',
    [switch]$KeepQemu,
    [switch]$SkipProvision,
    [switch]$SkipDeploy
)

$ErrorActionPreference = 'Stop'

$listener = $null

# A host listener that survives a failed run keeps the bridge ports bound, and the
# next run then cannot bind them at all (measured 2026-09-16 12:13). Sweep both on
# startup and on abort.
function Clear-HostListener {
    if ($listener) {
        Stop-Process -Id $listener.Id -Force -ErrorAction SilentlyContinue
        $script:listener = $null
    }
    try {
        Get-CimInstance Win32_Process -Filter "Name like '%python%'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine -like '*bridge_host.py*' } |
            ForEach-Object {
                Write-Host "  killing leftover listener pid $($_.ProcessId)"
                Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
            }
    } catch { Write-Host "  leftover sweep skipped: $_" }
}

trap {
    Write-Host "ABORTED: $_" -ForegroundColor Red
    Clear-HostListener
    exit 1
}

$runStamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$runDir = Join-Path (Join-Path (Join-Path $PSScriptRoot 'evidence') 'qemu-runs') "$runStamp-bridge"
New-Item -ItemType Directory -Force -Path $runDir | Out-Null
Write-Host "Evidence directory: $runDir" -ForegroundColor Cyan

$goFile = Join-Path $runDir 'go'
if (Test-Path -LiteralPath $goFile) { Remove-Item -LiteralPath $goFile -Force }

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

# Start-Process holds the log open, so plain Get-Content can hit a sharing violation.
function Get-TextShared([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return '' }
    try {
        $stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        $reader = New-Object System.IO.StreamReader($stream)
        $text = $reader.ReadToEnd()
        $reader.Close()
        $stream.Close()
        return $text
    } catch { return '' }
}

# ---------- step 1: retire the previous pair ----------
Clear-HostListener
if (-not $KeepQemu) {
    Write-Host '[1/7] stopping any previous QEMU pair' -ForegroundColor Cyan
    try { & $pairScript -Stop 2>$null | Out-Null } catch { Write-Host "  session stop skipped: $_" }
    Get-Process qemu-system-aarch64 -ErrorAction SilentlyContinue | ForEach-Object {
        Write-Host "  killing leftover qemu pid $($_.Id)"
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 3
}

# ---------- step 2: the bridge ports must really be free ----------
Write-Host '[2/7] waiting for free bridge ports' -ForegroundColor Cyan
foreach ($port in @($BridgePort1, $BridgePort2)) {
    $limit = (Get-Date).AddSeconds(25)
    while (-not (Test-TcpPortFree $port)) {
        if ((Get-Date) -gt $limit) { throw "bridge port $port is still not bindable after 25s" }
        Start-Sleep -Seconds 1
    }
    Write-Host "  port $port free"
}

# ---------- step 3: host listener ----------
Write-Host '[3/7] starting host-side listener' -ForegroundColor Cyan
$listener = Start-Process -FilePath $Python -PassThru -WindowStyle Hidden -ArgumentList @(
    $hostScript, '--port', $BridgePort1, '--port', $BridgePort2,
    '--go-file', $goFile, '--seconds', $BridgeSeconds, '--out', $hostResult
) -RedirectStandardOutput $hostLog -RedirectStandardError $hostErr
$listenLimit = (Get-Date).AddSeconds(15)
while ((Get-TextShared $hostLog) -notmatch 'HOST_LISTEN') {
    if ((Get-Date) -gt $listenLimit -or $listener.HasExited) {
        throw "host listener did not report HOST_LISTEN. stdout=[$(Get-TextShared $hostLog)] stderr=[$(Get-TextShared $hostErr)]"
    }
    Start-Sleep -Milliseconds 500
}
Write-Host "  $(($(Get-TextShared $hostLog) -split "`n" | Where-Object { $_ -match 'HOST_LISTEN' }) -join ' ')" -ForegroundColor Green

# ---------- step 4: the pair ----------
if (-not $KeepQemu) {
    Write-Host '[4/7] starting QEMU pair (chardev in client mode)' -ForegroundColor Cyan
    # -NetworkMode Socket must be explicit: the pair script defaults to Multicast,
    # and on this host that dies at startup with
    # "can't bind ip=230.0.0.1 to socket: Unknown error" (measured 2026-09-16 12:15).
    # Socket mode is what the working L3 orchestrator uses and it presents the same
    # virtual L2 to both guests.
    & $pairScript -SerialPort1 $SerialPort1 -SerialPort2 $SerialPort2 -VirtioSerialHostPort1 $BridgePort1 -VirtioSerialHostPort2 $BridgePort2 -BridgeHostListen -NetworkMode Socket | Out-Null
    Start-Sleep -Seconds $BootWaitSec
}

# ---------- step 5: provision + deploy ----------
if (-not $SkipProvision) {
    Write-Host '[5/7] provisioning nodes' -ForegroundColor Cyan
    & $provisionScript -Port $SerialPort1 -IpAddress $Ip1 -Sn $Sn1 -OutputFile (Join-Path $runDir 'provision-node1.txt') | Write-Host
    & $provisionScript -Port $SerialPort2 -IpAddress $Ip2 -Sn $Sn2 -OutputFile (Join-Path $runDir 'provision-node2.txt') | Write-Host
}
if (-not $SkipDeploy) {
    Write-Host '  deploying softbus_bridge' -ForegroundColor Cyan
    & $deployScript -Port $SerialPort1 -Binary $bridgeBin -RemoteName 'softbus_bridge' | Write-Host
    & $deployScript -Port $SerialPort2 -Binary $bridgeBin -RemoteName 'softbus_bridge' | Write-Host
}

# ---------- step 6: bridge up, then release the host ----------
Write-Host '[6/7] starting bridge on the guest 16550' -ForegroundColor Cyan
$started = @{}
foreach ($port in @($SerialPort1, $SerialPort2)) {
    $remote = 'killall -9 softbus_bridge 2>/dev/null; sleep 1; rm -f /tmp/br.log; (/root/softbus_bridge ' +
        $Tty + ' ' + $BridgeSeconds + ' > /tmp/br.log 2>&1 &); sleep 3; cat /tmp/br.log'
    $out = & $serialScript -Port $port -Command $remote -CommandDelayMs 2500 -ReadTimeoutSec 45 | Out-String
    Set-Content -LiteralPath (Join-Path $runDir "bridge-start-$port.log") -Value $out -Encoding utf8
    $started[$port] = ($out -match 'BRIDGE_CHANNEL')
    ($out -split "`n" | Where-Object { $_ -match 'BRIDGE_|SESSION_' }) | ForEach-Object { Write-Host "  [node $port] $($_.Trim())" }
}
if ($started.Values -contains $true) {
    Set-Content -LiteralPath $goFile -Value 'go' -Encoding ascii
    Write-Host '  channel open on at least one node - host frames released' -ForegroundColor Green
} else {
    Write-Host '  no node reported BRIDGE_CHANNEL; host will not send' -ForegroundColor Red
}

# ---------- step 7: verdict ----------
Write-Host '[7/7] waiting for the host side' -ForegroundColor Cyan
$verdictLimit = (Get-Date).AddSeconds(120)
while (-not $listener.HasExited -and (Get-Date) -lt $verdictLimit) {
    Start-Sleep -Seconds 5
}
if (-not $listener.HasExited) { Stop-Process -Id $listener.Id -Force -ErrorAction SilentlyContinue }
# Wait for the process to flush, then parse with retries. The result file appears the
# instant python opens it, so a single read can catch it mid-write and turn a healthy
# channel into a red verdict (measured 2026-09-16 12:32: the round trip was proven on
# both nodes while this script still reported BRIDGE_CHANNEL_FAILED).
$listener.WaitForExit(30000) | Out-Null
Get-TextShared $hostLog | Write-Host
$hostJson = $null
$parseLimit = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $parseLimit) {
    if (Test-Path -LiteralPath $hostResult) {
        try {
            $parsed = Get-Content -LiteralPath $hostResult -Raw | ConvertFrom-Json
            if ($parsed) { $hostJson = $parsed; break }
        } catch { }
    }
    Start-Sleep -Seconds 2
}
$ok = $false
if ($hostJson) {
    $hostJson | ConvertTo-Json -Depth 6 | Write-Host
    # A devices answer is the product contract for liveness (dsoftbus.py discover());
    # hello is fire-and-forget and is never acked, so it cannot be the criterion.
    $ok = @($hostJson | Where-Object { $_.discover_reply -ne $null }).Count -gt 0
} else {
    Write-Host 'host result file missing or unparsable' -ForegroundColor Red
}

Write-Host '--- guest bridge logs ---' -ForegroundColor Cyan
foreach ($port in @($SerialPort1, $SerialPort2)) {
    $out = & $serialScript -Port $port -Command 'cat /tmp/br.log' -CommandDelayMs 1500 -ReadTimeoutSec 25 | Out-String
    Set-Content -LiteralPath (Join-Path $runDir "bridge-log-$port.log") -Value $out -Encoding utf8
    ($out -split "`n" | Where-Object { $_ -match 'BRIDGE_|SESSION_' }) | ForEach-Object { Write-Host "  [node $port] $($_.Trim())" }
}

$verdict = if ($ok) { 'BRIDGE_CHANNEL_VERIFIED' } else { 'BRIDGE_CHANNEL_FAILED' }
Set-Content -LiteralPath (Join-Path $runDir 'verdict.txt') -Encoding utf8 -Value @("CHANNEL_OK=$ok", "VERDICT=$verdict")
Write-Host "VERDICT=$verdict" -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' })
if (-not $ok) { exit 1 }
