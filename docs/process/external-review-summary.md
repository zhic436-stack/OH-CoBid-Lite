# 外部评审意见与逐条应答

> 原名：`外部评审意见汇总.md`（2026-11-01 改名为 ASCII，内容未变）

> **这个文件是本仓库对外部评审意见的完整回应记录。**
>
> 提交前，我们把三份独立的应答记录合并到这里，内容一字未改，只把分散的文件收成一份。
> **为什么要记录这些**：本项目有一套「每个数字都要能追到原始文件」的自查流程
> （`tools/verify_headline_numbers.py`，30 条检查）。外部评审是这套流程之外的第二双眼睛 ——
> 它指出的问题，我们逐条查了、改了、或者写清了为什么不做。
>
> **读法**：每份记录都是「意见 → 我们的核实 → 处理」三段式。
> 有些意见我们核实后认为不成立（附证据反驳），有些成立（已修），有些属于范围外（写清原因）。
> **三种都记下来，才叫应答。**

---

## 第一部分：对本仓库 39 条意见的核实与处理

> 三份评审共 **约 39 条**（Qwen 7 + Gemini 14 + GPT 15 + GLM 补充 7，去重后）。
> 本文按「这条说得对不对 / 我们做了什么 / 还差什么」逐条回应。
> **说得不对的，我附证据反驳；说得对的，我写明做了什么；做不了的，写明为什么。**

---

## 一、三份评审的准确度对比（先给结论）

| 评审 | 条数 | 事实错误 | 最有价值的一条 |
| --- | --- | --- | --- |
| **Qwen 3.8** | 7 | **2 条错**：「README 为空」「Python 74% / ArkTS 1%」 | 「缺覆盖率报告」「缺官方模板设计文档」——**这两条是真的** |
| **Gemini 4** | 14 | **1 条不准确**：「HAP 未入库」（其实在 `deliverables/.../evidence/`） | **「`grep -v deliverables/` 让正式提交材料从没被扫过」**——这条抓到了我的系统性失职 |
| **GPT-5.6** | 15 | **1 条不准确**：「900 次逐任务数据只覆盖 seed 0」 | **「DSoftBus 网关多处 API 待核对，跑通了应用不等于跑通了软总线」**——这条最锋利 |
| **GLM 侧聊** | 7 | 无 | 「修的是坐标不是模式」——**这条治好了我一个坏习惯** |

---

## 二、Qwen 的两条事实错误（附证据反驳）

### 「README 为空」

**错。** `README.md` 在仓库根、45.9 KB、`origin/main` 上有：

```bash
git ls-tree --name-only origin/main | grep README   # → README.md
```

⇒ 这是抓取失败，不是我们的缺失。

### 「Python 74% / ArkTS 1%」

**不准。** 实测（排除 `engine/` `results/` `deliverables/`）：

| 语言 | 字节 | 占「代码」类 |
| --- | --- | --- |
| Python | 896.7 KB | **54.1%** |
| ArkTS（`.ets`+`.ts`） | 127.8 KB | **7.7%** |

⇒ **Python 确实主导（这条方向对）**，但 **74% → 54%**、**ArkTS 1% → 7.7%**。
⇒ 而且 `ohos-app/` 内部：**ArkTS 15 个文件 / 65.8 KB**，Python 仅 12.4 KB
—— **鸿蒙应用本身是纯 ArkTS 的**。

---

## 三、GPT-5.6 的一条不准确（附证据反驳）

### 「900 次主实验的逐任务数据只覆盖 seed 0」

**不准确。** `results/real_5seeds_main.json` 的 `metrics` 数组：

```
900 行 = 5 seeds × 30 题 × 6 方法   
seeds: [0, 1, 2, 3, 4]              
```

**只用这 900 行就能独立复算全部成功率**：

| 方法 | 复算 | 值 |
| --- | --- | --- |
| `G0_single` | 140/150 | 0.9333 |
| `G1_independent` | 140/150 | 0.9333 |
| `G2_debate` | 148/150 | 0.9867 |
| `G3_ohcobid_full` | 140/150 | **0.9333** |

⇒ **能独立复算，这条批评不成立。**

### 但 GPT 的**下一层意思是对的**

缺的不是「成功率的数据」，是**「怎么得到这个答案」的完整 trace**：

| 文件 | 有没有 |
| --- | --- |
| `real_5seeds_main`（900 次主实验） | `metrics` 有 / **`e2e_tasks/` 无** |
| `h20-*`（难题集） | 有 |
| `gsm8k-s1`（外部基准） | 有 |

⇒ **主实验的逐任务 trace（prompt / `answer_text` / 逐条 trace）不在仓库里**，
⇒ 所以「**为什么这道题答对了**」无法逐条复核，「**答对了几道**」可以。

---

## 四、GPT 的六条「优先级最高」逐条回应

### 1. 目标系统版本未验证（实测 7.0.0.105 vs 目标 6.0.0.1）

**说得对。** 我们的模拟器是 `OpenHarmony-7.0.0.105` / API 26，**不是 6.0.0.1**。

**为什么没解决**：
- 模拟器镜像由 DevEco Studio 提供，本机可用的只有 7.0.0.105；
- 6.0.0.1 Release 的 QEMU 镜像需要自行编译 OHOS 源码，**本机没有工具链**（`aarch64-linux-gnu-gcc` / `zig` 都不在 PATH，已在 `OPEN-ITEMS` 记录）。

**做了什么**：在 `docs/evidence/ADAPTATION-EVIDENCE.md` 第 5 格明确标「目标版本未验证」，
并且在 `docs/process/EMULATOR-RUN-RECORD.md` 保留**系统自报原文**，不做「近似当作 6.0」的糊弄。

### 3. 鸿蒙端核心分布式能力仍未跑通

