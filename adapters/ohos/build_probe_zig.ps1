[CmdletBinding()]
param(
    [string]$Zig = (Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) '.codex-build\zig\zig-x86_64-windows-0.16.0\zig.exe'),
    [string]$Sysroot = (Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) '.codex-build\oee-toolchain\sysroots\aarch64-openeuler-linux'),
    [string]$Source = (Join-Path $PSScriptRoot 'softbus_probe.c'),
    [string]$Output = (Join-Path $PSScriptRoot 'bin\softbus_probe'),
    # Plain socket probes (e.g. bcast_probe.c) do not need the DSoftBus client.
    [switch]$Standalone
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $Zig -PathType Leaf)) {
    throw "Zig not found: $Zig"
}
if (-not (Test-Path -LiteralPath $Sysroot -PathType Container)) {
    throw "openEuler SDK sysroot not found: $Sysroot"
}

# Build identity = the SOURCE revision, never a timestamp. This toolchain compiles
# with -Werror -Wdate-time precisely because a timestamp makes the binary
# non-reproducible; the revision is what actually tells two builds apart.
# Missing git must never break a build, so fall back to "nogit".
$buildId = "nogit"
try {
    $sha = & git -C $PSScriptRoot rev-parse --short HEAD 2>$null
    if ($LASTEXITCODE -eq 0 -and $sha) { $buildId = ([string]$sha).Trim() }
} catch {
    $buildId = "nogit"
}
Write-Host ("  BRIDGE_BUILD_ID=" + $buildId) -ForegroundColor DarkGray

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
    ('-DBRIDGE_BUILD_ID=' + $buildId),
    $Source,
    '-lpthread',
    '-ldl',
    '-lrt',
    '-o', $Output
)
if (-not $Standalone) {
    $arguments = $arguments[0..($arguments.Length - 7)] + @(
        (Join-Path $lib 'libsoftbus_client.z.so'),
        (Join-Path $lib 'libboundscheck.so')
    ) + $arguments[($arguments.Length - 6)..($arguments.Length - 1)]
}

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
