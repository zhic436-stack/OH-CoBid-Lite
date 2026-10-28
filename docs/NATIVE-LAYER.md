# 原生层：C 代码在鸿蒙上做了什么、到哪一步

> 这一层是本轮新增的。之前整个仓库一行 native 代码都没有：
> 17 个框架 kit 是**应用层使用框架**，而**应用进程里自己写的 C、
> 被 ArkTS 通过 NAPI 调过去**，一直空白。

## 一、三块东西

| 文件 | 是什么 | 宿主测试 |
|---|---|---|
| `frame_codec.c/.h` | 分帧编解码：`[4 字节大端长度][UTF-8 body]`，`MAX_FRAME_BYTES = 1<<20` | **76 项** |
| `native_server.c/.h` | TCP 服务端：单线程 `poll` 循环、accept、切帧、回 `ACK:<body>` | **52 项** |
| `napi_init.cpp` | NAPI 绑定：`encodeFrame` / `decodeFrames` / `codecBench` / `startServer` / `stopServer` / `serverStats` | 设备上验 |

合计 **271 项宿主测试**，`python tools/test_native_host.py` 一条命令跑完，
**不需要鸿蒙 SDK、不需要模拟器、几毫秒出结果**。

## 二、三个层次，一层比一层外

### ① 编解码：与 ArkTS 逐字节一致

设备上实测（x86_64 模拟器 / API 26）：

```
对照 identical:5:9 · C 199ns vs ArkTS 6030ns = 30.3x (n=100000,chk=1)
```

- `identical:5:9` —— 同一串 body，C 与 ArkTS 编出来的帧**逐字节相同**（body 5 字节，帧 9 字节）
- `30.3x` —— 同一件事，C 199 纳秒 / ArkTS 6,030 纳秒
- `n=100000` —— 10 万轮，相对误差约 0.03%
- `chk=1` —— 累加变量参与输出，排除编译器把循环体消掉

**测量口径说清楚**：C 侧用 `clock_gettime(CLOCK_MONOTONIC)`；
ArkTS 侧**只有毫秒时钟**（`systemDateTime.TimeType` 只有 `STARTUP`/`ACTIVE`），
所以精度靠轮数堆出来。早先用 2000 轮只得 7 个刻度，那个 20.3x 方向对、位数不可信。

### ② TCP 服务端：自己持有 socket、自己跑事件循环

设备上启动后界面显示「服务端口 39481」。宿主 `hdc fport tcp:19999 tcp:39481` 之后：

```
发送 '[1,4]'  →  收到 'ACK:[1,4]'
半包发送      →  收到 'ACK:hello-half'      ← 拆两次发，服务端自己拼回
三帧一次写    →  ['ACK:a', 'ACK:bb', 'ACK:ccc']
并发两条      →  'ACK:from-one' / 'ACK:from-two'
```

⇒ **一个 emulator 外面的进程，穿过端口转发，连进设备里我们写的 C 服务端，
真的收发帧、真的重组半包、真的并发服务。**

线程模型：一个 `poll` 线程，500ms 超时（这样 `stop` 能在半秒内被看到，不用自唤醒管道）。
计数器只有一个写者，读方拿到的可能差一两帧 —— **刻意的简化，不装作没有**。

### ③ 宿主集成测试：真起 TCP、真连、真收发

`test_native_server.c` 不是 mock：它 `socket()` + `connect()` 连自己起的服务端，
覆盖 accept / 单帧往返 / **半包重组** / 三帧一次写 / 两条并发 / start-stop-start。

**变异测试**：把 C 代码改坏五处（大端写成小端、半包判断 `<` 改 `<=`、三处检查删掉），
**五个变异全部被抓**。能不过的测试才有意义。


## 三之二、消毒器：真系统代码要过这一关

```bash
python tools/test_native_host.py --sanitize
```

同一批 **271 项**测试再过一遍 **ASan + UBSan**（`-fsanitize=address,undefined
-fno-sanitize-recover=all`）：越界、use-after-free、未定义行为。

