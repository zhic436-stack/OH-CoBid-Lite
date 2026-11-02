# 预编译 HAP：一键安装验证

> 评委不必自己装 DevEco Studio。这个包可以直接 `hdc install`。

## **装完第一件事：点「在设备上跑一次完整协商」**

> 2026-10-29 新增。这是「装得上、断网能用」那道门的答案（外部评审 W1）。

App 首屏最上面有一张卡片，一个按钮：

    离线现场演示（不联网、不接主机）
    [ 在设备上跑一次完整协商 ]

点下去会在**设备内部**跑完整套协商：

1. 三个确定性 Agent 各自竞价（`proposeBid` + 本地 MT19937，与 Python 逐位一致）；
2. **端侧逐条判定**三份固定答案（`verifyAnswer`，规则在设备上跑）；
3. 赢家（agent_A，能力 0.95）给的 `110` 被判 **F4_verifiable**（正确值是 111）；
4. 两个未胜者答对了 → **有资格提异议** → 各带一张**证据证书**
   （任务 / 答案标签 / 规则 id 与版本 / 结论 / 产出者）；
5. 决策落到 **`lock_disputed`** —— 有未解决的阻断异议，**锁不上**。

**全程不联网、不连主机、不读快照。** 输入是固定常量，所以每次点结果一样。

`ohos-app/negotiation-test.mjs` 里有一段断言钉住这套固定输入（50/50 通过），
跑：`node --experimental-strip-types ohos-app/negotiation-test.mjs`。

**⇒ 评委装完、断网、点一下，就能看到「有异议 → 锁不上」这件事真的发生了。**

## 主机连接是**可选的高级模式**

下面的 HTTP 控制台需要主机，默认连 `10.0.2.2` ——
**不接主机时它显示「未连接」是正常的**，因为那是另一条路径，不是主功能。

## 包信息

| 项 | 值 |
| --- | --- |
| 文件 | `OH-CoBid-Lite-terminal-unsigned.hap` |
| 大小 | **2877.9 KB**（2,960,851 字节） |
| sha256 | `ea8b595fd658c5fcee690cd5604c6d0fc28f006a4d9159fce90ddeeb81572914` |
| bundleName | `com.ohcobid.lite.terminal` |
| 入口 Ability | `EntryAbility` |
| 构建 | **2026-10-29**（HAP 内各条目的时间戳就是 10-29 07:28），ArkTS + ArkUI + **原生 C 库**，**未签名**（模拟器调试用） |
| 这一版包含 | VDR 状态机 / Bid·MT19937 / 跨设备 deliver 协商 / F5 不可达判定 / **端侧规则校验器（`AnswerValidator`，第 13 条评审的修复）** / 判定与证书的日志输出 |
| 目标系统 | OpenHarmony 7.0.0.105 / API 26 / x86_64（模拟器） |

## 安装与启动

```bash
# 1. 确认设备
hdc list targets
#    → 127.0.0.1:5555

# 2. 安装
hdc install deliverables/OH-CoBid-Lite-terminal-unsigned.hap
#    → install bundle successfully

# （Windows PowerShell 里没有 `sha256sum` / `grep`，等价写法：
#   Get-FileHash -Algorithm SHA256 deliverables\OH-CoBid-Lite-terminal-unsigned.hap
#   hdc shell "aa dump -a" | Select-String -Pattern com.ohcobid -Context 0,2 ）

# 3. 启动
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
#    → start ability successfully

# 4. 确认在前台
hdc shell "aa dump -a" | grep -A2 com.ohcobid
#    → state #FOREGROUND
```

## 已验证的记录

上面四条命令的原始输出在 [`../docs/process/EMULATOR-RUN-RECORD.md`](../docs/process/EMULATOR-RUN-RECORD.md)，
含 `hilog` 里 App 真实发出 HTTP 请求的证据：

```
10-25 13:00:31.769  NETSTACK: [http_exec.cpp:882]
  taskid=-2147483644, size:475, dns:0.053, connect:1.384, tls:0.000
```

**`size:475`** —— 而 `/api/overview` 的响应是 **469 字节**。

## 一个曾经的缺陷：**已在交付的 HAP 里修好**

> **2026-10-29 更正**：本节原来写着「这是 ArkUI 状态刷新 bug，
> 修它需要 DevEco Studio，**当前环境没有**」。**那句话过期了。**
>
> **交付的这个 HAP 里已经修好了。** 判据是包内实证，不是自述：
>
> ```bash
> # 解包看 ets/modules.abc 里有没有修复后的类型
> python -c "import zipfile;z=zipfile.ZipFile('OH-CoBid-Lite-terminal-unsigned.hap');\
> print(b'CardParams' in z.read('ets/modules.abc'))" # -> True
> ```
>
> **`ets/modules.abc` 里存在 `CardParams`** —— 也就是说按对象传参那一版（`@Builder card(params: CardParams)`）
> 已经编进去了。README 里「已修复并验证」说的是同一件事。
>
> **两份文档原本一份说没修、一份说修了。以包内容为准：修了。**
> （评审在解包时自己查到了 `CardParams`，指出的是 `HAP-INSTALL` 没更新 —— 说得对。）

