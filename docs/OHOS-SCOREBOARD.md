# 鸿蒙含量计分板（GLM 任务 N-58）

> **这张表的用途**：把「融入了多少鸿蒙」变成评委**一眼可见的数字**。
> **它的规矩**：**不吹**。每个 API 分三档验证深度，**没到那档就标没到**。

---

## 一、总览

| 指标 | 数字 |
|---|---|
| 覆盖 OpenHarmony 子系统 | **3 个子系统家族**（通信 / 数据与资源 / 应用框架）|
| 实际调用的 API 家族 | **6 个** |
| API 调用点（含重复） | **23 处** |
| **编译通过**的调用点 | **0 处**（见第四节）|
| **运行验证**的调用点 | **2 处**（`net.http`、`resourceManager`）|
| 声明的权限 | **2 个** |

---

## 二、子系统 × API × 调用点 × 验证深度

**验证深度三档**：
- **L1 声明**：代码里 import 并调用了，但**从未被编译**
- **L2 编译**：通过 hvigor 类型检查
- **L3 运行**：在模拟器/真机上实际执行过

| 子系统 | API | 调用点 | 深度 | 证据 |
|---|---|---|---|---|
| **网络** | `@ohos.net.http` | 1 处 | **L3** | `EMULATOR-RUN-RECORD.md` 的 `NETSTACK: size:475` |
| **分布式硬件** | `@ohos.distributedDeviceManager` | **7 处** | **L1** ⚠️ | `DSoftBusGateway.ets` —— **hvigor 报 14 个类型错误**（含 2 个编造的类型名），见 `evidence/ohos-build-20261025.log` |
| **应用框架** | `@ohos.app.ability.common` | 1 处 | L1 | `Index.ets` |
| **资源** | `@ohos.resourceManager` | 4 处 | **L3** | 离线演示快照读取（`overview-snapshot.json`），模拟器实跑 |
| **路由** | `@ohos.router` | 2 处 | **L1** | `Index.ets` → `DistributedDemo`（本轮新增，未编译）|
| **基础** | `@ohos.util` | 8 处 | **L2** | TextEncoder/TextDecoder（`entry` 模块编译通过）|
| **UI** | ArkUI（`@Entry` / `@Component` / `@State`）| 全页面 | **L3** | `state #FOREGROUND` + 三张实拍 |

**子系统归属**（按 OpenHarmony 官方分层）：
- **通信子系统**（`net.http`）✅
- **分布式硬件子系统**（`distributedDeviceManager`）⚠️
- **应用框架子系统**（`app.ability.common`、`router`、ArkUI）✅
- **基础工具**（`util`、`resourceManager`）✅

---

## 三、权限清单（最小化审计）

| 权限 | 用途 | 出处 |
|---|---|---|
| `ohos.permission.INTERNET` | 连主机侧只读控制台（`/api/overview`）| `entry/src/main/module.json5` |
| `ohos.permission.GET_NETWORK_INFO` | 判断网络状态，决定是否进离线模式 | 同上 |

**只有 2 个** —— 这是**刻意的**：不申请分布式数据同步、不申请读写外部存储、不申请位置。

**但代价是**：`distributedDeviceManager` 的真实使用**需要 `ohos.permission.DISTRIBUTED_DATASYNC`**，
**当前没申请** —— 因为那条路径**还没跑通过**，先不申请一个用不上的高权限。

---

## 四、最关键的一行：**编译通过 = 0**

这是这张表最不好看、但必须写在最显眼处的数字。

### 为什么

**`ohcobid-framework` 模块从未进入构建图** —— 缺 5 个结构性文件：

| # | 缺什么 | 何时补的 |
|---|---|---|
| 1 | `ohcobid-framework/build-profile.json5` | 2026-10-25 |
| 2 | `ohcobid-framework/hvigorfile.ts` | 2026-10-25 |
| 3 | `module.json5` 误用 HAP 专属 `deliveryWithInstall` | 2026-10-25 改 |
| 4 | 根 `build-profile` 模块名与 `module.json5` 不一致 | 2026-10-25 对齐 |
| 5 | `oh-package.json5` 的 `main` 指向不存在的根 `index.ets` | 2026-10-25 修 |

**补完之后 hvigor 第一次编译到框架模块，立刻报出 14 个错误**，其中两个是**编造的类型名**：

```
'distributedDeviceManager' has no exported member named 'DeviceStateChangeEvent'
Namespace 'distributedDeviceManager' has no exported member 'DiscoverSuccessEvent'
```

**从 SDK 的 `.d.ts` 查到的真签名是内联形状**：

```typescript
on(type: 'deviceStateChange', callback: Callback<{
  action: DeviceStateChange; device: DeviceBasicInfo;
}>): void;
on(type: 'discoverSuccess', callback: Callback<{ device: DeviceBasicInfo }>): void;
```

⇒ **原代码是凭记忆写的**，`【待核对】` 注释写的不是谦虚，是事实。

---

## 五、诚实的自我评分

| 维度 | 我们 | 满分 | 我们的实际情况 |
|---|---|---|---|
| 子系统覆盖 | **3 个家族 / 6 个 API** | —— | 薄 |
| 调用深度 | **L3 有 2 处，L1 有 3 处** | —— | 浅 |
| 编译通过 | **0** | —— | **不合格** |
| 权限最小化 | **2 个** | —— | 好（但也是因为没用上分布式权限）|
| 分布式能力 | **1 处（未编译）** | —— | **最弱** |

**一句话**：**这是一个「单机 HTTP 客户端 + 一个未编译的分布式网关」的鸿蒙应用。**
**网关里的代码是照着文档写的，但从没编译过。** 这张表就是承认这件事。

---

## 六、要把它变成什么样

| 目标 | 现在 | 要做到 |
|---|---|---|
| 编译通过 | 0 | **≥ 23 处全 L2** |
| 分布式真运行 | L1 | **`deviceManager` 至少 1 处 L3** |
| 子系统数 | 3 | **5+**（加 DFX、数据）|
| 权限 | 2 | **3–4**（加 `DISTRIBUTED_DATASYNC`）|

**这些是 GLM 63 条里 A/C/D/E/F 组的目标，不是今天能完成的。**

---

## 七、复算

```bash
# API 调用点统计
grep -rn "from '@ohos\." ohos-app --include=*.ets --include=*.ts \
  | grep -v build/ | grep -v oh_modules

# 权限
grep -A6 requestPermissions ohos-app/entry/src/main/module.json5

# 编译错误
cat docs/evidence/ohos-build-20261025.log | grep -c "Error Message"
```