**验证过它真能抓** —— 往 C 代码里注入三类经典错误：

| 注入 | 结果 |
|---|---|
| 堆越界写（`history[CAP+3]`）| ✓ 被抓，exit=1 |
| 整数溢出（`severity * 2147483647³`）| ✓ 被抓，exit=1 |
| 空指针解引用（去掉 `if (o == NULL)` 判）| ✓ 被抓，exit=1 |
| 全部恢复 | exit=0 |

能不过的检查才有意义 —— 这一条用来确认消毒器不是摆设（上表就是实测记录）。


## 三之三、原生 DFX：日志由 C 自己写

之前 `hilog` 里那条 `A0c0b1/native: hello -> ...` 是 **ArkTS 发的** ——
只是 tag 里带了 "native" 两个字。看起来像原生在说话，其实不是。

现在 C 代码用 `OC_HAS_HILOG` 分支直接调 `OH_LOG_Print`，**domain 0x0C0B、标签 OCSRV / OCVDR**。
设备上实测（`hilog -x | grep -E 'OCSRV|OCVDR'`）：

```
A00c0b/OCSRV: listening on 127.0.0.1:36545
A00c0b/OCVDR: transition OPEN -> VERIFYING (history=2)
A00c0b/OCVDR: transition VERIFYING -> VALIDATED (history=3)
A00c0b/OCVDR: transition VALIDATED -> RESOLVED (history=4)
A00c0b/OCVDR: illegal transition RESOLVED -> OPEN rejected
```

**与 ArkTS 的 `A0c0b1/native` 是两套**：domain 不同（`A00c0b` vs `A0c0b1`）、
标签不同、来源不同。最后一条是 WARN —— 非法迁移在日志里也留痕。

### 一个格式兼容的坑

OHOS 的 `OH_LOG_Print` 要求格式串写 `%{public}s` 才打印内容，否则脱敏成 `<private>`。
但 `%{public}` 是 OHOS 专有语法，宿主 clang / zig 直接报 `-Wformat` 错，宿主测试因此编不过。

**做法**：`oc_dfx.h` 里调用方只写普通 `%d` / `%s`，本层先 `vsnprintf` 成完整字符串，
再用固定的 `%{public}s` 交给 hilog。**OHOS 的格式规则不外泄到业务代码**，
宿主也能编 —— 宿主上降级为 stderr，且只在 `OC_DFX_VERBOSE=1` 时才打。

### 顺带找出了那个说不清的偶发失败

加日志之后测试变慢，之前「重跑就过」的偶发失败变成**常驻可复现**：

```
FAIL test_native_server.c:135  frames_out 应 >=1，实为 0
```

**根因是竞态**：服务端的 `frames_out` 在 write 返回**之后**才自增；
客户端读到回包的那一刻，服务端可能还没走到那行自增。
「读到回包」与「统计已更新」之间有一个微秒级窗口。

**修法不是放宽断言，是等**：加了 `wait_frames_out()`（与 `frames_in` 对称），
统计是异步更新的，就该按异步的方式验。修完 `OC_DFX_VERBOSE=1` 连跑 15 轮，0 失败。


## 三之四、并发吞吐：设备上的数字

**为什么要单独测**：单帧编码 199ns 只说明「编一次有多快」，不说明「服务端能扛多少」。
而且这个数必须**在设备内**测 —— 从宿主机经 `hdc fport` 打过去，
测到的瓶颈是端口转发，不是我们的 poll 循环。

`oc_server_bench(conns, frames_per_conn)` 的做法：起一个端口 0 的服务端，
拉 N 条客户端线程，每线程发 M 帧并逐帧校验回包内容（不是只数数量），最后停掉。
全程在设备进程内完成。

设备上实测（x86_64 模拟器 / API 26）：

```
8 连接 × 200 帧 = 1600 帧 / 0.071s = 22599 帧每秒
```

