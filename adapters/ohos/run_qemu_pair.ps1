# 起两个 QEMU 实例，用 socket 网络连成虚拟二层，验证 DSoftBus 互相发现。
#
# 为什么用 -netdev socket 而不是 bridge：
#   Windows 上 QEMU 没有 Linux 的 bridge 后端，装 TAP 驱动又要管理员权限。
#   -netdev socket 是 QEMU 自带的：一个实例 listen、另一个 connect，
#   两者即构成一个虚拟二层网络——而 DSoftBus 的 CoAP 发现正需要二层广播。
#
# 用法：
#   .\run_qemu_pair.ps1 -DryRun
#   .\run_qemu_pair.ps1
#   .\run_qemu_pair.ps1 -Stop
#
# 前置镜像目录默认是 D:\oee-img，至少需要 zImage 与 *rootfs.cpio.gz。
# 若目录内有 qemu_image_manifest.json，脚本会校验其中声明的 SHA256。

[CmdletBinding()]
param(
    [string]$Qemu = $env:QEMU_SYSTEM_AARCH64,
    [string]$ImageDir = 'D:\oee-img',
    [string]$Kernel,
    [string]$Rootfs,
    [ValidateSet('Socket', 'Multicast')]
    [string]$NetworkMode = 'Multicast',
    [string]$MulticastAddress = '230.0.0.1',
    [int]$SocketPort = 12345,
    [int]$SerialPort1 = 12346,
    [int]$SerialPort2 = 12347,
    # Host-to-guest TCP forwarding. "-netdev socket" only wires the two guests to
    # each other, so the Python side (which runs on the Windows host) has no way to
    # reach a bridge inside a guest. Setting BridgeGuestPort plus one host port per
    # node adds a user-mode NIC with hostfwd, giving 127.0.0.1:<hostPort> -> guest.
    # The NIC is added last so it enumerates as eth1 and DSoftBus keeps binding eth0.
    [int]$BridgeGuestPort = 0,
    [int]$BridgeHostPort1 = 0,
    [int]$BridgeHostPort2 = 0,
    [string]$LogDir = (Join-Path $PSScriptRoot 'evidence\qemu-runs'),
    [switch]$DryRun,
    [switch]$Stop
)

$ErrorActionPreference = 'Stop'

function Assert-File([string]$Path, [string]$Label) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "$Label not found: $Path"
    }
}

# SHA256 with certutil/python fallbacks: Get-FileHash is not guaranteed to exist
# in this pwsh host, and its absence used to abort the launch before QEMU started.
. (Join-Path $PSScriptRoot 'hash_util.ps1')

function Test-RecordedProcess([object]$ProcessInfo) {
    $process = Get-Process -Id ([int]$ProcessInfo.pid) -ErrorAction SilentlyContinue
    if ($null -eq $process) {
        return $false
    }
    return $process.ProcessName -like 'qemu-system-aarch64*'
}

if (-not $Qemu) {
    $Qemu = 'C:\Program Files\qemu\qemu-system-aarch64.exe'
}
if (-not $Kernel) {
    $Kernel = Join-Path $ImageDir 'zImage'
}
if (-not $Rootfs) {
    $candidate = Get-ChildItem -LiteralPath $ImageDir -File -Filter '*rootfs.cpio.gz' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if ($null -eq $candidate) {
        throw "No *rootfs.cpio.gz found under $ImageDir"
    }
    $Rootfs = $candidate.FullName
}

$sessionPath = Join-Path $LogDir 'session.json'

if ($Stop) {
    if (-not (Test-Path -LiteralPath $sessionPath)) {
        Write-Host "No recorded QEMU session: $sessionPath"
        exit 0
    }

    $session = Get-Content -Raw -LiteralPath $sessionPath | ConvertFrom-Json
    foreach ($node in @($session.node1, $session.node2)) {
        if ($null -ne $node -and (Test-RecordedProcess $node)) {
            Stop-Process -Id ([int]$node.pid) -Force
            Write-Host "Stopped QEMU pid $($node.pid)"
        }
    }
    exit 0
}

Assert-File $Qemu 'QEMU binary'
Assert-File $Kernel 'Kernel image'
Assert-File $Rootfs 'Rootfs image'

$manifestPath = Join-Path $ImageDir 'qemu_image_manifest.json'
if (Test-Path -LiteralPath $manifestPath) {
    $manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
    foreach ($entry in @(
        @{ Path = $Kernel; Name = (Split-Path $Kernel -Leaf) },
        @{ Path = $Rootfs; Name = (Split-Path $Rootfs -Leaf) }
    )) {
        $expected = $manifest.files.($entry.Name).sha256
        if ($expected) {
            $actual = Get-FileSha256 $entry.Path
            if ($actual -ne $expected.ToLowerInvariant()) {
                throw "SHA256 mismatch for $($entry.Name): expected $expected, got $actual"
            }
        }
    }
}

if (Test-Path -LiteralPath $sessionPath) {
    $existing = Get-Content -Raw -LiteralPath $sessionPath | ConvertFrom-Json
    if ((Test-RecordedProcess $existing.node1) -or (Test-RecordedProcess $existing.node2)) {
        throw "A recorded QEMU session is still running. Use -Stop first: $sessionPath"
    }
}

$runStamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$runDir = Join-Path $LogDir $runStamp
$serial1 = Join-Path $runDir 'node1.serial.log'
$serial2 = Join-Path $runDir 'node2.serial.log'
$stderr1 = Join-Path $runDir 'node1.stderr.log'
$stderr2 = Join-Path $runDir 'node2.stderr.log'

