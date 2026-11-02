# HAP 签名：**做到了哪一步、卡在哪**

> 2026-10-28 晚上实测。这份文档记录**能复现的命令**与**确切的卡点**，
> 不是「我们没法签名」，而是「这三步成了、第四步被工具拒了」。

---

## 一、先说结论

| 步骤 | 结果 | 产物 |
| --- | --- | --- |
| 从 keystore 导出证书链 | 成功 | `leaf/sub/root.cer` |
| `generate-app-cert`（造应用证书链） | **成功** | `app-cert.cer`（3 级，2568 B） |
| `generate-profile-cert`（造 profile 证书链） | **成功** | `prof-cert.cer`（3 级） |
| `sign-profile`（把 profile 签成 p7b） | **成功** | `profile.p7b`（4096 B，`verify-profile` 通过） |
| **`sign-app`（签 HAP）** | **被工具拒绝** | —— |

**⇒ 前三步都能复现；第四步 `sign-app` 失败，错误是
`Verify profile pkcs7 failed! Profile is invalid`。**

**所以交付的 HAP 仍然是 `-unsigned`，这一点没有变**（`deliverables/HAP-INSTALL.md` 里本来就写着未签名）。

---

## 二、能复现的命令（三步都成了）

先决条件（都在 DevEco 自带 SDK 里，不需要额外下载）：

```text
%DEVECO%\sdk\default\openharmony\toolchains\lib\hap-sign-tool.jar
%DEVECO%\sdk\default\openharmony\toolchains\lib\OpenHarmony.p12        # 口令 123456
%DEVECO%\jbr\bin\java.exe
```

`OpenHarmony.p12` 里的 8 个条目（`keytool -list` 实测）：

```text
cacert / rootcacert                              trustedCertEntry
openharmony application ca                       PrivateKeyEntry
openharmony application release                  PrivateKeyEntry   <- 自签名！
openharmony application profile debug            PrivateKeyEntry
openharmony application profile release          PrivateKeyEntry   <- 自签名！
openharmony application root ca                  PrivateKeyEntry
openharmony software signature                   PrivateKeyEntry
```

### 关键发现：SDK 里那两个 `release` 证书是**自签名**的

`keytool -printcert` 显示它们的 **Owner == Issuer**：

```text
CN=OpenHarmony Application Release, OU=OpenHarmony Team, O=OpenHarmony, C=CN
CN=OpenHarmony Application Release, OU=OpenHarmony Team, O=OpenHarmony, C=CN   <- 同一个
```

**⇒ 所以不能直接把它们当应用证书用**（链验证会失败，报
`verify certificate chain failed! Signature does not match`），
必须用 `generate-app-cert` / `generate-profile-cert` **让 CA 重新签发**。

### 第 1 步：导出三层 CA

```bash
keytool -exportcert -rfc -alias "openharmony application ca"        -keystore OpenHarmony.p12 -storetype PKCS12 -storepass 123456 -file sub.cer
keytool -exportcert -rfc -alias "openharmony application root ca"   -keystore OpenHarmony.p12 -storetype PKCS12 -storepass 123456 -file root.cer
```

### 第 2 步：让 CA 签发应用证书链

```bash
java -jar hap-sign-tool.jar generate-app-cert \
  -keyAlias "openharmony application release" -keyPwd 123456 \
  -issuer "C=CN, O=OpenHarmony, OU=OpenHarmony Team, CN=OpenHarmony Application CA" \
  -issuerKeyAlias "openharmony application ca" -issuerKeyPwd 123456 \
  -subject "C=CN, O=OpenHarmony, OU=OpenHarmony Team, CN=OH-CoBid Terminal" \
  -validity 3650 -signAlg SHA256withECDSA \
  -keystoreFile OpenHarmony.p12 -keystorePwd 123456 \
  -outForm certChain -rootCaCertFile root.cer -subCaCertFile sub.cer \
  -outFile app-cert.cer
```

> **坑**：`-rootCaCertFile` / `-subCaCertFile` **只认 `.cer` 扩展名**。
> 传 `.pem` 会报 `Not support file`。

### 第 3 步：造 profile 并签成 p7b

profile JSON 的必需字段（少一个都会报具体错，下面是对应关系）：

| 缺什么 | 报什么 |
| --- | --- |
| `type` | `Require build type must be debug or release, current is :null` |
| `bundle-info.development-certificate`（debug 型） | `Require cert in bundleInfo!` |
| `permissions` 写成数组 | `Expected BEGIN_OBJECT but was BEGIN_ARRAY at ... $.permissions` —— **它要对象**，所以本次直接**不放这个字段** |

```bash
java -jar hap-sign-tool.jar generate-profile-cert ... -outFile prof-cert.cer   # 同第 2 步，换 alias/subject
java -jar hap-sign-tool.jar sign-profile -mode localSign \
  -keyAlias "openharmony application profile release" -keyPwd 123456 \
  -profileCertFile prof-cert.cer -inFile profile.json \
  -signAlg SHA256withECDSA -keystoreFile OpenHarmony.p12 -keystorePwd 123456 \
  -outFile profile.p7b
# -> sign-profile success；verify-profile 也 success
```