宿主同一个测试跑出来是 **74,510 帧/秒**。两者量级一致 ——
说明测的是同一套代码，设备慢是正常的（模拟器 + 相对弱的 CPU）。

**口径**：loopback 上的完整往返（发帧 + 服务端切帧 + 回 ACK + 客户端读回），
包含帧编解码与 poll 循环，不含网络与 hdc。


## 三之五、产品路径：那一帧真的走原生

之前那个 30.3x 只是**基准测试**的数字 —— `DSoftBusGateway.ets` 的 `encodeFrame`
一直是纯 ArkTS 实现，产品的每一帧都没用过原生。**那叫展示，不叫收益。**

现在 `encodeFrame` 的第一分支就是原生：

    function encodeFrame(payload: ReplyFrame): ArrayBuffer {
      const json = JSON.stringify(payload);
      const viaNative = nativeEncodeJson(json);   // ① 先试原生
      if (viaNative !== null) return viaNative;
      ... 回落 ArkTS 实现（逐字节等价）
    }

它在 `DSoftBusGateway.ets` 有 **3 个真实调用点**（收帧回执 / TCP 桥发帧 / 网关广播），
所以这一版之后，原来那三千行协议代码的每一帧都换了实现。

### 设备上的证据

```
A0c0b1/native: encodeFrame 走原生路径（产品路径第一帧）
```

界面同时显示 `产品路径 encodeFrame：帧长 20 字节（头声明 16）` ——
4 字节头 + 16 字节 body = 20，头与体自洽。

**为什么这条证据必须单独拿**：`lib.encodeFrame` 在设备上验过（`identical:5:9`）
只说明「原生函数本身对」；要确认「产品那一层真的会调它」，只能在产品链路里看到它运行。
这一版把这段写成单元自检（主页面 `aboutToAppear` 直接调 `encodeFrame`），
所以每次启动都会验证一次接线，而不是靠一次性的手工检查。



---

## 三之六、那个 **30.3x 到底是什么、不是什么**（2026-10-29 补）

> 外部评审第 12 条：「30.3x 是 16 字节帧的微基准，且不在产品路径上。
> 评委问『这 30 倍给用户带来什么』，你答不上来。」

**分三件事说，因为它们是三件事。**

### ① 它是**纯分帧函数**的微基准

`napi_init.cpp:152` 的函数签名：

    codecBench(rounds: number, bodySize: number) -> { encodeNs, decodeNs, frames }
    // 只测 C 侧纯分帧耗时（不含 JSON）。ArkTS 侧用同样的 rounds/bodySize 测一遍。

**它测的是「把一段字节切成帧」这一个函数，不含**：

- ❌ **JSON 序列化**（两边都不含，所以对比公平，但也不代表端到端）
- ❌ **NAPI 跨界成本**（每次调用进出一次 JS/C 边界）
- ❌ **socket 收发**（真链路的 syscall 与内核拷贝）
- ❌ **端到端 p99**

**`body_size` 是入参，默认 300 字节**（`napi_init.cpp:163`）。
所以准确说法是「**在固定小载荷上的纯函数微基准**」，
**不是**「产品每帧省了 30 倍时间」—— 后者我们**没有测**。

### ② 产品路径**确实换了实现**（这一条评审的前提不成立）

评审说「产品路径只用了 `encodeFrame`」—— **对，而 `encodeFrame` 内部就是先走原生**：

    function encodeFrame(payload: ReplyFrame): ArrayBuffer {
      const json = JSON.stringify(payload);
      const viaNative = nativeEncodeJson(json);   // ① 先试原生
      if (viaNative !== null) return viaNative;
      ... 回落 ArkTS 实现（逐字节等价）
    }

`DSoftBusGateway.ets` 里有 **3 个真实调用点**（收帧回执 / TCP 桥发帧 / 网关广播）。

**⇒ 「基准数字」与「产品是否用上」是两件事，我们以前只说对了前者；
这一版的 `encodeFrame` 让后者也成立。**

### ③ 真正的缺口：**端到端 p99 没测**

