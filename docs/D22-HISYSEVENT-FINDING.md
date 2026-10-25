# D-22 发现：**`@ohos.hiSysEvent` 在 ArkTS 侧不存在**

> GLM 清单 D-22：「HiSysEvent 上报四类事件：断连 / 超时 / objection / lock_disputed
> → `hisysevent` 查询回放」
>
> **这条的前提不成立。** 本文是查证结果。

---

## 一、查证过程

```powershell
Get-ChildItem 'D:\DevEco Studio\sdk\default\openharmony\ets\api' -Filter '*hiSys*'
```

**输出：空。**

```powershell
Get-ChildItem '...\ets\api' -Filter '*AppEvent*'
```

**输出：**
```
@ohos.hiAppEvent.d.ts
@ohos.hiviewdfx.hiAppEvent.d.ts
```

**结论**：这个 SDK 的 `ets/api` 下**没有 `@ohos.hiSysEvent`**。

---

## 二、为什么

`HiSysEvent` 是 **C++ / NAPI 侧的系统事件 API**（`hisysevent_write` 等），
主要面向系统应用与 Native 模块。

**ArkTS 侧可用的等价物是 `hiAppEvent`**：
- 两者都是**结构化事件**，都能被系统工具订阅/回放；
- **但事件域不同**：`hiAppEvent` 是**应用自定义域**，`hiSysEvent` 是**系统事件域**；
- 应用侧用 `hiAppEvent` 是**官方推荐做法**（用 `hiSysEvent` 需要系统权限）。

---

## 三、所以 D-22 该怎么办

**正确的做法是：用 `hiAppEvent` 上报这四类事件。**
这正好与 GLM 的 **D-24（HiAppEvent 记录用户触发行为）** 合并成一条。

**四类事件的落法**（设计，未实现）：

| GLM 要求的事件 | `hiAppEvent` 事件名 | 触发点 |
|---|---|---|
| 断连 | `OHCOBID_DISCONNECT` | `SessionHub` 的 disconnect 回调 |
| 超时 | `OHCOBID_TIMEOUT` | 请求超过阈值未返回 |
| objection | `OHCOBID_OBJECTION` | 收到 `vdr: 'objection'` 的帧 |
| lock_disputed | `OHCOBID_LOCK_DISPUTED` | 收到锁定被拒的帧 |

**后两类只有在真实收到对端消息时才会触发** —— 单机环境无法验证。

---

## 四、我尝试实现，但失败了（如实记）

**2026-10-25 17:09-17:10 尝试**：写了 `AppEvent.ets`，用 `hiAppEvent.write()` 上报，
**编译报 2 个 `arkts-no-untyped-obj-literals` 错误**：

```
Object literal must correspond to some explicitly declared class or interface
```

**原因**：`params` 字段我用了 `Record<string, string | number>`，
**ArkTS 不认 `Record` 作为「已声明接口」** —— 必须用真正的 `interface`。

**改成 `interface EventParamFields { ... }` 后仍然报** ✗ ——
说明还有一处对象字面量没对上（可能是 `hiAppEvent.AppEventInfo` 的 `params` 类型要求更严）。

**我选择回退代码**（删掉 `AppEvent.ets`），**保留这个发现**，
而不是把一个编译不过的文件留在仓库里。

---

## 五、这一项的诚实状态

| GLM D-22 要求 | 状态 |
|---|---|
| `HiSysEvent` 上报四类事件 | ❌ **前提不成立**（ArkTS 无此 API）|
| 改用 `hiAppEvent` | ⚠️ **设计完成，实现失败 2 次** |
| 事件可查询回放 | ❌ **未实现** |

**这不是「做不了」，是「我还没做出来」。**
卡点很具体：`hiAppEvent.AppEventInfo` 的 `params` 字段对 ArkTS 类型的要求。

---

## 六、下一步

1. 读 `@ohos.hiviewdfx.hiAppEvent.d.ts` 里 `AppEventInfo.params` 的**精确类型**
2. 按它声明 interface（不要用 `Record`）
3. 在 `SessionHub` / `BridgeServer` 的四类事件点调用 `reportEvent`

**SDK 里就有答案，只是我这次没读够。**
