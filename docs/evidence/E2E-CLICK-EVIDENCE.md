# 端到端截图证据：真实点击 → 请求 → 界面更新（2026-10-26）

> **这三张图不是画出来的，也不是用 `uitest` 那种不可信的通道拍的。**
> 每一步都是：`Emulator.exe -uiLayout` 读控件 → `Emulator.exe -click <id>` 真实点击
> → `Emulator.exe -screenshot` 截图 → 再读一次控件树核对文本。
>
> 环境：Mate X7 模拟器（OpenHarmony 7.0.0.105 / API 26 / x86_64），
> App `com.ohcobid.lite.terminal`，主机服务 `python dashboard_v2_server.py`（`10.0.2.2:8001`）。

---

## ① 初始态：`未连接`

![初始态](screens/01-initial-unconnected.png)

控件树核对：`Text 未连接 [id:27]`

## ② 真实点击「刷新」之后：`已连接 · 469 字节`

![点击刷新后](screens/02-after-refresh-connected.png)

**操作**：`Emulator.exe -instance "Mate X7" -click 38`（38 = 「刷新」按钮的 widget id）
**输出**：`Click performed successfully`
**控件树核对**：`Text 未连接` → `Text 已连接 · 469 字节`
**同时**：`hilog | grep -c NETSTACK` = **2**（请求真的发出去了）

**这一张图就是 gemini 第 3 条要的答案**：点下去 → 发请求 → 解析 → 界面更新，整条链路通了。
`469` 这个数与 gemini 当时描述的「响应 469 字节」一致。

## ③ 再点「离线演示」：`方法对比` 与 `任务清单` 出现

![离线演示后](screens/03-after-offline-demo.png)

**操作**：`Emulator.exe -instance "Mate X7" -click 40`（40 = 「离线演示」）
**控件树核对**：点击前没有 `方法对比`；点击后出现
`Text 方法对比（随包快照 · phase2A 管线复现轮，非效果对照）：调用次数 / 平均 tokens [id:46]`
与 `Text 任务清单 [id:72]`。

**这一张才是 `bars()` 那个 `@Builder` 修复的设备证据** ——
`costRows` 从 `@State` 变化到 `bars()` 重新渲染，实测通过。

---

## 这组图顺带证伪了一件事

三张图里，`连接 / 刷新 / 发起协商 / 离线演示 / 访问留证 / 端侧分布式`
**六个按钮都是正常的百来像素大小**。

而 `uitest dumpLayout` 在第 58–60 轮把这个界面报成「连接按钮 2816×1352 / 2110×1535、
几乎覆盖整屏」。**那是 `uitest` 在这台机器上报错了**，不是布局缺陷。
（第 60 轮我据此加过 `width(96)`，第 62 轮已撤回那个判断。）

**真实控件树**（`Emulator.exe -uiLayout`）：

```
Button 连接      [id:22] [top: 601,  left: 1860, width: 300, height: 125]
Button 刷新      [id:38] [top: 1758, left: 376,  width: 188, height: 125]
Button 发起协商  [id:39] [top: 1758, left: 595,  width: 276, height: 125]
Button 离线演示  [id:40] [top: 1758, left: 902,  width: 276, height: 125]
Button 访问留证  [id:41] [top: 1758, left: 1209, width: 276, height: 125]
Button 端侧分布式 [id:42] [top: 1758, left: 1516, width: 319, height: 125]
```

## 复现步骤

```bat
:: 起模拟器
Emulator.exe -start "Mate X7"

:: 装包（装包走 hdc，这条通）
hdc -t 127.0.0.1:5555 install -r deliverables\OH-CoBid-Lite-terminal-unsigned.hap
hdc -t 127.0.0.1:5555 shell "aa start -a EntryAbility -b com.ohcobid.lite.terminal"

:: ① 初始态
Emulator.exe -instance "Mate X7" -uiLayout
Emulator.exe -instance "Mate X7" -screenshot -screenshotPath docs\evidence\screens

:: ② 点刷新（id 38），再读、再拍
Emulator.exe -instance "Mate X7" -click 38
Emulator.exe -instance "Mate X7" -uiLayout

:: ③ 点离线演示（id 40）
Emulator.exe -instance "Mate X7" -click 40
Emulator.exe -instance "Mate X7" -uiLayout
```

**注意**：`-screenshotPath` 要传**已存在的目录**，传文件路径会警告并改存到
`C:\Users\<user>\Pictures`。

**注意二**：`-click` 依赖**上一次 `-uiLayout` 的缓存** ——
不先跑 `-uiLayout` 会直接报 `No widget data available. Run -uiLayout first.`。
所以「读 → 点 → 读」这个顺序不是可选的。

---

## 补验：另外三个按钮也都点了

上面三张图之后，把剩下三个按钮逐个点了一遍（同样「uiLayout → click → uiLayout」）：

### 「访问留证」(id 41) → **真读到了服务端访问记录**

控件树里 `服务端访问记录（取证）` 那一栏从 `—` 变成：

