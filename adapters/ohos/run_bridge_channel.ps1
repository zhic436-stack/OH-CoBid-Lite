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
    [switch]$SendTest,
    [switch]$SkipTrust,
    [switch]$SkipShim,
    [switch]$ProbeAb,
    [int]$JoinWaitSec = 60,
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
# --- stale-artifact guard -----------------------------------------------------
# This harness deploys bin/softbus_bridge, a PREBUILT artifact. Editing
# softbus_bridge.c without rebuilding would silently deploy the old binary, and a
# fixed bug would look unfixed -- a false negative that is much harder to notice
# than a crash. Refuse to run when the source is newer, and print the rebuild line.
$bridgeSrc = Join-Path $PSScriptRoot 'softbus_bridge.c'
if ((Test-Path -LiteralPath $bridgeSrc) -and (Test-Path -LiteralPath $bridgeBin)) {
    $srcItem = Get-Item -LiteralPath $bridgeSrc
    $binItem = Get-Item -LiteralPath $bridgeBin
    if ($srcItem.LastWriteTime -gt $binItem.LastWriteTime) {
        $rebuild = '& "' + (Join-Path $PSScriptRoot 'build_probe_zig.ps1') + '" -Source "' + $bridgeSrc + '" -Output "' + $bridgeBin + '"'
        throw ('STALE BRIDGE BINARY: softbus_bridge.c is newer than the deployed artifact, so the run would test the OLD code. source=' + $srcItem.LastWriteTime + ' binary=' + $binItem.LastWriteTime + ' | rebuild with: ' + $rebuild)
    }
    Write-Host ('  bridge artifact is current (built ' + $binItem.LastWriteTime + ', ' + $binItem.Length + ' bytes)') -ForegroundColor DarkGray
} else {
    Write-Host '  WARNING: cannot verify bridge artifact freshness (missing source or binary)' -ForegroundColor Yellow
}
$hichainBin = Join-Path (Join-Path $PSScriptRoot 'bin') 'hichain_pair'
$fixbindBin = Join-Path (Join-Path $PSScriptRoot 'bin') 'fixbind.so'
$probeBin = Join-Path (Join-Path $PSScriptRoot 'bin') 'softbus_probe'
$hostLog = Join-Path $runDir 'host-bridge.log'
$hostErr = Join-Path $runDir 'host-bridge.err.log'
$hostResult = Join-Path $runDir 'host-bridge.json'

function Test-TcpPortFree([int]$Port) {
    $probe = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port)
    try { $probe.Start(); return $true } catch { return $false } finally { $probe.Stop() }
}

# --- 2026-10-06 H2 修复：PS 5.1 的 Start-Process 在环境里同时存在大小写变体键（NO_PROXY / no_proxy）
# 时会抛 ArgumentException（Item has already been added），QEMU/桥接进程因此永远起不来。
# 这里只在本进程内移除重复的小写变体（这些子进程不需要代理变量），不改其它行为。
try { [Environment]::SetEnvironmentVariable('no_proxy', $null, 'Process') } catch { }
try { [Environment]::SetEnvironmentVariable('no_proxy_upper', $null, 'Process') } catch { }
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
$listenerArgs = @($hostScript, '--port', $BridgePort1, '--port', $BridgePort2,
    '--go-file', $goFile, '--seconds', $BridgeSeconds, '--out', $hostResult)