下面保留**当时的现象与证据**，因为它是这个 bug 长什么样的唯一记录：

- 安装启动后，界面「状态」面板显示「未连接」，四个数据面板是 `—`；
- **但请求其实成功了**（`hilog` 有响应记录，`size:475` 对 469 字节响应）；
- 属于 **ArkUI 状态刷新**问题：响应到了，UI 状态没跟着变。

详见 [`../docs/process/EMULATOR-RUN-RECORD.md`](../docs/process/EMULATOR-RUN-RECORD.md)。

> **2026-10-28 补**：签名试到哪一步、卡在哪、还差什么，
> 逐条记在 `docs/HAP-SIGNING.md`。**结论是前三步（造证书链、造 profile、签 profile）都成了，
> `sign-app` 被工具自己的验证器拒掉** —— 只缺一个能用的 profile 文件，不需要改代码。

## 三个包：两个**已签名**、一个未签名

> **2026-10-29 更正**：本节原来写「这是 unsigned 包」。**现在有签名版了。**

| 文件 | 签名 | 用途 |
| --- | --- | --- |
| `OH-CoBid-Lite-terminal-signed.hap` | **release profile** | 优先试这个 |
| `OH-CoBid-Lite-terminal-debug-signed.hap` | debug profile（device-ids 空） | release 被拒时装这个 |
| `OH-CoBid-Lite-terminal-unsigned.hap` | 未签名 | 只用于模拟器 |

**签名过程与可复现命令**：[`../docs/HAP-SIGNING.md`](../docs/HAP-SIGNING.md)
（`verify-app` 实测 `verify codesign success`，签名块 version 3 / block count 3）。

**仍未验证的一步是「装机」** —— 当时 `hdc list targets` 为空。模拟器起来后按上表顺序试。

## 校验完整性

```bash
sha256sum deliverables/OH-CoBid-Lite-terminal-unsigned.hap
# 应为 ea8b595fd658c5fcee690cd5604c6d0fc28f006a4d9159fce90ddeeb81572914
```

## 另外两份 HAP 是**旧构建**，不是副本

`deliverables/converged-submission-rc2/evidence/` 下还有两个 HAP：

- `entry-default-unsigned.hap`
- `ohcobid-lite-terminal.hap`

**它们与顶层这份不同**：

| 位置 | 大小 | sha256 前缀 |
| --- | --- | --- |
| `deliverables/OH-CoBid-Lite-terminal-unsigned.hap`（**当前，给评委的**） | **2,960,851 字节** | `4011ecbdfd05` |
| `converged-submission-rc2/evidence/` 下两份 | 91,4xx 字节 | `7095d28b2c6f` |

那两份是 **2026-10 早些时候的构建**（只含当时的功能），
所在的 `converged-submission-rc2/` 是**冻结的提交包快照**，
**故意没有跟着更新**（改它会让那个包的 MANIFEST 校验失效）。

> **装哪个？装顶层的 `deliverables/OH-CoBid-Lite-terminal-unsigned.hap`。**
> 它才是与当前源码一致的（见下面「可复现」一节）。

> **核对口径**：顶层这份随每次重建更新 sha256；`converged-submission-rc2/evidence/`
> 下那两份保持快照原样。所以**以顶层为准**，两处不相同是设计如此。
> 安装与校验都请针对顶层那份做。

## 可复现：重建应当逐字节一致

```bash
cd ohos-app
DEVECO_SDK_HOME="<sdk 路径>" node <hvigorw.js> assembleHap --mode module -p product=default --no-daemon
sha256sum entry/build/default/outputs/default/entry-default-unsigned.hap
# 应等于 ea8b595fd658c5fcee690cd5604c6d0fc28f006a4d9159fce90ddeeb81572914
```

**2026-10-27 实测过**：从当前源码重建出来的 HAP 与入库那份
**逐字节相同**（2,960,851 字节 / `4011ecbdfd05…`）。
这是「入库的包确实来自这份源码」的直接证据 —— 不是靠声明。

## **装机实测（2026-10-29 23:50，模拟器 OpenHarmony-7.0.0.105）**

这是**实际跑出来的**，不是预期：

```
$ hdc -t 127.0.0.1:15557 shell param get const.ohos.fullname
OpenHarmony-7.0.0.105

$ hdc -t 127.0.0.1:15557 install deliverables/OH-CoBid-Lite-terminal-signed.hap
[Info]App install path:...\OH-CoBid-Lite-terminal-signed.hap msg:install bundle successfully.
AppMod finish

$ hdc -t 127.0.0.1:15557 shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
start ability successfully.

$ hdc -t 127.0.0.1:15557 shell "ps -ef | grep -c '[o]hcobid'"
1
```

