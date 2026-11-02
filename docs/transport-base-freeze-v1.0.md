# 通信底座冻结 v1.0（Communication Baseline v1.0）

> 原名：`通信底座冻结-v1.0.md`（2026-11-01 改名为 ASCII，内容未变）

**状态：VERIFIED — 已冻结**
**验证提交：`ff9af2c` `fix(bridge): normalize payload length across softbus and tty framing`**
**Git tag：`bridge-channel-v1.0-verified`**

> **2026-10-28 更正：本文及另外十余份文档里写的 `cb285c3` 已不可检出。**
>
> 那个 hash 是**历史重写之前**的编号。重写后同一个提交的 hash 是 **`ff9af2c`** ——
> 证据是三项都对得上：
>
> | 项 | 值 |
> |---|---|
> | 提交标题 | `fix(bridge): normalize payload length across softbus and tty framing`（完全一致）|
> | 提交时间 | `Wed Sep 16 20:03:29 2026 +0800` |
> | 证据目录 | `qemu-runs/**20260916-200336**-bridge/` —— 时间戳晚 7 秒 |
>
> **⇒ 看到 `cb285c3` 请按 `ff9af2c` 理解。** 其余文档里的旧写法**没有批量改写** ——
> 那是历史记录，改它等于篡改；在冻结文档里留一份映射就够了。
>
> 核验：`git show -s --format='%H %ad %s' ff9af2c`
**验证日期：2026-09-16**
**验证证据目录：`adapters/ohos/evidence/qemu-runs/20260916-200336-bridge/`**

---

## 0. 一句话口径

> 本项目在 **QEMU 双节点 + openEuler Embedded 22.03-LTS-SP4 + DSoftBus 3.1 兼容栈** 上，
> 建立了可验证的跨设备通信跑通；其可靠性不仅取决于底层传输能力，还受
> **异步对象生命周期、数据所有权、构建产物可追踪性、跨层协议长度语义一致性** 四类问题影响。

**注意口径边界**：本底座运行在 openEuler Embedded 兼容栈的 QEMU 环境中，**不是 OpenHarmony 真机**。
提交与答辩中不得把本结果表述为「未在 OpenHarmony 真机上验证」。

---

## 1. 冻结范围（此后任何实验一律引用本版本，不再改动）

| # | 冻结项 | 实现位置 | 关键约束 |
| --- | --- | --- | --- |
| 1 | DSoftBus LNN 加入与设备信任 | 桥 `StartBus()` / `JoinLNN` / hichain 配对 | 对端需传 peer 的 **auth session port**，不是 5684 |
| 2 | Session 生命周期 | `CreateSessionServer` / `OpenSession` | 推荐顺序 Create → Publish → Discover → Join → Open → Send |
| 3 | Listener 存储期 | `static const ISessionListener g_listener` | 交给常驻系统组件的回调结构体**必须长于其持有期**，绝不放函数栈 |
| 4 | 发送缓冲所有权 | `static char payload[MAX_FRAME]` | `SendBytes` 返回不等于数据已被复制；不得调用后立即 `free` |
| 5 | 回调 → 串口转发 | `OnBytesReceived` → `SendFrame` → `/dev/ttyS0` | 帧写用 `read`/`write`（`recv`/`send` 在字符设备上必然 `ENOTSOCK`） |
| 6 | 线上帧格式 | 4 字节大端长度前缀 + 紧凑 JSON | 发送长度 = `strlen(payload)`，**不含 C 字符串终止符** |
| 7 | 宿主帧解析 | `bridge_host.py` `read_frame` | 读超时表示「本片无数据」，**不是**「流结束」 |

## 2. 验证判据（跑前预登记，跑完不改）

判据写在 `adapters/ohos/run_bridge_channel.ps1`，客人侧日志采集提前到判定之前，逐项写入 `verdict.txt`。

| 判据 | 结果 |
| --- | --- |
| OPEN_OK(send_ack=2) | PASS |
| CALLBACK_ENTER=2 | PASS |
| CALLBACK_BODY=2 | PASS |
| TTY_FORWARD=2 | PASS |
| recv_frames=2 | PASS |
| bad_frames=0 | PASS |

`VERDICT=BRIDGE_CHANNEL_VERIFIED` ｜ `counters: send_acked=2 recv_seen=2 bad_frames=0 cb_enter=2 cb_body=2 fwd_ok=2`

### 数字链（修复前 → 修复后）

| 环节 | 修复前 | 修复后 |
| --- | --- | --- |
| `BRIDGE_SEND` | `bytes=113`（含 NUL） | `payload_len=112` |
| `CALLBACK_ENTER len=` | 113 | 112 |
| `CALLBACK_BODY` | `frame_bytes=153` | `frame_bytes=152 raw_len=112 normalized_len=112 trim_nul=0` |
| `TTY_FORWARD_ATTEMPT` | `bytes=153 result=0` | `bytes=152 result=0 errno=0` |
| 宿主 `recv_frames` | `[]` | 两端各 1 条，内容正确 |
| 宿主 `bad_frames` | 2 | 0 |