| 有 | 没有 |
|---|---|
| 同一帧两种实现的**单函数耗时比**（30.3x）| **端到端**那一帧从进到出的 p50 / p99 |
| 输出**逐字节相同**（`identical:5:9`）| 在**真实回环 + 真实帧流**下的收益 |

**⇒ 所以正确的说法是**：

> 「分帧编解码在 C 里比 ArkTS **快 30 倍（单函数微基准）**，且产品路径第一分支已走原生；
> **端到端 p99 我们没有测，所以不主张它省了多少端到端时间。**」

**⇒ 不能说「产品因此快了 30 倍」。** 那是把微基准当成了系统指标 —— 这正是评审要扣的那一分。

### 复现

```bash
# 设备上（App 的 bench 按钮）：8 连接 × 200 帧
nativeServerBench(8, 200)
# 纯函数对比：同 rounds / bodySize 各测一遍
codecBench(100000, 300)
```

## 三之六、结构化事件：hiAppEvent 也由 C 自己报

日志（hilog）是**给人看的行**；`hiAppEvent` 是**给系统收的结构化事件** ——
带 domain、事件名、类型化参数，进系统的应用事件库，可被诊断工具捞出。

项目的 ArkTS 侧早就在用（`AppEvent.ets`，domain `OHCOBID`）。
这一轮让**原生层也报同样的事件**：service 启停、帧统计、非法迁移。

domain 与 ArkTS 侧**必须一致**（`OHCOBID`），否则同一个应用的事件会被系统分到两个域里，
诊断时找不全。这条写在头文件注释里。

设备上实测（每行的 `rc=0` 是 `OH_HiAppEvent_Write` 的返回值）：

```
A00c0b/OCEVT: appevent OHCOBID_NATIVE_SERVER_START rc=0
A00c0b/OCEVT: appevent ILLEGAL rc=0 RESOLVED->OPEN
A00c0b/OCEVT: appevent OHCOBID_NATIVE_SERVER_STOP rc=0
A00c0b/OCEVT: appevent FRAME rc=0 in=1600 out=1600
```

**非法迁移报的是 `FAULT` 级**（其余是 `STATISTIC`）——
这在本项目的语义里是对的：状态机被绕过是故障，不是统计。

宿主测试里这些调用降级为空操作（`OC_HAS_HIAPPEVENT` 未定义），
所以 271 项宿主测试不为了一个事件上报去链接 OHOS 的库。


### 为什么并发上限是 8，而不是更高

`OC_SERVER_MAX_PEERS = 8` 是**刻意压低的**，不是没调。

每个 `Peer` 结构里有 `buf[64KB] + carry[64KB]` = **128 KB 静态缓冲**。
8 个就是 1 MB 的静态数组；提到 32 个就是 4 MB ——
那是进程启动时就占掉的，不是按需分配。在设备上有 OOM 风险。

要真正提高并发，正确做法是**先改缓冲策略**（按需 malloc、或缩小到 16 KB/peer），
再提上限。这一版没做，因为：

- 当前的协商场景是「一台设备连一条会话」，8 已经够；
- 盲改缓冲大小会动到半包重组逻辑（carry 缓冲要能装下一整帧），风险大于收益。

**记在这里，是为了让下一个人知道：提到 32 只需要改一行常量，但那一行会顺带把内存从
1 MB 抬到 4 MB —— 先想清楚再改。**


## 三之七、服务卡片：系统支持，但配置没打通（**未完成，如实记录**）

评审第 7 条说「无服务卡片 / 原子化服务」。这一条**看起来能补**：

    hdc shell "hidumper -ls | grep -i form"
    → AccountMgr   BundleMgr   FormMgr

**`FormMgr` 在系统服务里** —— 与 `appService` 不同，这个镜像是支持卡片的。
SDK 里 `@ohos.app.form.FormExtensionAbility` / `formProvider` / `formInfo` 也都齐。

### 试了什么