if ($SendTest) { $listenerArgs += '--send-test' }
$listener = Start-Process -FilePath $Python -PassThru -WindowStyle Hidden -ArgumentList $listenerArgs -RedirectStandardOutput $hostLog -RedirectStandardError $hostErr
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
    Write-Host '  deploying hichain_pair' -ForegroundColor Cyan
    & $deployScript -Port $SerialPort1 -Binary $hichainBin -RemoteName 'hichain_pair' | Write-Host
    & $deployScript -Port $SerialPort2 -Binary $hichainBin -RemoteName 'hichain_pair' | Write-Host
    Write-Host '  deploying fixbind.so' -ForegroundColor Cyan
    & $deployScript -Port $SerialPort1 -Binary $fixbindBin -RemoteName 'fixbind.so' | Write-Host
    & $deployScript -Port $SerialPort2 -Binary $fixbindBin -RemoteName 'fixbind.so' | Write-Host
    if ($ProbeAb) {
        Write-Host '  deploying softbus_probe (A/B control)' -ForegroundColor Cyan
        & $deployScript -Port $SerialPort1 -Binary $probeBin -RemoteName 'softbus_probe' | Write-Host
    }
}

# ---------- step 3b: restart DSoftBus under the discovery shim ----------
# Mirrors run_qemu_l3.ps1 step 3b. Without it JoinLNN answers -8997 even though the
# hichain group join succeeded (measured 2026-09-16: PAIR_JOIN_RESULT result=0 in the
# join log, yet BRIDGE_JOIN_FAILED result=-8997) - this image sends its connection
# requests to 0.0.0.0 unless the shim rewrites them to the subnet broadcast.
if (-not $SkipShim) {
    Write-Host '  restarting DSoftBus under the fixbind shim' -ForegroundColor Cyan
    foreach ($port in @($SerialPort1, $SerialPort2)) {
        & $serialScript -Port $port -Command 'killall -9 softbus_server_main 2>/dev/null; sleep 2; LD_PRELOAD=/root/fixbind.so softbus_server_main > /tmp/softbus_server.log 2>&1 &' -CommandDelayMs 2500 -ReadTimeoutSec 12 | Out-Null
    }
    Start-Sleep -Seconds 8
}

