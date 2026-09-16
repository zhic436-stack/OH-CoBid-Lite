# CoAP 发现复现率测试（每轮独立取证，判据预先登记）
#
# 背景：2026-09-15 用 LD_PRELOAD 垫片把发现请求的目的地址从 0.0.0.0 改写为子网广播后，
# 三次尝试只有一次拿到 DEVICE_FOUND。单次观测不能作为结论，因此这里做两臂对照。
#
# 预登记判据（跑之前写死，跑完不许改）：
#   每轮记为成功 <=> 该轮窗口内至少一端打印出 DEVICE_FOUND。
#   两端分别记录：n1_devfound / n2_devfound（0 或 1）。
#   交叉检查项（每轮都取，用来判断失败发生在哪一段）：
#     eth0 tx 包增量   -> 报文有没有离开本机网卡
#     udp InDatagrams  -> 对端 CoAP 流量有没有被本进程收到
#     rewrite 计数增量 -> 垫片有没有改写目的地址
#
# 三臂对照：
#   arm A: 双端都跑主动探针（对称，探针存活 20 秒）
#   arm B: node1 跑 server 被动模式（存活 120 秒），node2 主动
#   arm C: 双端都跑 server 模式（对称且都长驻）
# 目的：区分“本来就不稳定”与“存活窗口/配置相关”。
#
# -ResetSoftbus：每轮开始前重启两端的 softbus（带垫片），使每轮从干净状态开始。
# 2026-09-16 的 10 轮测试里 arm B 的 B2–B5 因上一轮 server 探针未退出而失效，
# 所以独立轮次必须重置，否则测到的是上一轮的残留。
# 另外：arm A（0/5）与“server + 主动”（1/1 双向成功）的差别可能只是探针存活窗口，
# arm C 就是为此设计的对照。

[CmdletBinding()]
param(
    [string[]]$Arms = @('A', 'C'),
    [int]$RoundsPerArm = 3,
    [switch]$ResetSoftbus,
    [int]$WindowSec = 25,
    [int]$GapSec = 3,
    [int]$Port1 = 12346,
    [int]$Port2 = 12347,
    [string]$RunDir = (Join-Path $PSScriptRoot ('evidence\qemu-runs\discovery-' + (Get-Date -Format 'yyyyMMdd-HHmmss')))
)

$ErrorActionPreference = 'Continue'
$serial = Join-Path $PSScriptRoot 'send_qemu_serial.ps1'
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
$csvPath = Join-Path $RunDir 'rounds.csv'
'arm,round,n1_eth0_tx_pre,n1_eth0_tx_post,n1_udp_in_pre,n1_udp_in_post,n1_rewrite_pre,n1_rewrite_post,n1_devfound,n2_eth0_tx_pre,n2_eth0_tx_post,n2_udp_in_pre,n2_udp_in_post,n2_rewrite_pre,n2_rewrite_post,n2_devfound' | Set-Content -LiteralPath $csvPath -Encoding utf8

function Send-Node {
    param([int]$Port, [string[]]$Command, [int]$DelayMs = 1500, [int]$ReadSec = 30, [switch]$NoMarker)
    $arguments = @{ Port = $Port; Command = $Command; CommandDelayMs = $DelayMs; ReadTimeoutSec = $ReadSec }
    if ($NoMarker) { $arguments.NoCompletionMarker = $true }
    # A serial connection can be dropped by the guest mid-run ("An existing
    # connection was forcibly closed"), which used to abort a whole arm and
    # produce data that looks like a result but is a harness failure.
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        try {
            return (& $serial @arguments | Out-String)
        } catch {
            Write-Host "  (serial $Port attempt $attempt failed: $($_.Exception.Message))" -ForegroundColor DarkYellow
            Start-Sleep -Seconds 4
        }
    }
    Write-Warning "serial $Port unresponsive after 3 attempts; round data will be empty."
    return ''
}

function Get-Metrics {
    param([int]$Port, [string]$ProbeLog)
    $text = Send-Node -Port $Port -Command @('grep eth0 /proc/net/dev', 'grep Udp: /proc/net/snmp | tail -1', "grep -c DEVICE_FOUND $ProbeLog", 'grep -c rewrite /tmp/softbus_server.log')
    $eth0 = [regex]::Matches($text, 'eth0:\s+(\d+)\s+(\d+)\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+(\d+)\s+(\d+)')
    $udp = [regex]::Matches($text, 'Udp:\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)')
    $counts = [regex]::Matches($text, '(?m)^\s*(\d+)\s*$')
    $tx = if ($eth0.Count -gt 0) { $eth0[$eth0.Count - 1].Groups[4].Value } else { '' }
    $udpIn = if ($udp.Count -gt 0) { $udp[$udp.Count - 1].Groups[1].Value } else { '' }
    # 三行裸计数按顺序出现：DEVICE_FOUND 计数、rewrite 计数
    $devfound = if ($counts.Count -ge 1) { $counts[0].Groups[1].Value } else { '' }
    $rewrite = if ($counts.Count -ge 2) { $counts[1].Groups[1].Value } else { '' }
    return @{ Tx = $tx; UdpIn = $udpIn; DevFound = $devfound; Rewrite = $rewrite }
}

