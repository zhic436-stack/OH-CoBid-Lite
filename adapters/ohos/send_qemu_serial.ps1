# 连接 run_qemu_pair.ps1 暴露的 QEMU 串口，发送一组命令并保存完整回显。
#
# 示例：
#   .\send_qemu_serial.ps1 -Port 12346 `
#     -Command 'ip addr add 192.168.10.2/24 dev eth0','ip link set eth0 up','echo 2 > /etc/SN' `
#     -OutputFile .\evidence\qemu-runs\node1.commands.log
#
# 为什么要带重试：客户机侧会偶发把串口 TCP 连接强制关闭
# （"An existing connection was forcibly closed by the remote host"）。重试以前只写在
# coap_discovery_rounds.ps1 里，导致任何直接调用本脚本的实验都会整轮中止——
# 第 5 次会话有两次对照实验就是这样丢掉的。重试下沉到这里，所有调用点一起受益。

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
    [string]$OutputFile,

    # One retry cycle re-sends the whole command list. Callers that must not
    # repeat a command should pass -Attempts 1.
    [int]$Attempts = 3,
    [int]$RetryDelaySec = 3,
    [switch]$QuietRetries
)

$ErrorActionPreference = 'Stop'
$doneMarker = 'OHCOBID_CMD_DONE'

function Invoke-SerialOnce {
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

        if (-not $NoCompletionMarker) {
            # The terminal echoes the typed line, so "echo OHCOBID_CMD_DONE" would
            # match the marker in the echo itself and the read loop would stop before
            # the real output arrived. Printing it through printf keeps the literal
            # out of the echoed text while the guest still emits exactly $doneMarker.
            $writer.WriteLine("printf 'OHCOBID_%s\n' CMD_DONE")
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
        if (-not $NoCompletionMarker -and -not $text.Contains($doneMarker)) {
            throw "QEMU serial command marker was not observed within $ReadTimeoutSec seconds."
        }
        return $text
    } finally {
        $client.Dispose()
    }
}

$text = ''
$lastError = $null
for ($attempt = 1; $attempt -le [Math]::Max(1, $Attempts); $attempt++) {
    try {
        $text = Invoke-SerialOnce
        $lastError = $null
        break
    } catch {
        $lastError = $_
        if ($attempt -lt [Math]::Max(1, $Attempts)) {
            if (-not $QuietRetries) {
                Write-Warning "serial $Port attempt $attempt failed: $($_.Exception.Message) - retrying"
            }
            Start-Sleep -Seconds $RetryDelaySec
        }
    }
}

if ($lastError -ne $null) {
    throw $lastError
}

if ($OutputFile) {
    $parent = Split-Path -Parent $OutputFile
    if ($parent) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    Set-Content -LiteralPath $OutputFile -Value $text -Encoding utf8
}

Write-Output $text
