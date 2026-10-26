# 三份 AI 评审的合并回应（Qwen 3.8 / Gemini 4 / GPT-5.6）

> 三份评审共 **约 39 条**（Qwen 7 + Gemini 14 + GPT 15 + GLM 补充 7，去重后）。
> 本文按「这条说得对不对 / 我们做了什么 / 还差什么」逐条回应。
> **说得不对的，我附证据反驳；说得对的，我写明做了什么；做不了的，写明为什么。**

---

## 一、三份评审的准确度对比（先给结论）

| 评审 | 条数 | 事实错误 | 最有价值的一条 |
|---|---|---|---|
| **Qwen 3.8** | 7 | **2 条错**：「README 为空」「Python 74% / ArkTS 1%」| 「缺覆盖率报告」「缺官方模板设计文档」——**这两条是真的** |
| **Gemini 4** | 14 | **1 条不准确**：「HAP 未入库」（其实在 `deliverables/.../evidence/`）| **「`grep -v deliverables/` 让正式提交材料从没被扫过」**——这条抓到了我的系统性失职 |
| **GPT-5.6** | 15 | **1 条不准确**：「900 次逐任务数据只覆盖 seed 0」| **「DSoftBus 网关多处 API 待核对，跑通了应用不等于跑通了软总线」**——这条最锋利 |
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
|---|---|---|
| Python | 896.7 KB | **54.1%** |
| ArkTS（`.ets`+`.ts`）| 127.8 KB | **7.7%** |

⇒ **Python 确实主导（这条方向对）**，但 **74% → 54%**、**ArkTS 1% → 7.7%**。
⇒ 而且 `ohos-app/` 内部：**ArkTS 15 个文件 / 65.8 KB**，Python 仅 12.4 KB
—— **鸿蒙应用本身是纯 ArkTS 的**。

---

## 三、GPT-5.6 的一条不准确（附证据反驳）

### 「900 次主实验的逐任务数据只覆盖 seed 0」

**不准确。** `results/real_5seeds_main.json` 的 `metrics` 数组：

```
900 行 = 5 seeds × 30 题 × 6 方法   ✓
seeds: [0, 1, 2, 3, 4]              ✓
```

**只用这 900 行就能独立复算全部成功率**：

| 方法 | 复算 | 值 |
|---|---|---|
| `G0_single` | 140/150 | 0.9333 |
| `G1_independent` | 140/150 | 0.9333 |
| `G2_debate` | 148/150 | 0.9867 |
| `G3_ohcobid_full` | 140/150 | **0.9333** |

⇒ **能独立复算，这条批评不成立。**

### 但 GPT 的**下一层意思是对的**

缺的不是「成功率的数据」，是**「怎么得到这个答案」的完整 trace**：

| 文件 | 有没有 |
|---|---|
| `real_5seeds_main`（900 次主实验）| `metrics` 有 ✓ / **`e2e_tasks/` 无** ✗ |
| `h20-*`（难题集）| 有 ✓ |
| `gsm8k-s1`（外部基准）| 有 ✓ |

⇒ **主实验的逐任务 trace（prompt / `answer_text` / 逐条 trace）不在仓库里**，
⇒ 所以「**为什么这道题答对了**」无法逐条复核，「**答对了几道**」可以。

---

## 四、GPT 的六条「优先级最高」逐条回应

### 1. 目标系统版本未验证（实测 7.0.0.105 vs 目标 6.0.0.1）

**说得对。** 我们的模拟器是 `OpenHarmony-7.0.0.105` / API 26，**不是 6.0.0.1**。

**为什么没解决**：
- 模拟器镜像由 DevEco Studio 提供，本机可用的只有 7.0.0.105；
- 6.0.0.1 Release 的 QEMU 镜像需要自行编译 OHOS 源码，**本机没有工具链**（`aarch64-linux-gnu-gcc` / `zig` 都不在 PATH，已在 `OPEN-ITEMS` 记录）。

**做了什么**：在 `docs/ADAPTATION-EVIDENCE.md` 第 5 格明确标「目标版本未验证」，
并且在 `docs/EMULATOR-RUN-RECORD.md` 保留**系统自报原文**，不做「近似当作 6.0」的糊弄。