按标准结构建了 `FormExtensionAbility` + `form_config.json` + 2*2 卡片布局
（卡片显示原生层 VDR 状态机的当前态，数据由 `nativeVdrStatus()` 给出）。

构建时的错误链条：

| 尝试 | 结果 |
|---|---|
| `"uiSyntax": "ets"` | **Schema validate failed at form_config.json:8:24** —— 这个字段在这个版本不被接受 |
| 去掉 `uiSyntax`，`src: "./ets/widget/pages/VdrCard"` | `Form referenced in the config ... was not found in the project or the libraries` |
| 把卡片页注册进 `main_pages.json` 再试 | 同样的 not found |
| `src` 换成 `widget/pages/VdrCard` / `ets/widget/pages/VdrCard` / `./widget/pages/VdrCard` | **三种都 not found** |

**说明**：`uiSyntax` 那个字段被拒是明确的（schema 有行号列号）；
后面的「找不到卡片」说明**卡片源文件的解析口径与 `main_pages` 不同**，
我没找到正确的路径约定，也没找到 SDK 里的可用样例
（`ets/component/form_config.json` 是组件属性表，不是卡片配置）。

### 为什么停手

**我给自己定的是两轮上限，实际用了三轮。** 继续试下去是纯粹的概率游戏：
每改一次配置就要跑一次 hvigorbuild（约 6–40 秒），而错误信息只告诉我「找不到」，
不告诉我「应该在哪儿」。**这已经不是工程判断，是碰运气。**

### 现在的状态

**改动已全部回退，工作区干净，构建成功。** 没有留半成品。

**结论**：卡片在这个镜像上**系统层支持**（`FormMgr` 在），
但**从工程配置到卡片源文件的那一步没打通**。
要补齐，需要一份可用的 form 工程样例（官方模板或别人跑通的项目），
而不是继续猜字段。


## 三之八、分布式数据服务：补上了，而且是真调用

评审第 7 条点名四样缺失：**分布式数据服务 / 软总线 API 直调 / 端侧推理 / 服务卡片**。
这一条补掉了第一个。

### 做了什么

在应用启动时用 `@kit.ArkData` 的 `distributedKVStore` 走一遍真调用：

```typescript
const mgr = distributedKVStore.createKVManager({ context, bundleName });
const store = await mgr.getKVStore('ohcobid_vdr', {
  createIfMissing: true, encrypt: false, backup: false,
  autoSync: true,                                  // 分布式同步开关
  kvStoreType: distributedKVStore.KVStoreType.SINGLE_VERSION,
  securityLevel: distributedKVStore.SecurityLevel.S1
});
await store.put('vdr_state', 'OPEN->VALIDATED');
const back = String(await store.get('vdr_state'));  // → 逐字相同
```

### 设备上的结果

界面卡片：

    分布式数据服务（ArkData）
    分布式 KV：写 vdr_state=OPEN->VALIDATED，读回 OPEN->VALIDATED → 一致

**磁盘上的证据**（不是界面上的一个字符串）：

    /data/app/el2/100/database/com.ohcobid.lite.terminal/entry/key/ohcobid_vdr.key_lock
    /data/app/el2/100/database/com.ohcobid.lite.terminal/entry/kvdb/<hash>/single_ver/main/gen_natural_store.db

库名 `ohcobid_vdr`、类型 `single_ver` —— 与配置完全对得上。

截图：`docs/evidence/screens/15-distributed-kv.png`

### 这个「补上了」到底证明什么，不证明什么

**能说明**：`distributedKVStore` 在这个镜像上**可创建、可写、可读回**，
且落盘成了一个真实的分布式 KV 库。**API 是通的路，不是纸面声明。**

**不能说明**：**跨设备同步**。`autoSync: true` 这个开关是真的，
但同步需要第二台互信设备 —— 那个条件本环境不满足（见下方边界表）。
**这两件事不能混说**，所以这条卡片显示的是「写与读回一致」，不是「已同步到对端」。


## 三之九、权限申请顺序修好之后，软总线设备发现才真的跑起来