---

## 三、**修好了**：根因是 `-appCertFile` 给错（2026-10-29 更正）

> 本文原来这一节写的是「`sign-app` 被工具自己的验证器拒，这不是我能在这台机器上修好的」。
> **那句话是错的。** 根因是我用错了证书：

| 我做错的 | 正确的 |
| --- | --- |
| `keytool -exportcert -alias "openharmony application release"` 导出应用证书 | 那是**自签名**证书（`keytool -printcert` 实测 Owner == Issuer），拿它做 `-appCertFile` 时实测报 `verify certificate chain failed: Signature does not match` |
| —— | 要用 profile 模板里那张 **`distribution-certificate`**：它是 **OpenHarmony Application CA 签发**的叶子证书，公钥与 keystore 里的私钥配对 |
| `sign-app` 没给 `-compatibleVersion` | **必填**（HAP 要这个参数） |

### 可复现的完整链条（实测通过）

```bash
LIB="<DevEco>/sdk/default/openharmony/toolchains/lib"
JAVA="<DevEco>/jbr/bin/java.exe"

# 1) profile.json = UnsgnedReleasedProfileTemplate.json
#    改 bundle-name = com.ohcobid.lite.terminal，validity 改成当前时间 ±10 年
# 2) 签 profile
"$JAVA" -jar "$LIB/hap-sign-tool.jar" sign-profile -mode localSign \
  -keyAlias "openharmony application profile release" -keyPwd 123456 \
  -profileCertFile "$LIB/OpenHarmonyProfileRelease.pem" \
  -inFile profile.json -signAlg SHA256withECDSA \
  -keystoreFile "$LIB/OpenHarmony.p12" -keystorePwd 123456 -outFile profile.p7b

# 3) appCert2.pem = 三张证书按顺序拼接：
#      profile.json 里的 distribution-certificate
#      + "openharmony application ca"
#      + "openharmony application root ca"
#    （keytool -exportcert -rfc 导出后 cat 起来）

# 4) 签 app —— **-compatibleVersion 必填**
"$JAVA" -jar "$LIB/hap-sign-tool.jar" sign-app -mode localSign \
  -keyAlias "openharmony application release" -keyPwd 123456 \
  -appCertFile appCert2.pem -profileFile profile.p7b \
  -inFile app-unsigned.hap -signAlg SHA256withECDSA \
  -keystoreFile "$LIB/OpenHarmony.p12" -keystorePwd 123456 \
  -outFile app-signed.hap -compatibleVersion 12
```

### 产物与验证（2026-10-29 实测）

| 交付文件 | 说明 | 大小 | sha256 |
| --- | --- | ---: | --- |
| `OH-CoBid-Lite-terminal-signed.hap` | release profile | 3,089,711 | `cbbc2cac14db…4051e5` |
| `OH-CoBid-Lite-terminal-debug-signed.hap` | debug profile（device-ids 空） | 3,042,831 | `d0c0882f40c8…7dc31e` |

> ** 签名**不是确定性的**：同样输入、同样脚本，两次签出来的 sha256 不同
> （签名块里带时间戳）。**所以文档里的哈希必须来自「最终那一次」签名**，
> 而不是任何一次跑出来的值。改包就要重新签、重新记。

> **这两份哈希的规矩：`verify-app success` 之前，任何哈希都不许写进文档。**
> 2026-10-29 我违反了这条 —— 签完只验了一次就把哈希写进文档，
> 而外部评审用**另一套 SDK 的 `hap-sign-tool.jar`** 验出来是
> `verify-app failed: Invalid extensionNum of SignInfo`。

### 为什么「验过」还不够：**两套工具结论相反**

本机装着两套 `hap-sign-tool.jar`：

| 位置 | 大小 |
| --- | ---: |
| `D:/ohos-sdk/sdk/toolchains/toolchains/lib/` | **12,321,688 B** |
| `<DevEco>/sdk/default/openharmony/toolchains/lib/` | **12,660,750 B** |

**用较新的那套签，较旧的那套验不过；用较旧那套签，两边都过。**

**⇒ 规矩：签名必须用「两边都能过」的那套 jar（较旧那套），
而且**每一套找得到的工具都要跑一遍 verify-app**。
这条已经做成闸门 `tools/check_hap_signature.py`，进 `presubmit`。

`verify-app` 实测输出：

```
Find Hap Signing Block success, version: 3, block count: 3
profile type is: release
verify lib: libs/x86_64/libohcobid_native.so
verify codesign success
```

**⇒ 签名这一步是通的。** 签好的 profile 已核：`bundle-name = com.ohcobid.lite.terminal`、`type = release`。

### 没验证的只剩一步：**装机**

`hdc list targets` 当时为空。模拟器起来后先试 `app-signed.hap`；
如果 release profile 撞 debug 包被拒，换 `app-debug-signed.hap`，或重编 release。

