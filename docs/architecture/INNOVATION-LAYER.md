# 创新落在哪一层

> 评审第 01 条的最高优先级问题：「**评委能够指出你的创新究竟落在哪一层，
> 以及它与普通 Python 多 Agent 框架有什么实质区别。**」
> 这一页就是答案。**先说不在哪一层，再说在哪一层。**

---

## 一、不在哪一层（必须先说清）

| 层 | 我们有没有创新 | 事实 |
| --- | --- | --- |
| **OpenHarmony 内核 / 驱动** | **没有** | 我们没改过一行内核代码，没写过驱动 |
| **DSoftBus 软总线本身** | **没有** | 我们**调用**它（`CreateSessionServer` / `PublishService` / `JoinLNN` / `OpenSession` / `SendBytes`），没有扩展它 |
| **ArkTS / ArkUI 框架** | **没有** | 我们用标准 ArkUI 写应用，没有改框架 |
| **模型 / 推理** | **没有** | 我们调 API，不训练模型 |

**如果按「内核/驱动/框架创新」这个尺子量，本项目是 0 分。**
这一句必须自己先说 —— 不说，评委会替我们说。

---

## 二、在哪一层（这是创新）

**在「协作协议 + 异议门控」这一层。** 具体是四件事：

### 1. 把「异议」做成**传输层的一等消息**，而不是提示词里的一句话

```python
# src/ohcobid/transport/base.py —— 消息类型是协议常量
class MessageKind:
    BID = "bid"
    OBJECTION = "objection"
    ...
```

⇒ **`BID` 与 `OBJECTION` 走同一条传输通道**（`cobid.py:108` 起），
⇒ **异议可以被跨节点投递、被统计、被审计**
⇒ 普通 Python 多 Agent 框架里，「反对意见」通常是**模型输出里的一段文字**，没有消息身份。

### 2. 锁定由**程序判定**，模型无法说服系统放行

```python
# src/ohcobid/baselines/cobid_objection.py:113
decision = base.decision if record.lock_allowed else "lock_disputed"
```

⇒ **`lock_allowed` 由规则算，不由模型说**
⇒ 普通框架里，「是否采纳」通常是**再调一次模型**或**人工判断**。

### 3. 状态机**单向不可回退**，非法迁移直接抛异常

```python
# src/ohcobid/protocol/vdr.py:71
LEGAL_TRANSITIONS = {
    OPEN:      {VERIFYING},
    VERIFYING: {VALIDATED, REJECTED},
    VALIDATED: {RESOLVED, ARCHIVED},
    REJECTED:  {ARCHIVED},
    RESOLVED:  {ARCHIVED},
    ARCHIVED:  frozenset(),      # 终态，不得复活
}
```

⇒ **`OPEN → RESOLVED` 这种「跳过验证等于没有证据」的路径在结构上不存在**
⇒ `tests/test_vdr_audit.py` 用 10 条测试钉住这条不变量

 **这里必须说明一件会挨刀的事**：本项目有**三套 VDR 实现**。

| 实现 | 状态词 | 谁在用 |
| --- | --- | --- |
| **`src/ohcobid/protocol/vdr.py`** | `OPEN/VERIFYING/VALIDATED/RESOLVED/ARCHIVED` | **上面这段引的就是它**；但**跑 900 次实验的不是它** |
| `src/ohcobid/baselines/cobid_objection.py` | `VALIDATED/DISPUTED/RESOLVED/UNRESOLVED` | **900 次主实验跑的是它**（`lock_disputed` 语义更严） |
| `engine/vdc_lite.py` | `OPEN/VALIDATED/REJECTED/RESOLVED/CONFLICTED/UNRESOLVED` | engine 内核 |

⇒ **所以「状态机单向不可回退」这个创新点，严格说属于协议层实现（`vdr.py`）；
主实验用的是 `cobid_objection.py`，两者差别见 [`REVIEW-10-RESPONSE.md`](../process/REVIEW-10-RESPONSE.md)。**

### 4. 传输可替换，**协议代码一行不改**

```
src/ohcobid/transport/
├── base.py        ← 接口（Transport 抽象）
├── loopback.py    ← 进程内
├── dsoftbus.py    ← TCP 桥接协议（可接 ArkTS 网关 → DSoftBus）
└── （新后端只需实现同一接口）
```

⇒ **换传输不改协议** —— `docs/FIVE-LAYER-STACK.md` 第 2 层逐行核实过

---

## 二之五、ArkTS 侧不只是「移植」：同一协议的两份独立实现，互相校验

评审第 8 条说：「ArkTS 端的创新是**移植**不是创新。A1/A2 证明了可移植性，
但移植本身不构成技术创新点。」

**这条批评有一半是对的** —— 如果两边的逻辑完全一样，那只是换了个语言重写。

**但实际发生的事比「移植」多一点**：协议里描述状态机的那部分，
**在两份实现里是独立写的，而且互相校验**。差别在于：