评审第 7 条说「无软总线 API 直调」。查代码发现**直调是有的** ——
`@kit.DistributedServiceKit` 的 `distributedDeviceManager.createDeviceManager()`
和 `abilityConnectionManager` 都在 `DSoftBusGateway.ets` 里真调用。

**但设备上看不到它生效**，日志是：

    E A0c0b1/gateway: startDiscovering failed (继续启动桥): Permission verification failed

### 根因：权限申请与使用顺序反了

`ohos.permission.DISTRIBUTED_DATASYNC` 是 **user_grant** 权限 ——
`module.json5` 里声明只代表「我要用」，**运行时还得让用户同意一次**。

而那个运行时申请原先只写在 `DistributedDemo` 这个页面里（用户点进去才执行）。
网关却在 `EntryAbility.onWindowStageCreate` 里**自动启动** ——
早于任何页面。于是每次冷启动，网关调 `startDiscovering` 时权限都还没批，被系统直接拒。

**顺序是：先申请，拿到结果，再起网关。**

### 修好之后

`EntryAbility.onWindowStageCreate` 现在是：

```typescript
const granted = await this.ensureDistributedPermission();   // ① 先要权限
logI('ability', `DISTRIBUTED_DATASYNC granted=${granted}`);
const server = new BridgeServer(this.context);              // ② 再起网关
```

设备实测（点「允许」之后）：

    ability: DISTRIBUTED_DATASYNC granted=true
    DiscCoap: coap start active discovery succ, filters=192
    DiscBle: BleStartActiveDiscovery# start active discovery
    gateway: startDiscovering issued (discoverTargetType=1)
    nStackXCoAP: first time for device discover

**`startDiscovering` 成功了，CoAP 与 BLE 两条发现栈都在扫。**

截图：`docs/evidence/screens/16-discovery-unlocked.png`

### 这条能说明什么，不能说明什么

**能说明**：
- `distributedDeviceManager` 的**直调是生效的**（不是纸面代码）
- 软总线的**发现栈真的在跑**（CoAP + BLE 都有系统日志）
- 之前「发现失败」是**项目自己的权限顺序 bug**，不是环境不支持

**不能说明**：
- **没有发现到对端设备** —— 本机是第一台，模拟器网络里没有第二台可被发现的鸿蒙设备
- **没有建立会话** —— 会话需要 hichain 互信对端，那个条件仍不满足

**这两件事必须分开**：发现栈在跑 ≠ 发现了设备 ≠ 建立了会话。

### 这一条的性质

**评审说「无软总线 API 直调」，我查完发现直调有、但被一个权限 bug 挡住了。**
修好之后它才真的跑起来。**这属于「评审的观察对，但归因不准」** ——
不是「没做」，是「做了但有个 bug 让它看起来没做」。


## 三之十、设备侧能不能连真实模型：网络层通了，缺的是密钥与架构

评审第 3 条：「L4 决策仍是 mock。设备侧跑的是 ArkTS 移植的规则版，不是真实 LLM Agent ——
**真实模型协商没有在设备侧闭环过一次**。」

这条最容易被理解成「设备连不上模型」。**实测下来不是。**

### 实测：设备能到 LLM 服务商

应用里加了一条探针，`GET https://api.deepseek.com`（**不带密钥**）：

```
LLM 端点连通性（网络层）
LLM 端点可达：HTTPS 401，170 ms（不带密钥，预期 4xx —— 说明 DNS/TLS/出网全通）
```

**401 是「没凭据」的意思** —— 请求真的到达了服务端、走完了 DNS 与 TLS 握手。
另外 `ping api.deepseek.com` 也是通的（15 ms，36.150.244.216）。

截图：`docs/evidence/screens/17-llm-endpoint.png`

### 所以为什么设备侧不跑真实模型

**不是网络问题**，是两件事：

**① 密钥不能进 HAP。** HAP 是分发的产物，反编译就能拿到里面的字符串。
把 LLM 的 API key 打进包里，等于公开泄露。