**⇒ `install bundle successfully` + `start ability successfully` + 进程存在。**
**「装得上、跑得起来」这一条，从主张变成了实测。**

### 两个包**不能直接互换**

先装 release 版之后再装 debug 版，会报：

```
error: failed to install bundle. code:9568286
error: install provision type not same.
```

**这不是包坏了，是 provision 类型不能原地切换。** 正确做法：

```bash
# 先卸，再装另一个
hdc uninstall com.ohcobid.lite.terminal
hdc install deliverables/OH-CoBid-Lite-terminal-debug-signed.hap
```

**⇒ 答辩现场如果设备拒 release 版，记得先 `uninstall` 再装 debug 版。**

### 模拟器本身的一个坑（顺带记下）

实例配置里 `hw.hdc.port=5557` **低于工具允许的下限**，启动会直接退出，只留一句：

```
HDC端口范围有误。指定HDC端口范围需要在10000-16555之间。
```

改成 `15557`（`E:/huawei/<实例名>/config.ini`）之后正常启动。
**⇒ 外部评审说「hdc 不在 PATH」不准确 —— 它在 SDK 目录里；真正的坑是这个端口。**

## **离线演示实拍（2026-10-30 00:56，模拟器 OpenHarmony-7.0.0.105）**

首屏那张卡片，点一下，设备内部跑完整套协商。**这是截图里的原文**：

```
决策：lock_disputed

获胜 Agent：agent_A（竞价 0.900）
端侧判定：是（规则在设备上跑）
逐条判定：
  · #1  F4_verifiable  声明的价值 175 与所选物品之和 115 不符
  · #2  ok             所选总重 45 ≤ 45，总价值 175（= DP 最优）
  · #3  F4_verifiable  物品 w4 重复选取
异议数：1（阻断权重合计 0.80）
  证书#1：task=offline-demo tag=8cfe7054ddf6a33a rule=knapsack_dp@v1 verdict=F4_verifiable
          reason=声明的价值 175 与所选物品之和 115 不符
决策：lock_disputed（锁不上 —— 有未解决的阻断异议）
```

**三条读法**：

1. **`rule=knapsack_dp@v1`** —— 判定用的规则是 DP 重算，**`expected` 是空串**，
   设备从 `capacity=45` + 7 件物品自己算出最优 175，一行标准答案都不读；
2. **`#2 ok`** —— 唯一选对的那份（`w1+w2+w6`，总重 45、价值 175）被判对，
   说明它**不是「一律拒绝」**；
3. **`#1` 与 `#3` 两种错法都被抓住** —— 一个是「数值对、选择错」（175 vs 115），
   一个是「重复选取」（两件 w4）。**这两种恰好是只比数字的校验器抓不到的。**

截图：[`docs/evidence/offline-dp-demo-run.jpeg`](../docs/evidence/offline-dp-demo-run.jpeg)
（点之前的初始状态：[`offline-dp-demo-form.jpeg`](../docs/evidence/offline-dp-demo-form.jpeg)）

**复现**：

```bash
# 模拟器起来后
hdc install deliverables/OH-CoBid-Lite-terminal-signed.hap
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
hdc shell uitest uiInput click 636 1295      # 点那颗按钮
hdc shell snapshot_display -f /data/local/tmp/x.jpeg
hdc file recv /data/local/tmp/x.jpeg run.jpeg
```

### 端侧策略：**答案有一份是设备算出来的**（2026-10-30 新增）

外部评审的 P0：「演示里三份答案是写死的，评委细看会问是不是又硬编码。」

**⇒ 现在 `agent_C` 的答案是设备上现算的。**

设备跑一个**贪心策略**（按单位价值降序），在 7 件物品 / 容量 45 上得到：

    贪心：w1 + w5 + w6 + w3 = 重 45，价值 **155**
    DP ：w1 + w2 + w6 = 重 45，价值 **175**

**贪心差 20** —— 0/1 背包上贪心本来就不保证最优。
然后设备**自己的 DP 自证**判它错：

```
· #3  F4_verifiable  所选总价值 155（总重 45 ≤ 45），
                     但 DP 重算最优是 175 —— 装得下不等于最优
```

**性质从「展示三个固定答案」变成「设备自己算、自己判、自己拒」。**
界面上那行黄字就是这件事的说明：

```
端侧策略：agent_C 的答案是设备现算的：贪心（按单位价值降序）选了 4 件，
          总重 45，总价值 155（策略 greedy-by-unit-value，不保证最优）
```

实现：`ohos-app/ohcobid-framework/src/main/ets/Strategy.ets`（约 110 行），
`negotiation-test.mjs` 有 6 条断言钉住它（含「贪心必须不最优」和「必须确定性」）。
截图：[`docs/evidence/offline-dp-strategy.jpeg`](../docs/evidence/offline-dp-strategy.jpeg)