> ** 2026-10-25 更新：评审说的这一点已经不成立了。**
> 网关**已编译、已装进模拟器、已在设备上运行**；并且跑通了**两台真实模拟器之间的 Agent 协商**。
> 真正仍然做不到的是 **DSoftBus 跨设备会话**（双模拟器各自 NAT，组播发现不通，已实测并落盘）。
> 下面保留最初的回应，再补一节说明后来发生了什么。

**（评审当时的判断是正确的）** `DSoftBusGateway.ets` 头部当时写着「未编译、未上机、多处 `【待核对】`」。

**做了什么**（本轮修复两个真 bug）：

| 问题 | 修法 |
| --- | --- |
| `BUNDLE_NAME = 'com.example.ohcobid'`（与真实包名不符） | → `'com.ohcobid.lite.terminal'` |
| 设备 ID 硬编码 `'local-device-placeholder'` | → `manager.getLocalDeviceId()`，取不到时置空 + 留日志 |
| `DistributedDemo.ets` 调用 `new BridgeServer()` 缺 `Context` | → 补 `getContext(this) as Context` |
| 调用 `new SessionHub()` 缺回调 | → 补回执回调 |
| `pages/DistributedDemo` 未注册 | → 加入 `main_pages.json` |
| 无入口 | → `Index.ets` 加「端侧分布式」按钮 |

**当时还差什么**：**它仍然没有编译上机跑过** —— 本机没有 hvigor。
⇒ **「代码里的错修了」和「它跑起来了」是两件事，我不混同。**

#### 后来发生了什么（2026-10-25，同一天打通）

| 里程碑 | 证据 |
| --- | --- |
| 补上 `build-profile.json5` + `hvigorfile.ts`，框架**第一次进入构建图** | `BUILD SUCCESSFUL` |
| ArkTS **14 个类型错误清到 0**（含两个编造的类型名、4 处对象字面量、2 处解构） | `docs/process/OHOS-BUILD-HANDOVER.md` |
| **HAP 编出来，装进模拟器，`state #FOREGROUND`** | `docs/evidence/` 的 hilog 实录 |
| **网关真调到系统 API**：`StartDeviceDiscover` 执行、`devices=` 业务日志、桥监听 `127.0.0.1:9527` | `docs/process/C12-GATEWAY-RUN-RESULT.md` |
| **两台模拟器**（MatePad Pro 13 @5555 / Mate X7 @5557），App 都装都跑都授权 | `docs/process/C14-C15-DUAL-EMULATOR-RESULT.md` |
| **设备发起 A→B 连接**：A 主动 `connect` B 的桥，B 用本地 MT19937 算 Bid 回传 | `results/device-initiated-p2p.json`（`diff_count=0`） |
| **跨设备 VDR 闭环**：Bid → allocate → 输家提异议 → `lock_disputed` | `results/cross-device-vdr.json`（`diff_count=0`） |
| **断连/重连实测**：对端 `force-stop` → `unverifiable`；恢复后同一进程回到 `lock_disputed` | `results/disconnect-reconnect.json` |

#### 真正仍然做不到的（不改口）

| 项 | 为什么 |
| --- | --- |
| **DSoftBus 跨设备会话收发** | 双模拟器各自 NAT（都是 `10.0.2.15`），`nStackX` 组播发现不通，`devices=` 恒为空 |
| **hichain 信任绑定** | 需要能发现到的对端，前提不成立 |
| **跨两台物理主机** | 两台模拟器在同一台主机上 |
| **arm64 真机** | 只有 x86_64 模拟器 |

⇒ **真实跨设备走的是 TCP 桥（`hdc fport` + 设备发起连接），不是 DSoftBus。这条不能含糊。**

### 5. 「跨设备协商」≠「跨设备传输验证」

**说得对，而且我们早就分开了**。见 `docs/evidence/ADAPTATION-EVIDENCE.md` 的 **3a / 3b** 两格：

- **3a 跨节点传输（桥级）** 已完成：QEMU 双节点、双向 17 字节、`sessionId=1`
- **3b Agent 级跨节点** → **2026-10-25 从 L2 升到 L3**（`docs/evidence/ADAPTATION-EVIDENCE.md` 已同步）：
  **两台真实模拟器上各跑一个 App，设备 A 主动连设备 B**，B 用本地 `proposeBid`（MT19937）算 Bid 回传，
  跑通跨设备 VDR 闭环（`lock_disputed`），与 Python 独立验算 `diff_count = 0`。
  ** 但传输段是 `hdc fport` + TCP，不是 DSoftBus；且同一主机上的两个模拟器，不是跨机器。**

  （最早的说法：「`tools/two_node_agent_demo.py` 让两节点的 Bid 与 Objection 经桥接协议双向可达，
  但传输段是本地 TCP 网关、两个 QEMU 节点上仍没有 Agent」。那段描述的是 L2 阶段，已被上面取代。）

⇒ **我们从来没说过「多设备 Agent 完成真实协作」。**

### 6. 漏检率 0.60 → 0 存在指标循环验证

> **口径补充（2026-10-25）**：那个 `0.60` 的分母是**全部运行**。
> 按「错误中未检出」这个与字段名相符的定义，它是 **1.0000 → 0.0000**（100% → 0%）。
> 两个口径都在 `docs/results/ATTRIBUTION.md` 第一节并列；完整推导见
> `docs/results/UNDETECTED-ERROR-TWO-DENOMINATORS.md`。**下面关于「恒等式」的判断不受口径影响，仍然成立。**

**说得对。** `docs/results/CORRECTION-UNDETECTED-RATE.md` 全文就是在承认这一点。

**2026-10-26 补：它现在有实测数据了。**

之前这个模块只是「写好了、有 20 项单元测试」，**从来没对真实数据集跑过**。
这一轮跑了，而且做了反向测试：

