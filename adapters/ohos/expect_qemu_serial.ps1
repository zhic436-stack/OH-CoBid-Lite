[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [int]$Port,

    # Each item has the form '<regex-expected-before-send>=><text-to-send>'.
    [Parameter(Mandatory = $true)]
    [string[]]$Step,

    [string[]]$Secret = @(),
    [int]$ConnectTimeoutSec = 30,
    [int]$ExpectTimeoutSec = 45,
    [int]$CommandDelayMs = 500,
    [switch]$Prime,
    [string]$OutputFile
)

$ErrorActionPreference = 'Stop'

function Read-UntilPattern {
    param(
        [System.IO.Stream]$Stream,
        [string]$Pattern,
        [int]$TimeoutSec
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    $buffer = New-Object byte[] 4096
    $capture = [System.Text.StringBuilder]::new()

    while ((Get-Date) -lt $deadline) {
        try {
            $count = $Stream.Read($buffer, 0, $buffer.Length)
            if ($count -gt 0) {
                [void]$capture.Append([System.Text.Encoding]::UTF8.GetString($buffer, 0, $count))
                if ([regex]::IsMatch($capture.ToString(), $Pattern, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)) {
                    return $capture.ToString()
                }
            }
        } catch [System.IO.IOException] {
        }
        Start-Sleep -Milliseconds 100
    }

    throw "Timed out waiting for pattern '$Pattern'. Output so far: $($capture.ToString())"
}

$deadline = (Get-Date).AddSeconds($ConnectTimeoutSec)
$client = [System.Net.Sockets.TcpClient]::new()
try {
    while ($true) {
        try {
            $client.Connect('127.0.0.1', $Port)
            break
        } catch {
            if ((Get-Date) -ge $deadline) {
                throw "Could not connect to QEMU serial port $Port."
            }
            Start-Sleep -Milliseconds 250
        }
    }

    $stream = $client.GetStream()
    $stream.ReadTimeout = 1000
    $encoding = [System.Text.UTF8Encoding]::new($false)
    $writer = [System.IO.StreamWriter]::new($stream, $encoding)
    $writer.NewLine = "`r"
    $transcript = [System.Text.StringBuilder]::new()

    if ($Prime) {
        $writer.WriteLine('')
        $writer.Flush()
        Start-Sleep -Milliseconds $CommandDelayMs
    }

    foreach ($item in $Step) {
        $parts = $item -split '=>', 2
        if ($parts.Count -ne 2) {
            throw "Invalid step: $item"
        }
        $expected = $parts[0]
        $send = $parts[1]
        [void]$transcript.Append((Read-UntilPattern -Stream $stream -Pattern $expected -TimeoutSec $ExpectTimeoutSec))
        $writer.WriteLine($send)
        $writer.Flush()
        Start-Sleep -Milliseconds $CommandDelayMs
    }

    $done = 'OHCOBID_CMD_DONE'
    $writer.WriteLine("echo $done")
    $writer.Flush()
    [void]$transcript.Append((Read-UntilPattern -Stream $stream -Pattern $done -TimeoutSec $ExpectTimeoutSec))

    $text = $transcript.ToString()
    foreach ($value in $Secret) {
        if ($value) {
            $text = $text.Replace($value, '***')
        }
    }
    if ($OutputFile) {
        $parent = Split-Path -Parent $OutputFile
        if ($parent) {
            New-Item -ItemType Directory -Force -Path $parent | Out-Null
        }
        Set-Content -LiteralPath $OutputFile -Value $text -Encoding utf8
    }
    Write-Output $text
} finally {
    $client.Dispose()
}