# ---------- step 5b: device trust ----------
# JoinLNN answers -8997 (SOFTBUS_INVALID_PARAM) until a hichain group exists, so the
# cross-device send cannot work on a pair that never established trust: measured
# 2026-09-16, BRIDGE_JOIN_REQUEST result=0 then BRIDGE_JOIN_FAILED result=-8997.
# Same sequence as run_qemu_l3.ps1 step 4.
if (-not $SkipTrust) {
    Write-Host '  establishing device trust (hichain P2P group)' -ForegroundColor Cyan
    # The listener line can land a little after "softbus framework init success", so poll
    # instead of reading once: a single early read failed with "could not determine the
    # node1 auth session port" (measured 2026-09-16).
    $listenerText = ''
    for ($i = 0; $i -lt 15 -and -not $listenerText; $i++) {
        $probeText = & $serialScript -Port $SerialPort1 -Command 'grep StartBaseListener /tmp/softbus_server.log' -CommandDelayMs 1200 -ReadTimeoutSec 25 | Out-String
        if ($probeText -match 'module') { $listenerText = $probeText } else { Start-Sleep -Seconds 2 }
    }
    Set-Content -LiteralPath (Join-Path $runDir 'node1-listeners.log') -Value $listenerText -Encoding utf8
    if (-not $listenerText) {
        # Keep the reason on disk: an empty grep is not evidence, the log tail is.
        $tail = & $serialScript -Port $SerialPort1 -Command 'ls -l /tmp/softbus_server.log; tail -20 /tmp/softbus_server.log' -CommandDelayMs 1200 -ReadTimeoutSec 25 | Out-String
        Set-Content -LiteralPath (Join-Path $runDir 'node1-softbus-tail.log') -Value $tail -Encoding utf8
        throw 'could not determine the node1 auth session port; see node1-softbus-tail.log'
    }
    $authPort = ''
    $moduleOne = [regex]::Match($listenerText, 'fd = ([0-9]+), module = 1')
    if ($moduleOne.Success) {
        $authPort = $moduleOne.Groups[1].Value
    } else {
        $anyListener = [regex]::Match($listenerText, 'fd = ([0-9]+), module = [0-9]+')
        if ($anyListener.Success) { $authPort = $anyListener.Groups[1].Value }
    }
    if (-not $authPort) { throw 'could not determine the node1 auth session port from the server log' }
    Write-Host "  node1 auth session port: $authPort" -ForegroundColor Green

    # Both ends need it: L3's working directed chain hands the peer its AUTH SESSION PORT
    # (the module=1 listener), never 5684. JoinLNN answers -8997
    # (SOFTBUS_AUTH_SYNC_DEVID_FAILED) when it knocks on the wrong port - see WORKLOG
    # line 2452 and run_qemu_l3.ps1 step 5.
    $listenerText2 = ''
    for ($i = 0; $i -lt 15 -and -not $listenerText2; $i++) {
        $probeText2 = & $serialScript -Port $SerialPort2 -Command 'grep StartBaseListener /tmp/softbus_server.log' -CommandDelayMs 1200 -ReadTimeoutSec 25 | Out-String
        if ($probeText2 -match 'module') { $listenerText2 = $probeText2 } else { Start-Sleep -Seconds 2 }
    }
    Set-Content -LiteralPath (Join-Path $runDir 'node2-listeners.log') -Value $listenerText2 -Encoding utf8
    $authPort2 = ''
    $m2 = [regex]::Match($listenerText2, 'fd = ([0-9]+), module = 1')
    if ($m2.Success) { $authPort2 = $m2.Groups[1].Value } else {
        $mA2 = [regex]::Match($listenerText2, 'fd = ([0-9]+), module = [0-9]+')
        if ($mA2.Success) { $authPort2 = $mA2.Groups[1].Value }
    }
    if (-not $authPort2) { throw 'could not determine the node2 auth session port' }
    Write-Host "  node2 auth session port: $authPort2" -ForegroundColor Green
    $authPort1 = $authPort

    & $serialScript -Port $SerialPort1 -Command '/root/hichain_pair host > /tmp/hichain_host.log 2>&1 &' -CommandDelayMs 1000 -ReadTimeoutSec 12 | Out-Null
    $groupId = ''
    for ($i = 0; $i -lt 15 -and -not $groupId; $i++) {
        Start-Sleep -Seconds 2
        $hostLog = & $serialScript -Port $SerialPort1 -Command 'cat /tmp/hichain_host.log' -CommandDelayMs 1200 -ReadTimeoutSec 20 | Out-String
        $match = [regex]::Match($hostLog, 'GROUP_ID=([0-9A-Fa-f]{64})')
        if ($match.Success) { $groupId = $match.Groups[1].Value }
    }
    if (-not $groupId) { throw 'the host node never reported a group id; see node1-hichain-host.log' }
    Write-Host "  groupId: $groupId" -ForegroundColor Green

    & $serialScript -Port $SerialPort2 -Attempts 1 -Command "/root/hichain_pair join $groupId $Ip1 $authPort; echo JOIN_EOF" -CommandDelayMs 3000 -ReadTimeoutSec $JoinWaitSec | Out-File -Encoding utf8 (Join-Path $runDir 'node2-hichain-join.log')
    & $serialScript -Port $SerialPort1 -Command 'cat /tmp/hichain_host.log' -CommandDelayMs 1200 -ReadTimeoutSec 20 | Out-File -Encoding utf8 (Join-Path $runDir 'node1-hichain-host.log')
    # Verify the join instead of assuming it: a failed trust produced a confusing
    # -8997 three layers later (measured 2026-09-16).
    $joinText = Get-Content -LiteralPath (Join-Path $runDir 'node2-hichain-join.log') -Raw
    if ($joinText -notmatch 'PAIR_JOIN_RESULT operation=3 result=0') {
        throw 'hichain join did not report PAIR_JOIN_RESULT result=0; see node2-hichain-join.log'
    }
    Write-Host '  device trust verified (PAIR_JOIN_RESULT result=0)' -ForegroundColor Green
}