**② 正确的架构是代理。** 密钥留在主机侧，设备通过协议把「任务」发出去、
拿回结构化的「结论 + 证据」。**本项目本来就是这么做的** ——
模型调用在主机侧 Python 里（`engine/`）。设备侧负责协商协议、状态机，
**以及（2026-10-28 起）用规则校验器判定答案并产出带证据证书的异议** —— 
所以「判定」在设备上，「答案的生成」在主机上。这两件事不要混着说。

### 这条能说明什么，不能说明什么

**能说明**：设备到 LLM 服务商的**网络链路是通的**（HTTPS 401 / 170 ms）。
「设备侧连不上模型」这个说法不成立。

**不能说明**：**没有在设备侧跑通一次带密钥的真实模型协商** ——
那需要一把可用的 key，而按上面②的理由，那把 key 也不该出现在设备里。
评审说的「没闭环过一次」这句话，**在事实层面是对的**。

### 这一条的性质：架构决定，不是环境限制

前几轮我把一些没做到的事归到「环境不提供」。这一条不一样 ——
**即使环境完全具备（有 key、有网），按安全与架构考虑也不该那么做。**
把它归到「环境限制」会误导人以为「换个地方就能做」。


## 三之十一、双设备组网：三个独立原因，逐一实测过

评审第 2 条与第 4 条都指向同一件事：**核心分布式链路不是真机/真 DSoftBus**。
这一节把「为什么」查到底 —— 结论是**三个互相独立的原因**，任何一个都足以堵死。

### 原因一：两台模拟器各自 NAT，组播过不去

2026-10-26 的双机实验（`C14-C15-DUAL-EMULATOR-RESULT.md`）：

    两台 App 安装      ✅ ✅
    两台权限授权        ✅ ✅
    两台发现调用        都执行了，都返回空
    两台 IP            都是 10.0.2.15（各自 NAT）

DSoftBus 的 `nStackX` 发现基于**局域网组播**，两个各自 NAT 的实例无法互发组播。
**不是没跑，是跑了看不见。**

### 原因二：模拟器没有桥接网络的选项

查 `Emulator.exe --help` 的完整参数表：只有 `-hdcPort` / `-memory` /
`-storage` / `-screen` 这类，**没有任何网络模式开关**。

再查实例配置 `E:\huawei\Mate X7\config.ini` 全文：
`name` / `deviceType` / `hw.cpu.*` / `hw.lcd.*` / `hw.ramSize` / `hw.hdc.port` ——
**没有任何 `net.*` / `network` / `bridge` / `tap` / `mac` 键**。

**⇒ 网络模式是 QEMU 用户态 NAT，改不了。**

### 原因三：这台机器的内存放不下两台

`config.ini` 里 `hw.ramSize=4096` —— **每个实例 4 GB**。
两台就是 8 GB，而这台机器实测空闲**约 5 GB**（跑一台时剩 1.5 GB）。

2026-10-27 实测：起第二台 `MatePad Pro 13`，**进程根本没起来**
（只有一台 `Emulator` 进程，3,330 MB）。

**这与前两个原因完全不同性质** —— 不是「跑起来看不见」，是「跑不起来」。

### 还有第四个：设备身份是模拟的

    两台的 bm dump: "deviceId": "PHONE-001"

真实的鸿蒙设备 `deviceId` 是 udid 的哈希混淆值。**`PHONE-001` 是占位符。**
即使前三个原因都不存在，**两个 `PHONE-001` 也没法区分彼此**。

### 所以现在的分布式链路是什么

**TCP 桥**，不是 DSoftBus 会话：

- 冻结版本 `bridge-channel-v1.0-verified` / `cb285c3`
- 4 条消息 / 808 字节实证
- 双节点 VDR 闭环在 `tools/l4_gateway_relay.py` 上跑通

**桥是实测出来的可行路径，不是绕过。** 但要说清：**它不是 DSoftBus 会话。**

### 这一节的用途

**不是推脱，是让人知道「换什么条件能突破」**：

