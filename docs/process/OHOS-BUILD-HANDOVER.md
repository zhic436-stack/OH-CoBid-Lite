# ArkTS 编译错误交接单（2026-10-25 16:50 停手）

> **接手的人只需要看这一页。**
> 上一棒从 **14 条错误修到 2 条**，最后 2 条卡了 3 轮没动。

---

## 一、先看这个：构建链怎么跑

**关键教训**：PowerShell 的 `Tee-Object` **拿不到 hvigor 的 stderr**，
必须用 `cmd /c` 硬重定向，否则日志是空的（我在这上面浪费了一整轮）。

```powershell
$Root='D:\OH-CoBid-Lite\ohos-app'
$node='D:\DevEco Studio\tools\node\node.exe'
$hvigor='D:\DevEco Studio\tools\hvigor\bin\hvigorw.js'
Push-Location $Root
$env:PATH = 'D:\DevEco Studio\tools\node;D:\DevEco Studio\tools\ohpm\bin;D:\DevEco Studio\tools\hvigor\bin;' + $env:PATH
$env:DEVECO_SDK_HOME = 'D:\DevEco Studio\sdk'
cmd /c "`"$node`" `"$hvigor`" assembleHap --mode module -p product=default --no-daemon > BUILD-CURRENT.log 2>&1"
Pop-Location
```

**工具链现状**（都在本机，只是不在 PATH）：
- `hvigor 6.26.8` — `D:\DevEco Studio\tools\hvigor\bin\hvigorw.js`
- `node v24.14.1` — `D:\DevEco Studio\tools\node\node.exe`
- `ohpm` — `D:\DevEco Studio\tools\ohpm\bin\ohpm.bat`
- SDK — `D:\DevEco Studio\sdk\default\openharmony\`

---

## 二、已经修好的 12 条（别回退）

| 类 | 修法 |
| --- | --- |
| **编造的类型名** `DeviceStateChangeEvent` / `DiscoverSuccessEvent` | 换成 `.d.ts` 里的真内联形状；`DeviceStateChangeEvent` 拆成 `IDeviceStateEvent` 接口 |
| **`arkts-no-destruct-decls`**（2 处） | `for (const [k,v] of map)` → `map.forEach((v, k) => {...})` |
| **`arkts-no-untyped-obj-literals`**（4 处） | 加 `ReplyFrame` 接口，`reply()` / `encodeFrame()` 签名改用它 |
| **`arkts-no-obj-literals-as-types`** | 不用内联对象类型，必须显式 `interface` |
| **`arkts-no-indexed-signatures`** | `MessageBody` 去掉 `[key: string]: ESObject` |
| **声明顺序** | `DeviceSnapshot` → `MessageBody` → `ReplyFrame` 按依赖排 |
| **接口打架** | 删掉重复的 `DeviceBasicInfoLike`，统一用 `DeviceSnapshot` |
| **`clientId` 类型** | `socket.clientId` 是 `number`，统一 `String(...)` 当 map 键 |
| **`device_type` 类型** | 真 API `.d.ts:62` 是 **`string`**，不是 number |

---

## 三、剩下的 2 条（接手从这里开始）

### ① `DSoftBusGateway.ets:297:49` — No overload matches this call

```typescript
// 现在写的（报错）
abilityConnectionManager.on('receiveData', sessionId,
  (info: abilityConnectionManager.EventCallbackInfo): void => {
    this.onPayload(deviceId, new Uint8Array(info.data));
  });
```

**真签名**（`@ohos.distributedsched.abilityConnectionManager.d.ts:446`）：
```typescript
function on(type: 'receiveData', sessionId: number, callback: Callback<EventCallbackInfo>): void;
```

**已确认**：`sessionId` 是 `number`

**未确认（这是根因候选）**：
`EventCallbackInfo` 的字段里**有没有 `data`**？
我只看到 `.d.ts:231` 起的 `sessionId: number` 和 `reason?: DisconnectReason`，
**没看到 `data` 字段** ⇒ **`info.data` 可能不存在** ⇒ 这是我下一步要查的。

### ② `DSoftBusGateway.ets:61:33` — `Record<string, any>` 不是 `ReplyFrame`

**注意**：行号 61 对应的不是 `ReplyFrame` 的定义处，
说明**还有一处 `Record` 传给 `ReplyFrame` 参数**，我没找到。

**建议**：全局搜 `Record<`，逐个看是不是传给了 `reply()` / `encodeFrame()`。
已知还有这些（都可能有问题）：
```
:116 feed(chunk: Uint8Array): Array<Record<string, ESObject>>
:122 const frames: Array<Record<string, ESObject>> = []
:138 frames.push(JSON.parse(...) as Record<string, ESObject>)
:392 let frames: Array<Record<string, ESObject>> = []
:417 frame: Record<string, ESObject>
:472 let frames: Array<Record<string, ESObject>> = []
```

---

## 四、我对下一棒的建议

1. **先查 `EventCallbackInfo` 有没有 `data` 字段** —— 如果没有，`receiveData` 的回调要改成从别的字段取
2. **全局 `Record<` 清零** —— ArkTS 的 `arkts-no-untyped-obj-literals` 对 `Record` 不友好，
   要么换成显式 interface，要么加 `as` 断言到具体 interface
3. **每次改完只跑一次构建**，不要一次改多处（我第 10 轮就是一次改太多，错误从 5 涨到 15）

---

## 五、这条路走通之后能解锁什么

**这 2 条清掉，就是整个 GLM 63 条清单里 A–L 共 54 条的门槛。**

因为在此之前：
- `ohcobid-framework` 模块**从未进入构建图**（缺 5 个结构性文件，我 2026-10-25 补的）
- 所以 `DSoftBusGateway.ets` **从未被类型检查过**
- 所以那 5 处 `【待核对】` 注释**一直留着**

**HAP 编出来的那一刻，`docs/evidence/OHOS-SCOREBOARD.md` 里「编译通过 = 0」就能改成 23。**