| 项 | 结果 |
| --- | --- |
| 能自证的类别（correct 判过） | `constraint` 3 · `resource` 4 · `knapsack` 2 · `linear` 2 = **11 题** |
| 判不了的类别（照实返回 ok=False） | `set` 2 · `math` 4 · `extraction` 6 · `conflict` 4（structure_only） |
| **改坏答案能不能抓** | **抓 25 / 漏 0** |

跑之前先修了两个 bug：
1. `_PROVERS` 漏注册了 `linear` 与 `knapsack` —— 而这两个类别的 metadata
   与 `constraint` / `resource` 的 metadata 结构一致（`variables`+`equations` / `items`+`capacity`），对应的 _prove_* 函数早写好了，只是没注册进 `_PROVERS`；
2. 我自己的测试用 `str(expected)` 传答案，那是 Python repr（单引号）不是 JSON，
   6 题误报「答案不是 JSON 对象」。

**故意没注册的三个类别**（理由在代码注释里）：
`set` 的 `metadata.raw.both` **就是标准答案本身**，注册它等于循环论证；
`math` 的 `raw` 只给中间量，要判对错得写题目专用规则；
`extraction` 缺 `source_text`。

**2026-10-26 续：发现原始答案其实一直存着，于是拿 1264 个真实任务文件重评了一遍。**

`results/**/e2e_tasks/*.json` 每个文件都有 `result.answer_text`（模型原始输出）与
`metrics.correct`（离线评分器结论）。**零模型调用**就能让 `self_prove` 独立再判一遍。

结果（按类别一致率）：`linear` 100% · `planning` 100% · `constraint` 99.6% ·
`resource` 92.9% · `knapsack` 91.3% · `math` 89.2%；
**合计 839 / 可对比 894 = 93.8%**。
反向测试：把 `expected` 改坏再重评，**抓 985 / 漏 0**。

重评过程中修了三个 bug（都写进文档了）：
1. `_prove_resource` **只验可行不验最优** —— resource_002 capacity=6、最优 15，
   模型答总价值 13，自证说「总重 4 ≤ 6，通过」。修完该类从 53.5% 升到 92.9%；
2. `extraction` 缺 `source_text` 却报 `ok=False + kind=self_proved`，等于谎称「判了」，
   真实数据里 122 条正确答案被它否掉。已从注册表摘除，现在报 `unprovable`；
3. `_prove_constraint` 在 `equations` 为空时**空集合恒真**，任何格式合法的答案都放行。
   已加守卫。

**边界（2026-10-26 修正）**：~~主实验用的 GSM8K 不在此列~~ —— **这句是错的，已改。**

主实验的任务类别是 `math / constraint / resource / extraction / conflict / planning`，
**都是本项目自己的合成任务**；GSM8K 只是单独一个 `gsm8k-s1` 外部基准批次（60 条）。

在实际主实验数据（`results/main-with-meta/e2e_tasks`，90 条）上重评：
可判的 **60 条 100% 一致、0 误杀 0 漏过**；消融 468 条 98.3%（6 误杀 2 漏过）。
**⇒ 在合成任务上，两套判别不是同一个判定。**

仍然只有一套判别的部分，照实说：
`extraction`（缺 `source_text`）· `conflict`（只做结构检查）· `gsm8k-s1`（算术应用题无第二解法）。
**这三类的「0 漏检」还是同函数恒等式。**
另外 **900 次主实验没有逐任务文件**，`main-with-meta` 只有 90 条，用它推 900 次是外推。
完整方法、逐类数据、复算脚本见 [`SELF-PROVING-EXPERIMENT.md`](../evidence/SELF-PROVING-EXPERIMENT.md)。
新增 `tests/test_self_proving_coverage.py`（7 项）守着这些结论。

**本轮的新东西**：`src/ohcobid/validation/self_proving.py`
—— 对 5 类任务**只用题目自带约束重新推导**（math 重算 / constraint 代入 / resource DP 重算 /
extraction 查原文 / planning 查依赖），**全程不读 `task.expected`**。
20 项测试全过，其中一项用 **AST 扫源码**钉住「没读 expected」。

⇒ **但主实验 900 次仍跑旧 validator** —— 换要重跑，成本高。
⇒ 详见 [`SELF-PROVING-VALIDATOR.md`](../evidence/SELF-PROVING-VALIDATOR.md)。

### 8. 现场演示有已知 UI 缺陷

**说得对。** 请求到了（`NETSTACK: size:475` vs 响应 469 字节），但界面仍显示「未连接」。

**做了什么**：
- 把这段从 README 首屏**移到文末**「边界与已知限制」专章（Gemini #14）；
- 在 `deliverables/HAP-INSTALL.md` 里**安装前就告诉评委**这个缺陷；
- `hilog` 原文、`uitest` 坐标、三张实拍全部入库。

** 已修复并验证（2026-10-26）**。~~修它需要 hvigor 重编 ArkTS，本机没有~~ —— 本机有 hvigor 了。

**根因**：`@Builder` 的**值参数**不会重绘。`@Builder card(title: string, body: string)`
配合 `this.card('状态', this.status)` 时，`this.status` 从「未连接」变成
「已连接 · 469 字节」（`console.info` 探针亲眼看到字段变了），**界面却一直停在初始值**。

**修法**：改成传对象 —— `@Builder card(params: CardParams)` + `this.card({ title, body })`，
ArkUI 才会在渲染时追踪属性访问。5 处调用全部改掉。

**设备验证（Mate X7）**：按 Enter 前界面「未连接」；按后显示「已连接」且文本里出现
`469`（响应体长度，与 gemini 当时说的 469 一致）与 `transport` 字段。

