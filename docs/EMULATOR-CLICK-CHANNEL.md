# `Emulator.exe` 自己就能点击和读控件树（2026-10-26）

> **这是本项目在模拟器上做 UI 验证时最重要的一条发现。**
> 之前一直以为「触摸注入坏了、没法验 UI」，其实是**用错了通道** ——
> `hdc` 那套（`uinput` / `uitest`）在这台机器上不通，
> 而宿主机的 `Emulator.exe` 自己有一整套输入与布局接口，**完全绕开 hdc**。

---

## 一、能用的两条命令

```bat
:: 读控件树（含 widget id、bounds、文本）
Emulator.exe -instance "Mate X7" -uiLayout
::   输出两行：Scenario simulation success. / Analysis saved to: E:/huawei/Mate X7/uiLayout/analysis.md
::   analysis.md 里每个控件一行，形如：
::   - Button 刷新 [id:38] [top: 1758, left: 376, width: 188, height: 125]

:: 按控件 id 点击（也可按坐标 toX toY）
Emulator.exe -instance "Mate X7" -click 38
::   输出：Click performed successfully
```

还有这些（`-instance <name>` 后面可以接）：

| 参数 | 作用 |
| --- | --- |
| `-uiLayout [-i] [-a]` | 控件树；`-i` 不合并窗口、`-a` 带字体属性 |
| `-click <widgetId>` / `-click <toX> <toY>` | 点击 |
| `-slide "<widgetId> <direction>"` / `-slide "<x1> <y1> <x2> <y2>"` | 滑动 |
| `-fill "<widgetId> <text>"` | 向输入框写文本（**这条没验过**） |
| `-power` | 电源键 |
| `-screenshot [-screenshotPath <path>]` | 截图（**这条没验过**） |

**注意**：`-slide` 在熄屏时会失败并明确报 `Device screen is off (powered down)` —— 那就先 `-power`。

## 二、它解决的三个问题

### 1. gemini 第 3 条「连接后状态不刷新」——**用真实点击验完了**

```
点击前： Text 未连接 [id:27]
执行：   Emulator.exe -instance "Mate X7" -click 38
输出：   Click performed successfully
点击后： Text 已连接 · 469 字节 [id:27]
NETSTACK：2
```

**这是「点下去 → 发请求 → 解析 → 界面更新」整条链路的端到端证据**，
而且用的是**真实触摸事件**（不是键盘模拟，也不是直接调函数）。

### 2. `bars()` 的 `@Builder` 修复——**也在设备上验完了**

上一轮修 `bars` 之后只能说「编译过 + 静态检查守住了」，因为「离线演示」按钮点不到。
用 `-click 40` 之后：

```
点击前： 无「方法对比」
点击后： Text 方法对比（随包快照 · phase2A 管线复现轮，非效果对照）：调用次数 / 平均 tokens [id:46]
        Text 任务清单 [id:72]
```

**`costRows` 从 `@State` 变化到 `bars()` 重新渲染，实测通过。**

### 3. 顺带证伪了我自己的一个错误结论

第 60 轮我把 `uitest dumpLayout` 报的「连接按钮 2110×1535」当成布局缺陷，
还加了 `width(96)`。**真实控件树是：**

```
Button 连接 [id:22] [top: 601, left: 1860, width: 300, height: 125]
Button 刷新 [id:38] [top: 1758, left: 376, width: 188, height: 125]
```

**每个按钮都是正常的百来像素。** `uitest` 那套报的 bounds 在这台机器上不可信。

## 三、和之前两条结论的关系

| 之前的结论 | 现在怎么看 |
| --- | --- |
| [`INPUT-INJECTION-AND-IME-BLOCKER.md`](process/INPUT-INJECTION-AND-IME-BLOCKER.md)：`uinput -T -c` 与 `uitest uiInput click` 点不动系统弹窗，`uinput -K` 键盘有效 | **那条观察本身没错** —— 它验的是 hdc 那套。但由此推出的「在这台机器上没法验 UI」**是错的**，因为还有 `Emulator.exe` 这条通道 |
| [`UI-REFRESH-ROOT-CAUSE-AND-FIX.md`](UI-REFRESH-ROOT-CAUSE-AND-FIX.md)：结论是修 `@Builder` 值参数 | **结论成立**，而且现在**证据更强**：当时靠键盘 Enter + 内联 Text 对照，现在有真实点击的完整链路 |
| 第 60 轮「连接按钮撑满屏是布局缺陷」 | **错的**，已撤回 |

## 四、还没验的

- `-fill`（往输入框写文本）—— 没试过，所以「改主机 IP」这条路径仍未实测；
- `-screenshot`（截图）—— 没试过。如果能用，`hdc file recv` 挂死那个问题也就绕过去了；
- **熄屏状态下的操作** —— `-power` 之后要等一会儿，`-slide` 才不报错。

## 五、给下次的命令模板

```bat
:: 1. 起模拟器
Emulator.exe -start "Mate X7"

:: 2. 等它就绪，装包、启动
hdc -t 127.0.0.1:5555 install -r deliverables\OH-CoBid-Lite-terminal-unsigned.hap
hdc -t 127.0.0.1:5555 shell "aa start -a EntryAbility -b com.ohcobid.lite.terminal"

:: 3. 读控件树，找 id
Emulator.exe -instance "Mate X7" -uiLayout

:: 4. 点
Emulator.exe -instance "Mate X7" -click <id>

:: 5. 再读一次控件树，对比文本
Emulator.exe -instance "Mate X7" -uiLayout
```

**关键点：装包和启动仍走 `hdc`（这条通），点击和读布局走 `Emulator.exe`（这条也通），
两条通道各管各的。**