### 3. 鸿蒙端核心分布式能力仍未跑通

> **⚠️ 2026-10-25 更新：评审说的这一点已经不成立了。**
> 网关**已编译、已装进模拟器、已在设备上运行**；并且跑通了**两台真实模拟器之间的 Agent 协商**。
> 真正仍然做不到的是 **DSoftBus 跨设备会话**（双模拟器各自 NAT，组播发现不通，已实测并落盘）。
> 下面保留最初的回应，再补一节说明后来发生了什么。

**（评审当时的判断是正确的）** `DSoftBusGateway.ets` 头部当时写着「未编译、未上机、多处 `【待核对】`」。

**做了什么**（本轮修复两个真 bug）：

| 问题 | 修法 |
|---|---|
| `BUNDLE_NAME = 'com.example.ohcobid'`（与真实包名不符）| → `'com.ohcobid.lite.terminal'` |
| 设备 ID 硬编码 `'local-device-placeholder'` | → `manager.getLocalDeviceId()`，取不到时置空 + 留日志 |
| `DistributedDemo.ets` 调用 `new BridgeServer()` 缺 `Context` | → 补 `getContext(this) as Context` |
| 调用 `new SessionHub()` 缺回调 | → 补回执回调 |
| `pages/DistributedDemo` 未注册 | → 加入 `main_pages.json` |
| 无入口 | → `Index.ets` 加「端侧分布式」按钮 |

**当时还差什么**：**它仍然没有编译上机跑过** —— 本机没有 hvigor。
⇒ **「代码里的错修了」和「它跑起来了」是两件事，我不混同。**

#### 后来发生了什么（2026-10-25，同一天打通）

| 里程碑 | 证据 |
|---|---|
| 补上 `build-profile.json5` + `hvigorfile.ts`，框架**第一次进入构建图** | `BUILD SUCCESSFUL` |
| ArkTS **14 个类型错误清到 0**（含两个编造的类型名、4 处对象字面量、2 处解构） | `docs/OHOS-BUILD-HANDOVER.md` |
| **HAP 编出来，装进模拟器，`state #FOREGROUND`** | `docs/evidence/` 的 hilog 实录 |
| **网关真调到系统 API**：`StartDeviceDiscover` 执行、`devices=` 业务日志、桥监听 `127.0.0.1:9527` | `docs/C12-GATEWAY-RUN-RESULT.md` |
| **两台模拟器**（MatePad Pro 13 @5555 / Mate X7 @5557），App 都装都跑都授权 | `docs/C14-C15-DUAL-EMULATOR-RESULT.md` |
| **设备发起 A→B 连接**：A 主动 `connect` B 的桥，B 用本地 MT19937 算 Bid 回传 | `results/device-initiated-p2p.json`（`diff_count=0`）|
| **跨设备 VDR 闭环**：Bid → allocate → 输家提异议 → `lock_disputed` | `results/cross-device-vdr.json`（`diff_count=0`）|
| **断连/重连实测**：对端 `force-stop` → `unverifiable`；恢复后同一进程回到 `lock_disputed` | `results/disconnect-reconnect.json` |

#### 真正仍然做不到的（不改口）

| 项 | 为什么 |
|---|---|
| **DSoftBus 跨设备会话收发** | ❌ 双模拟器各自 NAT（都是 `10.0.2.15`），`nStackX` 组播发现不通，`devices=` 恒为空 |
| **hichain 信任绑定** | ❌ 需要能发现到的对端，前提不成立 |
| **跨两台物理主机** | ❌ 两台模拟器在同一台主机上 |
| **arm64 真机** | ❌ 只有 x86_64 模拟器 |

⇒ **真实跨设备走的是 TCP 桥（`hdc fport` + 设备发起连接），不是 DSoftBus。这条不能含糊。**

### 5. 「跨设备协商」≠「跨设备传输验证」

**说得对，而且我们早就分开了**。见 `docs/ADAPTATION-EVIDENCE.md` 的 **3a / 3b** 两格：