**2026-10-26 补：真实点击也验完了。** 后来发现宿主机的 `Emulator.exe` 自己有
`-uiLayout` / `-click <widgetId>` 这套接口（绕开 hdc），于是做了端到端的一次：
`-click 38`（刷新）→ `Text 未连接` 变成 `Text 已连接 · 469 字节`，NETSTACK=2。
**这是「点下去→发请求→解析→界面更新」整条链路的证据，用的是真实触摸事件。**
见 `docs/process/EMULATOR-CLICK-CHANNEL.md`。

**过程里还有两件事值得记**：
- 前两轮点不动，不是 App 的问题 —— 我用**系统弹窗**做对照，证明 `uinput -T -c` 与
  `uitest uiInput click` 在两台模拟器上**都点不动**，`uinput -K` 键盘有效。
  于是先给按钮加键盘可达性（`focusable`/`defaultFocus`/`onKeyEvent`），才拿到真正的观测。
  这个改动本身也该有 —— 当时以为触摸不可用（后来发现是 hdc 那条通道不可用，
宿主机 `Emulator.exe -click` 是能用的），但键盘可达性本身是无障碍需求，不因为有了点击就该删；
- 中间我一度把 `uitest` 报的按钮 bounds（2816×1352）当成「按钮撑满屏」，
  加了 `width(96)` 后那个数字**没变** ⇒ 我读错了它的含义。已改掉那句注释。

完整记录：[`UI-REFRESH-ROOT-CAUSE-AND-FIX.md`](UI-REFRESH-ROOT-CAUSE-AND-FIX.md)。
边界：**触摸路径仍未实测**（模拟器触摸注入坏了），只能说 `onClick` 挂的是同一个
已验证可用的同一个函数；**不是真机**。

### 11. 结果可复核性不足

**已在上文第三节用数据反驳「只覆盖 seed 0」**，
**但承认「主实验缺逐任务 trace」** —— 这是真缺口，登记在 `OPEN-ITEMS`。

---

## 五、其余七条（4 / 7 / 9 / 10 / 12 / 13 / 14 / 15）

| # | GPT 说的 | 我们的状态 |
| --- | --- | --- |
| 4 | 核心协商在主机侧，不在设备侧 | **已在 README 与 `INNOVATION-LAYER.md` 明说**：鸿蒙端是控制台 + 传输通道 |
| 7 | 跨节点容错语义不完整 | **四个子项都有对应实现/测试**（2026-10-26 复核）：①丢包/延迟/超时 → `tests/test_transport_faults.py`；②乱序与重复 → 同上（F5 重复、F6 乱序）；③**状态不一致检测**已进生产代码 `src/ohcobid/protocol/divergence.py`（分歧 ⇒ `unverifiable`，14 项测试）；④**异常恢复**分两层且都测了 —— **实验级**：`experiments/recover.py` + `tests/test_recover.py` 9 项（含「中断时最后一行是半截 JSON 要跳过」）；**协议级**：`tests/test_unreachable.py` 9 项（F5 无条件阻断、传输错误归 F5、LLM 错误不归 F5、低 domain_match 也阻断 —— 绕开严重度×可靠性×领域匹配的乘积）。**仍然没有的是共识协议**（检出 ≠ 解决），这一点登记在 `tests/test_divergence_detection.py::test_still_no_consensus_protocol` |
| 9 | HAP 是 unsigned/debug | **明说**：`HAP-INSTALL.md` 写「适用于模拟器，真机需签名，真机部署未做」 |
| 10 | GSM8K 只 20 题单 seed | **明说**：`EXTERNAL-BENCHMARK-GSM8K.md` 第 4 节四条边界 |
| 12 | 主要基于 deepseek-chat | **异构实验已做过**（deepseek + glm + gpt），见 `HETEROGENEITY-RESULT.md`；**异构只有小规模对照，主实验仍是单模型** |
| 13 | 故障注入 6 例去向未交代 | **已澄清**：`FAULT-INJECTION-LEDGER.md` —— 那 2/类 是 `VALIDATED → ARCHIVED`（修正失败归档）在统计里蒸发，**根因与修法都写了** |
| 14 | 核心实现与实验实现不一致 | **已澄清**：`REVIEW-10-RESPONSE.md` 三套 VDR 对照表；README 两处已补指向 `cobid_objection.py` |
| 15 | 缺真实网络性能与规模测试 | **明说**：主实验 loopback；DSoftBus 只有桥级 4 条 / 808 字节 |

---

## 六、三份评审加起来，仍然没解决的有哪些

| 缺口 | 为什么没解决 |
| --- | --- |
| **OpenHarmony 6.0.0.1 未验证** | 本机只有 7.0.0.105 镜像；6.0.0.1 的 QEMU 需自行编译，工具链不在 PATH |
| **arm64 真机未验证** | 没有设备 |
| ~~**DSoftBus 网关未编译上机**~~ | **2026-10-25 已解决**：补了 `build-profile.json5` + `hvigorfile.ts`，框架进入构建图，`BUILD SUCCESSFUL`，装进模拟器并 `state #FOREGROUND`（见第三节的更新表） |
| ~~**UI 状态刷新 bug**~~ | **已修**：`DeviceRoster` 触发 → `BridgeServer` 转发 → Demo 刷新，设备上注册无崩溃（见 `docs/process/C13-REALTIME-REFRESH-BLOCKER.md`）。**但「真实上下线触发」仍无法验证**（双模拟器 NAT 发现不到对端） |
| ~~**主实验逐任务 trace 缺失**~~ | **部分已补（2026-10-26）**：`results/main-with-meta/e2e_tasks/` 有 90 个逐任务文件（30 题 × 3 方法，含 `answer_text`）；但 **900 次那批仍然只有 `metrics` 汇总**，没有逐任务文件 —— 重跑要重花钱 |
| **在线 checker 换 `self_proving`** | **已实测（2026-10-26）**：主实验那 90 条里可判的 **60 条 100% 一致、0 误杀 0 漏过**；消融 468 条 **98.3%**（6 误杀 2 漏过 ⇒ 两套判别不是同一判定）；全批次可判 744 条一致率 **95.7%**。**仍然只有一套判别的部分**：`extraction` / `conflict` / `gsm8k-s1`。**900 次那批没有逐任务文件，所以没法这样重评** |
| **真实网络性能（时延/丢包/并发/长稳）** | 主实验 loopback；DSoftBus 只有桥级验证 |
| **没有跨节点共识协议** | 不是疏漏，是设计边界：协商是一次性的（不重议、不加轮）。检出分歧（`divergence.py`）≠ 解决分歧；后者要 Paxos/Raft 级别的东西，那是另一个项目 |