跨设备互达证据：`port 19627` 收到 `cross-19628-…`，`port 19628` 收到 `cross-19627-…`（各自对端的 payload）。

## 3. 四层根因分类（答辩/论文叙事用）

不要表述为「修了四个 bug」。按性质分层：

### 第一层：运行时对象生命周期
**问题**：`ISessionListener` 定义在 `StartBus()` 的栈帧上，函数返回后 DSoftBus 仍长期持有该指针并在线程中解引用。
**现象**：`OnSessionOpened` 能触发（调用期间栈帧尚在），`OnBytesReceived` 永不触发。
**修复**：提升为文件作用域 `static`。
**性质**：*异步框架中的回调对象生命周期管理*。
**对照证据**：同一环境下 `softbus_probe.c` 把 listener 定义在 `main()`，主帧终身存活，因此探针能收、桥收不到。

### 第二层：异步数据所有权
**问题**：`malloc` → `SendBytes` → 立即 `free`，假设「`SendBytes` 返回即数据已被复制」。
**修复**：改为进程生命周期缓冲。
**长期形态**：Agent → 发送队列 → worker → `SendBytes`（未实施，作为多 Agent 并发变化方向）。
**性质**：*异步通信中的内存所有权管理*。

### 第三层：跨层协议长度语义
**问题**：`SendBytes(payload, strlen(payload) + 1)` 把 C 字符串终止符当协议数据发出；收端按 `data_len` 原样 `memcpy` 把 NUL 拷进转发帧；`SendFrame` 用 `strlen` 计算长度，在 NUL 处截断，丢掉尾部 `}`。
**结果**：宿主收到一条**完整、自洽、但不合法**的 JSON 帧（花括号 2 开 1 闭）→ `__unparsable__`。
**修复**：发送长度改为 `strlen(payload)`（根治）；接收端对尾部 NUL 做边界清理并留痕（防御，实测 `trim_nul=0` 未被触发）。
**性质**：*跨层接口中的长度语义一致性*。

### 第四层：工程验证可信度
**问题**：源码 → 编译 → 二进制 → 部署 → 运行，中间任一环断裂都会让实验「验 A 实跑 B」。
**机制**：`build_probe_zig.ps1` 注入 `-DBRIDGE_BUILD_ID=<git short sha>`；桥启动首行打印 `BRIDGE_BUILD_ID=`；
`run_bridge_channel.ps1` 设陈旧产物守卫（源码比二进制新即拒绝运行）；每次运行目录落 `build_id.txt` 与 `verdict.json`。
**性质**：*实验输入可追踪机制*。

## 4. 观测系统自身的两次假象（方法论价值）

本底座的调试过程中，有两次真正误导判断的不是被测代码，而是**观测层**：

1. 把脚本计数器 `recv_seen`（**宿主侧** `recv_frames` 端口数）读成设备侧 `CALLBACK_ENTER`，得出「DSoftBus 没有派发到用户回调」，被设备日志直接推翻。
2. 运行脚本的展示过滤器（`BRIDGE_|SESSION_|RECEIVED`）**不匹配** `CALLBACK_ENTER` / `CALLBACK_BODY` / `TTY_FORWARD_ATTEMPT`，使健康的回调在控制台输出里看似不存在。

**已固化的对策**：不同来源的计数器不互读；判定只看证据目录里的原始日志；观测探针一经加入即属于实验可信度的一部分，不随清理删除。

## 5. 遗留项（不影响本版本验收，登记备查，不并入 baseline）

| 项 | 定性 | 处理 |
| --- | --- | --- |
| `BRIDGE_SESSION_NOT_CONFIRMED outbound=1 last=2` | 诊断态（入站 `SESSION_OPENED` 覆盖全局出站 session id），**非通信正确性问题** | 不并入 baseline；后续单独 `fix(debug): separate inbound/outbound session state` |
| `[TRAN]head not enough, recv biz head next time.` | DSoftBus 传输层内部日志；NUL 修复后仍存在，证明与业务无关 | 不再追查 |
| `SCRIPT_EXIT=-1` | 末尾串口辅助脚本的退出码，成功路径脚本本身不 `exit` | 不影响判定 |
| `SendFrame` 使用 `strlen` 而非显式长度 | 设计债：未来二进制/protobuf/压缩/加密载荷会失败 | 暂缓，归入健壮性/可复现评分项 |

## 6. 引用规则

- 任何后续实验（30 任务 baseline、G3/Debate/单 Agent 对照）**必须**引用本版本；
- 改动第 1 节任一项即视为**新版本**，需重新走一遍预登记判据；
- 通信层保持为**常量**，实验的变量只允许是 Agent 协商策略，否则「性能提升来自通信优化还是协商算法」不可回答。
