# Run one L4 G3 experiment through a prepared two-QEMU DSoftBus pair.
#
# Prerequisites are intentionally explicit: the QEMU pair must already be running,
# device trust must be established, and /root/softbus_bridge must be deployed. This
# script never kills global QEMU or Python processes, so it is safe in the shared
# workspace. Use the existing L3 provisioning flow to prepare a pair first.
[CmdletBinding()]
param(
    [int]$PeerAuthPort1 = 0,
    [int]$PeerAuthPort2 = 0,
    [string]$Ip1 = '192.168.10.2',
    [string]$Ip2 = '192.168.10.3',
    [int]$SerialPort1 = 12346,
    [int]$SerialPort2 = 12347,
    [int]$BridgePort1 = 19627,
    [int]$BridgePort2 = 19628,
    [string]$TransportConfig = '',
    [string]$Python = 'python',
    [string]$ResultName = '',
    [string]$OutputDir = 'results',
    [string]$EnvFile = '.env',
    [string]$Password = '',
    [string]$Model = '',
    [switch]$Real,
    [switch]$StartQemuPair,
    [int]$BootWaitSec = 35,
    [int]$WarmupEpochs = 2,
    [int]$BridgeSeconds = 1800
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
if (-not $TransportConfig) { $TransportConfig = Join-Path $PSScriptRoot 'l4_transport.json' }
if (-not $ResultName) { $ResultName = 'l4-dsoftbus-' + (Get-Date -Format 'yyyyMMdd-HHmmss') }

function Test-TcpPortFree([int]$Port) {
    $probe = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port)
    try { $probe.Start(); return $true } catch { return $false } finally { $probe.Stop() }
}

function Read-Shared([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return '' }
    try {
        $stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        $reader = New-Object System.IO.StreamReader($stream)
        $text = $reader.ReadToEnd(); $reader.Close(); $stream.Close(); return $text
    } catch { return '' }
}

if (-not (Test-Path -LiteralPath $TransportConfig)) { throw "transport config not found: $TransportConfig" }
foreach ($port in @($BridgePort1, $BridgePort2, 19527, 19528)) {
    if (-not (Test-TcpPortFree $port)) { throw "required relay port is occupied: $port" }
}
if (-not $StartQemuPair -and (Get-Process qemu-system-aarch64 -ErrorAction SilentlyContinue | Measure-Object).Count -lt 2) {
    throw 'expected a prepared two-QEMU pair; none was found'
}

$runDir = Join-Path (Join-Path (Join-Path $PSScriptRoot 'evidence') 'qemu-runs') ((Get-Date -Format 'yyyyMMdd-HHmmss') + '-l4')
New-Item -ItemType Directory -Path $runDir -ErrorAction Stop | Out-Null
$relayOut = Join-Path $runDir 'l4-relay.json'
$relayLog = Join-Path $runDir 'l4-relay.log'
$relayErr = Join-Path $runDir 'l4-relay.err.log'
$stopFile = Join-Path $runDir 'relay.stop'
$serial = Join-Path $PSScriptRoot 'send_qemu_serial.ps1'
$expect = Join-Path $PSScriptRoot 'expect_qemu_serial.ps1'
$pair = Join-Path $PSScriptRoot 'run_qemu_pair.ps1'
$provision = Join-Path $PSScriptRoot 'provision_qemu_node.ps1'
$deploy = Join-Path $PSScriptRoot 'deploy_qemu_probe.ps1'
$relay = Join-Path $root 'tools\l4_gateway_relay.py'
$runner = Join-Path $root 'tools\run_cross_device_g3.py'
$checker = Join-Path $root 'tools\check_l4_evidence.py'

$relayArgs = @($relay, '--transport-config', $TransportConfig,
    '--device', "qemu_node_1=$BridgePort1", '--device', "qemu_node_2=$BridgePort2",
    '--out', $relayOut, '--stop-file', $stopFile, '--seconds', $BridgeSeconds)
# --- 2026-10-06 H2 修复：PS 5.1 的 Start-Process 在环境里同时存在大小写变体键（NO_PROXY / no_proxy）
# 时会抛 ArgumentException（Item has already been added），QEMU/桥接进程因此永远起不来。
# 这里只在本进程内移除重复的小写变体（这些子进程不需要代理变量），不改其它行为。
try { [Environment]::SetEnvironmentVariable('no_proxy', $null, 'Process') } catch { }
try { [Environment]::SetEnvironmentVariable('no_proxy_upper', $null, 'Process') } catch { }
$relayProc = Start-Process -FilePath $Python -ArgumentList $relayArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $relayLog -RedirectStandardError $relayErr

