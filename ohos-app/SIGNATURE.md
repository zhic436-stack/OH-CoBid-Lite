# 签名材料说明（已移出公开仓库）

签名材料**不在本仓库内**。原因：即使是公开证书，签名配置档与证书链也不适合随公开仓库分发；
且赛事评审**不需要**它们（HAP 已在仓库内可直接查看/构建）。

## 原来放了什么

| 类型 | 文件 | 是否敏感 |
|---|---|---|
| 证书链 | `ca.pem` / `root.pem` / `leaf.pem` / `app-*.pem` | 否（公开证书） |
| 证书 | `*.cer` | 否（公开证书） |
| 签名配置档 | `ohcobid.p7b` | 否（不含私钥） |

**本仓库从不包含**：`*.p12` / `*.pfx` / `*.jks` / `*.keystore` / `*.key` / `*.p8` 等私钥材料。
`.gitignore` 已忽略这些后缀与 `.env`。

## 想自己重新签名

用你自己的 DevEco 材料在本地生成，路径放在 `ohos-app/signature/`（该目录已被 gitignore），**不要提交**。

## 当前仓库里还有什么

- `ohos-app/entry/build/default/outputs/default/entry-default-unsigned.hap`：未签名 HAP（可复现构建产物）
- 构建链说明：`ohos-app/MANUAL-BUILD-CHAIN.md` / `ohos-app/BUILD-TOOLCHAIN.md`

# 签名材料说明（安全边界）

本目录只包含**公开证书**与签名后的产物，用于复核 HAP 构建链：

| 类型 | 文件 | 是否敏感 |
|---|---|---|
| 证书链 | `ca.pem` / `root.pem` / `leaf.pem` / `app-*.pem` | 否（公开证书） |
| 证书 | `*.cer` | 否（公开证书） |
| 签名配置档 | `ohcobid.p7b` | 否（不含私钥） |

**本仓库从不包含**：`*.p12` / `*.pfx` / `*.jks` / `*.keystore` / `*.key` 等私钥材料。
`.gitignore` 已把这些后缀与 `.env` 一并忽略。若要重新签名，请用你自己的 DevEco 材料在本地生成，不要提交。