$common = @(
    '-M', 'virt',
    '-m', '1G',
    '-cpu', 'cortex-a57',
    '-display', 'none',
    '-monitor', 'none',
    '-kernel', $Kernel,
    '-initrd', $Rootfs,
    '-append', 'console=ttyAMA0'
)

if ($NetworkMode -eq 'Multicast') {
    $net1 = @(
        '-chardev', "socket,id=serial0,host=127.0.0.1,port=$SerialPort1,server=on,wait=off,logfile=$serial1",
        '-serial', 'chardev:serial0',
        '-netdev', "socket,id=n1,mcast=${MulticastAddress}:$SocketPort",
        '-device', 'virtio-net-device,netdev=n1,mac=52:54:00:12:34:56'
    )
    $net2 = @(
        '-chardev', "socket,id=serial0,host=127.0.0.1,port=$SerialPort2,server=on,wait=off,logfile=$serial2",
        '-serial', 'chardev:serial0',
        '-netdev', "socket,id=n2,mcast=${MulticastAddress}:$SocketPort",
        '-device', 'virtio-net-device,netdev=n2,mac=52:54:00:12:34:57'
    )
} else {
    $net1 = @(
        '-chardev', "socket,id=serial0,host=127.0.0.1,port=$SerialPort1,server=on,wait=off,logfile=$serial1",
        '-serial', 'chardev:serial0',
        '-netdev', "socket,id=n1,listen=:$SocketPort",
        '-device', 'virtio-net-device,netdev=n1,mac=52:54:00:12:34:56'
    )
    $net2 = @(
        '-chardev', "socket,id=serial0,host=127.0.0.1,port=$SerialPort2,server=on,wait=off,logfile=$serial2",
        '-serial', 'chardev:serial0',
        '-netdev', "socket,id=n2,connect=127.0.0.1:$SocketPort",
        '-device', 'virtio-net-device,netdev=n2,mac=52:54:00:12:34:57'
    )
}

if ($BridgeGuestPort -gt 0) {
    if ($BridgeHostPort1 -gt 0) {
        $net1 += @(
            '-netdev', "user,id=u1,hostfwd=tcp:127.0.0.1:$BridgeHostPort1-:$BridgeGuestPort",
            '-device', 'virtio-net-device,netdev=u1,mac=52:54:00:12:34:58'
        )
    }
    if ($BridgeHostPort2 -gt 0) {
        $net2 += @(
            '-netdev', "user,id=u2,hostfwd=tcp:127.0.0.1:$BridgeHostPort2-:$BridgeGuestPort",
            '-device', 'virtio-net-device,netdev=u2,mac=52:54:00:12:34:59'
        )
    }
}

if ($DryRun) {
    Write-Host 'Node 1:'
    Write-Host ($Qemu + ' ' + (($common + $net1) -join ' '))
    Write-Host 'Node 2:'
    Write-Host ($Qemu + ' ' + (($common + $net2) -join ' '))
    exit 0
}

New-Item -ItemType Directory -Force -Path $runDir | Out-Null

Write-Host "Starting QEMU node 1 (socket listen :$SocketPort, serial :$SerialPort1)" -ForegroundColor Cyan
$p1 = Start-Process -FilePath $Qemu -ArgumentList ($common + $net1) -WindowStyle Hidden `
    -RedirectStandardError $stderr1 -PassThru
Start-Sleep -Seconds 3

if ($p1.HasExited) {
    throw "QEMU node 1 exited during startup. See $stderr1"
}

Write-Host "Starting QEMU node 2 (socket connect 127.0.0.1:$SocketPort, serial :$SerialPort2)" -ForegroundColor Cyan
$p2 = Start-Process -FilePath $Qemu -ArgumentList ($common + $net2) -WindowStyle Hidden `
    -RedirectStandardError $stderr2 -PassThru
Start-Sleep -Seconds 2

if ($p2.HasExited) {
    Stop-Process -Id $p1.Id -Force -ErrorAction SilentlyContinue
    throw "QEMU node 2 exited during startup. See $stderr2"
}

$session = [ordered]@{
    started_at = (Get-Date).ToString('o')
    kernel = $Kernel
    rootfs = $Rootfs
    rootfs_sha256 = (Get-FileSha256 $Rootfs)
    node1 = [ordered]@{
        pid = $p1.Id
        serial_port = $SerialPort1
        serial_log = $serial1
        stderr_log = $stderr1
    }
    node2 = [ordered]@{
        pid = $p2.Id
        serial_port = $SerialPort2
        serial_log = $serial2
        stderr_log = $stderr2
    }
}
$session | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 -LiteralPath $sessionPath

Write-Host @"

Both QEMU nodes are running. Session: $sessionPath

Node 1 serial: 127.0.0.1:$SerialPort1
Node 2 serial: 127.0.0.1:$SerialPort2

Configure each node with:
  node 1: ip addr add 192.168.10.2/24 dev eth0; ip link set eth0 up; echo 2 > /etc/SN
  node 2: ip addr add 192.168.10.3/24 dev eth0; ip link set eth0 up; echo 3 > /etc/SN

Then start the matching DSoftBus service in both consoles:
  DSoftBus 3.2: /system/bin/start_services.sh softbus
  DSoftBus 3.1: softbus_server_main > log.file &
Expected: each node prints the peer networkId / deviceName / deviceTypeId.
Use -Stop to terminate only the two PIDs recorded in session.json.
"@ -ForegroundColor Yellow
