# 起两个 QEMU 实例，用 socket 网络连成虚拟二层，验证 DSoftBus 互相发现。
#
# 为什么用 -netdev socket 而不是 bridge：
#   Windows 上 QEMU 没有 Linux 的 bridge 后端，装 TAP 驱动又要管理员权限。
#   -netdev socket 是 QEMU 自带的：一个实例 listen、另一个 connect，
#   两者即构成一个虚拟二层网络——而 DSoftBus 的 CoAP 发现正需要二层广播。
#
# 用法（在 Windows PowerShell 里，需要先装好 QEMU）：
#   .\run_qemu_pair.ps1
#
# 前置：镜像放在 D:\oee-img\（zImage + rootfs.cpio.gz）

$ErrorActionPreference = 'Stop'

$Qemu  = 'C:\Program Files\qemu\qemu-system-aarch64.exe'
$Img   = 'D:\oee-img'
$Kernel = Join-Path $Img 'zImage'
$Rootfs = Join-Path $Img 'openeuler-image-qemu-aarch64-20260416170019.rootfs.cpio.gz'
$Port   = 12345   # 两个 QEMU 之间 socket 互联用的端口

foreach ($f in @($Qemu, $Kernel, $Rootfs)) {
    if (-not (Test-Path $f)) { throw "找不到: $f" }
}

# 公共参数：ARM virt-4.0 + virtio-net（DSoftBus 走 eth0 的 CoAP 广播）
$common = @(
    '-M', 'virt-4.0',
    '-m', '1G',
    '-cpu', 'cortex-a57',
    '-nographic',
    '-kernel', $Kernel,
    '-initrd', $Rootfs
)

# 实例 1：作为 socket 服务端（listen）
$net1 = @('-netdev', "socket,id=n1,listen=:$Port", '-device', 'virtio-net-device,netdev=n1,mac=52:54:00:12:34:56')
# 实例 2：连到实例 1
$net2 = @('-netdev', "socket,id=n2,connect=127.0.0.1:$Port", '-device', 'virtio-net-device,netdev=n2,mac=52:54:00:12:34:57')

Write-Host "启动 QEMU 实例 1（socket listen :$Port）..." -ForegroundColor Cyan
Start-Process -FilePath $Qemu -ArgumentList ($common + $net1) `
    -RedirectStandardOutput "$Img\qemu1.log" -RedirectStandardError "$Img\qemu1.err"

Start-Sleep -Seconds 3

Write-Host "启动 QEMU 实例 2（socket connect）..." -ForegroundColor Cyan
Start-Process -FilePath $Qemu -ArgumentList ($common + $net2) `
    -RedirectStandardOutput "$Img\qemu2.log" -RedirectStandardError "$Img\qemu2.err"

Write-Host @'

两个实例已启动。接下来在每个实例的串口控制台里执行：

  # 1) 确认网卡与互通（实例1 配 192.168.10.2，实例2 配 192.168.10.3）
  ip addr add 192.168.10.2/24 dev eth0 && ip link set eth0 up     # 实例 1
  ip addr add 192.168.10.3/24 dev eth0 && ip link set eth0 up     # 实例 2
  ping 192.168.10.3                                               # 实例 1 上验证

  # 2) 写 UDID（否则可能因设备标识重复而发现失败）
  echo 2 > /etc/SN      # 实例 1 写 2，实例 2 写 3，必须不同

  # 3) 两端启动软总线服务端
  softbus_server_main > log.file &

  # 4) 两端跑客户端，应能列出对端设备
  #    （若镜像内自带 /system/bin/softbus_client_main 则直接用它）

预期结果：两端都能打印出对端的 networkId / deviceName / deviceTypeId。
若看不到，见 verification-checklist.md 第五节的排查表。
'@ -ForegroundColor Yellow