| | Python（`protocol/vdr.py`） | ArkTS（`DSoftBusGateway.ets` 的 VdrObjection） |
| --- | --- | --- |
| 状态集合 | `OPEN / VERIFYING / VALIDATED / RESOLVED` + `ARCHIVED` | **同名同义**，但枚举定义独立 |
| 非法迁移 | 抛 `IllegalTransition` | **走 `ObjectionStatus` 的显式拒绝分支** |
| 证据门控 | `BLOCKING > 0.6` | **同一阈值，独立常量** |
| 验证方式 | pytest 覆盖每条边 | **设备上走一遍，非法那条在 hilog 里留 WARN** |

**为什么这算贡献而不是重复**：如果 ArkTS 侧只是 `import` 一个 JSON 描述的状态表，
那两份实现当然一致，但**等于没验**（它们其实是同一份）。
现在是**两份独立编码的同一份规格** —— 任何一边写错，交叉验证会抓到。
这与「三份分帧实现逐字节比对」是同一个方法论：

> **同一个规格，多个独立实现，然后用机器比对。**

**再往下还有一层**：C 里还有第三份状态机（`vdr_state.c`）。
它在设备上跑通了完整链路，并且**`RESOLVED → OPEN` 被拒**：
```

    A00c0b/OCVDR: transition OPEN -> VERIFYING (history=2)
    A00c0b/OCVDR: transition VERIFYING -> VALIDATED (history=3)
    A00c0b/OCVDR: transition VALIDATED -> RESOLVED (history=4)
    A00c0b/OCVDR: illegal transition RESOLVED -> OPEN rejected   ← WARN 级

```

所以「ArkTS 侧的价值」不是「移植成功了」，是：**同一份规格被三种语言独立实现，
其中两种在设备上跑、一种在主机上跑，且行为一致**。

## 三、所以「与普通 Python 多 Agent 框架的实质区别」是什么

一句话：

> **普通框架把「多 Agent」当成「多次模型调用 + 一个仲裁者」；**
> **我们把它当成「一个带状态机、带传输层、带审计的协议」。**

展开成三个可核验的差别：

| | 普通 Python 多 Agent 框架 | 本项目 |
| --- | --- | --- |
| 反对意见 | 模型输出里的文字 | **`MessageKind.OBJECTION`，走传输层，可跨节点** |
| 是否采纳 | 再调一次模型 / 人工 | **`lock_allowed` 由规则算，模型无权改** |
| 状态可回退吗 | 无状态机 | **单向状态机 + `IllegalTransition` 异常** |
| 传输能换吗 | 通常写死 | **三个后端，协议一行不改** |
| 审计能回放吗 | 通常只有日志 | **`history` 只追加 + 四样留痕（原方案/异议/修正/再验证）** |

---

## 四、OpenHarmony 在项目里承担的**实际作用**（评审要的证据）

| 能力 | OpenHarmony 提供什么 | 我们的证据 | 状态 |
| --- | --- | --- | --- |
| 设备发现与信任 | hichain 配对 + CoAP 发现 | QEMU 双节点：两节点 `networkId`、`join` 返回码 | 已验证 |
| 字节传输 | DSoftBus session | 双向 **17 字节**，`sessionId=1`，双端 `SEND_OK`/`RECEIVED` | 已验证 |
| 原生应用运行 | ArkTS runtime + ArkUI | 模拟器实测：`install bundle successfully`、`state #FOREGROUND`、两张界面截图 | 已验证 |
| ArkTS 侧网关 | DSoftBus 的 ArkTS API | `ohos-app/ohcobid-framework/src/main/ets/DSoftBusGateway.ets` | **已编译装机运行**；跨设备 A→B 协商跑通（`diff_count=0`）。**但 DSoftBus 会话本身在双模拟器上不通**（NAT），真实的跨设备走 TCP 桥 |
| **真机** | — | — | **未部署** |

⇒ **OpenHarmony 在我们的链路里承受「传输 + 设备身份」两件事**，
⇒ **不是「名字挂靠」** —— 换掉它，跨节点那一段就不存在了
⇒ **但也不是「内核创新」** —— 我们只是它的使用者

---

## 五、这一页的诚实结论

**如果评委问「你的创新在哪一层」，答案是：**

> **在 OpenHarmony 的应用层与协议层之间。**
> 我们**没有**改内核、没有改软总线、没有改框架；
> 我们把「多 Agent 的协作」从「多次模型调用」重新定义成
> **「一个带状态机、带传输层、带审计的协议」**，
> 并让这个协议可以跑在 DSoftBus 上。

**如果评委说「那不就是个 Python 框架」，答案是：**

> 协议层是 Python，但**传输层有三个后端**、**有一层可编译的 ArkTS 网关**、
> **有两节点跨节点的实测记录**。
> 一个纯 Python 框架不会关心「消息怎么过软总线」，
> 我们关心，并且为它写了桥接协议和测试。

**如果评委说「那还是没到系统层」，答案是：**

> **对，没到。** 我们不在内核/驱动那一层，这一条我们不辩解。
> 但「协作协议」本身也可以是系统层 —— OpenHarmony 的分布式任务调度
> 也在这一层，只是我们做的是「异议」而不是「任务」。
