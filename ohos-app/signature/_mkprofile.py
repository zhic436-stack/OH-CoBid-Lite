import io, json, base64, sys
lib = r"D:\ohos-sdk\sdk\toolchains\toolchains\lib"
work = r"D:\OH-CoBid-Lite\ohos-app\signature"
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