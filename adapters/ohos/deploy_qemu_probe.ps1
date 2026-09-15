[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [int]$Port,

    [string]$Binary = (Join-Path $PSScriptRoot 'bin\softbus_probe'),
    [string]$RemoteName = 'softbus_probe',
    [string]$OutputFile
)

$ErrorActionPreference = 'Stop'
$serialScript = Join-Path $PSScriptRoot 'send_qemu_serial.ps1'
$bytes = [IO.File]::ReadAllBytes((Resolve-Path $Binary))
$encoded = [Convert]::ToBase64String($bytes)
$chunkSize = 1800
$chunks = for ($i = 0; $i -lt $encoded.Length; $i += $chunkSize) {
    $encoded.Substring($i, [Math]::Min($chunkSize, $encoded.Length - $i))
}

$remoteB64 = "/tmp/$RemoteName.b64"
$remoteBin = "/root/$RemoteName"
& $serialScript -Port $Port -Command "rm -f $remoteB64" -CommandDelayMs 200 -ReadTimeoutSec 8 | Out-Null
for ($i = 0; $i -lt $chunks.Count; $i++) {
    $operator = if ($i -eq 0) { '>' } else { '>>' }
    $command = "echo -n '$($chunks[$i])' $operator $remoteB64"
    & $serialScript -Port $Port -Command $command -CommandDelayMs 120 -ReadTimeoutSec 8 | Out-Null
}

$finalCommand = @(
    "base64 -d $remoteB64 > /tmp/$RemoteName",
    "cp /tmp/$RemoteName $remoteBin",
    "chmod +x $remoteBin",
    'mkdir -p /lib',
    'ln -sf /lib64/ld-linux-aarch64.so.1 /lib/ld-linux-aarch64.so.1',
    "sha256sum $remoteBin"
) -join '; '
$output = & $serialScript -Port $Port -Command $finalCommand `
    -CommandDelayMs 1500 -ReadTimeoutSec 8 -OutputFile $OutputFile
$expected = (Get-FileHash -Algorithm SHA256 -LiteralPath $Binary).Hash.ToLowerInvariant()
$actual = ([regex]::Match($output, "(?m)^([0-9a-f]{64})\s+$([regex]::Escape($remoteBin))\s*$")).Groups[1].Value
[pscustomobject]@{
    Port = $Port
    Chunks = $chunks.Count
    ExpectedSha256 = $expected
    ActualSha256 = $actual
    Match = ($expected -eq $actual)
} | Format-List
if ($expected -ne $actual) {
    exit 1
}
