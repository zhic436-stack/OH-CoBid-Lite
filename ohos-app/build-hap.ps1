# 一条命令把 ohos-app 编成 HAP（有工具链就编，没有就告诉你缺什么）
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
function Find-Tool([string]$name) { (Get-Command $name -ErrorAction SilentlyContinue) }

$hvigor = Find-Tool 'hvigorw'
if (-not $hvigor) { $hvigor = Find-Tool 'hvigorw.bat' }

if (-not $hvigor) {
  Write-Host "== 本机没有 HarmonyOS 构建工具链 ==" -ForegroundColor Yellow
  Write-Host "需要其一："
  Write-Host "  A) DevEco Studio 5.0+（含 hvigorw / ohpm / hdc）：https://developer.huawei.com/consumer/cn/deveco-studio/"
  Write-Host "  B) DevEco 命令行工具包（同样需要华为账号登录后下载）"
  Write-Host "OpenHarmony SDK 可从镜像直接取（见 BUILD-TOOLCHAIN.md）："
  Write-Host "  https://repo.huaweicloud.com/openharmony/os/5.0.0-Release/"
  Write-Host ""
  Write-Host "注意：SDK 只提供编译目标，hvigorw 属于 DevEco 命令行工具；签名必须用华为开发者账号（DevEco 自动签名）。"
  exit 2
}

Write-Host "== 用 $($hvigor.Source) 构建 entry 模块 ==" -ForegroundColor Cyan
Push-Location $root
try {
  & $hvigor.Source assembleHap --mode module -p product=default 2>&1 | Tee-Object -FilePath (Join-Path $root 'BUILD.log')
  $hap = Get-ChildItem -Recurse -File -Filter '*.hap' -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($hap) {
    $sha = (Get-FileHash $hap.FullName -Algorithm SHA256).Hash.ToLower().Substring(0,16)
    Write-Host "HAP: $($hap.FullName)  sha256[:16]=$sha" -ForegroundColor Green
  } else {
    Write-Host "构建结束但没找到 .hap —— 看 BUILD.log" -ForegroundColor Yellow
  }
} finally { Pop-Location }
