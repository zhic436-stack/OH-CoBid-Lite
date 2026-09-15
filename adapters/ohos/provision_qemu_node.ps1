[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [int]$Port,

    [Parameter(Mandatory = $true)]
    [string]$IpAddress,

    [Parameter(Mandatory = $true)]
    [string]$Sn,

    [string]$StartServiceCommand = 'softbus_server_main > /tmp/softbus_server.log 2>&1 &',
    [string]$Password,
    [int]$ExpectTimeoutSec = 45,
    [string]$OutputFile
)

$ErrorActionPreference = 'Stop'
$expectScript = Join-Path $PSScriptRoot 'expect_qemu_serial.ps1'
if (-not $Password) {
    $Password = 'O{0}#Aa9' -f (Get-Random -Minimum 1000 -Maximum 9999)
}

$loginSteps = @(
    'login:\s*$=>root',
    ("New password:\s*$=>" + $Password),
    ("Retype new password:\s*$=>" + $Password),
    '[#\$].*$=>echo OHCOBID_LOGIN_OK; whoami; uname -a'
)
$loginOutput = & $expectScript -Port $Port -Step $loginSteps `
    -Secret @($Password) -ExpectTimeoutSec $ExpectTimeoutSec -Prime

if ($loginOutput -notmatch 'OHCOBID_LOGIN_OK' -or $loginOutput -notmatch '(?m)^root\s*$') {
    throw "Login or root-shell verification failed on serial port $Port."
}

$setupSteps = @(
    ("[#\$].*$=>ip addr flush dev eth0; ip addr add $IpAddress/24 dev eth0; ip link set eth0 up; ip addr show eth0"),
    ("[#\$].*$=>echo $Sn > /etc/SN; cat /etc/SN"),
    ("[#\$].*$=>$StartServiceCommand"),
    # busybox ps truncates the command name to 15 characters, so match the
    # prefix, and grep the whole log for the init banner instead of tailing a
    # window that may be written before the banner lands.
    '[#\$].*$=>for i in 1 2 3 4 5 6 7 8 9 10; do grep -q "softbus framework init success" /tmp/softbus_server.log && break; sleep 1; done; grep "softbus framework init success" /tmp/softbus_server.log; ps | grep softbus_server'
)
$setupOutput = & $expectScript -Port $Port -Step $setupSteps `
    -ExpectTimeoutSec $ExpectTimeoutSec -Prime

$report = @"
LOGIN_OK=$($loginOutput -match 'OHCOBID_LOGIN_OK')
ROOT_OK=$($loginOutput -match '(?m)^root\s*$')
IP_OK=$($setupOutput -match [regex]::Escape("inet $IpAddress/24"))
SN_OK=$($setupOutput -match "(?m)^\s*$Sn\s*$")
SOFTBUS_STARTED=$($setupOutput -match 'softbus framework init success')
"@

if ($OutputFile) {
    $parent = Split-Path -Parent $OutputFile
    if ($parent) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    Set-Content -LiteralPath $OutputFile -Value $report -Encoding utf8
}

$report
if ($report -match '.*OK=False' -or $report -match 'SOFTBUS_STARTED=False') {
    exit 1
}
