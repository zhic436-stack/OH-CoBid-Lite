# 离线签名：用 SDK 自带的 OpenHarmony 调试材料把 HAP 签出来（不依赖华为服务器）
# 说明：签出的是 OpenHarmony 调试证书包，华为商用平板大概率拒装；但构建链因此完整。
$ErrorActionPreference = 'Continue'
$lib = 'D:\ohos-sdk\sdk\toolchains\toolchains\lib'
$jar = "$lib\hap-sign-tool.jar"
$kt  = 'D:\DevEco Studio\jbr\bin\keytool.exe'
$work = (Join-Path $PSScriptRoot 'signature')
$hap  = (Join-Path $PSScriptRoot 'entry\build\default\outputs\default\entry-default-unsigned.hap')
$pwd  = '123456'
New-Item -ItemType Directory -Force -Path $work | Out-Null

Write-Host "== 1/5 取应用证书（从 p12 导出 openharmony application release 的证书链）==" -ForegroundColor Cyan
& $kt -exportcert -alias 'openharmony application release' -keystore "$lib\OpenHarmony.p12" -storetype PKCS12 -storepass $pwd -rfc -file "$work\app-release-cert.pem" 2>&1 | Select-Object -First 3
Write-Host ("  app-release-cert.pem = " + (Test-Path "$work\app-release-cert.pem"))

Write-Host "== 2/5 生成 profile JSON（改 bundle-name / 有效期 / 开发证书）==" -ForegroundColor Cyan
$py = @'
import io, json, base64, os, sys
lib = r"D:\ohos-sdk\sdk\toolchains\toolchains\lib"
# 这个脚本被写到 $work 目录下再执行，所以自身所在目录就是 work
work = os.path.dirname(os.path.abspath(__file__))
tpl = json.load(io.open(lib + r"\UnsgnedDebugProfileTemplate.json", encoding="utf-8"))
cert = io.open(work + r"\app-release-cert.pem", encoding="utf-8").read().strip()
tpl["bundle-info"]["bundle-name"] = "com.ohcobid.lite.terminal"
tpl["bundle-info"]["development-certificate"] = cert
tpl["validity"] = {"not-before": 1610519532, "not-after": 2524608000}   # 至 2050
tpl["issuer"] = "pki_internal"
io.open(work + r"\ohcobid-profile.json", "w", encoding="utf-8", newline="\n").write(
    json.dumps(tpl, ensure_ascii=False, indent=2) + "\n")
print("  bundle-name:", tpl["bundle-info"]["bundle-name"])
print("  not-after  :", tpl["validity"]["not-after"])
'@
[IO.File]::WriteAllText("$work\_mkprofile.py", $py, (New-Object System.Text.UTF8Encoding($false)))
python "$work\_mkprofile.py" 2>&1 | Select-Object -First 6

Write-Host "== 3/5 签 profile（alias: openharmony application profile debug）==" -ForegroundColor Cyan
& java -jar $jar sign-profile -mode localSign -keyAlias "openharmony application profile debug" -keyPwd $pwd `
  -profileCertFile "$lib\OpenHarmonyProfileDebug.pem" -inFile "$work\ohcobid-profile.json" `
  -signAlg SHA256withECDSA -keystoreFile "$lib\OpenHarmony.p12" -keystorePwd $pwd `
  -outFile "$work\ohcobid.p7b" 2>&1 | Select-Object -Last 4
Write-Host ("  ohcobid.p7b = " + (Test-Path "$work\ohcobid.p7b") + "  " + (Get-Item "$work\ohcobid.p7b" -ErrorAction SilentlyContinue).Length + "B")

Write-Host "== 4/5 签 HAP（alias: openharmony application release）==" -ForegroundColor Cyan
& java -jar $jar sign-app -mode localSign -keyAlias "openharmony application release" -keyPwd $pwd `
  -appCertFile "$work\app-release-cert.pem" -profileFile "$work\ohcobid.p7b" -inFile $hap `
  -signAlg SHA256withECDSA -keystoreFile "$lib\OpenHarmony.p12" -keystorePwd $pwd `
  -outFile "$work\entry-signed.hap" -compatibleVersion 12 -signCode "1" 2>&1 | Select-Object -Last 6
Write-Host ("  entry-signed.hap = " + (Test-Path "$work\entry-signed.hap"))

Write-Host "== 5/5 结果 ==" -ForegroundColor Cyan
if (Test-Path "$work\entry-signed.hap") {
  $i = Get-Item "$work\entry-signed.hap"
  Write-Host ("  大小 = " + [math]::Round($i.Length/1KB,1) + " KB")
  Write-Host ("  sha256 = " + (Get-FileHash $i.FullName -Algorithm SHA256).Hash)
} else {
  Write-Host "  未产出已签名 HAP（看上面 4/5 的报错）" -ForegroundColor Yellow
}