**以上 7 条全部登记在 [`OPEN-ITEMS.md`](../OPEN-ITEMS.md)。**

---

## 第二部分：对本仓库 14 条意见的逐条应答

> 审查原文：`C:\Users\21828\Downloads\gemini指出.md`（2026-10-25）。
> 本文逐条给状态与证据。**「已修」是指代码/文档里能查到；「未修」会写清为什么。**

---

## 一、速览

| # | 意见 | 状态 |
| --- | --- | --- |
| 1 | 赛道一定位偏离底层技术要求 | **不修（承认定位）** —— 见下 |
| 2 | 缺少真机验证且模拟器版本不匹配 | **不修（无设备）** —— 已如实标注 |
| 3 | 主界面「连接后状态不刷新」 | ** 根因已找到并修复、设备验证** —— `@Builder` 值参数不重绘 |
| 4 | `DistributedDemo.ets` 构造参数错误、未接入路由 | **已修** |
| 5 | 网关硬编码占位符与未核对接口 | **已修** |
| 6 | Bid 阶段脱离任务语义 | **不修（会破坏冻结实验）** —— 见第三节 |
| 7 | checker 与评分器同函数（恒等式） | **口径已标注 + 自证校验器实测**：主实验（`main-with-meta` 90 条）**可判的 60 条 100% 一致、0 误杀 0 漏过**；消融 468 条 **98.3%**（6 误杀 2 漏过 ⇒ 两套判别不是同一判定）；`extraction`/`conflict`/GSM8K 仍只有一套判别（明细见 `docs/evidence/SELF-PROVING-EXPERIMENT.md`） |
| 8 | 三套 VDR 状态机互不兼容 | **已核实 + 补齐测试** |
| 9 | 异构与外部基准下不及多数投票 | **如实写入文档** |
| 10 | 故障注入账本不闭合 | **已修** |
| 11 | 两份 900 次口径冲突、缺元数据 | **已记录差异** |
| 12 | 提交材料与勘误不一致 | **已修（9 份全通读）** |
| 13 | 仓库混入历史脚本、HAP 未入库 | **HAP 已入库；历史脚本保留有理由** |
| 14 | README 首屏勘误过多 | **已精简** |

---

## 二、逐条

### 1. 赛道定位 —— 不修，但说清楚

审查说「本质是 AI 算法应用，不是鸿蒙系统级创新」。**这个判断部分成立**，
我们不打算用话术绕开。

`docs/architecture/INNOVATION-LAYER.md` 第一句就是「先列不在哪一层」：
不在内核层、不在驱动层、不在软总线实现层。**在「协作协议 + 异议门控」层。**

代码构成也说明同一件事（2026-10-26 实测，不含 `engine/` 与 `results/`）：

| 模块 | 语言构成 |
| --- | --- |
| `src/ohcobid`（协议层） | **Python 100%** |
| `ohos-app`（设备层） | **ArkTS 90%** |
| `adapters`（传输层） | **C 75%** |

审查说的「Python 74%、ArkTS 1%」是按**全仓**算的；按模块看，设备侧确实几乎全是 ArkTS。
但**协议与实验确实在主机侧**，这一点不辩解。

### 2. 真机与版本 —— 不修，因为没有设备

审查建议用 DAYU200 / RK3568 跑 OpenHarmony 6.0 Release。**我们没有板子。**
现有的全部证据都是 x86_64 模拟器（OpenHarmony 7.0.0.105 / API 26）
与 QEMU + openEuler 兼容栈（DSoftBus 3.1）。

`docs/evidence/ADAPTATION-EVIDENCE.md` 第 131 行起有一张对照表，明确写「不能主张已在
OpenHarmony 6.0.0.1 Release 上完成适配」。**这一条我们从来没有含糊过。**

### 3. 主界面刷新 —— 代码是对的，README 的声明已删

审查说 `Index.ets:61-88` 点击连接/刷新后状态不刷新，且这个 bug 被写在 README 第一屏。

**现在的情况**（2026-10-26 复核）：

- `Index.ets` 的 `get()` 显式设置 `expectDataType: http.HttpDataType.STRING`，
  `res.result` 因此是字符串；`refresh()` 用 `raw.split('|')[0]` 取状态码再比较 `'200'`，
  字段映射与 `Overview` 接口一致 —— **这一段逻辑本身没有发现问题**；
- **README 第一屏已经没有那句 bug 声明**（现在的首屏是一张数字表 + 一行口径链接）。

**但我们要诚实**：我们没有重新在设备上点一遍「连接 → 看状态变化」并录屏。
所以准确的说法是「**代码复核未发现问题，缺一次现场复验**」，不是「已确认修好」。

### 4. `DistributedDemo.ets` —— 已修

审查指出的三处，**现在都不成立**：

| 审查说 | 现在 |
| --- | --- |
| `new BridgeServer()` 构造参数不对 | 已按 `DSoftBusGateway.ets` 的签名调用 |
| `new SessionHub()` 构造参数不对 | 同上 |
| `main_pages.json` 只注册了 `pages/Index` | **已注册两个**：`["pages/Index", "pages/DistributedDemo"]` |

### 5. 网关硬编码 —— 已修

