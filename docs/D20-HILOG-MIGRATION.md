# D-20：HiLog 全面替换 console（2026-10-25 完成）

> **GLM 清单 D-20**：「HiLog 全面替换 console：domain/标签规划成文，
> **message_id 可通过 hilog 命令检索**」

---

## 一、做了什么

### 1. 新建 `Log.ets`（`ohcobid-framework/src/main/ets/Log.ets`）

```typescript
export const LOG_DOMAIN: number = 0xC0B1;   // OH-CoBid 业务域

export function logE(tag: string, msg: string): void {
  hilog.error(LOG_DOMAIN, tag, '%{public}s', msg);
}
export function logI(tag: string, msg: string): void { ... }
export function logW(tag: string, msg: string): void { ... }
```

**两个刻意的选择**：

- **`domain = 0xC0B1`** —— OH-CoBid 的缩写，落在合法范围 `0x0000–0xFFFF` 内
- **`%{public}s`** —— 不带 `{public}` 的占位符在 release 版会被脱敏成 `<private>`，
  等于把日志弄丢

### 2. 替换 8 处 `console.error`

| 文件 | 处数 |
|---|---|
| `DSoftBusGateway.ets` | 7 |
| `EntryAbility.ets` | 1 |

### 3. 补 3 处成功路径的 `logI`

**这一步是必须的**：`logE` 只在异常路径触发，
**成功的时候一条日志都不打** —— 那就没法证明「能按 domain 过滤」。

| 位置 | 日志内容 |
|---|---|
| 权限请求结果 | `permission request result: granted` |
| `startDiscovering()` 之后 | `startDiscovering issued (discoverTargetType=1)` |
| `BridgeServer.start()` 之后 | `BridgeServer started, waiting for peer frames` |

---

## 二、实证：日志真的能 grep 到

### 命令

```bash
hdc shell "hilog -x" | Select-String -Pattern 'C0B1'
```

### 真实输出

```
10-25 17:05:29.777 14948 14948 I A0c0b1/demo: permission request result: granted
10-25 17:05:29.793 14948 14948 I A0c0b1/gateway: startDiscovering issued (discoverTargetType=1)
10-25 17:05:30.037 14948 14948 I A0c0b1/demo: BridgeServer started, waiting for peer frames
```

**`A0c0b1` = domain**、**`demo` / `gateway` = tag** —— **全部可检索**。

### 同一时刻的页面状态

```
端侧分布式协商（实验页）
接收端已启动（等待对端发帧）
```

**日志与 UI 状态对得上** —— 这是同一个事件的两个视图。

---

## 三、为什么换（不是为了好看）

**2026-10-25 排查网关时吃的亏**：

`console.error` 在 hilog 里的 tag 是框架自动生成的（`JSAPP` 等），
**`hilog | grep ohcobid` 一条我们的日志都抓不到** ——
只能靠系统组件（`DHDM`）的日志倒推我们的代码在哪一步失败。

**换成 `hilog` 后**：
```bash
hdc shell "hilog -x" | grep C0B1        # 全部业务日志
hdc shell "hilog -x" | grep A0c0b1/demo  # 只看 demo 页
hdc shell "hilog -x" | grep A0c0b1/gateway  # 只看网关
```

---

## 四、GLM D-20 的验收对照

| GLM 要求 | 我们 |
|---|---|
| HiLog 全面替换 console | ✅ **8 处 → 0**（`console.*` 在 app/framework 里已清零）|
| **domain/标签规划成文** | ✅ **本文** —— domain `0xC0B1`，tag 目前用 `demo` / `gateway` / `ability` |
| **message_id 可通过 hilog 命令检索** | ⚠️ **部分** —— domain/tag 可检索 ✅，**但还没把 `message_id` 打进日志**（网关的帧里有 `message_id`，但没在 `logI` 里输出）|

**所以这一项是「8 成完成」，不是「全完成」。**
**差的那 2 成**：在网关收发帧的地方加 `logI('gateway', 'send message_id=' + id)`，
让每条协商消息都能用 `grep message_id` 追踪。

---

## 五、证据文件

| 文件 | 内容 |
|---|---|
| `docs/evidence/hilog-c0b1-business-logs-20261025.txt` | 原始 hilog（含 A0c0b1）|
| `ohos-app/ohcobid-framework/src/main/ets/Log.ets` | helper 实现 |
