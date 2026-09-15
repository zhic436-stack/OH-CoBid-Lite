[CmdletBinding()]
param(
    [string]$Zig = (Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) '.codex-build\zig\zig-x86_64-windows-0.16.0\zig.exe'),
    [string]$Sysroot = (Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) '.codex-build\oee-toolchain\sysroots\aarch64-openeuler-linux'),
    [string]$Source = (Join-Path $PSScriptRoot 'hichain_pair.c'),
    [string]$Output = (Join-Path $PSScriptRoot 'bin\hichain_pair')
)

$ErrorActionPreference = 'Stop'
$lib = Join-Path $Sysroot 'usr\lib64'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Output) | Out-Null
$arguments = @(
    'cc',
    '-target', 'aarch64-linux-gnu.2.34',
    '-Os',
    '-s',
    "--sysroot=$Sysroot",
    '-I', (Join-Path $Sysroot 'usr\include'),
    '-Wl,-rpath,/usr/lib64',
    $Source,
    (Join-Path $lib 'libdeviceauth_sdk.z.so'),
    (Join-Path $lib 'libsyspara.z.so'),
    (Join-Path $lib 'libboundscheck.so'),
    '-lpthread',
    '-ldl',
    '-lrt',
    '-o', $Output
)
# Zig writes ordinary compiler warnings to stderr. With
# $ErrorActionPreference = 'Stop' PowerShell turns that into a terminating
# NativeCommandError even when the build succeeded, so relax it for the call
# and rely on the real exit code instead.
$previousErrorAction = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$buildOutput = & $Zig @arguments 2>&1
$buildExitCode = $LASTEXITCODE
$ErrorActionPreference = $previousErrorAction
$buildOutput | ForEach-Object { Write-Host $_ }
if ($buildExitCode -ne 0) {
    exit $buildExitCode
}
Get-Item -LiteralPath $Output | Select-Object FullName, Length, LastWriteTime
