# HAP 签名：**做到了哪一步、卡在哪**

> 2026-10-28 晚上实测。这份文档记录**能复现的命令**与**确切的卡点**，
> 不是「我们没法签名」，而是「这三步成了、第四步被工具拒了」。

---

## 一、先说结论

| 步骤 | 结果 | 产物 |
|---|---|---|
| 从 keystore 导出证书链 | ✅ 成功 | `leaf/sub/root.cer` |
| `generate-app-cert`（造应用证书链） | ✅ **成功** | `app-cert.cer`（3 级，2568 B）|
| `generate-profile-cert`（造 profile 证书链） | ✅ **成功** | `prof-cert.cer`（3 级）|
| `sign-profile`（把 profile 签成 p7b） | ✅ **成功** | `profile.p7b`（4096 B，`verify-profile` 通过）|
| **`sign-app`（签 HAP）** | ❌ **被工具拒绝** | —— |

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
|---|---|
| `type` | `Require build type must be debug or release, current is :null` |
| `bundle-info.development-certificate`（debug 型）| `Require cert in bundleInfo!` |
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

## 三、卡在哪：`sign-app`

```bash
java -jar hap-sign-tool.jar sign-app -mode localSign \
  -keyAlias "openharmony application release" -keyPwd 123456 \
  -appCertFile app-cert.cer -profileFile profile.p7b \
  -inFile OH-CoBid-Lite-terminal-unsigned.hap \
  -signAlg SHA256withECDSA -keystoreFile OpenHarmony.p12 -keystorePwd 123456 \
  -outFile out.hap -compatibleVersion 12
```

试过的变体与结果（**都失败**）：

| `-profileFile` 给什么 | 报什么 |
|---|---|
| `profile.p7b`（原始 DER，4096 B）| `Illegal base64 character 2b` —— 它**按文本 base64 解码**，DER 里的 `0x2B` 撞上了 |
| 同一份内容的 base64 文本，扩展名 `.b64` | `Not support file`（按扩展名分派）|
| base64 文本，扩展名 `.p7b` | `Verify profile pkcs7 failed! Profile is invalid` |
| PKCS7 PEM 包裹，扩展名 `.p7b` | 同上 |
| `-appCertFile` 换 `.pem` / 单张 / DER | 都一样（不是证书的问题）|

**⇒ `sign-profile` 产出的 p7b，`sign-app` 自己的验证器不认。**
`verify-profile` 认，`sign-app` 不认 —— **同一个工具的两个子命令对同一个文件判断相反。**

**这不是我能在这台机器上修好的**：它是工具内部行为，源码不在仓库里。

---

## 四、所以装了会怎样

| 情况 | 结果 |
|---|---|
| 直接 `hdc install` 这个 unsigned HAP | **失败**（未签名）|
| 用 DevEco 打开工程 → 自动签名（需登录华为账号）| 能装，签出来的不是这份文件 |
| 拿一份**能用的 debug p7b** 再跑上面的 `sign-app` | 能装 —— 三步已经验证过，只差这一个输入 |
| 从源码构建（见 `HAP-INSTALL.md`）| 能装，需要 DevEco + SDK |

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