- **3a 跨节点传输（桥级）** ✅ 已完成：QEMU 双节点、双向 17 字节、`sessionId=1`
- **3b Agent 级跨节点** → **2026-10-25 从 L2 升到 L3**（`docs/ADAPTATION-EVIDENCE.md` 已同步）：
  **两台真实模拟器上各跑一个 App，设备 A 主动连设备 B**，B 用本地 `proposeBid`（MT19937）算 Bid 回传，
  跑通跨设备 VDR 闭环（`lock_disputed`），与 Python 独立验算 `diff_count = 0`。
  **⚠️ 但传输段是 `hdc fport` + TCP，不是 DSoftBus；且同一主机上的两个模拟器，不是跨机器。**

  （最早的说法：「`tools/two_node_agent_demo.py` 让两节点的 Bid 与 Objection 经桥接协议双向可达，
  但传输段是本地 TCP 网关、两个 QEMU 节点上仍没有 Agent」。那段描述的是 L2 阶段，已被上面取代。）

⇒ **我们从来没说过「多设备 Agent 完成真实协作」。**

### 6. 漏检率 0.60 → 0 存在指标循环验证

> **口径补充（2026-10-25）**：那个 `0.60` 的分母是**全部运行**。
> 按「错误中未检出」这个与字段名相符的定义，它是 **1.0000 → 0.0000**（100% → 0%）。
> 两个口径都在 `docs/ATTRIBUTION.md` 第一节并列；完整推导见
> `docs/UNDETECTED-ERROR-TWO-DENOMINATORS.md`。**下面关于「恒等式」的判断不受口径影响，仍然成立。**

**说得对。** `docs/CORRECTION-UNDETECTED-RATE.md` 全文就是在承认这一点。

**2026-10-26 补：它现在有实测数据了。**

之前这个模块只是「写好了、有 20 项单元测试」，**从来没对真实数据集跑过**。
这一轮跑了，而且做了反向测试：

| 项 | 结果 |
|---|---|
| 能自证的类别（correct 判过）| `constraint` 3 · `resource` 4 · `knapsack` 2 · `linear` 2 = **11 题** |
| 判不了的类别（照实返回 ok=False）| `set` 2 · `math` 4 · `extraction` 6 · `conflict` 4（structure_only）|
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
完整方法、逐类数据、复算脚本见 [`SELF-PROVING-EXPERIMENT.md`](SELF-PROVING-EXPERIMENT.md)。
新增 `tests/test_self_proving_coverage.py`（7 项）守着这些结论。

**本轮的新东西**：`src/ohcobid/validation/self_proving.py`
—— 对 5 类任务**只用题目自带约束重新推导**（math 重算 / constraint 代入 / resource DP 重算 /
extraction 查原文 / planning 查依赖），**全程不读 `task.expected`**。
20 项测试全过，其中一项用 **AST 扫源码**钉住「没读 expected」。

⇒ **但主实验 900 次仍跑旧 validator** —— 换要重跑，成本高。
⇒ 详见 [`SELF-PROVING-VALIDATOR.md`](SELF-PROVING-VALIDATOR.md)。

### 8. 现场演示有已知 UI 缺陷

**说得对。** 请求到了（`NETSTACK: size:475` vs 响应 469 字节），但界面仍显示「未连接」。

**做了什么**：
- 把这段从 README 首屏**移到文末**「边界与已知限制」专章（Gemini #14）；
- 在 `deliverables/HAP-INSTALL.md` 里**安装前就告诉评委**这个缺陷；
- `hilog` 原文、`uitest` 坐标、三张实拍全部入库。

