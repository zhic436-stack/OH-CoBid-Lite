# HAP 构建：未完成项与排障记录（内部）

> 本文件是**内部工作记录**，不进提交面。

## 五、尚未完成（如实，且不在本机权限内）

1. **签名**：需在 DevEco 内勾选 `Signing Configs → Automatically generate signature`（华为账号绑定），
   之后同一条命令产出**已签名 HAP**；
   实测：系统驱动库只有扩展驱动 `hdbusext.inf`（无基驱动）、DevEco 安装目录内**无任何** `.inf/.sys/.cat`、
   两版 `hdc` 均**无**驱动安装命令、`pnputil /restart-device` 非管理员失败、
   华为云 harmonyos 镜像 / npmjs / npmmirror / 华为云 npm 全 404，`repo.harmonyos.com` 与 `ohpm` 401，
   `developer.huawei.com` 403，OpenHarmony `developtools_hdc` 无 Windows 驱动目录；