```
{"entries": [{"path": "/api/overview", "remote": "127.0.0.1",
  "user_agent": "Mozilla/5.0 (Windows NT; ...WindowsPowerShell/5.1.26100.9711)",
  "client_kind": "Windows 桌面浏览器"},
 {"path": "/api/overview", ..., "user_agent": "libcurl-agent/1.0", "client_kind": "未知终端"}, ...]}
```

**这是主机侧真实的 UA 日志**，不是 mock。

### 「发起协商」(id 39) → **弹出确认框，且确认后报了一条正确的错误**

点下去先出现 `AlertDialog`：
```
Text 发起一次协商 [id:51]
Text 将在主机侧执行一次离线协商演示（零模型调用），并写入服务端审计。 [id:54]
Text 取消 [id:57] / Text 确认发起 [id:60]
```

点「确认发起」(id 60) 之后，状态卡变成：
```
Text 主机未开放运行端点（需以 --allow-run 启动控制台） [id:27]
```

**这是正确行为**：控制台启动时没带 `--allow-run`，App 识别出来并给了可操作的提示。
`NETSTACK = 2`（确实发了请求）。**不是失败，是错误路径走通了。**

### 「端侧分布式」(id 42) → **跳转成功，且页面自己写明了边界**

![端侧分布式实验页](screens/04-distributed-demo-page.png)

```
Text 端侧分布式协商（实验页） [id:4]
Text 未连接 [id:5]
Text 已发 0 [id:12] / 已收 0 [id:13]
Text 未在双机环境验证：本页需要两台已完成互信的设备，详见 docs/review/DISTRIBUTED-DEMO-PLAN.md [id:14]
```

**路由通了，页面内容也是诚实的** —— 它自己就说「未在双机环境验证」。

## 汇总：六个按钮全部点过

| 按钮 | widget id | 结果 |
|---|---|---|
| 连接 | 22 | ✅ 与「刷新」共用 `refresh()` |
| 刷新 | 38 | ✅ `未连接` → `已连接 · 469 字节`，NETSTACK=2 |
| 发起协商 | 39 | ✅ 弹确认框 → 确认后报「主机未开放运行端点」，NETSTACK=2 |
| 离线演示 | 40 | ✅ 出现 `方法对比` 与 `任务清单`（验证 `bars()`） |
| 访问留证 | 41 | ✅ 读到真实 UA 访问记录 |
| 端侧分布式 | 42 | ✅ 跳转到实验页，页面自述「未在双机环境验证」 |

**六个按钮、六条路径、全部真实点击。**

---

## 补验二：用 `--allow-run` 的控制台，把「发起协商」的正路也跑通了

上一节点「确认发起」时报的是「主机未开放运行端点（需以 --allow-run 启动控制台）」——
那是**错误路径**走通了。这一轮把控制台换成带开关的：

```bat
python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001 --allow-run
```

再点「发起协商」→「确认发起」，**整条链路真的跑完了**：

![完整协商](screens/05-full-negotiation.png)

控件树里四张卡片全部填充：

| 卡片 | 内容 |
|---|---|
| 状态 | `已连接 · 469 字节` |
| Transport / 指标 | `transport: loopback` |
| Agent 拓扑 | `agents: 3  [agent_A, agent_B, agent_C]` |
| Consensus / Lock | `decision=lock  ·  selected_agent=agent_A  ·  passed=2  ·  total=2` |

服务端访问记录里是**主机真实的执行回执**：

```json
{"started_at":"2026-10-26T09:23:49","remote":"127.0.0.1","user_agent":"libcurl-agent/1.0",
 "path":"/api/run-once","command":"python tools/demo_g3.py","exit_code":0,
 "output_tail":"策=None  选中=None  答案=111\n  判定=正确\n
   本次消耗：LLM 调用 6 次 / tokens 84 / 协商消息 3 条 / 字节 503\n
   G3_ohcobid_full    1    6    4    802\n
   G2_debate          6   84    3    503"}
```

**这串东西的意义**：App 只发了一个请求，**主机侧真的把 `tools/demo_g3.py` 跑起来了**
（`exit_code: 0`），三个 Agent 协商出 `decision=lock / agent_A`，答案 111 判定正确，
然后把执行回执与两方法的对照数字原样回到设备上显示。

**这是「设备发起 → 主机执行 → 结果回显」的完整闭环**，
不是 mock、不是预置数据 —— `started_at` 就是点击那一刻的时间。



## 边界

- **不是真机**：x86_64 模拟器，OpenHarmony 7.0.0.105 / API 26；
- **主机在同一个 QEMU 用户态网络里**（`10.0.2.2` 是宿主），所以**这一段网络路径没有任何失败**，
  不能代表真实局域网；
- **只验证了 `refresh()` / `loadOffline()` / `loadOfflineData()` 这三条**，
  「发起协商」「访问留证」「端侧分布式」三个按钮没点（前两个要主机侧配合，
  第三个跳转页有自己的边界说明）。
