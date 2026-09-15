# 连接 run_qemu_pair.ps1 暴露的 QEMU 串口，发送一组命令并保存完整回显。
#
# 示例：
#   .\send_qemu_serial.ps1 -Port 12346 `
#     -Command 'ip addr add 192.168.10.2/24 dev eth0','ip link set eth0 up','echo 2 > /etc/SN' `
#     -OutputFile .\evidence\qemu-runs\node1.commands.log

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [int]$Port,

    [Parameter(Mandatory = $true)]
    [string[]]$Command,

    [int]$ConnectTimeoutSec = 30,
    [int]$InitialDelaySec = 0,
    [int]$CommandDelayMs = 750,
    [int]$ReadTimeoutSec = 30,
    [switch]$NoCompletionMarker,
    [string]$OutputFile
)

$ErrorActionPreference = 'Stop'
$deadline = (Get-Date).AddSeconds($ConnectTimeoutSec)
$client = [System.Net.Sockets.TcpClient]::new()

try {
    while ($true) {
        try {
            $client.Connect('127.0.0.1', $Port)
            break
        } catch {
            if ((Get-Date) -ge $deadline) {
                throw "Could not connect to QEMU serial port $Port within $ConnectTimeoutSec seconds."
            }
            Start-Sleep -Milliseconds 250
        }
    }

    $stream = $client.GetStream()
    $stream.ReadTimeout = 1000
    $encoding = [System.Text.UTF8Encoding]::new($false)
    $writer = [System.IO.StreamWriter]::new($stream, $encoding)
    $writer.NewLine = "`r"

    if ($InitialDelaySec -gt 0) {
        Start-Sleep -Seconds $InitialDelaySec
    }

    foreach ($line in $Command) {
        $writer.WriteLine($line)
        $writer.Flush()
        Start-Sleep -Milliseconds $CommandDelayMs
    }

    $doneMarker = 'OHCOBID_CMD_DONE'
    if (-not $NoCompletionMarker) {
        $writer.WriteLine("echo $doneMarker")
        $writer.Flush()
    }

    $buffer = New-Object byte[] 4096
    $capture = [System.Text.StringBuilder]::new()
    $readDeadline = (Get-Date).AddSeconds($ReadTimeoutSec)

    while ((Get-Date) -lt $readDeadline) {
        try {
            $count = $stream.Read($buffer, 0, $buffer.Length)
            if ($count -gt 0) {
                [void]$capture.Append($encoding.GetString($buffer, 0, $count))
                if (-not $NoCompletionMarker -and $capture.ToString().Contains($doneMarker)) {
                    break
                }
            }
        } catch [System.IO.IOException] {
            # ReadTimeout is expected while the guest is quiet.
        }
    }

    $text = $capture.ToString()
    if ($OutputFile) {
        $parent = Split-Path -Parent $OutputFile
        if ($parent) {
            New-Item -ItemType Directory -Force -Path $parent | Out-Null
        }
        Set-Content -LiteralPath $OutputFile -Value $text -Encoding utf8
    }

    Write-Output $text
    if (-not $NoCompletionMarker -and -not $text.Contains($doneMarker)) {
        throw "QEMU serial command marker was not observed within $ReadTimeoutSec seconds."
    }
} finally {
    $client.Dispose()
}