**✅ 已修复并验证（2026-10-26）**。~~修它需要 hvigor 重编 ArkTS，本机没有~~ —— 本机有 hvigor 了。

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
见 docs/EMULATOR-CLICK-CHANNEL.md。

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
|---|---|---|
| 4 | 核心协商在主机侧，不在设备侧 | ✅ **已在 README 与 `INNOVATION-LAYER.md` 明说**：鸿蒙端是控制台 + 传输通道 |
| 7 | 跨节点容错语义不完整 | ✅ **四个子项都有对应实现/测试**（2026-10-26 复核）：①丢包/延迟/超时 → `tests/test_transport_faults.py`；②乱序与重复 → 同上（F5 重复、F6 乱序）；③**状态不一致检测**已进生产代码 `src/ohcobid/protocol/divergence.py`（分歧 ⇒ `unverifiable`，14 项测试）；④**异常恢复**分两层且都测了 —— **实验级**：`experiments/recover.py` + `tests/test_recover.py` 9 项（含「中断时最后一行是半截 JSON 要跳过」）；**协议级**：`tests/test_unreachable.py` 9 项（F5 无条件阻断、传输错误归 F5、LLM 错误不归 F5、低 domain_match 也阻断 —— 绕开严重度×可靠性×领域匹配的乘积）。**仍然没有的是共识协议**（检出 ≠ 解决），这一点登记在 `tests/test_divergence_detection.py::test_still_no_consensus_protocol` |
| 9 | HAP 是 unsigned/debug | ✅ **明说**：`HAP-INSTALL.md` 写「适用于模拟器，真机需签名，真机部署未做」|
| 10 | GSM8K 只 20 题单 seed | ✅ **明说**：`EXTERNAL-BENCHMARK-GSM8K.md` 第 4 节四条边界 |
| 12 | 主要基于 deepseek-chat | ⚠️ **异构实验已做过**（deepseek + glm + gpt），见 `HETEROGENEITY-RESULT.md`；**异构只有小规模对照，主实验仍是单模型** |
| 13 | 故障注入 6 例去向未交代 | ✅ **已澄清**：`FAULT-INJECTION-LEDGER.md` —— 那 2/类 是 `VALIDATED → ARCHIVED`（修正失败归档）在统计里蒸发，**根因与修法都写了** |
| 14 | 核心实现与实验实现不一致 | ✅ **已澄清**：`REVIEW-10-RESPONSE.md` 三套 VDR 对照表；README 两处已补指向 `cobid_objection.py` |
| 15 | 缺真实网络性能与规模测试 | ✅ **明说**：主实验 loopback；DSoftBus 只有桥级 4 条 / 808 字节 |

---

## 六、三份评审加起来，仍然没解决的有哪些

| 缺口 | 为什么没解决 |
|---|---|
| **OpenHarmony 6.0.0.1 未验证** | 本机只有 7.0.0.105 镜像；6.0.0.1 的 QEMU 需自行编译，工具链不在 PATH |
| **arm64 真机未验证** | 没有设备 |
| ~~**DSoftBus 网关未编译上机**~~ | ✅ **2026-10-25 已解决**：补了 `build-profile.json5` + `hvigorfile.ts`，框架进入构建图，`BUILD SUCCESSFUL`，装进模拟器并 `state #FOREGROUND`（见第三节的更新表）|
| ~~**UI 状态刷新 bug**~~ | ✅ **已修**：`DeviceRoster` 触发 → `BridgeServer` 转发 → Demo 刷新，设备上注册无崩溃（见 `docs/C13-REALTIME-REFRESH-BLOCKER.md`）。**但「真实上下线触发」仍无法验证**（双模拟器 NAT 发现不到对端）|
| ~~**主实验逐任务 trace 缺失**~~ | **部分已补（2026-10-26）**：`results/main-with-meta/e2e_tasks/` 有 90 个逐任务文件（30 题 × 3 方法，含 `answer_text`）；但 **900 次那批仍然只有 `metrics` 汇总**，没有逐任务文件 —— 重跑要重花钱 |
| **在线 checker 换 `self_proving`** | **已实测（2026-10-26）**：主实验那 90 条里可判的 **60 条 100% 一致、0 误杀 0 漏过**；消融 468 条 **98.3%**（6 误杀 2 漏过 ⇒ 两套判别不是同一判定）；全批次可判 744 条一致率 **95.7%**。**仍然只有一套判别的部分**：`extraction` / `conflict` / `gsm8k-s1`。**900 次那批没有逐任务文件，所以没法这样重评** |
| **真实网络性能（时延/丢包/并发/长稳）** | 主实验 loopback；DSoftBus 只有桥级验证 |
| **没有跨节点共识协议** | 不是疏漏，是设计边界：协商是一次性的（不重议、不加轮）。检出分歧（`divergence.py`）≠ 解决分歧；后者要 Paxos/Raft 级别的东西，那是另一个项目 |

**以上 7 条全部登记在 [`OPEN-ITEMS.md`](OPEN-ITEMS.md)。**
