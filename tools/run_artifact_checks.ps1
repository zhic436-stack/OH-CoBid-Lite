[CmdletBinding()]
param(
    [string]$Deck
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

if (-not $Deck) {
    $Deck = Get-ChildItem -LiteralPath (Join-Path $root 'deliverables') `
        -File -Filter 'OH-CoBid-Lite-*.pptx' |
        Where-Object { $_.Name -notmatch '-v\d+\.pptx$' } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1 -ExpandProperty FullName
}
if (-not $Deck -or -not (Test-Path -LiteralPath $Deck -PathType Leaf)) {
    throw "No final presentation deck found. PPT/video work is deferred until the project is complete."
}

$runtimeRoot = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies'
$runtimeNode = Join-Path $runtimeRoot 'node\bin\node.exe'
$runtimeNodeModules = Join-Path $runtimeRoot 'node\node_modules'
if (-not (Test-Path -LiteralPath $runtimeNode -PathType Leaf)) {
    $runtimeNode = (Get-Command node -ErrorAction Stop).Source
}
if (-not (Test-Path -LiteralPath $runtimeNodeModules -PathType Container)) {
    throw "Runtime node_modules not found: $runtimeNodeModules"
}

$env:RUNTIME_NODE_MODULES = $runtimeNodeModules
$env:PYTHONUTF8 = '1'

Write-Host "Deck: $Deck"
python (Join-Path $root 'tools\check_submission.py') --json
if ($LASTEXITCODE -ne 0) {
    throw "Submission checker failed."
}

& $runtimeNode (Join-Path $root 'tools\verify_deck_claims.mjs') $Deck
if ($LASTEXITCODE -ne 0) {
    throw "Deck claim verifier failed."
}

python (Join-Path $root 'tools\build_submission_manifest.py') `
    --root $root `
    --out (Join-Path $root '.codex-build\submission-manifest.json') |
    Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Submission manifest failed."
}

Write-Host 'Artifact checks passed.' -ForegroundColor Green
