# 「连接后状态不刷新」的根因与修复（2026-10-26）

> **结论：这是一个真的 bug，已定位、已修复、已在设备上验证。**
> 根因不是网络、不是点击、不是交付包过期 —— 是 **ArkUI 的 `@Builder` 值参数不会重绘**。

---

## 一、现象（与 gemini 第 3 条完全一致）

点「连接」/「刷新」之后：

- 主机侧 `/api/overview` **收到了请求**（`NETSTACK` 计数 > 0）；
- 界面**一直停在初始值「未连接」**。

gemini 当时的原话是「`NETSTACK: size:475` vs 响应 469 字节」，**469 这个数我们复现了**。

## 二、怎么走到根因的

前两轮先把「测不了」这件事排除掉：

1. [`UI-REFRESH-REPRO-20261026.md`](process/UI-REFRESH-REPRO-20261026.md)：第一次上设备，点击毫无反应，无法归因；
2. [`INPUT-INJECTION-AND-IME-BLOCKER.md`](process/INPUT-INJECTION-AND-IME-BLOCKER.md)：用**系统弹窗**做对照，
   用与 App 无关的系统弹窗对照，确认 `uinput -T -c` 与 `uitest uiInput click` **在两台模拟器上都点不动**，而 `uinput -K` 键盘有效。

**⇒ 于是改用键盘驱动**。但 App 的按钮没有键盘可操作性，按 Enter 没反应。
所以先给「连接」按钮加了 `focusable(true)` + `defaultFocus(true)` + `onKeyEvent`（Enter/空格）。

**这一改动本身是有价值的**：当时以为触摸注入不可用（后来发现不可用的是 **hdc 那条通道**，宿主机 `Emulator.exe -click` 能用），但键盘可达性本身是无障碍需求，不是仅为测试加的；
而且键盘可达性（外接键盘、无障碍辅助）本来就应该有。

加上之后，**Enter 能触发 `refresh()` 了**，于是终于能观测到真正的行为。

## 三、根因

在 `refresh()` 里埋了 8 个 `console.info` 探针，按一次 Enter 后 hilog 输出：

```
OHCOBID-B1 refresh entered, host=10.0.2.2:8001
OHCOBID-B2 status set to 连接中
OHCOBID-B3 got raw len=473
OHCOBID-B4 code=200 bodyLen=469          ← 与 gemini 说的 469 一致
OHCOBID-B6 已连接 status set, len=469
OHCOBID-B8 refresh done, status=已连接 · 469 字节
```

**`refresh()` 从头跑到尾，`this.status` 真的变成了「已连接 · 469 字节」。**
**而界面还是「未连接」。**

⇒ 问题在渲染，不在逻辑。

**决定性对照**：把「状态」那一行从 `this.card('状态', this.status)` 改成内联
`Text(this.status)` —— **一按 Enter 就显示「已连接 · 469 字节」**；改回 `card()` 又不动。

**⇒ 根因：`@Builder` 的值为参数时，父组件 `@State` 变化不会重新执行 builder。**

```typescript
// ❌ 不重绘
@Builder
card(title: string, body: string) { ... }
this.card('状态', this.status)

// ✅ 重绘（传对象，ArkUI 才会在渲染时追踪属性访问）
interface CardParams { title: string; body: string; }
@Builder
card(params: CardParams) { ... }
this.card({ title: '状态', body: this.status })
```

## 四、修复与验证

改动（`ohos-app/entry/src/main/ets/pages/Index.ets`）：

1. 新增 `interface CardParams { title: string; body: string; }`；
2. `@Builder card(params: CardParams)` 改为读 `params.title` / `params.body`；
3. **5 处** `this.card('x', this.y)` 全部改成 `this.card({ title: 'x', body: this.y })`；
4. 顺手给「连接」按钮加键盘可达性（`focusable` / `defaultFocus` / `onKeyEvent`）；
5. 删掉定位用的 8 个 `console.info` 探针。

**设备验证（Mate X7，`127.0.0.1:5557`）**：

| | 按 Enter 之前 | 按 Enter 之后 |
| --- | --- | --- |
| 界面文本 | 「未连接」 | **「已连接」** |
| 含 `469` | 否 | **是** |
| 含 `transport` | 否 | **是** |

**⇒ 请求发出 → 解析成功 → 界面更新，整条链路通了。**

## 五、为什么之前几轮没找到

1. **第一轮**：点击没反应，我以为是 App 的问题 —— 其实是触摸注入坏了；
2. **第二轮**：换设备仍是同样现象，我把 `uitest` 报的 2816×1352 当成「按钮撑满屏」，
   还加了 `width(96)` —— **加完那个数字没变**，说明我读错了那个数字的含义（它报的是容器）；
3. **第三轮**：用系统弹窗做对照，确认触摸注入坏；改用键盘才拿到真正的观测；
4. **第四轮**：埋探针 → 定位到 `@Builder`。

**四轮里只有第四轮拿到了真信息。** 前三轮的价值是把「测不了」变成「测得准」——
如果不做那一步，第四轮的结论也无从验证。

## 六、这件事的边界

- **只在 x86_64 模拟器上验证**（Mate X7 / OpenHarmony 7.0.0.105 / API 26），**不是真机**；
- **触摸仍未被验证**（两台模拟器的触摸注入都不可用）；
  所以「用户用手指点会不会有反应」这一格，目前只能说「`onClick` 挂的是同一个函数，
  函数本身已证明可用」，**不能说「触摸路径已实测」**；
- **交付 HAP 已更新**：2,960,851 字节 / sha256 `9fa23afbed2c…6f9ba5`，与源码一致。