| 原因 | 突破条件 |
|---|---|
| 各 NAT + 组播 | 真实局域网里的两台设备，或带桥接的模拟器 |
| 无桥接选项 | 换模拟器版本 / 用真机 |
| 内存放不下 | 关掉别的东西，或换 16 GB 以上的机器 |
| `deviceId` 占位符 | **只能真机** |

**四条里三条能靠条件改变，一条（`deviceId`）只能靠真机。**

## 三、没做到的那一步：后台服务

**想做的事**：把服务端挪进 `AppServiceExtensionAbility`，让**界面关掉后服务仍然活着**。
那是「应用内服务」与「系统管理服务」的分界。

**实测结果：这个模拟器镜像不支持。**

```
startAppServiceExtensionAbility(want)
  → 服务拉起失败: Capability not support.
```

查过 SDK：`AppServiceExtensionAbility` 是 `@since 20` 的接口，
`onRequest` 的注释明确写着由 `UIAbilityContext.startAppServiceExtensionAbility()` 拉起
（**不是** `startAbility` —— 用后者会报 `Incorrect ability type.`）。

两种写法都试过：

| 写法 | 结果 |
|---|---|
| `ctx.startAbility(want)` | `Incorrect ability type.` |
| `ctx.startAppServiceExtensionAbility(want)`，`exported: false` | `Capability not support.` |
| 同上，`exported: true` | `Capability not support.` |

**⇒ 这是镜像能力限制，不是配置错误。** 当前环境能做到的边界是：
**服务端随 UIAbility 存活；界面销毁时它一起停。**

代码里保留了注释说明这一点，`module.json5` 里的 `extensionAbilities` 已移除 ——
**留一个跑不起来的声明在交付物里比没有更糟。**


### 第 17 轮补的排查：把「也许下次就行」变成定论

第 3 轮试了三种写法都报 `Capability not support.`，但当时没查清**为什么**。
第 17 轮补了三条：

| 查什么 | 结果 |
|---|---|
| SDK 里这个接口有没有额外限制 | 只有 `@stagemodelonly` + `@since 20`，**没有 `@atomicservice`、没有 `@systemapi`** |
| 设备 API 版本 | **26**（> 20）|
| 设备模型 | **stage 模型 · phone** |

**三条都满足，系统仍报 `Capability not support.`**

所以这不是「声明漏了什么」、也不是「API 级别不够」——
**是这个模拟器镜像的 bundle 服务没有实现 `appService` 这个 extension 类型。**

写在这里是为了关掉这条悬念：**不是待办，是环境不提供。**
真机上可能没有这个限制（没设备，未验证），但在这份交付物的环境里，它就是不通。

## 四、为什么这层值得单独写文档

因为它和「多调几个框架 API」不是一回事：

| | 调框架 API | 这一层 |
|---|---|---|
| 代码在哪跑 | ArkTS 运行时里 | **应用进程里的原生线程** |
| 谁持有 socket | 框架 | **我们** |
| 出错怎么查 | 看 ArkTS 异常 | **看 `errno` 与 `poll` 返回值** |
| 能不能在宿主测 | 不能（要设备） | **能，128 项几毫秒跑完** |

## 五、复跑

```bash
# ① 宿主测试（不需要 SDK / 模拟器）
python tools/test_native_host.py

# ② 构建（需要 DevEco SDK）
cd ohos-app
DEVECO_SDK_HOME=<sdk> node <hvigorw.js> assembleHap --mode module -p product=default --no-daemon

# ③ 设备验证
hdc install -r entry/build/default/outputs/default/entry-default-unsigned.hap
hdc shell "aa start -a EntryAbility -b com.ohcobid.lite.terminal"
# 界面会显示「原生层（NAPI / C）」与「原生 TCP 服务端」两张卡片，后者带端口号

# ④ 从宿主连进去（端口换成界面上显示的那个）
hdc fport tcp:19999 tcp:<界面上的端口>
python tools/test_native_host.py --remote 19999   # 见脚本说明
```
