# 鸿蒙现场演示脚本（HarmonyOS 终端 · 5 步）

> ### 关于「未被发现的错误率」的一条口径（必读）
>
> 本项目的 checker 与评分器调用**同一个** `run_validator`、同一份 `task.expected`。
> 所以「评分器判错 ⇒ checker 必然反对」是**结构保证** —— **「0 漏检」是恒等式，不构成检测能力证据**。
> 它说明的是「**错误不会静默通过**」，不是「检出了多少」。
> 真正的检测能力只有 A3 实验能给出（人为削弱校验器，`gap = 0.667`）。
>
> 另外这一列的分母是**全部运行**；换成「错误中未检出」这个与字段名相符的定义，
> 单 Agent 是 **1.0000**（错误一个都没检出）、全机制是 **0.0000**。
> 两个口径见 `docs/results/ATTRIBUTION.md` 与 `docs/results/UNDETECTED-ERROR-TWO-DENOMINATORS.md`。

前提：鸿蒙与主机同一 WiFi；主机侧控制台已启动。全程**离线**（不调用任何模型 API）。

## 开场一句话（先说口径，再动手）

> 这是一个**多 Agent 自主协商系统**。协商与实验运行在主机侧，鸿蒙终端负责交互与展示。
> 我们只调一次模型，把质量门与异议跑通放在程序侧；30 个任务全部成功，平均 170 tokens，
> 而一轮 Debate 方案要 1413 tokens。下面在鸿蒙上完整走一遍。

## 第 0 步：主机侧准备（10 秒）

```powershell
cd <repo>
powershell -ExecutionPolicy Bypass -File ohos-app\demo-tablet.ps1
```
脚本会打印一行 `鸿蒙地址： http://<IP>:8001`。**记住这个 IP**。

## 第 1 步：打开 App，指向主机（10 秒）

- 鸿蒙上打开 **OH-CoBid**（`ohos-app/` 编出的 App；图标是深蓝底）。
- 顶部两个输入框：主机 IP、端口。IP 填第 0 步打印的那个，端口 `8001`。
- 点 **连接**。

**预期画面**（把鸿蒙转向评委）：
- 状态卡：`已连接 http://<IP>:8001 · 只读`
- `Transport / 指标`：`transport: loopback`
- `Agent 拓扑`：`agents: 3 [agent_A, agent_B, agent_C]`
- `Consensus / Lock`：`decision=lock · selected_agent=…`

> 一句话解释：**三个 Agent 的报价、校准、分配、交叉核验都在主机侧完成，鸿蒙只是控制台。**

## 第 2 步：看「一条异议怎么被处理」（15 秒）

点 **刷新**。Consensus 卡里若出现 `lock_disputed`，就说明：**存在未解决且有证据的反对，系统拒绝锁定**。
这正是我们与「民主投票式」多 Agent 的差别：不要求一致，只要求每条有效反对被解决。

## 第 3 步：让鸿蒙真的"发起一次协商"（20 秒）

点 **发起协商** → 弹窗确认 → 点「确认发起」。

**预期**：状态卡变为 `主机侧协商完成：exit_code=0`；下方的
`服务端访问记录（取证）` 卡显示本次调用的审计 JSON（来源、时间、命令、退出码）。

> 口径必须说清：**计算发生在主机侧**，鸿蒙是触发起点。
> 审计是**服务端**写的（`logs/run-once-audit.jsonl`），不是前端自述。

## 第 4 步：断网也演得下去（10 秒）

拔掉 WiFi（或把主机地址改错）→ 点 **离线演示**。

**预期**：状态卡变为 `离线演示（随包真实快照，非实时）`，三张卡仍显示
`transport=loopback`、`agents=[agent_A,agent_B,agent_C]`、`consensus={decision:lock,…}`。
这些是**随包的真实数据快照**，不是编的占位符。

## 第 5 步：留证（5 秒）

回到第 3 步的「访问留证」卡，或让评委看主机上的
`logs/run-once-audit.jsonl`（该文件被 `.gitignore` 忽略、不在仓库里，所以不给链接；演示时直接在终端 `type` 给他看）。

## 可能的追问与标准回答

| 追问 | 回答 |
| --- | --- |
| 这是鸿蒙原生应用吗？ | 是。原生 ArkTS（ArkUI + `@ohos.net.http`），不含 Web 组件，`python ohos-app/verify-structure.py` 会断言这一点。 |
| Agent 跑在鸿蒙上吗？ | **分两层说**：①**Bid 计算已经跑在设备上**（`proposeBid` + MT19937，设备 hilog 有 `bid vector seed=... bid=...` 与 `mt19937 check: random=0.753466810348039`，与 Python 逐位一致）；②**LLM 执行不在设备上** —— 模型调用仍在主机侧。所以不能说「Agent 完全在设备上」，也不能说「Agent 完全不在设备上」。见 `docs/process/3B-DEVICE-INITIATED-P2P.md` 与 `docs/evidence/OHOS-SCOREBOARD.md` 的「六点五」节。 |
| 能在 OpenHarmony 真机上跑吗？ | 未验证。项目的通信验证跑在 QEMU + openEuler Embedded 的 DSoftBus 兼容栈上。 |
| 为什么 900 次实验里看不出方法差异？ | 因为**本任务集**在单模型下已到天花板（单 Agent 93.3% → G2/G3 1.000）；差异要看**未被发现的错误率**（cross-check 把它从 0.0667 压到 0）。 |
| token 省了多少？ | 同样 1.000 成功率，G3 平均 170.0 tokens，G2 Debate 1413.4，约 1/8。不给百分比。 |

## 失败回退（按顺序试）

1. **App 连不上** → 鸿蒙浏览器打开 `http://<IP>:8001`：能开说明是 App 里的 IP 填错；不能开说明网络/防火墙问题。
2. **防火墙** → 主机上执行脚本已尝试放行；仍不通就手工允许 Python 的**专用网络**访问。
3. **同一 WiFi 确认** → 鸿蒙看 WiFi 详情里的网关是否与主机同网段（`192.168.*`）。
4. **App 没装上** → 用浏览器路径先把数据讲清楚，同时说明 App 已在仓库里（`ohos-app/`，105 项结构检查与 15 项契约检查通过）。