| 审查说 | 现在（2026-10-26 实测） |
| --- | --- |
| `BUNDLE_NAME = 'com.example.ohcobid'` | **`'com.ohcobid.lite.terminal'`**，与 `AppScope/app.json5` 的 `bundleName` 一致 |
| `'local-device-placeholder'` | **全文 0 处** |
| 5 处 `【待核对】` | **0 处**（那 6 处已逐一对照 SDK 声明文件核实，记录在文件头注释里） |

### 6. Bid 不反映任务语义 —— 不改，并解释为什么

审查说得对：`propose_bid()` 收了 `task_prompt` 却不用，`raw_bid` 只由
`capability + 确定性扰动` 决定。docstring 里也承认了这一点。

**为什么明知道还不改：**

1. **不调模型是 G3 成本优势的来源**（1 次调用 vs Debate 的 6 次）。让 Bid 读任务语义，
   要么加一次模型调用（成本优势没了），要么加一套本地特征提取（那是另一项工作）；
2. 审查建议的「基于任务类别（Category-aware）的轻量路由与校准」，
   需要给 `CalibrationProfile` 加 per-category 维度 ——
   而 `agents/calibration.py` **是冻结文件**（sha256 钉在 `tests/test_vdr_isolation.py`）；
3. **就算加了，也必须重跑 900 次主实验**才能说它对结果有什么影响。
   在截止前重跑一整套主实验，风险大于收益。

**当前口径**（写进 `项目文档.md` §7.4 与 `方法论`）：
Bid 是**程序化自评**，不反映任务语义，这是刻意的成本取舍。
`--llm-bid` 模式实测过（4 次调用 / 744.6 tokens，贵约 1.4 倍），并在文档里写了
「LLM 自评的 capability 普遍偏高、需要校准」。

### 7. 恒等式 —— 已全面标注

这一条是对的，而且是本轮修得最多的一条。**全仓 28 个文档提到这个指标，
现在全部带口径说明**（`tools/verify_headline_numbers.py` 第 12 组会在缺失时报红）。

审查的第二点是更深的批评：**真实运行时拿不到 `task.expected`。**
这一点我们接受，并写在 `方法论-从共识驱动到冲突驱动.md` 第 92 行：

> **必须存在可机检的期望值**：单元测试 / 类型检查 / 编译器 / 形式规约 / 参考答案。
> 实验中是我们直接给了参考答案，**真实系统不会自带**。

⇒ **代价是适用范围，不是钱。** 这句话是那一节的原话。

### 而且我们为这一点做了东西

审查第 7 条的第二半是「依赖 `task.expected` 的在线 checker 在真实开放场景下无法工作」——
这条比恒等式更致命（恒等式只影响一个指标的 credibility，这条影响机制能不能跑）。

**`src/ohcobid/validation/self_proving.py` 就是为此写的**：对每一类任务，
**只用任务自带的约束重新推导答案是否成立，全程不读 `task.expected`**。

| 类别 | 自证依据 |
| --- | --- |
| `math` | `metadata.operands` + `operator` → **重算一遍**（不是查表） |
| `constraint` | `metadata.equations` → 代入验算每条方程 |
| `resource` | `metadata.capacity` + `items` → **DP 重算最优值**（不用 `best_selection`，那等于另一种查表） |
| `extraction` | `metadata.source_text` → 检查每个值都出现在原文 |
| `planning` | `metadata.dependencies` → 检查顺序满足全部依赖 |
| `conflict` | `metadata.rules` → **只能查结构**，语义冲突判不了 |

**「真的没读 `expected`」是机器验的**：`tests/test_self_proving.py::test_source_never_reads_expected`
用 AST 扫源码，出现 `obj["expected"]` / `obj.get("expected")` / `obj.expected` 任一即失败
（第一版用行匹配，被文档里「不读 `task.expected`」这句话误判了，改成 AST 才对）。

