# Shared SHA256 helper for the QEMU toolchain.
#
# Why this exists: the whole toolchain verifies image and probe hashes before
# use, but Get-FileHash is not always available in the DSH pwsh host
# (Microsoft.PowerShell.Utility is not guaranteed to be loaded, and a missing
# Get-FileHash aborts run_qemu_pair.ps1 before QEMU ever starts). certutil ships
# with Windows and python is already a project dependency, so they are used as
# fallbacks in that order.

function Get-FileSha256 {
    param([Parameter(Mandatory)][string]$Path)

    $resolved = (Resolve-Path -LiteralPath $Path).Path

    if (Get-Command Get-FileHash -ErrorAction SilentlyContinue) {
        return (Get-FileHash -LiteralPath $resolved -Algorithm SHA256).Hash.ToLowerInvariant()
    }

    if (Get-Command certutil -ErrorAction SilentlyContinue) {
        $line = (& certutil -hashfile $resolved SHA256 2>&1 | Select-Object -Skip 1 -First 1)
        $hash = (($line -as [string]) -replace '[^0-9a-fA-F]', '')
        if ($hash.Length -eq 64) {
            return $hash.ToLowerInvariant()
        }
    }

    if (Get-Command python -ErrorAction SilentlyContinue) {
        $code = 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],''rb'').read()).hexdigest())'
        $hash = (& python -c $code $resolved 2>&1 | Select-Object -First 1)
        if (($hash -as [string]).Trim().Length -eq 64) {
            return ($hash -as [string]).Trim().ToLowerInvariant()
        }
    }

    throw "No SHA256 implementation available for $resolved (Get-FileHash, certutil and python all failed)."
}