# ---------- step 5c: probe A/B ----------
# The bridge's JoinLNN callback answers -8997 while softbus_probe's answered 0 in L3 under
# the same trust + shim conditions. Running the probe on THIS pair, immediately before the
# bridge starts, is the one experiment that splits "my orchestration environment is wrong"
# from "the bridge code is wrong": same nodes, same order, different caller.
if ($ProbeAb) {
    Write-Host '  A/B: softbus_probe on node1 toward the peer (known-good caller)' -ForegroundColor Cyan
    & $serialScript -Port $SerialPort1 -Command ('/root/softbus_probe ' + $Ip2 + ' ' + $authPort2 + ' > /tmp/probe_ab.log 2>&1 &') -CommandDelayMs 1000 -ReadTimeoutSec 12 | Out-Null
    Start-Sleep -Seconds 40
    $probeLog = & $serialScript -Port $SerialPort1 -Command 'grep -E "JOIN_REQUEST|JOIN_DONE|OPEN_SESSION|SESSION_OPENED" /tmp/probe_ab.log' -CommandDelayMs 1500 -ReadTimeoutSec 25 | Out-String
    Set-Content -LiteralPath (Join-Path $runDir 'probe-ab-node1.log') -Value $probeLog -Encoding utf8
    $probeJoin = [regex]::Match($probeLog, 'JOIN_DONE networkId=S* result=(-?[0-9]+)')
    if ($probeJoin.Success) {
        Write-Host "  A/B result: softbus_probe JOIN_DONE result=$($probeJoin.Groups[1].Value)" -ForegroundColor Yellow
    } else {
        Write-Host '  A/B result: softbus_probe produced no JOIN_DONE line (see probe-ab-node1.log)' -ForegroundColor Red
    }
}