$summary = @()
foreach ($arm in $Arms) {
    for ($round = 1; $round -le $RoundsPerArm; $round++) {
        Write-Host "--- arm $arm round $round ---" -ForegroundColor Cyan
        Send-Node -Port $Port1 -Command @('killall -9 softbus_probe 2>/dev/null', 'rm -f /tmp/probe1.log') | Out-Null
        Send-Node -Port $Port2 -Command @('killall -9 softbus_probe 2>/dev/null', 'rm -f /tmp/probe2.log') | Out-Null
        if ($ResetSoftbus) {
            foreach ($port in @($Port1, $Port2)) {
                Send-Node -Port $port -Command @('killall -9 softbus_server_main 2>/dev/null; sleep 2; LD_PRELOAD=/root/fixbind.so softbus_server_main > /tmp/softbus_server.log 2>&1 &') -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
            }
            Start-Sleep -Seconds 8
        }
        Start-Sleep -Seconds 1
        $pre1 = Get-Metrics -Port $Port1 -ProbeLog '/tmp/probe1.log'
        $pre2 = Get-Metrics -Port $Port2 -ProbeLog '/tmp/probe2.log'

        if ($arm -eq 'A') {
            Send-Node -Port $Port1 -Command @('/root/softbus_probe > /tmp/probe1.log 2>&1 &') -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
            Start-Sleep -Seconds $GapSec
            Send-Node -Port $Port2 -Command @('/root/softbus_probe > /tmp/probe2.log 2>&1 &') -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
        } elseif ($arm -match '^S(\d+)$') {
            # Server mode with an explicit lifetime: the decisive control that
            # separates "mode matters" from "lifetime matters"
            # (softbus_probe server <seconds>).
            $secs = $Matches[1]
            Send-Node -Port $Port1 -Command @("/root/softbus_probe server $secs > /tmp/probe1.log 2>&1 &") -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
            Start-Sleep -Seconds $GapSec
            Send-Node -Port $Port2 -Command @("/root/softbus_probe server $secs > /tmp/probe2.log 2>&1 &") -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
        } elseif ($arm -match '^W(\d+)$') {
            # Window-boundary arm: both nodes run the plain client with an explicit
            # lifetime in seconds (softbus_probe wait <seconds>).
            $secs = $Matches[1]
            Send-Node -Port $Port1 -Command @("/root/softbus_probe wait $secs > /tmp/probe1.log 2>&1 &") -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
            Start-Sleep -Seconds $GapSec
            Send-Node -Port $Port2 -Command @("/root/softbus_probe wait $secs > /tmp/probe2.log 2>&1 &") -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
        } elseif ($arm -eq 'C') {
            Send-Node -Port $Port1 -Command @('/root/softbus_probe server > /tmp/probe1.log 2>&1 &') -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
            Start-Sleep -Seconds $GapSec
            Send-Node -Port $Port2 -Command @('/root/softbus_probe server > /tmp/probe2.log 2>&1 &') -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
        } else {
            Send-Node -Port $Port1 -Command @('/root/softbus_probe server > /tmp/probe1.log 2>&1 &') -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
            Start-Sleep -Seconds $GapSec
            Send-Node -Port $Port2 -Command @('/root/softbus_probe > /tmp/probe2.log 2>&1 &') -NoMarker -DelayMs 2000 -ReadSec 10 | Out-Null
        }
        Start-Sleep -Seconds $WindowSec

        $post1 = Get-Metrics -Port $Port1 -ProbeLog '/tmp/probe1.log'
        $post2 = Get-Metrics -Port $Port2 -ProbeLog '/tmp/probe2.log'
        Send-Node -Port $Port1 -Command @('cp /tmp/probe1.log /tmp/round-probe1.log') | Out-Null
        Send-Node -Port $Port2 -Command @('cp /tmp/probe2.log /tmp/round-probe2.log') | Out-Null
        Send-Node -Port $Port1 -Command @('cat /tmp/round-probe1.log | grep -E "DEVICE_FOUND|DEVICE_ADDR|RESULT"') | Set-Content -LiteralPath (Join-Path $RunDir "arm$arm-round$round-node1.log") -Encoding utf8
        Send-Node -Port $Port2 -Command @('cat /tmp/round-probe2.log | grep -E "DEVICE_FOUND|DEVICE_ADDR|RESULT"') | Set-Content -LiteralPath (Join-Path $RunDir "arm$arm-round$round-node2.log") -Encoding utf8

        $row = "$arm,$round,$($pre1.Tx),$($post1.Tx),$($pre1.UdpIn),$($post1.UdpIn),$($pre1.Rewrite),$($post1.Rewrite),$($post1.DevFound),$($pre2.Tx),$($post2.Tx),$($pre2.UdpIn),$($post2.UdpIn),$($pre2.Rewrite),$($post2.Rewrite),$($post2.DevFound)"
        Add-Content -LiteralPath $csvPath -Value $row -Encoding utf8
        Write-Host $row -ForegroundColor Green
        $summary += $row
    }
}

Write-Host ''
Write-Host "CSV: $csvPath" -ForegroundColor Yellow
Send-Node -Port $Port1 -Command @('killall softbus_probe 2>/dev/null') | Out-Null
Send-Node -Port $Port2 -Command @('killall softbus_probe 2>/dev/null') | Out-Null
