[CmdletBinding()]
param(
    [string]$Zig = (Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) '.codex-build\zig\zig-x86_64-windows-0.16.0\zig.exe'),
    [string]$Sysroot = (Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) '.codex-build\oee-toolchain\sysroots\aarch64-openeuler-linux'),
    [string]$Source = (Join-Path $PSScriptRoot 'fixbind.c'),
    [string]$Output = (Join-Path $PSScriptRoot 'bin\fixbind.so')
)

$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Output) | Out-Null
$arguments = @(
    'cc',
    '-target', 'aarch64-linux-gnu.2.34',
    '-shared', '-fPIC', '-O2', '-s',
    "--sysroot=$Sysroot",
    '-I', (Join-Path $Sysroot 'usr\include'),
    $Source,
    '-ldl',
    '-o', $Output
)
$previousErrorAction = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$buildOutput = & $Zig @arguments 2>&1
$buildExitCode = $LASTEXITCODE
$ErrorActionPreference = $previousErrorAction
$buildOutput | ForEach-Object { Write-Host $_ }
if ($buildExitCode -ne 0) { exit $buildExitCode }
Get-Item -LiteralPath $Output | Select-Object FullName, Length, LastWriteTime
