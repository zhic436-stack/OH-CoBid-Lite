# 启动「OpenHarmony 构建用」的 Linux VM：Ubuntu 22.04 云镜像 + QEMU/WHPX 硬件加速。
#
# 为什么这么搭（每一条都是本机实测过的约束）：
#   * 本机没有 Linux 环境，也没有管理员权限 -> 装不了 WSL、开不了 Docker Desktop；
#   * 但 QEMU 支持 whpx（-accel help 有 whpx，且 -accel whpx -S 实测能启动）-> 免管理员硬件加速；
#   * 官方 Ubuntu 云镜像可下载（jammy-server-cloudimg-amd64.img，SHA 尺寸已核对）；
#   * 云镜像没有可用的控制台登录 -> 用 cloud-init 种子盘（卷标 CIDATA）配好 SSH 公钥；
#   * 宿主侧用 hostfwd 的 $SshPort 端口以密钥登录，全程无人值守，数据全部落在 D 盘（不占 C 盘）。
#
# 磁盘布局：root.qcow2 是 jammy.img 的**写时复制覆盖层**（基础镜像保持原样，可随时 -Fresh 重来），
#           build.qcow2 是构建卷（OH 源码 + 编译产物很大，单独一块盘便于挂到 /build）。
[CmdletBinding()]
param(
    [string]$VmDir = 'D:\oh-vm',
    [int]$MemoryMb = 8192,
    [int]$Cpus = 8,
    [int]$SshPort = 2222,
    [int]$BuildDiskGb = 200,
    # -cpu max trips WHPX ("Unexpected VP exit code 4" with an empty console, measured
    # 2026-09-16); host passthrough is the configuration WHPX is designed for.
    [string]$Cpu = 'host',
    [string]$Machine = 'q35',
    # -Foreground blocks the caller instead of detaching. Required when this script is
    # run inside a background job: the harness reaps a finished command's process tree,
    # so a detached QEMU dies with the job that started it (measured twice).
    [switch]$Foreground,
    [switch]$Fresh,
    [switch]$Stop
)

$ErrorActionPreference = 'Stop'
$qemu = 'C:\Program Files\qemu\qemu-system-x86_64.exe'
$qemuImg = 'C:\Program Files\qemu\qemu-img.exe'
$pidFile = Join-Path $VmDir 'vm.pid'
$rootImg = Join-Path $VmDir 'root.qcow2'
$buildImg = Join-Path $VmDir 'build.qcow2'
$baseImg = Join-Path $VmDir 'jammy.img'
$seedIso = Join-Path $VmDir 'seed.iso'
$consoleLog = Join-Path $VmDir 'console.log'
$errLog = Join-Path $VmDir 'qemu.err.log'

if ($Stop) {
    if (Test-Path $pidFile) {
        $oldPid = (Get-Content $pidFile -Raw).Trim()
        Stop-Process -Id $oldPid -Force -ErrorAction SilentlyContinue
        Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
        Write-Host "stopped pid $oldPid"
    } else {
        Get-Process qemu-system-x86_64 -ErrorAction SilentlyContinue | ForEach-Object {
            Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
        }
        Write-Host 'stopped by process name'
    }
    exit 0
}

foreach ($required in @($baseImg, $seedIso)) {
    if (-not (Test-Path $required)) { throw "missing prerequisite: $required" }
}
if ($Fresh -and (Test-Path $rootImg)) { Remove-Item $rootImg -Force }
if (-not (Test-Path $buildImg)) {
    & $qemuImg create -f qcow2 $buildImg "$($BuildDiskGb)G" | Out-Null
    Write-Host "created build disk $BuildDiskGb G"
}
if (-not (Test-Path $rootImg)) {
    & $qemuImg create -f qcow2 -F qcow2 -b $baseImg $rootImg | Out-Null
    Write-Host 'created root overlay'
}

$arguments = @(
    '-accel', 'whpx',
    '-M', $Machine,
    '-cpu', $Cpu,
    '-smp', $Cpus,
    '-m', $MemoryMb,
    '-drive', "file=$rootImg,if=virtio,format=qcow2,cache=writeback",
    '-drive', "file=$buildImg,if=virtio,format=qcow2,cache=writeback",
    '-drive', "file=$seedIso,media=cdrom,readonly=on",
    '-netdev', "user,id=n0,hostfwd=tcp:127.0.0.1:$SshPort-:22",
    '-device', 'virtio-net-pci,netdev=n0',
    '-display', 'none',
    '-serial', "file:$consoleLog"
)

if ($Foreground) {
    Write-Host "running qemu in the foreground (ssh=127.0.0.1:$SshPort console=$consoleLog)"
    & $qemu @arguments 2>> $errLog
    exit $LASTEXITCODE
}

$process = Start-Process -FilePath $qemu -ArgumentList $arguments -PassThru -WindowStyle Hidden -RedirectStandardError $errLog
Set-Content -LiteralPath $pidFile -Value $process.Id -Encoding ascii
Write-Host "started qemu pid=$($process.Id) ssh=127.0.0.1:$SshPort console=$consoleLog"
Write-Host "ssh -i $(Join-Path $VmDir 'id_ed25519') -p $SshPort -o StrictHostKeyChecking=no ohbuild@127.0.0.1"
