# 一条命令复现 L3：双节点启动 → 配置 → 部署 → 设备信任 → 定向链路 → 验收。
#
# 为什么需要这个脚本：
#   1. 设备信任状态存在 /data/data/deviceauth（initramfs），QEMU 一重启就没了，
#      所以「建群 + 加入」必须每次重跑，手工点一遍串口既慢又容易漏。
#   2. 上一轮的失败有一半来自手工步骤与假失败（ps 截断、被动端提前退出、端口猜错）。
#      把顺序固化成脚本，才能把「DSoftBus 不工作」和「操作姿势不对」区分开。
#
# 用法：
#   .\run_qemu_l3.ps1 -DryRun         # 只打印将要做什么
#   .\run_qemu_l3.ps1                 # 完整跑一遍并在结束时关掉节点
#   .\run_qemu_l3.ps1 -KeepRunning    # 跑完保留节点，便于继续做发现实验
#   .\run_qemu_l3.ps1 -SkipProvision -SkipDeploy -KeepRunning   # 复用已配置好的节点
#   .\run_qemu_l3.ps1 -Stop           # 只停止 session.json 里记录的节点

[CmdletBinding()]
param(
    [string]$ImageDir = 'D:\oee-img',
    [string]$Qemu = $env:QEMU_SYSTEM_AARCH64,
    [string]$Kernel = 'D:\oee-img\zImage-20240807202916',
    [string]$Rootfs = 'D:\oee-img\openeuler-image-qemu-aarch64-20240807202916.rootfs.cpio.gz',
    [ValidateSet('Socket', 'Multicast')]
    [string]$NetworkMode = 'Socket',
    [int]$SocketPort = 12345,
    [int]$SerialPort1 = 12346,
    [int]$SerialPort2 = 12347,
    [int]$BootWaitSec = 25,
    [string]$Node1Ip = '192.168.10.2',
    [string]$Node2Ip = '192.168.10.3',
    [string]$Node1Sn = 'OHCOBID-NODE-1',
    [string]$Node2Sn = 'OHCOBID-NODE-2',
    # Leave empty to let provision_qemu_node.ps1 generate a random guest root
    # password; a hard-coded default does not belong in a committed script.
    [string]$Password = '',
    [int]$JoinWaitSec = 60,
    [switch]$SkipProvision,
    [switch]$SkipDeploy,
    # DSoftBus on this image sends its discovery requests to 0.0.0.0, which the
    # kernel can only route through loopback. The fixbind shim rewrites that
    # destination to the subnet broadcast; without it CoAP discovery never
    # leaves eth0. Disable only for a deliberate A/B comparison.
    [switch]$NoShim,
    [switch]$KeepRunning,
    [switch]$Stop,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$pairScript = Join-Path $PSScriptRoot 'run_qemu_pair.ps1'
$serialScript = Join-Path $PSScriptRoot 'send_qemu_serial.ps1'
$provisionScript = Join-Path $PSScriptRoot 'provision_qemu_node.ps1'
$deployScript = Join-Path $PSScriptRoot 'deploy_qemu_probe.ps1'
$verifyScript = Join-Path $PSScriptRoot 'verify_qemu_l3.py'
$hichain = Join-Path $PSScriptRoot 'bin\hichain_pair'
$probe = Join-Path $PSScriptRoot 'bin\softbus_probe'
$shim = Join-Path $PSScriptRoot 'bin\fixbind.so'

if ($Stop) {
    & $pairScript -Stop
    exit 0
}

$needsBuild = -not $SkipDeploy
if ($needsBuild) {
    foreach ($artifact in @($hichain, $probe)) {
        if (-not (Test-Path -LiteralPath $artifact -PathType Leaf)) {
            throw "Missing $artifact. Run build_pair_zig.ps1 / build_probe_zig.ps1 first."
        }
    }
}

if ($DryRun) {
    Write-Host '--- step 1: start QEMU pair ---' -ForegroundColor Cyan
    & $pairScript -ImageDir $ImageDir -Kernel $Kernel -Rootfs $Rootfs -NetworkMode $NetworkMode `
        -SocketPort $SocketPort -SerialPort1 $SerialPort1 -SerialPort2 $SerialPort2 -DryRun
    Write-Host '--- step 2: provision (IP / SN / softbus_server_main) ---' -ForegroundColor Cyan
    Write-Host "  node1 $Node1Ip  SN=$Node1Sn   node2 $Node2Ip  SN=$Node2Sn"
    Write-Host '--- step 3: deploy hichain_pair + softbus_probe (sha256 verified) ---' -ForegroundColor Cyan
    Write-Host '--- step 4: device trust ---' -ForegroundColor Cyan
    Write-Host '  node1: /root/hichain_pair host        -> GROUP_ID'
    Write-Host '  node2: /root/hichain_pair join <groupId> <node1-ip> <auth-port>'
    Write-Host '--- step 5: directed chain ---' -ForegroundColor Cyan
    Write-Host '  node1: /root/softbus_probe server'
    Write-Host '  node2: /root/softbus_probe <node1-ip> <auth-port>'
    Write-Host '--- step 6: verify_qemu_l3.py -> l3-report.json ---' -ForegroundColor Cyan
    exit 0
}

function Invoke-Node {
    param(
        [Parameter(Mandatory)][int]$Port,
        [Parameter(Mandatory)][string[]]$Command,
        [string]$OutputFile,
        [int]$CommandDelayMs = 1500,
        [int]$ReadTimeoutSec = 40,
        [switch]$NoMarker
    )
    $arguments = @{
        Port = $Port
        Command = $Command
        CommandDelayMs = $CommandDelayMs
        ReadTimeoutSec = $ReadTimeoutSec
    }
    if ($OutputFile) { $arguments.OutputFile = $OutputFile }
    if ($NoMarker) { $arguments.NoCompletionMarker = $true }
    return (& $serialScript @arguments | Out-String)
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$runDir = Join-Path $PSScriptRoot "evidence\qemu-runs\run-$stamp"
New-Item -ItemType Directory -Force -Path $runDir | Out-Null
Write-Host "Evidence directory: $runDir" -ForegroundColor Cyan

# ---------- step 1: start the pair ----------
Write-Host '[1/6] starting QEMU pair' -ForegroundColor Cyan
& $pairScript -ImageDir $ImageDir -Kernel $Kernel -Rootfs $Rootfs -NetworkMode $NetworkMode `
    -SocketPort $SocketPort -SerialPort1 $SerialPort1 -SerialPort2 $SerialPort2 | Out-Null
Start-Sleep -Seconds $BootWaitSec

# ---------- step 2: provision ----------
if (-not $SkipProvision) {
    Write-Host '[2/6] provisioning nodes (IP / SN / DSoftBus service)' -ForegroundColor Cyan
    $provisionArgs = @(
        @{ Port = $SerialPort1; IpAddress = $Node1Ip; Sn = $Node1Sn },
        @{ Port = $SerialPort2; IpAddress = $Node2Ip; Sn = $Node2Sn }
    )
    for ($i = 0; $i -lt $provisionArgs.Count; $i++) {
        $target = $provisionArgs[$i]
        $arguments = @{
            Port = $target.Port
            IpAddress = $target.IpAddress
            Sn = $target.Sn
            OutputFile = (Join-Path $runDir ("node$($i + 1)-provision.log"))
        }
        if ($Password) { $arguments.Password = $Password }
        & $provisionScript @arguments | Write-Host
    }
} else {
    Write-Host '[2/6] provisioning skipped' -ForegroundColor Yellow
}

# ---------- step 3: deploy ----------
if (-not $SkipDeploy) {
    Write-Host '[3/6] deploying binaries' -ForegroundColor Cyan
    foreach ($target in @(
        @{ Port = $SerialPort1; Bin = $hichain; Name = 'hichain_pair' },
        @{ Port = $SerialPort2; Bin = $hichain; Name = 'hichain_pair' },
        @{ Port = $SerialPort1; Bin = $probe; Name = 'softbus_probe' },
        @{ Port = $SerialPort2; Bin = $probe; Name = 'softbus_probe' },
        @{ Port = $SerialPort1; Bin = $shim; Name = 'fixbind.so' },
        @{ Port = $SerialPort2; Bin = $shim; Name = 'fixbind.so' }
    )) {
        & $deployScript -Port $target.Port -Binary $target.Bin -RemoteName $target.Name `
            -OutputFile (Join-Path $runDir ("deploy-$($target.Port)-$($target.Name).log")) |
            Select-String 'Match' | Write-Host
    }
} else {
    Write-Host '[3/6] deploy skipped' -ForegroundColor Yellow
}

# ---------- step 3b: restart DSoftBus under the discovery shim ----------
if (-not $NoShim) {
    Write-Host '[3b/6] restarting DSoftBus with the fixbind shim' -ForegroundColor Cyan
    foreach ($port in @($SerialPort1, $SerialPort2)) {
        Invoke-Node -Port $port -NoMarker -CommandDelayMs 2500 -ReadTimeoutSec 12 -Command @(
            'killall -9 softbus_server_main 2>/dev/null; sleep 2; LD_PRELOAD=/root/fixbind.so softbus_server_main > /tmp/softbus_server.log 2>&1 &'
        ) | Out-Null
    }
    Start-Sleep -Seconds 8
} else {
    Write-Host '[3b/6] shim disabled (-NoShim): CoAP discovery is expected to fail' -ForegroundColor Yellow
}

# ---------- step 4: device trust ----------
Write-Host '[4/6] establishing device trust (hichain P2P group)' -ForegroundColor Cyan

# The auth-session port is the one DSoftBus advertises for CONNECTION_ADDR_ETH. Until CoAP
# discovery works we read it off the server log: the module=1 listener is the one hichain's
# OpenAuthSession reaches (verified 2026-09-15 on port 42817).
$listenerText = Invoke-Node -Port $SerialPort1 -Command 'grep StartBaseListener /tmp/softbus_server.log' `
    -OutputFile (Join-Path $runDir 'node1-listeners.log')
Write-Host $listenerText.Trim()
$authPort = ''
$moduleOne = [regex]::Match($listenerText, 'fd = (\d+), module = 1')
if ($moduleOne.Success) {
    $authPort = $moduleOne.Groups[1].Value
} else {
    $anyListener = [regex]::Match($listenerText, 'fd = (\d+), module = \d+')
    if ($anyListener.Success) {
        $authPort = $anyListener.Groups[1].Value
        Write-Warning 'module = 1 listener not found; falling back to the first listener port.'
    }
}
if (-not $authPort) { throw 'Could not determine the node1 auth session port from the server log.' }
Write-Host "node1 auth session port: $authPort" -ForegroundColor Green

Invoke-Node -Port $SerialPort1 -Command '/root/hichain_pair host > /tmp/hichain_host.log 2>&1 &' | Out-Null
$groupId = ''
for ($i = 0; $i -lt 15 -and -not $groupId; $i++) {
    Start-Sleep -Seconds 2
    $hostLog = Invoke-Node -Port $SerialPort1 -Command 'cat /tmp/hichain_host.log'
    $match = [regex]::Match($hostLog, 'GROUP_ID=([0-9A-Fa-f]{64})')
    if ($match.Success) { $groupId = $match.Groups[1].Value }
}
if (-not $groupId) { throw 'The host node never reported a group id; see the serial log.' }
Write-Host "groupId: $groupId" -ForegroundColor Green

$joinLog = Join-Path $runDir 'node2-hichain-join.log'
Invoke-Node -Port $SerialPort2 -NoMarker -ReadTimeoutSec $JoinWaitSec `
    -Command "/root/hichain_pair join $groupId $Node1Ip $authPort; echo JOIN_EOF" `
    -OutputFile $joinLog -CommandDelayMs 3000 | Out-Null
$hostFinalLog = Invoke-Node -Port $SerialPort1 -Command 'cat /tmp/hichain_host.log' `
    -OutputFile (Join-Path $runDir 'node1-hichain-host.log')

# ---------- step 5: directed chain ----------
Write-Host '[5/6] opening a session and passing one directed message' -ForegroundColor Cyan
Invoke-Node -Port $SerialPort1 -Command '/root/softbus_probe server > /tmp/probe1.log 2>&1 &' | Out-Null
Start-Sleep -Seconds 3
$activeLog = Join-Path $runDir 'node2-probe-active.log'
Invoke-Node -Port $SerialPort2 -NoMarker -ReadTimeoutSec 80 `
    -Command "/root/softbus_probe $Node1Ip $authPort; echo PROBE_EOF" `
    -OutputFile $activeLog -CommandDelayMs 3000 | Out-Null
$serverLog = Join-Path $runDir 'node1-probe-server.log'
Invoke-Node -Port $SerialPort1 -NoMarker -ReadTimeoutSec 30 `
    -Command 'cat /tmp/probe1.log; echo PROBE_EOF' `
    -OutputFile $serverLog -CommandDelayMs 2500 | Out-Null

# ---------- step 6: verify ----------
Write-Host '[6/6] verifying evidence' -ForegroundColor Cyan
$reportPath = Join-Path $runDir 'l3-report.json'
python $verifyScript --join-log $joinLog --host-log (Join-Path $runDir 'node1-hichain-host.log') `
    --active-log $activeLog --server-log $serverLog --out $reportPath
$verified = $LASTEXITCODE -eq 0

Get-Content -LiteralPath $activeLog | Select-String 'JOIN_DONE|SESSION_OPENED|SEND_|RECEIVED|RESULT ' | Write-Host
Get-Content -LiteralPath $serverLog | Select-String 'SESSION_OPENED|RECEIVED' | Write-Host

if (-not $KeepRunning) {
    Write-Host 'stopping the node pair (use -KeepRunning to keep it alive)' -ForegroundColor Cyan
    & $pairScript -Stop
}

Write-Host @"

L3 orchestration finished.
  evidence : $runDir
  report   : $reportPath
  verified : $verified   (device trust + directed chain; CoAP discovery is reported separately)

If verified is False, read the report before touching any status document.
"@ -ForegroundColor Yellow

if (-not $verified) { exit 1 }