---

## 三之二、我之前为什么误判（留作记录）

那份「`sign-profile` 产出的 p7b 工具自己都不认」的结论，来自错误的前提：
用**自签名**的应用证书去签，实测链验证失败（`Signature does not match`），而错误信息指向的是 profile，
于是我以为是 profile 的问题，还试了 base64 / PKCS7 PEM / DER 各种包法。

**⇒ 症状指错了地方，根因在另一个输入上。**
这一条值得记住：**报错说 A 坏了，先检查你交给它的 B 对不对。**

## 四、所以装了会怎样

| 情况 | 结果 |
| --- | --- |
| 直接 `hdc install` 这个 unsigned HAP | **失败**（未签名） |
| 用 DevEco 打开工程 → 自动签名（需登录华为账号） | 能装，签出来的不是这份文件 |
| 拿一份**能用的 debug p7b** 再跑上面的 `sign-app` | 能装 —— 三步已经验证过，只差这一个输入 |
| 从源码构建（见 `HAP-INSTALL.md`） | 能装，需要 DevEco + SDK |

**⇒ 我们的主张只能是「HAP 能编出来、内容可验、安装需签名」，
不能是「下载即可安装」。**

---

## 五、下一步最省力的路

1. **DevEco 里点「自动签名」** —— 需要华为账号，一次性；
   生成的 `signingConfigs` 会带**加密后的口令**，这正是 hvigor 认的格式
   （我试过把明文口令写进 `build-profile.json5`，hvigor **静默产出 unsigned**，不报错）。
2. 或者从任何一台已配好 DevEco 签名的机器上拷一份 `default.p7b`，
   把它填进上面的 `-profileFile`，其余命令原样就能跑。

**两条路都不需要改代码，只缺一个能用的 profile 文件。**

---

## 附：**ArkTS 层** HMAC（`cryptoFramework`）与它的边界（2026-10-30）

App 的「离线现场演示」里有一段**端侧消息完整性**。**hilog 原文**（`hdc shell "hilog -x | grep OCMAC"`）：

```
I A0c0b1/OCMAC: verify OK (id=msg-0-1793296227909, sig=79479f2b92a9f51a…)
W A0c0b1/OCMAC: verify FAIL (reason=replayed, id=msg-0-1793296227909)
W A0c0b1/OCMAC: verify FAIL (reason=bad_signature, id=msg-1-1793296227909)
```

**三条一次跑全**：验签通过 → 重放被挡 → 篡改被抓。
存证：[`evidence/hlog-ocmac-hmac.txt`](evidence/hlog-ocmac-hmac.txt)

### 做法（外部评审 2026-10-30 的三句话）

1. **只签确定性序列化**：`message_id | timestamp | sender | receiver | kind | payload`。
   用 `|` 分隔而**不是** JSON —— 键序问题从根上消失；字段里的 `|` / `;` / `\` 先转义。
2. **时间窗 + nonce 去重一起做**：单有 HMAC 挡不住重放（Python 侧
   `src/ohcobid/transport/signed.py` 早就写过这条）。nonce 就是 `message_id`，
   台账按时间窗裁剪，防止无界增长。
3. **密钥是 toy key**：`ohcobid-toy-key-2026-not-a-secret`，**硬编码在代码里**。

### 这不是安全设计

- **toy key 硬编码**：拿到 HAP 的人都能提取；
- **不做密钥分发**：生产要走 hichain / 设备配对；
- **不防内部人**：拥有设备的人能改 key；
- **与 Python 侧尚未互通**：两侧都叫「规范串」但字节不同
  （Python 用 `json.dumps(sort_keys=True)`，本侧用 `|` 管道分隔）。
  **⇒ 跨语言互通还没做，不要声称「端云一致」。**

**层级说清楚**：这是 **ArkTS 层**（`@kit.CryptoArchitectureKit` 的 `cryptoFramework.createMac`），**不是原生 C 层**。`OCMAC` 这个 tag 只出现在 `modules.abc` 里，`libohcobid_native.so` 里没有 —— **别写成「原生层 HMAC」。**

### 接进传输通道了吗？**接了一半**

`DSoftBusGateway.ets` 的 `handleFrame()` 已经加了验签门 `authGate()`，`BUILD SUCCESSFUL`；默认 **`authEnforce = false`（观察模式）**，因为现有 Python 侧帧还没有 `sig` 字段，一上来强制会打断**已经跑通的 TCP 桥**（那条路与 DSoftBus 不是一回事）。

** 但观察模式的 `OCSRV: drop-check: ...` 日志还没在真实帧上触发过** ——
我发过 JSON 帧，`handleFrame` 没被走到（帧格式或端口不对）。
**所以：不声称「传输层已签名」。** 能说的是：
**验签逻辑已实现并单测通过；收帧门已接线且编译通过；尚未产生「真实帧被验/被丢」的日志证据。**

它证明的是**机制在设备上能跑**：算得出签名、验得出篡改、挡得住重放。
