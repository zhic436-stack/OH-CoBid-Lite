# 框架复用夹具（**不是第二个应用，不参与提交**）

> ## ⚠️ 先读这一段
>
> **提交要求的是一仓一应用。本仓库提交的应用是 `ohos-app/`，
> bundle 名 `com.ohcobid.lite.terminal`。**
>
> 这个目录**不是应用提交物**，是**一个测试夹具** —— 它存在的唯一目的，
> 是让「框架包可以被别的应用直接复用」这句话可验证。
>
> `bundleName` 故意不同（`com.ohcobid.consumer`），**这正是它要证明的事**：
> 一个不同包名的独立工程，只写一行 `file:` 依赖，就能用上框架包。
> 如果包名相同，就证明不了「别人能用」。
>
> 它**不产出交付物**、**不进提交清单**、**产物在 .gitignore 里**。

---

## 它证明什么

`@ohcobid/framework` 的可复用性一直只是**声明**：
「别的鸿蒙应用写一行 `file:` 依赖就能接进来」。

这个工程把它变成可验证的东西。全部业务代码就一页 ArkTS
（`consumer/src/main/ets/pages/Index.ets`），只有 import + 三个调用，
**没有复制粘贴任何协议实现**：

```typescript
import { codecSpeedup, nativeVdrWalkthrough, nativeServerBench, nativeAvailable }
  from '@ohcobid/framework';
```

## 唯一的依赖声明

```json5
// consumer/oh-package.json5
"dependencies": {
  "@ohcobid/framework": "file:../../ohos-app/ohcobid-framework"
}
```

注意 `../../`：`file:` 路径相对于**这个模块**，不是工程根。

## 还要在模块列表里

跨工程目录引用本地模块时，光有 `file:` 依赖不够，框架包也要作为模块出现在
`build-profile.json5` 的 `modules` 里（`srcPath` 指回仓库里那一份）：

```json5
{
  "name": "ohcobid_framework",
  "srcPath": "../ohos-app/ohcobid-framework",
  "targets": [{ "name": "default" }]
}
```

**这一条是踩出来的**：只写 `file:` 不写模块，框架的 `.ets` 会被当普通源码编，
然后报一堆 `ERROR File: .../index.ets` —— 看起来像框架有错，其实是没被当模块。

## 怎么跑

```bash
cd ohos-app-reuse-fixture
ohpm install --all
DEVECO_SDK_HOME=<sdk> node <hvigorw.js> assembleHap --mode module -p product=default --no-daemon
```

产物 `consumer/build/default/outputs/default/consumer-default-unsigned.hap` 里带着
`libs/x86_64/libohcobid_native.so` —— **框架的原生层跟着一起走了**。

## 设备上跑出来什么

装上（bundle `com.ohcobid.consumer`）并启动后，界面显示三行：

```
第三方应用 · 只依赖 @ohcobid/framework
C 451ns vs ArkTS 30100ns = 66.8x (n=20000,chk=1)
OPEN → OK:VERIFYING → OK:VALIDATED → VALIDATED:3:1 → OK:RESOLVED → ERR:RESOLVED
```

截图：`docs/evidence/screens/13-consumer-app.png`

## ⚠️ 关于 66.8x 这个数

**不要引用它。** 它与主应用的 **30.3x** 不是同一个测量条件：

| | 这个夹具 | 主应用 |
|---|---|---|
| 轮数 | 20,000 | **100,000** |
| ArkTS 侧基线 | 30,100 ns（冷启动、轮数少）| **6,030 ns** |
| 结论 | 位数不可信 | **可引用** |

这个夹具的用途是**证明可复用**，不是产出性能数字。
性能数字以主应用（预热 + 10 万轮）为准。