function Invoke-NodeCommand([int]$Port, [string]$Command, [int]$ReadTimeoutSec = 20) {
    if ($Password) {
        $steps = @(
            'login:\s*$=>root',
            ("Password:\s*$=>" + $Password),
            ("[#\$].*$=>" + $Command)
        )
        return (& $expect -Port $Port -Step $steps -Secret @($Password) -ExpectTimeoutSec $ReadTimeoutSec -Prime | Out-String)
    }
    return (& $serial -Port $Port -Command $Command -CommandDelayMs 1000 -ReadTimeoutSec $ReadTimeoutSec | Out-String)
}

try {
    $listenLimit = (Get-Date).AddSeconds(15)
    while ((Read-Shared $relayLog) -notmatch 'L4_LISTEN') {
        if ($relayProc.HasExited -or (Get-Date) -gt $listenLimit) { throw "relay did not start: $(Read-Shared $relayErr)" }
        Start-Sleep -Milliseconds 300
    }

    if ($StartQemuPair) {
        # A fresh initramfs loses DSoftBus trust on each boot.  Use the canonical
        # per-node provisioning flow, which handles its one-time console password
        # setup without persisting or exposing it here.
        & $pair -NetworkMode Socket -SerialPort1 $SerialPort1 -SerialPort2 $SerialPort2 `
            -VirtioSerialHostPort1 $BridgePort1 -VirtioSerialHostPort2 $BridgePort2 -BridgeHostListen | Out-Null
        Start-Sleep -Seconds $BootWaitSec
        & $provision -Port $SerialPort1 -IpAddress $Ip1 -Sn '2' -OutputFile (Join-Path $runDir 'node1-provision.log') | Out-Null
        & $provision -Port $SerialPort2 -IpAddress $Ip2 -Sn '3' -OutputFile (Join-Path $runDir 'node2-provision.log') | Out-Null
        # Provisioning leaves each serial TTY at a root shell.  Subsequent commands
        # must not repeat a login sequence on a live shell.
        $Password = ''
        foreach ($target in @(
            @{ Port = $SerialPort1; File = 'softbus_bridge'; Name = 'softbus_bridge' },
            @{ Port = $SerialPort2; File = 'softbus_bridge'; Name = 'softbus_bridge' },
            @{ Port = $SerialPort1; File = 'hichain_pair'; Name = 'hichain_pair' },
            @{ Port = $SerialPort2; File = 'hichain_pair'; Name = 'hichain_pair' },
            @{ Port = $SerialPort1; File = 'fixbind.so'; Name = 'fixbind.so' },
            @{ Port = $SerialPort2; File = 'fixbind.so'; Name = 'fixbind.so' }
        )) {
            $binary = Join-Path (Join-Path $PSScriptRoot 'bin') $target.File
            if (-not (Test-Path -LiteralPath $binary)) { throw "required bridge artifact missing: $binary" }
            & $deploy -Port $target.Port -Binary $binary -RemoteName $target.Name -OutputFile (Join-Path $runDir ("deploy-$($target.Port)-$($target.Name).log")) | Out-Null
        }
        foreach ($port in @($SerialPort1, $SerialPort2)) {
            & $serial -Port $port -Command 'killall -9 softbus_server_main 2>/dev/null; sleep 2; LD_PRELOAD=/root/fixbind.so softbus_server_main > /tmp/softbus_server.log 2>&1 &' -CommandDelayMs 2500 -ReadTimeoutSec 12 | Out-Null
        }
        Start-Sleep -Seconds 8
        $listeners1 = Invoke-NodeCommand $SerialPort1 'grep StartBaseListener /tmp/softbus_server.log' 25
        $listeners2 = Invoke-NodeCommand $SerialPort2 'grep StartBaseListener /tmp/softbus_server.log' 25
        $m1 = [regex]::Match($listeners1, 'fd = ([0-9]+), module = 1')
        $m2 = [regex]::Match($listeners2, 'fd = ([0-9]+), module = 1')
        if (-not $m1.Success -or -not $m2.Success) { throw 'could not determine DSoftBus AUTH session ports' }
        $PeerAuthPort1 = [int]$m1.Groups[1].Value
        $PeerAuthPort2 = [int]$m2.Groups[1].Value
        Invoke-NodeCommand $SerialPort1 '/root/hichain_pair host > /tmp/l4_hichain_host.log 2>&1 &' 20 | Out-Null
        $groupId = ''
        for ($i = 0; $i -lt 15 -and -not $groupId; $i++) {
            Start-Sleep -Seconds 2
            $hostLog = Invoke-NodeCommand $SerialPort1 'cat /tmp/l4_hichain_host.log' 20
            $match = [regex]::Match($hostLog, 'GROUP_ID=([0-9A-Fa-f]{64})')
            if ($match.Success) { $groupId = $match.Groups[1].Value }
        }
        if (-not $groupId) { throw 'fresh node1 never reported a hichain group id' }
        $joinLog = Join-Path $runDir 'node2-hichain-join.log'
        & $serial -Port $SerialPort2 -Attempts 1 -Command "/root/hichain_pair join $groupId $Ip1 $PeerAuthPort1; echo JOIN_EOF" -CommandDelayMs 3000 -ReadTimeoutSec 60 | Out-File -Encoding utf8 $joinLog
        $join = Get-Content -LiteralPath $joinLog -Raw
        & $serial -Port $SerialPort1 -Command 'cat /tmp/l4_hichain_host.log' -CommandDelayMs 1200 -ReadTimeoutSec 20 | Out-File -Encoding utf8 (Join-Path $runDir 'node1-hichain-host.log')
        if ($join -notmatch 'PAIR_JOIN_RESULT operation=3 result=0') { throw 'fresh node2 hichain join did not pass' }
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'evidence\qemu-runs\session.json') -Destination (Join-Path $runDir 'qemu-session.json') -Force
    }
    if ($PeerAuthPort1 -le 0 -or $PeerAuthPort2 -le 0) { throw 'peer AUTH session ports are required' }

    # The guest bridges are started only after the relay owns both serial ports.
    Invoke-NodeCommand $SerialPort1 "killall -9 softbus_bridge 2>/dev/null; /root/softbus_bridge /dev/ttyS0 $BridgeSeconds $Ip2 $PeerAuthPort2 > /tmp/l4_bridge.log 2>&1 &" 20 | Out-Null
    Invoke-NodeCommand $SerialPort2 "killall -9 softbus_bridge 2>/dev/null; /root/softbus_bridge /dev/ttyS0 $BridgeSeconds $Ip1 $PeerAuthPort1 > /tmp/l4_bridge.log 2>&1 &" 20 | Out-Null

    $connectLimit = (Get-Date).AddSeconds(45)
    while (([regex]::Matches((Read-Shared $relayLog), '"event": "device_connected"').Count -lt 2)) {
        if ($relayProc.HasExited -or (Get-Date) -gt $connectLimit) { throw "both QEMU bridges did not connect: $(Read-Shared $relayLog) $(Read-Shared $relayErr)" }
        Start-Sleep -Milliseconds 500
    }

    $runArgs = @($runner, '--transport', 'dsoftbus', '--transport-config', $TransportConfig,
        '--name', $ResultName, '--output-dir', $OutputDir, '--trace-dir', (Join-Path $runDir 'l4-traces'), '--warmup-epochs', $WarmupEpochs)
    if ($Real) { $runArgs += @('--real', '--env-file', $EnvFile) }
    if ($Model) { $runArgs += @('--model', $Model) }
    & $Python @runArgs *>&1 | Tee-Object -FilePath (Join-Path $runDir 'l4-run.log')
    if ($LASTEXITCODE -ne 0) { throw "L4 runner failed with exit code $LASTEXITCODE" }
} finally {
    New-Item -ItemType File -Path $stopFile -Force | Out-Null
    Wait-Process -Id $relayProc.Id -Timeout 20 -ErrorAction SilentlyContinue
    if (-not $relayProc.HasExited) { throw 'relay did not stop after stop-file was created' }
    Invoke-NodeCommand $SerialPort1 'cat /tmp/l4_bridge.log' 25 | Out-File -Encoding utf8 (Join-Path $runDir 'node1-l4-bridge.log')
    Invoke-NodeCommand $SerialPort2 'cat /tmp/l4_bridge.log' 25 | Out-File -Encoding utf8 (Join-Path $runDir 'node2-l4-bridge.log')
}

$resultPath = Join-Path $OutputDir ($ResultName + '.json')
$verdict = & $Python $checker --result $resultPath --relay $relayOut --transport-config $TransportConfig --node-log (Join-Path $runDir 'node1-l4-bridge.log') --node-log (Join-Path $runDir 'node2-l4-bridge.log') --json
$verdictExitCode = $LASTEXITCODE
$verdictText = ($verdict -join [Environment]::NewLine) + [Environment]::NewLine
[System.IO.File]::WriteAllText((Join-Path $runDir 'l4-verdict.json'), $verdictText, [System.Text.UTF8Encoding]::new($false))
Write-Output $verdictText
if ($verdictExitCode -ne 0) { throw "L4 evidence verification failed; inspect $runDir" }
Write-Host "L4 evidence verified: $runDir" -ForegroundColor Green