**20 项测试全过**：6 类 × 30 题的正确答案无一条误杀；每类人工构造的错误答案全部被拒；
乱码不崩、` ```json ` 围栏能解析、未知类别返回 `unprovable` 而不是静默通过。

**但必须说清楚边界**：这套自证校验器**还没有替换主实验里的那个**。
所以主实验表里的「0 漏检」**仍然是恒等式**（旧 checker 读 `expected`）。
换过去要重跑 900 次才能说结论，那笔成本我们没付。
**「能做的已经做了，但没接到跑分的那条路上」—— 这就是它现在的状态。**

### 8. 三套 VDR —— 已核实，并补齐了测试

审查说 `cobid_objection.py` 缺少同等强度的状态不变量测试。**这一点说对了**，
它当时的覆盖率是 **0%**。

**现在**：`tests/test_cobid_objection_baseline.py` 9 项，覆盖率 **0% → 100%**。

三套实现的关系在第 26 轮已用 AST 核实过：`engine/vdc_lite.py` 是**独立的实验装置**
（那套状态名不同是因为它测的是另一件事），不是 `protocol/vdr.py` 的副本或替代。
`cobid_objection.py` 则**直接调用** `protocol/vdr.py`，不是第三套状态机 ——
它是组合封装。

**`ARCHIVED` 与 `RESOLVED` 混同的判定**：`is_resolved` 保留旧语义（既有实验依赖），
严格版 `is_genuinely_resolved` 另立。两条都在 `vdr.py` 里，注释写明了谁该用哪条。

### 9. 不及多数投票 —— 如实写入

异构（G1 0.75 vs G3 0.70）与 GSM8K（G1 0.80 vs G3 0.75）两组数据都在仓库里，
也都在文档里明写了。`docs/results/EXTERNAL-BENCHMARK-GSM8K.md` 第 62 行：

> 「G3 在外部基准上最准」—— **投票比它准**

审查建议的「异议触发修订时切换到次优异构 Agent 接管作答」是个好方向，
但它同样需要重跑实验才能主张效果 —— 与第 6 条同因，本轮不做。

### 10. 故障注入账本 —— 已修

第 18 轮已修：`_aggregate` 新增 `detected_not_resolved` 与
`detected_and_unresolved_rate_corrected`，闭合了 `resolved + not_resolved == detected`。
`ARCHIVED`（修正失败归档）现在**显式单列**，不再在汇总里蒸发。

`validator_pass_rate = 1.0000` 与 `ground_truth_correct_rate = 0.3333`
（`validator_gap = 0.6667`）**一直是并列展示的** —— 那是 A3 实验的核心结论，不是缺陷：
**更强的验证器买到的是诚实，不是正确。**

### 11. 两份 900 次 —— 已记录差异

`docs/results/MAIN-EXPERIMENT-TWO-RUNS.md` 就是为这件事写的。
`real_5seeds_main.json`（探索关，G3 0.9333）与 `real_5seeds_explore.json`
（探索开，G3 1.0000）是**两套不同配置**，不是同一实验的两次不一致结果。
对外引用一律取源 B（explore），出处钉在 `docs/evidence/NUMBER-PROVENANCE.md:47`。

**元数据缺失**：确实没有 `experiment_meta`。这是早期跑批的遗留，**补不了**
（当时没记）。文档里如实登记，不假装有。

### 12. 提交材料不一致 —— 已修

2026-10-26 把 `deliverables/` 下 9 份文档**全部通读**，修了 30 余处：
`项目文档.md`（603 行，8 处）、`提交材料检查报告.md`（10 处）、
`作品简介.md`（3 处）、`开发设计文档*.md/.docx`（8 处）、`视频脚本.md`（2 处）等。

并且加了机器检查：`deliverables` 里提到 `undetected` 就必须带口径说明，
`md` 与 `docx` 的关键数字必须一致。

### 13. 历史脚本与 HAP —— HAP 已入库，脚本保留有理由

**HAP 已入库**：`deliverables/OH-CoBid-Lite-terminal-unsigned.hap`（2877.9 KB，
sha256 `9fa23afbed2c…6f9ba5`），`deliverables/HAP-INSTALL.md` 给了三步安装。

**历史脚本保留的理由**写在 `engine/README.md` 里：
「打开时会看到很多 `_fire_rNNN.py`，它们是证据，不是垃圾」——
每个脚本都被流水线日志逐条登记，构成「这一轮由谁跑、跑了什么」的历史记录。
**删掉它们等于删掉证据链。**

### 14. README 勘误过多 —— 已精简

2026-10-26 把首屏两段长勘误压成一行 + 一个链接，旧错误的历史删掉（那属于
`docs/evidence/NUMBER-PROVENANCE.md`，不属于门面）。首屏 `` 从多处降到 **1 处**。

**但口径说明本身没有删** —— 只是从「在首屏讲完整推导」改成「一句话 + 详解链接」。

---

## 三、三条我们明确「不做」的，以及原因

| 不做 | 原因 |
| --- | --- |
| 改 Bid 让它读任务语义 | 冻结文件 + 要重跑 900 次 |
| 上真机 / OpenHarmony 6.0 | 没有设备 |
| 重跑带 `experiment_meta` 的主实验 | 需要真实 API 额度与数小时；且旧数据无法补元数据 |

**这三条不是「不想做」，是「在这个时间与资源下做了反而更差」。**
它们的边界都写在对应文档里，评委问到能直接指出来。

---

## 第三部分：鸿蒙适配相关意见的逐条应答

> 外部审查（GLM 5.3）对 `README` 的难题集结论段提出 5 条矛盾、3 个会被问倒的点、3 项缺失证据。
> 我逐条核实代码，**4 条成立、1 条不成立**。下面是核实结果与我做的改动。

## 一、逐条核实

### 1. 「首句仍拿恒等式当卖点，第三行才承认」

**成立。** README 第 229 行仍写「被拉开的是『错误有没有被发现』：三个种子都是 0.0000」，
第 230 行才说「这是恒等式」。**评委只读首句就会被误导。**

**已改**（见第三节）。

### 2. 「与是否异构无关」是没测出来的否定结论

**成立，而且这是最严重的一条。**

我们的实验**全程单一模型**（`build_real_agents(model=...)`，三个 Agent 同一个 `deepseek-chat`），
「异构」这个变量**从未被开关过**。所以「检测能力与是否异构无关」**不是实验结果，是没测**。

这跟「把不显著写成显著」是同一类毛病——**把没做过的事写成结论**。

**已改**：改为「我们没有异质性对照实验，因此对异构是否有增益不作主张」。

### 3. A3 的 truth 臂也是恒等式

**成立。** `truth` 臂 = 在原 validator 之上加「真值复校」，
所以 `truth` 的 `validator_pass_rate = 0.333` **就等于**真值正确率——同一种恒等式。

**这意味着 A3 只有一半有信息量**：
- `base` 臂：`validator_pass_rate 1.0` vs 真值 `0.333` ⇒ **gap 0.667 是真的**（弱校验器放行了 2/3 错误）
- `truth` 臂：**只是把校验器换成了评分器本身**，通过率自然等于真值正确率 ⇒ **没有新信息**

**已改**：只说 `base` 臂的 gap，`truth` 臂标注为「等价于评分器，不构成独立证据」。

### 4. 数字悬空：ill_posed 与难题集什么关系

**成立。** `ill_posed` 是 A3 的实验任务集（不是 30 题主集、也不是 hard-20），
`0.333` 与难题集 G0 的 `0.40` 是**两组不同数据**，我之前并排放却没交代。

**已改**：明确标注任务集来源与样本量。

### 5. 「README 其他段落若还写防同源同错，就是两套说法」

**成立。** README 有「异质认知：让它们『不同』，而不是让它们『都同意』」一节，
与「与异构无关」并存 ⇒ **两套说法**。

**已改**：该节加一句边界声明。

---

## 二、GLM 说错的一条：success rate 不是循环

GLM 问：「success 若也是 run_validator 口径，那 1.000 与 0.0000 同样循环——需要一句全局声明。」

**核实结果：不成立。** `success` 与 `undetected` 的区别在**传入的参数**：

```python
# 评分（correct / success）
judge()          -> run_validator(task.validator, answer_text, task.expected, task.metadata)
run_validator()  -> get_validator(name)(answer, expected, metadata)
numeric_exact()  -> target = _as_float(expected)      # 与 expected 比较
```

**`expected` 就是任务的正确答案（真值）**，它是 `datasets/*.json` 里人工定义的字段。
所以 `correct` 是**真值判定**，不循环。

而 `undetected_error_rate` 循环的原因**不在判定口径**，在**它的定义**：

```python
# metrics.py:156
error_detected = None if outcome.ok else objections > 0
```

它问的是「**评分器判错时，checker 有没有反对**」。checker 用同一个 `validator` + 同一份 `expected`
⇒ **评分器判错时 checker 必然反对** ⇒ `error_detected` 恒真。

**一句话**：`success` 是「答案对不对真值」，**不循环**；`undetected` 是「判分器和检查器是不是同一个」，**循环**。

**已写入 `docs/results/CORRECTION-UNDETECTED-RATE.md` 第八节**（这次新增）。

---

## 三、GLM 提的三项缺失证据，我们的回答

### 3.1 主任务集/难题集用的校验器是哪一档？对真值的 gap 是多少？

**难题集 hard-20**：20 道题，校验器按题目类型分配——`linear_system`（方程组，代回三个等式核）、
`numeric_exact`（数值精确）、`knapsack_selection`（背包，验最优值）、`json_object_match`（结构匹配）、
`set_match`、`topological_order`。

**这些校验器对真值的 gap = 0**（因为它们**直接与 `expected` 比较**，而 `expected` 就是真值）。

**这正是问题所在**：难题集用的校验器**就是评分器**，所以它的 gap 必然是 0，
**无法用来估计「检测能力」**。

**能给出非零 gap 的，只有人为削弱校验器的 A3 实验**（`ill_posed` 配 `base` 弱校验器，gap = 0.667）。

⇒ **诚实结论**：**主实验与难题集上「检测能力」的上限是未知的**，因为我们从未在那两组任务上跑过弱校验器。

### 3.2 有一句全局声明吗？

**原来没有，现在有。** 在 [`CLAIM-EVIDENCE-MATRIX.md`](../evidence/CLAIM-EVIDENCE-MATRIX.md) 的「**零、口径声明**」一节（共 6 条）：

> **`correct` / `success_rate` = 答案与 `expected`（真值）比较的结果，不循环。**
> **`undetected_error_rate` = 评分器判错时 checker 是否反对，因两者同函数而恒为 0，不构成检测能力证据。**

> **如实更正**：这段在写下的当时（2026-10-24）**其实并没有真的加入那个文件** ——
> `CLAIM-EVIDENCE-MATRIX.md` 里原本没有这一节，是 2026-10-25 才补上的。
> 「声称做了但没做」比「没做」更糟，所以这里留一条记录。
> 现在那一节已扩成 6 条，还包括：两个分母不同的「未检出」口径、「零错误 ≠ 零漏检」、
> `error_rate` 的可加分解、以及「对端不可达必须阻断（F5）」。

### 3.3 真值口径下 G3 vs G0 的端到端对比

GLM 猜「0.50 vs 0.40 级别」。核实结果：

| 方法 | 难题集 hard-20 成功率（真值口径） |
| --- | --- |
| `G0_single` | **0.4000** |
| `G1_independent` | **0.4000** |
| `G3_ohcobid_full` | **0.4000** |

**三者完全相同，没有 0.50 vs 0.40 的落差。** 所以「更正后叙事落差有多大」的答案是：
**在真值口径下，难题集上 G3 与单 Agent 的成功率持平，没有落差可讲。**

（主实验 30 题上是 0.9333 vs 1.0000，差 2 道题，已写在 `docs/results/ATTRIBUTION-SPLIT.md`。）

---

## 四、已做的改动清单

| 文件 | 改动 |
| --- | --- |
| `README.md` | 难题集段：首句不再拿 0.0000 当卖点；「与异构无关」改为「未测」 |
| `README.md` | 「异质认知」一节加边界声明 |
| `docs/results/CORRECTION-UNDETECTED-RATE.md` | 新增第八节：`success` 为何不循环、`undetected` 为何循环 |
| `docs/evidence/CLAIM-EVIDENCE-MATRIX.md` | 新增全局口径声明 |
| `docs/architecture/HETEROGENEITY.md` | 已有（承认单模型、无异构实验） |

## 五、这次审查暴露的方法论问题

GLM 抓到的核心是同一件事：**我们把「没测」写成了「无关」，把「定义」写成了「发现」。**

这两类错误的共同点是：**读起来像结论，实际上是同义反复**。
以后写任何数字前，先问一句：**「这个数是算出来的，还是定义出来的？」**

---

## 这些记录怎么用

- **想知道某个数字从哪来**：看 [`NUMBER-PROVENANCE.md`](../evidence/NUMBER-PROVENANCE.md) 与 [`CLAIM-EVIDENCE-MATRIX.md`](../evidence/CLAIM-EVIDENCE-MATRIX.md)；
- **想知道哪些问题还没解决**：看 [`OPEN-ITEMS.md`](../OPEN-ITEMS.md)（每一条都写了卡在哪）；
- **想自己复核**：跑 `python tools/verify_headline_numbers.py`，
  30 条检查全部从原始文件重算，不读本文里的任何数字。