# ---------- step 6: bridge up, then release the host ----------
Write-Host '[6/7] starting bridge on the guest 16550' -ForegroundColor Cyan
$started = @{}
# Start the PEER side first and leave a gap before the active side. softbus_probe's own
# comment records the reason: "the passive side has to outlive the active side's JoinLNN +
# OpenSession sequence", and L3's directed chain starts node2's server first for the same
# reason. Starting both bridges at once made every JoinLNN answer -8997 (measured
# 2026-09-16, including the softbus_probe control on the same pair).
foreach ($port in @($SerialPort2, $SerialPort1)) {
    # Each node is told where the peer is, so its bridge can JoinLNN/OpenSession to it.
    $peerIp = if ($port -eq $SerialPort1) { $Ip2 } else { $Ip1 }
    $peerAuthPort = if ($port -eq $SerialPort1) { $authPort2 } else { $authPort1 }
    Write-Host "  [node $port] peer=$peerIp authPort=$peerAuthPort" -ForegroundColor DarkGray
    $remote = 'killall -9 softbus_bridge 2>/dev/null; sleep 1; rm -f /tmp/br.log; (/root/softbus_bridge ' +
        $Tty + ' ' + $BridgeSeconds + ' ' + $peerIp + ' ' + $peerAuthPort + ' > /tmp/br.log 2>&1 &); sleep 3; cat /tmp/br.log'
    $out = & $serialScript -Port $port -Command $remote -CommandDelayMs 2500 -ReadTimeoutSec 45 | Out-String
    Set-Content -LiteralPath (Join-Path $runDir "bridge-start-$port.log") -Value $out -Encoding utf8
    $started[$port] = ($out -match 'BRIDGE_CHANNEL')
    # Show EVERY line, not a whitelist. Hiding is the more dangerous default here:
    # the old filter matched only BRIDGE_/SESSION_/RECEIVED, so it silently dropped
    # CALLBACK_ENTER / CALLBACK_BODY / TTY_FORWARD_ATTEMPT and a healthy callback
    # looked absent (2026-09-16 19:45 run). The full text also goes to
    # bridge-start-$port.log, so the console view was pure loss, never safety.
    ($out -split "`n" | Where-Object { $_.Trim().Length -gt 0 }) | ForEach-Object { Write-Host "  [node $port] $($_.Trim())" }
    if ($port -eq $SerialPort2) {
        Write-Host '  letting the peer bus settle before the active side joins' -ForegroundColor DarkGray
        Start-Sleep -Seconds 10
    }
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
Write-Host '--- guest bridge logs ---' -ForegroundColor Cyan
$guestLogs = @{}
foreach ($port in @($SerialPort1, $SerialPort2)) {
    $out = & $serialScript -Port $port -Command 'cat /tmp/br.log' -CommandDelayMs 1500 -ReadTimeoutSec 25 | Out-String
    Set-Content -LiteralPath (Join-Path $runDir "bridge-log-$port.log") -Value $out -Encoding utf8
    $guestLogs[$port] = $out
    # Show EVERY line, not a whitelist: the old 'BRIDGE_|SESSION_|RECEIVED' filter
    # silently dropped CALLBACK_ENTER / CALLBACK_BODY / TTY_FORWARD_ATTEMPT and made a
    # healthy callback look absent. The full text is also saved to bridge-log-$port.log.
    ($out -split "`n" | Where-Object { $_.Trim().Length -gt 0 }) | ForEach-Object { Write-Host "  [node $port] $($_.Trim())" }
}

# --- evidence bundle: build identity -----------------------------------------
# A run directory must be able to prove WHICH artifact produced it, otherwise a
# result can be attributed to the wrong build (the same failure mode the stale-artifact
# guard covers on the binary side). Recorded per run, both ends, plus the repo state.
$buildIds = @()
foreach ($port in @($SerialPort1, $SerialPort2)) {
    $nodeNo = if ($port -eq $SerialPort1) { 1 } else { 2 }
    $m = [regex]::Match([string]$guestLogs[$port], 'BRIDGE_BUILD_ID=(\S+)')
    $buildIds += ('node{0}(port {1}) BRIDGE_BUILD_ID={2}' -f $nodeNo, $port, $(if ($m.Success) { $m.Groups[1].Value } else { 'MISSING' }))
}
$headSha = (& git -C $PSScriptRoot rev-parse HEAD 2>$null | Select-Object -First 1)
$dirtyCount = @(& git -C $PSScriptRoot status --porcelain 2>$null).Count
Set-Content -LiteralPath (Join-Path $runDir 'build_id.txt') -Encoding utf8 -Value (@($buildIds) + @(
    'repo HEAD=' + $headSha,
    'repo dirty_entries=' + $dirtyCount))
Write-Host ('  build identity: ' + ($buildIds -join ' | ') + ' HEAD=' + $headSha + ' dirty=' + $dirtyCount) -ForegroundColor DarkGray

# --- pre-registered criteria (declared 2026-09-16 BEFORE this run; not adjusted after) ---
# These six are the acceptance criteria for the payload-length fix. They are evaluated
# from independent counters on both sides of the channel: host-side (send_ack_ok,
# recv_frames, bad_frames) and guest-side (the bridge's own printf probes).
$criteriaLines = @()
$acked = $null; $received = $null; $badFrames = $null
$cbEnter = $null; $cbBody = $null; $fwdOk = $null; $results = $null
$ok = $false
if ($hostJson) {
    $hostJson | ConvertTo-Json -Depth 6 | Write-Host
    # A devices answer is the product contract for liveness (dsoftbus.py discover());
    # hello is fire-and-forget and is never acked, so it cannot be the criterion.
    if ($SendTest) {
        # Cross-device criterion, checked ACROSS ports: the sender's bridge acked the send
        # (bytes went onto the bus) AND some side logged a recv frame (they arrived). The
        # ack and the recv land on different channels, so a single-port test would always fail.
        $acked = @($hostJson | Where-Object { $_.send_ack_ok -eq $true }).Count
        $received = @($hostJson | Where-Object { @($_.recv_frames).Count -gt 0 }).Count
        $badFrames = 0
        foreach ($entry in $hostJson) { $badFrames += @($entry.bad_frames).Count }
        $guestText = (($guestLogs.Values | ForEach-Object { [string]$_ }) -join "`n")
        $cbEnter = ([regex]::Matches($guestText, 'CALLBACK_ENTER ')).Count
        $cbBody = ([regex]::Matches($guestText, 'CALLBACK_BODY result=ok')).Count
        $fwdOk = ([regex]::Matches($guestText, 'TTY_FORWARD_ATTEMPT [^\r\n]*result=0')).Count
        $results = [ordered]@{
            'OPEN_OK(send_ack=2)' = ($acked -eq 2)
            'CALLBACK_ENTER=2' = ($cbEnter -eq 2)
            'CALLBACK_BODY=2' = ($cbBody -eq 2)
            'TTY_FORWARD=2' = ($fwdOk -eq 2)
            'recv_frames=2' = ($received -eq 2)
            'bad_frames=0' = ($badFrames -eq 0)
        }
        Write-Host '--- pre-registered criteria ---' -ForegroundColor Yellow
        foreach ($key in $results.Keys) {
            $verdictText = if ($results[$key]) { 'PASS' } else { 'FAIL' }
            Write-Host ("  {0,-22} {1}" -f $key, $verdictText) -ForegroundColor $(if ($results[$key]) { 'Green' } else { 'Red' })
            $criteriaLines += ($key + '=' + $verdictText)
        }
        Write-Host "counters: send_acked=$acked recv_seen=$received bad_frames=$badFrames cb_enter=$cbEnter cb_body=$cbBody fwd_ok=$fwdOk" -ForegroundColor Yellow
        $script:crossAcked = $acked
        $script:crossReceived = $received
        $ok = -not ($results.Values -contains $false)
    } else {
        # Channel criterion: a devices answer is the product contract for liveness
        # (dsoftbus.py discover()); hello is fire-and-forget and is never acked.
        $ok = @($hostJson | Where-Object { $_.discover_reply -ne $null }).Count -gt 0
    }
} else {
    Write-Host 'host result file missing or unparsable' -ForegroundColor Red
}

# The guest-log collection used to sit here, i.e. AFTER the verdict had already been
# decided from host-side counters alone. It now runs before it, because the
# pre-registered criteria below include guest-side probes (CALLBACK_ENTER /
# CALLBACK_BODY / TTY_FORWARD_ATTEMPT). A verdict that cannot see its own probes
# reintroduces exactly the observability gap of 2026-09-16 19:45.

$verdict = if ($ok) { 'BRIDGE_CHANNEL_VERIFIED' } else { 'BRIDGE_CHANNEL_FAILED' }
Set-Content -LiteralPath (Join-Path $runDir 'verdict.txt') -Encoding utf8 -Value (@("CHANNEL_OK=$ok") + $criteriaLines + @("VERDICT=$verdict"))
# Same content, machine-readable, so downstream tooling never has to parse printf text.
$verdictObj = [ordered]@{
    verdict = $verdict
    channel_ok = $ok
    criteria = $results
    counters = [ordered]@{
        send_acked = $acked
        recv_seen = $received
        bad_frames = $badFrames
        cb_enter = $cbEnter
        cb_body = $cbBody
        fwd_ok = $fwdOk
    }
    build_ids = $buildIds
    repo_head = $headSha
    repo_dirty_entries = $dirtyCount
    run_dir = $runDir
    send_test = [bool]$SendTest
}
Set-Content -LiteralPath (Join-Path $runDir 'verdict.json') -Encoding utf8 -Value ($verdictObj | ConvertTo-Json -Depth 6)
Write-Host "VERDICT=$verdict" -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' })
if (-not $ok) { exit 1 }
