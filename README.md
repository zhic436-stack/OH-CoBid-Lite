![OH-CoBid](docs/assets/banner.png)

# OH-CoBid

> **这是一个鸿蒙应用。** 原生 ArkTS + ArkUI，真编译、真安装、真在前台运行
> （`install bundle successfully` → `state #FOREGROUND`，hdc 输出原文见
> [`docs/EMULATOR-RUN-RECORD.md`](docs/EMULATOR-RUN-RECORD.md)）。


> **一句话**：模型只给结论与证据，判定交给程序侧规则校验器。
> 一次协商 **1 次模型调用**、**129 tokens**、**错误答案不进入执行**。

| 一个任务 | 我们 | 一轮 Debate |
|---|---|---|
| 模型调用 | **1 次** | 6 次 |
| 平均 tokens | **170.0**（源 B）<br>*129.1（源 A，复现轮）* | 1,413.4（源 B）|
| 错误答案进入执行 | **0 / 20**（难题集，3 seed 各 20 题）| **约 10 / 20**（同样 3 seed 共 60 次，错 31 次 ⇒ 每题 10.3）|
| **错误答案进入执行前被标记** | **10 / 10 = 100%**（900 次主实验） | G0 单 Agent **0 / 10 = 0%**<br>G2 Debate **0 / 2 = 0%** |

> 每个数字的出处：[`docs/NUMBER-PROVENANCE.md`](docs/NUMBER-PROVENANCE.md)。table 里的「约 10 / 20」是按 60 次里 Debate 错 31 次算的（每题 10.3），不是估的。

> **这一列的机制**：判定在**派发之前**由程序侧规则完成 —— 模型给的每个结论都带证据，
> 规则不成立就不放行。所以「错误答案进入执行」这一行是 **0 / 20**，而单 Agent 是约 10 / 20。
> 口径与两个分母的定义见 [`docs/UNDETECTED-ERROR-TWO-DENOMINATORS.md`](docs/UNDETECTED-ERROR-TWO-DENOMINATORS.md)。

| | |
|---|---|
| **应用代码** | [`ohos-app/`](ohos-app) —— 原生 ArkTS，无 WebView，`@ohos.net.http` 直连 |
| **运行环境** | OpenHarmony **7.0.0.105** / API 26 / x86_64 · 已装已跑（`#FOREGROUND`）|
| **构建与安装** | [`ohos-app/README-BUILD.md`](ohos-app/README-BUILD.md) · 已验证：`install bundle successfully` → `state #FOREGROUND` |
| **运行证据** | [`docs/EMULATOR-RUN-RECORD.md`](docs/EMULATOR-RUN-RECORD.md)（hdc 输出原文 + 截图 + 服务端日志）|
| **系统层对接** | **两条真实调用的分布式能力**：①**设备发现** —— `distributedDeviceManager.StartDeviceDiscover` 真调用，取本机 deviceId；②**跨设备传输** —— `net.socket` TCP 桥，**设备发起**的 A→B 连接，VDR 闭环跑通（见下方 3b 行）。另有 `abilityConnectionManager` 会话 API 已编译进包。证据：[`docs/ADAPTATION-EVIDENCE.md`](docs/ADAPTATION-EVIDENCE.md) |
| **鸿蒙含量** | [`docs/OHOS-SCOREBOARD.md`](docs/OHOS-SCOREBOARD.md) —— **9 个子系统家族 / 18 个 API**，分「声明·编译·运行」三档标注：**16 处 L3、2 处 L2、0 处未实现**；跨设备能力见该文「六点五」节 |
| **架构图** | [`docs/ARCHITECTURE-TWO-DIAGRAMS.md`](docs/ARCHITECTURE-TWO-DIAGRAMS.md) —— **两张**：今天真实运行的（协商在主机、设备是终端）+ 演进目标（Agent 住设备、DSoftBus 互通）|
| **现场取证** | [`docs/FORENSICS-PLAYBOOK.md`](docs/FORENSICS-PLAYBOOK.md) —— 三条命令 30 秒证明「App 真在设备上跑 + 请求真发了」（全是设备自己的 `hilog`/`aa dump`/`snapshot_display` 输出）|
| **一键安装** | [`deliverables/OH-CoBid-Lite-terminal-unsigned.hap`](deliverables/OH-CoBid-Lite-terminal-unsigned.hap)（236.3 KB，sha256 `fc5c5532…9126`）—— 直接 `hdc install`，步骤见 [`deliverables/HAP-INSTALL.md`](deliverables/HAP-INSTALL.md) |


**创新落在「协作协议 + 异议门控」层** —— 这一层是 40/30 分所在的那一层，
见 [`docs/INNOVATION-LAYER.md`](docs/INNOVATION-LAYER.md)（分层依据 + 覆盖范围 + 复跑方式）。

---

## 术语对照（Ctrl+F 用这个）

同一个概念在本仓库里有几种写法，**搜哪一个都能找到**，先在这里对齐：

| 你可能会搜 | 本仓库的写法 | 一句话定义 |
|---|---|---|
| **漏检** / 漏检率 | **未被发现的错误率**（代码里 `undetected_error_rate`）| 模型答错、而系统没有拦下的比例 |
| 漏检 / 未检出（分母版）| `undetected_error_ratio` | 同上，但**分母是错误数**而不是全部运行；这两个口径差在分母，两个数都已标出处 |
| 协商 / 谈判 | **协商** | 三个 Agent 各自出结论、互相提异议、走到 lock 或 lock_disputed |
| 软总线 | **DSoftBus** | OpenHarmony 的分布式通信能力；本项目在 ArkTS 侧直调其管理 API |
| 真机 | **真机** | 物理鸿蒙设备。本仓库的实测在**模拟器**（x86_64 / OpenHarmony 7.0.0.105）上完成 |

**搜「漏检」= 搜「未被发现错误率」= 搜「undetected」，指的是同一件事。**

## 对齐评分表的四行（一屏看完）

> 按一赛道评分表组织，四行 = 四个打分动作。每行：**我们主张什么 → 一个数字 → 证据**。

| 分项 | 我们的主张 | 一个数字 | 证据 |
|---|---|---|---|
| **功能完整性（40）** | 原生鸿蒙应用，真编译、真安装、真在前台跑；六个入口全部用**真实触摸**点过 | `install bundle successfully` → `#FOREGROUND`；点击后界面从「未连接」变「已连接 · 469 字节」 | [`E2E-CLICK-EVIDENCE`](docs/evidence/E2E-CLICK-EVIDENCE.md)（5 张真实截图）· [`EMULATOR-RUN-RECORD`](docs/EMULATOR-RUN-RECORD.md) |
| **技术创新性（30）** | 模型只给结论与证据，**判定交给程序侧规则**；因此一次协商只要一次模型调用，而错误答案不进入执行 | **1 次调用 / 170.0 tokens**，对 Debate **6 次 / 1,413.4** | [`NUMBER-PROVENANCE`](docs/NUMBER-PROVENANCE.md) · [`ATTRIBUTION-SPLIT`](docs/ATTRIBUTION-SPLIT.md) |
| **技术实现难度（20）** | 跨设备协议 + ArkTS 适配层 + VDR 状态机，全部在鸿蒙侧有可运行实现 | **9 个子系统家族 / 18 个 API**，其中 **16 处运行级（L3）**、2 处仅编译 | [`OHOS-SCOREBOARD`](docs/OHOS-SCOREBOARD.md)（逐项标声明/编译/运行）|
| **工程规范性（10）** | 数字不手写、全部从原始文件重算；每条主张可追到出处 | **30 条机器检查 + 616 项测试 + 79% 覆盖**，全绿 | [`verify_headline_numbers.py`](tools/verify_headline_numbers.py) · [`TEST-COVERAGE`](docs/TEST-COVERAGE.md) |

**本项目的 40 分项有实证**：应用真装了、六个按钮真点了、请求真发了、界面真更新了。
**30 分项有对比**：一次调用 vs 六次，数字都可从 `results/` 重算。



---

## 评审路线图（按这个顺序看，六步）

> 本文很长，因为它同时要服务三种读者。**评委只需按下面六步走，每步都直接给锚点链接。**
>

| 步 | 看什么 | 在哪 |
|---|---|---|
| **1** | **项目解决什么问题、创新在哪** | 本文 [`它解决什么痛`](#它解决什么痛) + [`创新点`](#创新点八项逐条挂证据)|
| **2** | **30 秒架构图** | [`docs/DIAGRAMS.md`](docs/DIAGRAMS.md) 图一 |
| **3** | **最关键的实验结果** | 本文 [`战绩`](#战绩每个数都能可核验) + [`docs/ATTRIBUTION-SPLIT.md`](docs/ATTRIBUTION-SPLIT.md) |
| **4** | **实际运行环境与适配边界** | [`docs/ADAPTATION-EVIDENCE.md`](docs/ADAPTATION-EVIDENCE.md) + 本文 [`边界与口径`](#边界与口径)|
| **5** | **一键复现** | [`REPRODUCE.md`](REPRODUCE.md)（三条命令，不需要 API 额度）|
| **6** | **测试证据、已知限制、未做清单** | [`docs/CLAIM-EVIDENCE-MATRIX.md`](docs/CLAIM-EVIDENCE-MATRIX.md) + [`docs/REPRO-GAPS.md`](docs/REPRO-GAPS.md) |

**外部评审怎么回的**：[`docs/外部评审意见汇总.md`](docs/外部评审意见汇总.md) ——
三份独立评审的逐条应答（核实 → 处理 → 证据），合在一处。
有些意见经核实不成立（附证据反驳），有些成立（已修），有些在范围外（写清原因）——**三种都记着**。

**其余章节是给开发者与维护者的**（安装、配置、项目结构、文档索引），评委可以跳过。

## 只想看主线的人，从这里开始（**八成以上是证据归档**）

> 口径：`git ls-files` 里 `engine/`、`results/`、`docs/evidence/`、`adapters/ohos/evidence/` 这四个前缀下的文件都是证据归档，**不需要通读**。
> 比例随提交增长会变（2026-10-26 实测 **4,133 / 4,976 ≈ 83%**），所以这里只写「八成以上」而不写死——**精确值用 `python tools/verify_headline_numbers.py` 现算**。
> 早先这里写的是「47%」，但按任何口径都算不出 47%。**真实比例比 47% 更能支持这句话的原意** —— 文件多是因为证据全，不是正文臃肿。

| 想做的事 | 直接去哪 | 规模 |
|---|---|---|
| 看机制怎么设计的 | **本文往下读**（首屏 3 段 + 创新点案例） | — |
| 看一个真实案例 | [`docs/WHY-THIS-WORKS.md`](docs/WHY-THIS-WORKS.md) | 1 篇 |
| 复现核心结论 | [`REPRODUCE.md`](REPRODUCE.md)（三条命令，不需要 API 额度） | 1 篇 |
| 核验某个数字 | [`docs/CLAIM-EVIDENCE-MATRIX.md`](docs/CLAIM-EVIDENCE-MATRIX.md) | 十条主张 |
| 看协议与机制代码 | [`src/ohcobid/`](src/ohcobid)（60 个文件，0.3 MB） | 协议的**全部**代码 |
| 看鸿蒙端 | [`ohos-app/`](ohos-app)（52 个文件）+ [`docs/ADAPTATION-EVIDENCE.md`](docs/ADAPTATION-EVIDENCE.md) | — |
| 看实验原始数据 | [`results/`](results)（1329 个文件，含每任务原始记录） | — |

> **`engine/`（1826 个文件）不是主线**：它是协商内核的完整实现与历史证据归档，与本作品的核心实验是两套东西。
> 它被保留是因为其中 153 个逐轮驱动脚本被流水线日志**逐条登记**，移动会断证据链。
> 来源与读法见 [`docs/REPO-LAYOUT.md`](docs/REPO-LAYOUT.md)。

**一次模型调用，加程序侧规则校验。**

模型只负责给出结论与它引用的证据，质量门交给程序侧的规则校验器。同一份 900 次主实验数据里，
我们的平均调用次数是 1.00（一轮 Debate 是 6 次），平均 tokens 是 170.0（Debate 是 1413.4）。

多 Agent 在这里的作用不是「互相辩论直到达成共识」，而是**角色分离**：提案者给出结论与它引用的证据，规则校验器对着证据逐条核对。

**有一处必须说清**：主实验的 `G3` **只调用一次模型**，所以「多个 Agent 各自独立给出主张」在这个配置下**没有实例化** —— 那是 `G1`（3 次调用、同厂商）和异构实验（3 次、不同厂商）在做的事。**`G3` 的「多 Agent」体现在角色分离**（提案 / 校验 / 状态机各司其职），**不是多次模型调用**。
所以有个反直觉的结论要先讲在前面：**成功率上我们和单 Agent 相同**（**本任务集**在单模型下已到天花板）。
> 「天花板」只说这 30 题 —— 把题变难之后单 Agent 掉到 **0.40**，但那不是我们赢的地方，见下文「[难度提上来之后](#难度提上来之后回答题太简单)」。

真正的差别是**流程保证**，不是检测能力：**有错必被拦成 `lock_disputed`，不会静默放行**。
这句话必须和下面这句一起读 —— **「未被发现的错误率」这个指标在本项目里是恒等式**
（checker 与评分器调用同一个 `run_validator`、同一份 `task.expected`），
**它不能用来证明机制价值**，详见 [`docs/CORRECTION-UNDETECTED-RATE.md`](docs/CORRECTION-UNDETECTED-RATE.md)。

> 口径写在明面上：G3 = 单次模型调用 + 程序侧规则校验收敛器（`mean_llm_calls = 1`）；
> cross-check 与 VDR 由规则校验器执行，不额外花模型调用。
> **它保证的是「错误不会静默通过」，不是「错误一定被发现」** ——
> 检测能力取决于校验器强度（A3 实验：弱校验器 gap = 0.667）。

## 性能与稳定性（20 分项）

一次协商的平均耗时：单 Agent 5,244 ms，三个 Agent 各自跑 15,534 ms，**全机制 5,083 ms** ——
比多 Agent 方案快约 3 倍，**与单 Agent 相当**（5,083 vs 5,244 ms，差 161 ms，在噪声内，不作方向性主张）。通信开销 1,475 字节/任务、广播零丢弃、接收超时 2 秒。
故障注入实验（预注册判据）：3 类 × 5 次 × 每次 2 条异议 = **30 条异议全部检出**。
**必须并报两个口径**（预登记 `reading_rule` 要求）：**`validator_pass_rate = 1.0000`**，但 **`ground_truth_correct_rate = 0.3333`** —— **`validator_gap = 0.667`**，即校验器放行了 2/3 的错误修订。另有 **2/10 条异议因「修正失败归档」（`VALIDATED → ARCHIVED`）在统计里既不算解决也不算未解决** —— 这是**账本缺口，已登记**：[`docs/FAULT-INJECTION-LEDGER.md`](docs/FAULT-INJECTION-LEDGER.md)。
> 预注册边界：「本实验只支持一句结论：**有效反对可以阻止未经解决的问题进入 Lock**。不得表述为「VDR 保证正确性」。」
详见 [性能与稳定性说明](docs/PERFORMANCE-STABILITY.md)，含尚未覆盖的四项。

## 参赛定位

> **「创新落在哪一层」的完整回答见 [`docs/INNOVATION-LAYER.md`](docs/INNOVATION-LAYER.md)** ——
> 先列不在哪一层（内核/驱动/软总线/框架/模型），再列在哪一层（协作协议 + 异议门控）。

本作品参赛 **2026 开源鸿蒙大学生创新大赛 · 赛道一（系统与技术创新赛道）**。

赛道一考的是「系统与技术创新」，所以我们把创新点压在**协商协议本身**：一次模型调用加程序侧规则校验，
用可验证的异议把「错误能不能被发现」压到零。鸿蒙在其中的角色是**承载层**，具体做了三件事：
原生 ArkTS 应用在 OpenHarmony 7.0.0.105 上真编装机运行、端侧访问留证、协议与传输解耦后的软总线网关（`DSoftBusGateway.ets`；框架目录 7 个文件）。

鸿蒙侧的量化证据（每条都能一条命令复跑）：

| 检查 | 命令 | 结果 |
|---|---|---|
| 工程完整性 | python ohos-app/verify-structure.py | **105 项**，0 失败 |
| App 与主机接口契约 | python ohos-app/contract-test.py | 15 项，0 失败 |
| App 逻辑层真执行 | node ohos-app/logic-test.mjs | 10 项，0 失败 |
| 端侧真跑 | hdc install / aa start / snapshot_display | 装机成功、前台运行，截图见 docs/assets/emulator-ohcobid.jpg |

#### 为什么算「框架层」而不是应用层

赛道一考的是内核、驱动、框架等底层技术。**本项目落在框架层**——
这一层是唯一能让第三方应用**直接复用**的：
协议与传输已经打包成 HarmonyOS 共享包 `@ohcobid/framework`（对外五个出口），
本仓库的 `entry` 模块**真实依赖它**，别的鸿蒙应用写一行 `file:` 依赖就能接进来。


我们做的是**框架层**的一块：把「多 Agent 怎么写结论、怎么互相核对、什么时候允许放行」抽成一层与业务无关的协议。

三条可核验的框架性证据：

1. **协议与传输解耦**：同一套报文既走 loopback，也走 DSoftBus。换传输只换适配层，协议代码一行不改
   （两套实现都在仓库：`src/ohcobid/transport/` 与 `adapters/ohos/DSoftBusGateway.ets`）。
2. **协商与校验逻辑零网络依赖**：`protocol/`、`evaluation/`、`tasks/`、`experiments/`、`agents/`、`baselines/`
   六个子包一行网络代码都没有（实测 0 处 import），可离线跑完全部判定与审计。
   网络只出现在两处，且都是可替换的边界：模型客户端（`llm/openai_compatible.py`，HTTP）与软总线传输（`transport/dsoftbus.py`，socket）。
3. **可被别的应用复用**：鸿蒙端只通过 HTTP 只读接口消费结果（只读端点声明在 `ohos-app/entry/src/main/ets/common/contract.ets`），
   换一个前端或换一类任务，协议层不用动。

换句话说，我们贡献的是**一层可以被别的鸿蒙应用直接拿去用的协作框架**，不是一个应用本身。

这条界线我们主动划清：**机制创新是本作品的主张对象，鸿蒙是它的运行与交互环境**，两者不互相冒充。

这一层的完整说明（含分层依据、覆盖范围、复跑方式）见 [框架层说明](docs/FRAMEWORK-LAYER.md)。

## 先看这两个（30 秒就有概念）

- **演示短片（45 秒）**：[`docs/assets/ohcobid-demo.mp4`](docs/assets/ohcobid-demo.mp4)，Manim 矢量动画，六幕依次是痛点、异议撞门、16 项硬点、真实数据与产业定位；脚本 [`tools/make_film_manim.py`](tools/make_film_manim.py)（Manim 矢量动画，可重渲）；旧版 PIL 生成器保留在 [`tools/make_demo_video.py`](tools/make_demo_video.py)
- **展示 PPT（17 页，正式版）**：
  [`docs/assets/OH-CoBid-展示-图片版.pptx`](docs/assets/OH-CoBid-展示-图片版.pptx) —— 每页整张渲染图，现场演示用
  [`docs/assets/OH-CoBid-展示-文字版.pptx`](docs/assets/OH-CoBid-展示-文字版.pptx) —— 同内容，文字可检索、可二次编辑
  说明与「已知待修项」见 [`docs/assets/README.md`](docs/assets/README.md)
- 早期自动生成的简版 deck（14 页，`tools/make_deck.py` 的输出）保留在 [`docs/assets/OH-CoBid-deck.pptx`](docs/assets/OH-CoBid-deck.pptx)，**仅作脚本示例，不是对外展示版**

## 先说一个场景（30 秒）

早上出门前，手机、平板、车机、客厅屏、门锁要一起决定三件事：走哪条路、车里放谁的歌单、空调要不要提前开。
**它们都能连上。麻烦的是意见不一致的时候，谁说了算。**

导航说高架最快，中控屏说高架在施工。谁对？
我们的做法：**每台设备的 AI 都能反对，但反对必须带证据**，没有证据的反对不生效，有证据的反对不被解决，任何一台设备都不能单方面锁定执行。

完整版（含 30 秒可背版本）见 [`docs/SCENARIO-30S.md`](docs/SCENARIO-30S.md)。

## 先把边界说清楚

为避免口径混淆，这里先说明我们主张什么、不主张什么：

**我们主张的**：VDR 异议闭环机制本身；以及「每条断言都挂证据」的纪律（断言-证据矩阵、`unknown` 不填 0、失败自曝）。

**我们明确不主张的**：
- **L4 跨设备决策是 mock**，900 次主实验全部跑在 loopback 上；跨设备能力由**已冻结的桥**（`bridge-channel-v1.0-verified` / `cb285c3`，4 条 / 808 字节 / 零丢包）单独主张，两者不混说。
- **鸿蒙端不是协商主体**，协商与决策在主机侧 Python 跑；鸿蒙端是**交互控制台与分布式传输通道**。原因是 OpenHarmony 的分布式能力只经 ArkTS 暴露、没有 Python 绑定，所以**协议-传输解耦是我们刻意的架构决策**，不是没做完。
- **未在 OpenHarmony 真机部署**；鸿蒙侧证据是 **OpenHarmony 7.0.0.105 模拟器（API 26）上真编、真装、真运行**的原生 ArkTS 应用，截图见 [`docs/assets/emulator-ohcobid.jpg`](docs/assets/emulator-ohcobid.jpg)。

完整口径表见文末[「边界与口径」](#边界与口径)。

## 它解决什么痛

多 Agent 讨论最常见的失败不是聊得不够多，是**聊成了一个人**。让几个 Agent 共享完整推理，
它们就会给出高度一致的答案，交叉检查失效，错的答案照样被锁定。
我们遇到的真实场景：三个 Agent 讨论完毕，系统准备锁定结论，答案仍然是错的；
有时候错误已经被检出，最后还是没被修正。

这里的做法是把「一致」和「正确」拆开：不要求达成共识，只要求**每一条有效反对都被解决**。
只要还有未解决的 `VALIDATED` 异议，结论就只能是 `lock_disputed`，锁不上。

## 安装

零运行时依赖，Python 3.10 以上即可。

```bash

# 1) 只跑测试/演示（推荐，最轻）

git clone <本仓库地址> && cd OH-CoBid
python -m pytest -q                # 全量：363 项，约 2 到 3 分钟（本机实测 153 秒；含真实桥接等待，正常）
python -m pytest -q --ignore=tests/test_bridge_channel_evidence.py --ignore=tests/test_robustness.py --ignore=tests/test_l4_gateway_relay.py   # 快集：跳过需要真实等待的 3 个文件，本机实测 53 秒

# 2) 当作包安装（开发模式）

pip install -e .

# 3) 连测试工具一起装

pip install -e ".[dev]"
```

Windows PowerShell 下若直接跑脚本，先设一次路径：

```powershell
$env:PYTHONPATH = "src"
```

## 快速开始

```bash

# 一次协商怎么跑完（零凭据、秒级）

python tools/demo_g3.py

# 看一条异议的生命周期（离线、不调模型）

python tools/demo_vdr.py

# 三模式离线演示：不联网、不调模型

cd deliverables/converged-submission-rc2
python demo/run_demo.py --mode A     # B / C 同理
```

只读控制台（数据来自仓库内已有 JSON，不重跑实验）：

```bash
python tools/dashboard_server.py        # v1
python tools/dashboard_v2_server.py     # v2（展示层升级版）
```

## 战绩（每个数都能可核验）

| 数字 | 是什么 | 证据 |
|---|---|---|
| **24 / 24** | 只读闭包审计 R1 到 R11 全过。真实模型上走完一次完整自主生命周期：全部必需任务 DONE，进入终态 `PROJECT SUCCESS`，且只提交一次 | [`engine/EVIDENCE-RUNS/r191/closure-24of24.log`](engine/EVIDENCE-RUNS/r191/closure-24of24.log) |
| **900** | 30 个任务、5 个种子、6 种方法，`deepseek-chat`，`temperature = 0`；按任务聚合，配对 bootstrap + Bonferroni 校正 | [`RC2-EXPERIMENT-CLAIMS.md`](deliverables/converged-submission-rc2/docs/RC2-EXPERIMENT-CLAIMS.md) |
| **1 对 6** | 同样的成功率，G3 一个任务调一次模型，一轮 Debate 调六次 | 同上主结果表 |
| **170.0 对 1413.4** | 平均 tokens，G3 约为 G2 Debate 的 **1/8** | 同上主结果表 |
| **0.9333 提升到 1.0000** | 冷启动死锁修复前后：修复前 30 个任务、2 个种子共 60 次任务全被同一个 Agent 抢走，修完参与分布正常 | 同上 |
| **鸿蒙端已实际运行** | **原生 ArkTS 应用**（ArkUI + `@ohos.net.http`，无 WebView）**依次真编、装机、前台运行**在 **OpenHarmony 7.0.0.105(26.0.0) 鸿蒙镜像**（`hdc list targets` = `127.0.0.1:5555`；`aa dump` = `state #FOREGROUND`）。功能：连接主机只读控制台、看 Transport / Agent 拓扑 / Consensus·Lock、一键拉**服务端访问留证**、**离线演示**（随包真实快照 + 六行真实对比条）、**发起一次协商**（需主机 `--allow-run`，二次确认，主机侧留审计）。工程自检：结构 **87** · 契约 **15** · 逻辑 **10** 全绿；`canonical pytest -q` **709 passed** | [`DEVICE-RUN-EVIDENCE.md`](deliverables/converged-submission-rc2/DEVICE-RUN-EVIDENCE.md) · [`evidence/harmonyos-offline-demo.png`](deliverables/converged-submission-rc2/evidence/harmonyos-offline-demo.png) · [`evidence/`](deliverables/converged-submission-rc2/evidence) |
| **跨节点传输层已验证** | 冻结的桥 `bridge-channel-v1.0-verified` / `cb285c3` + DSoftBus 正式 run：`G3_ohcobid_full` **实发 4 条 / 808 字节，`broadcast_drops = 0`**，`criteria_passed = true`；L3 双端另有 hichain 信任 + CoAP 发现 + 双向 17 字节定向载荷 | [`results/l4-dsoftbus-formal-20261006.json`](results/l4-dsoftbus-formal-20261006.json) · [`adapters/ohos/evidence/qemu-runs/`](adapters/ohos/evidence/qemu-runs) |

主结果表（仓库内文档原文，不是转述）：

| 方法 | 任务成功率 | 未被发现的错误率 | LLM 调用 | 平均 tokens |
|---|---|---|---|---|
| G0 单 Agent | 0.933 | 0.067 | 1 | 129.1 |
| G1 独立多 Agent | 0.927 | 0.073 | 3 | 522.5 |
| G2 Debate（1 轮） | 1.000 | 0.000 | 6 | 1413.4 |
| **G3 OH-CoBid** | **1.000** | **0.000** | **1** | **170.0** |

> 主结果表（900 次运行、5 seed）出自 [`deliverables/作品简介.md`](deliverables/作品简介.md)。另有一套 180 次运行的管线复现数据，两者用途不同，出处见 [`docs/NUMBER-PROVENANCE.md`](docs/NUMBER-PROVENANCE.md)。

### 难度提上来之后（回答「题太简单」）

主结果表的题集确实偏简单（`22+89` 级别），成功率到顶说明不了机制价值。所以我们另做了一套
**20 道多步推理题**（`datasets/tasks_hard_v2.json`，含单位陷阱、顺序陷阱与组合最优），
真实模型、**3 个种子、共 300 次运行**：

| 方法 | 成功率 | **未被发现的错误率**（s1 / s2 / s3） | 平均 tokens | 平均调用 | 单任务耗时 |
|---|---|---|---|---|---|
| `G0_single` | 0.40 | **0.65 / 0.55 / 0.60** | 157.7 | 1.00 | 5,244 ms |
| `G1_independent` | 0.40 | **0.60 / 0.60 / 0.60** | 567.6 | 3.00 | 15,534 ms |
| **`G2_debate`（一轮辩论）** | **0.4833** | 0.5167 | **1,901.3** | **6.00** | **31,603 ms** |
| **`G3_ohcobid_full`** | **0.40** | **0.0000 / 0.0000 / 0.0000** | **157.8** | **1.00** | **5,083 ms** |
| `G3_ohcobid_no_cross_check` | 0.40 | **0.60 / 0.55 / 0.65** | 157.8 | 1.00 | 5,018 ms |

三条读法：

1. **成功率不是卖点**：全机制 0.40，与独立多 Agent 相同，与单 Agent 只差 0.05。
2. **「错误有没有被发现」这个数不能用来说明机制价值**：全机制三个种子都是 **0.0000**，但这是**恒等式**——
   checker 与评分器调用同一个 `run_validator`、同一份 `task.expected`，所以「评分器判错」必然「checker 反对」。
   单 Agent 的 0.60 同理：没有 checker 时「漏检」就等于「出错率」，**是定义不是发现**。
   ⚠️ **重要更正**：这里的 0.0000 是**恒等式**——交叉检查的 checker 与评分器调用的是**同一个** `run_validator`，所以「评分器判错」必然「checker 反对」。它说明的是**流程保证**（有错即 `lock_disputed`），**不是检测能力**。检测能力取决于校验器强度（A3 实验：弱校验器 gap=0.667），但我们**没有异质性对照实验**，所以对「异构是否有增益」不作主张。
3. **归因要拆开说**：**成功率**的提升（0.9333 → 1.0000，**差 0.0667 不显著、CI 含 0、剔除 resource 类 2 题后精确为 0**）
   来自历史校准与探索配额，关掉校准就回到基线。
   ⚠️ **上面这两个数是同一个差值**：本节当「归因」讲的是它从哪来，
   [`docs/PER-TASK-MATRIX-AND-ABLATION.md`](docs/PER-TASK-MATRIX-AND-ABLATION.md) 当「不显著」讲的是它有多硬。
   **不是两笔战果**，是一笔钱两种记法。

成本上，全机制 tokens 与单 Agent 持平（157.8 对 157.7），而独立多 Agent 要多花 **3.6 倍** tokens、
**3.05 倍**时间。


### 真正的检测能力：A3 验证器强度实验

「0 漏检」是同函数恒等式，那**检测能力该用什么量**？用「在环校验器 vs 离线真值」的差距：

| 单元（`results/validator_strength_v1/`） | 在环校验器通过率 | 真值正确率 | **gap** |
|---|---|---|---|
| `ill_posed` / **base**（在环用弱校验器） | **1.0** | **0.333** | **0.667 —— 2/3 的错误直接进 Lock** |
| `ill_posed` / **truth**（在环加真值复校） | **0.333** | — | ⚠️ **等价于评分器本身，不构成独立证据** |

**检测能力由校验器强度决定**（`base` 臂 gap=0.667 是真的）。
⚠️ 但我们**没有跑异构对照**，也没有跑「辩论开关」对照，所以对这两者**不作主张**——「无关」是没测出来的，不是测出来的。

**G2 是这张表里成功率最高的（0.4833），但贵 12 倍**（1,901 vs 158 tokens、6 vs 1 次调用、31.6s vs 5.1s）。
**G3 的成功率与单 Agent 持平（0.40）**，它的定位是「最便宜 + 错不上路」，在准确率与成本两个维度都不是最优。完整五组对比见 [`docs/HARD20-FIVE-ARM.md`](docs/HARD20-FIVE-ARM.md)。

完整数据见 [`results/hard-20-ANALYSIS-3SEED.md`](results/hard-20-ANALYSIS-3SEED.md)。

## 机制归因（四组消融，真实模型，2026-10-07 实测）

> 下表为 **seed 0** 的单 seed 结果；三个种子的一致复现见文末「样本」一行与
> [`results/ablation-3seed-ANALYSIS.md`](results/ablation-3seed-ANALYSIS.md)。

| 臂 | 任务成功率 | **未被发现的错误率** | 平均调用 | 平均 tokens |
|---|---|---|---|---|
| *（下表：`results/real_5seeds_explore.json`，exploration = 开；不开探索的同一批见文末说明）* | | | | |
| `G0_single`（单 Agent） | 0.8667 | **0.1333** | 1 | 109.0 |
| `G1_independent`（独立多 Agent） | 0.8667 | 0.1333 | 3 | 531.7 |
| **`G3_full`（全机制）** | 0.8667 | **0.0000** | 1 | **117.2** |
| `G3_no_calibration`（关历史校准） | 0.8667 | 0.0000 | 1 | 117.3 |
| **`G3_no_cross_check`（关交叉检查）** | 0.8667 | **0.1333** | 1 | 109.1 |

**结论（3 seed 复现）：交叉检查的作用是「让错的被拦下」，不是「让漏检率下降」。** 关掉它，错误不再被拦成 `lock_disputed`、会直接进入执行；开着时被拦成 `lock_disputed`。⚠️ **「未被发现的错误率」在本项目里是恒等式**（checker 与评分器同函数），`0.1333 → 0.0000` **不能归因给交叉检查的检测能力**。
`exploration`（探索）与历史校准在本子集上**无差异**。代价 **+8.2 tokens（约 +7.5%）**、调用仍为 **1 次**
（对比 `G1`：1 次对 3 次、117.2 对 531.7 tokens，约 1/4.5）。

> ⚠️ **同一批 900 次有两个版本**：上表来自 `real_5seeds_explore`（exploration 开，G3 = 1.0000）；
> 不开探索的 `real_5seeds_main` 里 **G3 = 0.9333，与单 Agent 完全相同**，且 `no_cross_check` 也是 1.0000。
> 两者差别全部来自 exploration 开关 —— 见 [`docs/MAIN-EXPERIMENT-TWO-RUNS.md`](docs/MAIN-EXPERIMENT-TWO-RUNS.md)。

样本：15 题，**3 个 seed（0、1、2）**，参数 `--no-debate`、真实模型，结论在 3 个 seed 上一致复现；
成功率都是 0.8667（题集到顶了），所以要看的是漏掉的错误，不是成功率。
产物：`results/ablation-2x2-seed{0,1,2}-{expon,expoff}/`（6 个目录，各 75 个 per-task，共 450 个）· **3-seed 复现报告** [`results/ablation-3seed-ANALYSIS.md`](results/ablation-3seed-ANALYSIS.md) · 单 seed 详解 `results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md`。

## 架构：模块与功能全图

![模块与功能全图](docs/assets/architecture.png)

**14 个模块、56 条功能点**。左边七个是协商内核（团队组建与调度 / 异构认知约束 / 异议生命周期 VDR /
计划权限与流程 / 上下文与记忆纪律 / 调用契约与网关 / 可观测与台账）；
右边七个是 OpenHarmony 与交付（传输与桥接协议 / 兼容栈 / 实验与统计复现 / 离线替身与质量门 /
审计与取证 / 金丝雀与就绪预检 / 项目流水线与交付物）。
每条功能点都能在 `engine/` 或本仓对应文件里找到出处，底部是六个可查的数字。

#### 同样内容的文字版（图片不渲染时看这里）

| 模块 | 功能点 | 模块 | 功能点 |
|---|---|---|---|
| **1 · 团队组建与调度** | 动态组队：一次任务只临时组一个小项目组；三级调度：任务、小组、具体 Agent；四维人才库：能力、家族、成本、健康；实际运行过一次最小 completion 才进 AVAILABLE | **8 · 传输与桥接协议** | 4 字节大端长度 + UTF-8 JSON 显式分帧；loopback 与 DSoftBus 可插拔，协议一行不改；ArkTS 网关 `DSoftBusGateway.ets` 只接协议；8 项离线测试：分帧 / 路由 / ACK / 广播 / 降级 |
| **2 · 异构认知约束** | Critic 与 Planner 必须不同模型家族；Critic 之间两两不同（防止单一来源的错误被当成共识）；同轮互不可见：没有「跟着说」这条路；`team_builder.py` 里是硬约束，不是提示词 | **9 · OpenHarmony 兼容栈** | QEMU 双节点 + openEuler Embedded 22.03-LTS-SP4；hichain 信任建立 + CoAP 发现（`fixbind` shim）；L3：双向 17 字节定向载荷，`verified = true`；L4 最小 G3：`criteria_passed = true`（mock 决策） |
| **3 · 异议生命周期 VDR** | 状态机在 `src/ohcobid/protocol/vdr.py`：`OPEN`、`VERIFYING`、`VALIDATED`、`RESOLVED`、`ARCHIVED` 依次推进；**跑 900 次实验的是 `baselines/cobid_objection.py`（状态词更少、`lock_disputed` 语义更严格），两套的差别见 `docs/REVIEW-10-RESPONSE.md`**；无证据的反对永不生效；有未解决 `VALIDATED`，就只能 `lock_disputed`；有界：`MAX_ROUNDS=2` / `RESOLUTION_BUDGET=1` / 哈希去重 | **10 · 实验与统计复现** | 30 个任务、5 个种子、6 种方法 = **900 次**真实运行；按任务聚合 + 配对 bootstrap + Bonferroni 校正；冻结配置 `frozen_v1.json`，改 N 只改配置不改代码；G3 **1.000** / 1 次调用 / **170.0** tokens |
| **4 · 计划权限与流程** | Plan Lock：锁的是「谁有权决定可以执行」；Review Gate：独立验收，每个任务最多 4 次；修复回环与重规划回环，预算显式声明；终态恰一次提交：单一权威路径 | **11 · 离线替身与质量门** | `fake_models`：替身模型让协议可离线全量验证；**84** 个测试文件覆盖门控、契约、回环、终态；`verify_*` 系列：就绪 / 编排 / 结构指标自检；`tools/check_*`：提交材料与证据引用自检 |
| **5 · 上下文与记忆纪律** | `context_manager`、`context_pack`、`context_metrics`；append-only：从不挖掉已发上下文重写；`estimated_prefix_stability` 自证没破坏缓存条件；`context_boundary`：边界明确，不靠猜 | **12 · 审计与取证** | 只读闭包审计 R1 到 R11（**24 / 24** 通过）；`audit_run_evidence` / `audit_runstore_impact`；`canonical_trajectory`：轨迹规范化，回放保真；evidence digest：证据指纹可比对 |
| **6 · 调用契约与网关** | `gateway.py`：`call()` 永远返回 envelope，不抛；失败带 `error.kind`，上层看不到各家返回体差异；流式、直连与方言差异由 gateway 吸收；`provider_policy`：按家族与成本选路 | **13 · 金丝雀与就绪预检** | `canary_readiness`：跑真实模型前的就绪判定；`canary_orchestration`：金丝雀编排与留痕；`preflight` / `verify_models`：凭据与模型可用性；供应商异常（404/503）有专项韧性与留痕测试 |
| **7 · 可观测与台账** | `event_log`：事件级留痕；`run_store`：run 级别可追溯；调用台账：`request_id` / `agent_id` / `family` / `model` / `step`；`structural_metrics`：结构指标可算 | **14 · 项目流水线与交付物** | `project_builder` / `pipeline` / `runner` 三段式；交付物真的写进工作区并物化（不是截图）；`project-diff.json` / `.patch` 可复核差异；收敛提交包 + AtomGit 双分支 + 2 个 tag |

## 创新点（八项，逐条挂证据）

### 一 · 我们不求共识，只求「每条有证据的反对都被解决」

大多数多 Agent 方案的判据是「大家一致了没有」。我们把判据换掉了：
反对**必须带证据**才生效，有效反对**必须被解决**才允许锁定。
没证据的反对不会阻断流程，有证据的反对谁也压不下去，只要还存在未解决的 `VALIDATED` 异议，
结论只能是 `lock_disputed`。这一条把「没人反对」和「已经解决」彻底拆开。
`engine/vdc_lite.py`

### 二 · 异构认知是硬约束，写死在组队逻辑里

让几个 Agent 共享完整推理，它们就会说一样的话。我们的做法是**结构上不给这条路**：
同轮批评者互不可见；Critic 与 Planner 必须不同模型家族；Critic 之间两两不同。
不是「多问几个模型」，是防同源模型同错。`engine/team_builder.py`

### 三 · 两套权限：锁计划的人，不一定是判验收的人

计划锁定（Plan Lock）管的是「谁有权决定这件事可以开始执行」；
验收（Review Gate）管的是「交付物是否真的达标」。两条线分开跑，
模型在两边都只能提供认知，说「完成」不算完成。而且验收有上限，每个任务最多问 4 次。
`engine/P1A-Plan-Lock-DAG.md`、`engine/P1D-交叉验收.md`、`engine/review_gate.py`

### 四 · 双层审计：计划期契约门 + 只读闭包审计

第一层挡在派发之前：证据必须此刻读得到、必须能被评审看见、极性必须声明式、CLI 入口形态唯一、
每条已解决的异议都要有覆盖指派。第二层在运行结束后独立复核 R1 到 R11，**审计器是只读的**：
它改不了被测对象，被测对象也不能自己宣布通过。
`engine/planner_dispatch.py`、`engine/_closure_final.py`、`engine/EVIDENCE-RUNS/r191/closure-24of24.log`

### 五 · 计量纪律：`unknown` 就是 `unknown`

token 数据分三级：`fact`（权威响应/台账）、`computed`（我们自己算得准）、`estimated`（必须带 `estimated_` 前缀）。
供应商不给 `cached_tokens`，我们就写 `unknown`，**不写 0，也不写一个好看的百分比**。
别人 README 里的「缓存命中率 95%」，在这里是不允许出现的。
`engine/0-1A-Token-Accounting.md`、`engine/0-1B-Token-Budget-Shadow.md`

### 六 · 可恢复 run 带指纹锁

恢复走 `workflow_fingerprint`：代码变了，旧 run **拒绝静默恢复**，逼你显式处理。
避免的是最隐蔽的一类事故，拿着错的血缘继续跑，还相信自己有可恢复性。
`engine/vdc_resumable.py`、`engine/P0-可恢复Run.md`

### 七 · 一套协议，换传输不改一行

协商协议与传输解耦：从 loopback 换到 DSoftBus，Bid / Calibration / Allocation / Cross-check / Lock
一行都不用动。桥接协议本身有 8 项离线测试覆盖分帧、路由、ACK、广播与降级。
`src/ohcobid/transport/dsoftbus.py`、`adapters/ohos/README.md`

### 八 · 把「没有 Python 绑定的平台 API」接成可离线验证的契约

OpenHarmony 的分布式能力只通过 ArkTS 暴露，没有 Python 绑定。我们的拆法让进度不被设备卡住：
协议、实验、指标全都能在没有设备的情况下跑完，ArkTS 侧只剩一件事，把同一套协议接到 DSoftBus。
`adapters/ohos/DSoftBusGateway.ets`、`adapters/ohos/README.md`

## 其余工程细节（不在首屏展开）

首屏只讲四个机制创新（反对闭环 / 异构认知 / 两套权限 / 协议解耦）。
资源锁、回放保真、指纹锁、计量纪律等实现细节统一收在 [`docs/IMPLEMENTATION-NOTES.md`](docs/IMPLEMENTATION-NOTES.md)，它们**是工程基本功，不当作创新点**。

（原「十六个硬点」整段已移入上述文档，内容一字未删。）

## 异质认知：让它们「不同」，而不是让它们「都同意」

> **2026-10-25 更新：异构实验已跑完**（20 题，`agent_A=deepseek-chat` / `agent_B=glm-5.3-flash` / `agent_C=gpt-6-sol`）。
> 主实验那 900 次仍是同构的（三个 Agent 全 `deepseek-chat`）；异构是**单独一批对照**。
> 完整数据：[`docs/HETEROGENEITY-RESULT.md`](docs/HETEROGENEITY-RESULT.md)

### 三组数字

**① 认知差异是真实的（这条最硬，不依赖显著性）**

| 三个 Agent 的答案 | 异构（deepseek+glm+gpt）| 同构（3 × deepseek）|
|---|---|---|
| **三家全同** | **3 题** | **10 题** |
| **三家全不同** | **9 题** | **4 题** |

⇒ 不同训练数据的模型**在同一批题上给出了不同的答案**（分布事实，非因果主张），不是话术。

**② 异构提升了正确率，但不显著**

| 组 | 成功率 | 答错 |
|---|---|---|
| 同构 G3 | 0.4000（8/20）| 12 题 |
| **异构 G3** | **0.6000（12/20）** | 8 题 |

净 **+4 题**（修复 5、弄错 1）；**McNemar p = 0.2188，不显著**（n=20）。

**③ 换成「执行且错误」这个口径，价差出来了**

| 指标 | G1 三模型投票 | G3 我们的机制 |
|---|---|---|
| 答案正确 | **15/20 = 0.75** | 12/20 = 0.60 |
| **★ 执行且错误** | **5/20 = 0.25** | **0/20 = 0.00** |
| 被拦下（无决策）| 0/20 | **8/20 = 0.40** |

⇒ **G1 更会「答对」，G3 更会「不把错的执行」。**
⇒ 哪个更好，取决于「答错被执行」和「暂时没答案」哪个代价大 —— **这个问题我们不替评委回答。**

三个硬约束，都写在代码里，不是提示词里的建议：

- **同轮批评者互不可见。** 谁也不知道别人说了什么，所以没有「跟着说」这条路。
- **强制异构模型家族。** Critic 与 Planner 必须不同家族，Critic 之间也两两不同。同源模型容易同错。
- **异议必须带证据，没证据的反对不生效。** 系统按「反对是否有证据、是否被解决」决定能不能锁定，
  不按多数票。这条把「有人不同意」和「有人反对并且有理由」分开了。

异议生命周期（VDR）管最后一段：状态机在 `src/ohcobid/protocol/vdr.py`（`OPEN`→`VERIFYING`→`VALIDATED`→`RESOLVED`→`ARCHIVED`）。**注意：跑实验的是 `baselines/cobid_objection.py`，不是这份状态机；两者关系见 `docs/REVIEW-10-RESPONSE.md`。**
有界：`MAX_ROUNDS = 2`、`RESOLUTION_BUDGET = 1`、按内容哈希去重、归档不能重开。
异议由规则校验器产生，**不多花模型调用**：实测 `mean_llm_calls = 1.00`，**与单 Agent 完全相同**（`G0_single` 也是 1.00）。
> ⚠️ 早先这里写的是「1.03 倍」—— 那是 `docs/PERFORMANCE-STABILITY.md` 里的**延迟比**（5,244 ÷ 5,083 = 1.03，指单 Agent 比全机制慢 3%），被误抄成了调用次数比。**调用次数实测没有任何差距**（1.00 对 1.00）。

## 同样的活，更少的 token：我们把它当工程做

省 token 不是喊口号，是三层东西撑起来的：

**一、少调用。** 一个任务一次模型调用（G3 = 1 次），比一轮 Debate 的 6 次少 5 次。
成功率没有变差：两组都是 1.000。

**二、能不出网就不出网。** 调度层有 memo 再用：命中一次 memo，就是**一次 0 token 的调用**
（`memo_hit_rate` 是我们自己可算的事实，不依赖供应商）。这类「网络调用数」在计量层里是 `computed` 级别，
自己算得准，不猜。

**三、给供应商创造缓存条件，并且证明我们没破坏它。** 计量层有两个指标：
`estimated_prefix_stability`（相邻调用的最长公共前缀占本次消息数的比例）与
`prefix_stability_append_only`（上一次 prompt 是否整体仍是本次的前缀，= 1.0 表示「只追加、不改写」没被破坏）。
换句话说：**我们从不把已经发过的上下文挖掉重写**，供应商那边的前缀缓存才有机会命中。

> 市面上爱写「缓存命中率 XX%」。我们写不了 ， 供应商在现有 15 次调用里**一次都没返回** `cached_tokens`，
> 所以这一项在我们的报告里是 `unknown`，**不是 0，也不是 95%**。引擎的纪律是：`fact` / `computed` / `estimated`
> 三级分开，估算字段必须带 `estimated_` 前缀，供应商不给就写 `unknown`。
> 见 [`0-1A-Token-Accounting.md`](engine/0-1A-Token-Accounting.md)（18 项离线验收测试）与
> [`0-1B-Token-Budget-Shadow.md`](engine/0-1B-Token-Budget-Shadow.md)（影子预算：策略文件写 `enforce` 也会被降级为 shadow 并留痕）。

## 分工与工作能力：一个人给目标，系统自己走完

```
目标
  → 协商控制门（组队 / 盲批判 / 证据门控 / 锁计划）
  → 真实规划出任务清单，过计划期契约门
  → 逐任务派发 → Worker 交付 → ReviewGate 独立验收
  → 全部必需任务 DONE
  → PROJECT SUCCESS（终态只提交一次）
  → 只读闭包审计 R1–R11：24 / 24
```

- **动态组队 + 三级调度**：人才库按能力、家族、成本、健康四维登记，**必须真的通过一次最小 completion
  才能进 `AVAILABLE`**（不允许「自称可用」）。一次任务只临时组一个小项目组。
- **权限分离**：模型管认知，程序管权限。计划锁定与验收分开跑，模型说「完成」不算完成。
- **验收有界**：每个任务最多问验收器 4 次，实测 `[1,1,1,1]`。
- **交付真的落地**：这次运行的产物 `pipeline-result.json`、`artifacts/project-result.json` 都在
  [`engine/EVIDENCE-RUNS/r191/`](engine/EVIDENCE-RUNS/r191) 里，不是截图。

计划期契约门挡在派发之前：证据必须此刻读得到、必须能被评审看见、极性必须写清楚、CLI 入口形态唯一、
每条已解决的异议都要有 `coverage` 指派。这些门的作用是让「看起来跑通了」在执行前就露馅。

## 边界与口径

| 项 | 说明 |
|---|---|
| 真机 | 未在 OpenHarmony 真机部署 |
| L4 决策 | `criteria_passed = true`，其中 agent 决策为 mock |
| 缓存命中率 | 供应商未返回该字段，就记为 `unknown`，不填数 |
| token | 只给表格与来源，不给百分比 |
| 主实验 | 900 次运行在 loopback 上完成，跨设备能力由冻结的桥单独主张 |

## 仓库地图

| 位置 | 内容 |
|---|---|
| [`ENGINE-OVERVIEW.md`](ENGINE-OVERVIEW.md) | 引擎一页说明（机制、证据、边界） |
| [`engine/`](engine) | 引擎全量：源码、测试、报告、[`competition-delivery/`](engine/competition-delivery)、[`competition-evidence-audit/`](engine/competition-evidence-audit)、[`results/`](engine/results) |
| [`deliverables/converged-submission-rc2/`](deliverables/converged-submission-rc2) | 收敛后的提交包，单源口径见 [`SUBMISSION-INDEX.md`](deliverables/converged-submission-rc2/SUBMISSION-INDEX.md) |
| [`adapters/ohos/`](adapters/ohos) | OpenHarmony 侧适配层与 QEMU 证据 |
| [`docs/使用手册.md`](docs/使用手册.md) | 完整操作手册 |
| [`deliverables/开发设计文档-赛道一（脱敏）.docx`](deliverables/开发设计文档-赛道一（脱敏）.docx) | **赛事《开发设计文档》，按官方模板填写**（docx，模板结构完整保留；仅隐去学校与姓名）；同目录另有可在线浏览的 [`.md` 版](deliverables/开发设计文档-赛道一.md) |

Apache-2.0。

## 在 HarmonyOS 设备上运行（原生 App）

![在 OpenHarmony 7.0.0.105 设备上运行的界面](docs/assets/device-offline-demo.png)

运行证据（真编 / 装机 / 前台运行 / 离线演示截图 / 服务端访问记录）见 [deliverables/converged-submission-rc2/DEVICE-RUN-EVIDENCE.md](deliverables/converged-submission-rc2/DEVICE-RUN-EVIDENCE.md)。

仓库内含**可构建的原生 HarmonyOS 工程** [`ohos-app/`](ohos-app/README-BUILD.md)：ArkUI + `@ohos.net.http`，不使用 Web 组件；功能见下表。装到鸿蒙需要 DevEco Studio + 华为账号自动签名。

### 本机快速验证（无需连接设备）

```bash
python ohos-app/verify-structure.py   # 工程完整性 105 项
python ohos-app/contract-test.py      # App 与主机接口契约 15 项
```

### 临时回退路径（仅排查网络用，不是目标形态）

主机侧：`python tools/dashboard_v2_server.py --host 0.0.0.0 --port 8001`
鸿蒙侧：浏览器打开 `http://<主机局域网IP>:8001`

鸿蒙上的这一步是**交互与展示**；协商与实验都运行在主机侧。完整步骤、防火墙与留证方式见
[`docs/DEVICE-RUNBOOK.md`](docs/DEVICE-RUNBOOK.md)；要装成 App（出 HAP）见 [`ohos-app/README-BUILD.md`](ohos-app/README-BUILD.md)。

## 配置

想接真实模型时才需要配置。复制 `.env.example` 为 `.env`，填三个键：

| 键 | 用途 |
|---|---|
| `DEEPSEEK_API_KEY` | 模型访问凭据（**不要提交到仓库**） |
| `OHCOBID_LLM_BASE_URL` | 模型网关地址（可指向自建中转） |
| `OHCOBID_LLM_MODEL` | 模型名 |

不配也能跑：上面「快速开始」里的演示与测试全部离线，`provider_calls = 0`。

## 项目结构

OH-CoBid/
src/ohcobid/          协商协议、VDR 异议生命周期、实验与传输实现
tests/                仓库测试
tools/                demo、只读控制台、证据校验器、L4 relay
adapters/ohos/        OpenHarmony 侧适配层：ArkTS 网关契约、C 探针、QEMU 证据
results/              实验与 L4 结果 JSON
docs/                 设计、实验规格、状态板、复盘
deliverables/         提交物：收敛后的提交包 converged-submission-rc2/
engine/               协商内核全量：源码、测试、文档、报告、证据审计
experiments/          实验定义
datasets/             数据集
```

## 文档索引

修订记录见 [`CHANGELOG.md`](CHANGELOG.md)。这里是精选入口；**完整文档索引（35 篇）见 [`docs/README.md`](docs/README.md)**。

| 文档 | 看什么 |
|---|---|
| [`REPO-INTRO.md`](docs/REPO-INTRO.md) | 仓库介绍（一句话 / 短版 / 长版 / 关键词） |
| [`ENGINE-OVERVIEW.md`](ENGINE-OVERVIEW.md) | 引擎一页说明 |
| [`docs/architecture.md`](docs/architecture.md) | 系统结构 |
| [`docs/protocol.md`](docs/protocol.md) | 协商协议 |
| [`docs/experiment_spec.md`](docs/experiment_spec.md) | 实验规格（怎么跑的 900 次） |
| [`docs/execution_status.md`](docs/execution_status.md) | 执行状态板（含 L3/L4 复现记录） |
| [`docs/使用手册.md`](docs/使用手册.md) | 完整操作手册 |
| [`docs/retrospective.md`](docs/retrospective.md) | 复盘 |
| [`docs/通信底座冻结-v1.0.md`](docs/通信底座冻结-v1.0.md) | 通信底座冻结说明 |
| [`docs/ohos_native_design.md`](docs/ohos_native_design.md) | OpenHarmony 侧设计（含未做部分） |
| [`engine/0-1A-Token-Accounting.md`](engine/0-1A-Token-Accounting.md) | token 计量层与数据分级纪律 |
| [`engine/0-1B-Token-Budget-Shadow.md`](engine/0-1B-Token-Budget-Shadow.md) | 影子预算 |
| [`engine/P0-可恢复Run.md`](engine/P0-可恢复Run.md) | 可恢复 run |
| [`engine/P1A-Plan-Lock-DAG.md`](engine/P1A-Plan-Lock-DAG.md) | 计划锁定到 DAG |
| [`engine/P1D-交叉验收.md`](engine/P1D-交叉验收.md) | 交叉验收 |
| [`deliverables/converged-submission-rc2/SUBMISSION-INDEX.md`](deliverables/converged-submission-rc2/SUBMISSION-INDEX.md) | 提交面单源口径 |

## 复现实验与校验

仓库自带证据校验器，它们不改任何东西，只检查：

```bash
python tools/check_submission.py            # 提交材料自检
python tools/check_l4_evidence.py           # L4 证据自检
python tools/check_evidence_citations.py    # 证据引用自检
python tools/check_claim_consistency.py   # 对外表述一致性（0 处冲突）
python tools/verify_headline_numbers.py    # 首屏 12 个数字逐条从原始文件重算
pwsh -File tools/run_artifact_checks.ps1        # 产物检查（含演示稿主张核验）
```

QEMU 侧复现步骤（起两节点 → 重建信任 → L3 自检 → 正式 L4）见
[`deliverables/converged-submission-rc2/docs/RC2-OHOS-L4-PREREQUISITES.md`](deliverables/converged-submission-rc2/docs/RC2-OHOS-L4-PREREQUISITES.md)；
主实验的配置与判定见 [`docs/experiment_spec.md`](docs/experiment_spec.md)。

## 更多

路线图 [`docs/ROADMAP.md`](docs/ROADMAP.md) · 常见问题 [`docs/FAQ.md`](docs/FAQ.md) · 参与与反馈 [`CONTRIBUTING.md`](CONTRIBUTING.md) · 修订记录 [`CHANGELOG.md`](CHANGELOG.md)

## 许可与致谢

Apache-2.0，见 [`LICENSE`](LICENSE)。

本项目在通信侧依赖并感谢这些开源成果：OpenHarmony / DSoftBus（分布式软总线）、
openEuler Embedded（QEMU 评估镜像）、以及华为云 ModelArts/`huaweicloud` 相关开发工具链的支持。

`engine/` 目录为该作品协商内核的实现与运行证据，纳入清单与发布前脱敏记录见
[`engine/INCLUSION-MANIFEST.md`](engine/INCLUSION-MANIFEST.md)。

## Contact

**稚辰.** · 上海 · 本科在读 · 方向：AI 前沿与 Agent 系统
邮箱：[1024111787@qq.com](mailto:1024111787@qq.com) · 备用：[zhic436@gmail.com](mailto:zhic436@gmail.com)
更多（想找我聊什么）：[`CONTACT.md`](CONTACT.md)

## 测试口径：两个测试集合

本仓库有两个测试集合，范围不同：

| 集合 | 位置 | 数量 | 依赖 | 默认是否执行 |
|---|---|---|---|---|
| 离线单测 | `tests/` | **363** 项 | 零依赖 | 默认（`testpaths = ["tests"]`） |
| 引擎侧测试 | `engine/` | 84 个文件 | 多数需要**真实模型凭据**（`engine/.env`），部分时序/平台敏感 | 不在默认 `pytest` 里 |

```bash
python -m pytest -q                                    # 离线集合（363 项，约 2 到 3 分钟）
python -m pytest -q --ignore=tests/test_bridge_channel_evidence.py --ignore=tests/test_robustness.py --ignore=tests/test_l4_gateway_relay.py   # 快集，本机实测 53 秒
```

历史证据里出现的 `709 passed` 是**引擎那一轮** `canonical pytest -q` 的记录，**口径包含 `engine/` 侧测试**，
不是"任何人 clone 下来跑默认 pytest 就能复现 709"。我们选择把这条写清楚，而不是拿它当免检徽章。

---

# 边界与已知限制（**从这里开始都是「不能主张什么」**）

> 上面是能力；这一节是**边界**。放在文末不是藏，是因为它要在你了解能力之后才有意义。

## 鸿蒙端

**鸿蒙端定位**：协商在主机侧运行，鸿蒙端是**交互控制台 + 分布式传输通道**；**未在 OpenHarmony 真机部署**。适配能力的五格证据见 [`docs/ADAPTATION-EVIDENCE.md`](docs/ADAPTATION-EVIDENCE.md)。


**界面「状态」显示「未连接」，但请求其实成功了。** 这不是辩解，有日志：

```
10-25 13:00:31.769  NETSTACK: [http_exec.cpp:882]
  taskid=-2147483644, size:475, dns:0.053, connect:1.384, tls:0.000
```

**`size:475`** —— 而 `/api/overview` 的响应是 **469 字节**。App 不仅发出了请求，还收到了响应。
`uitest dumpLayout` 也确认「连接」按钮存在且 `enabled: true`，点击返回 `No Error`。

⇒ 定位到根因：ArkUI 的 `@Builder` 用**值参数**时，父组件 `@State` 变化不会重新执行 builder。

**已修复并验证。** 改成传对象（`@Builder card(params: CardParams)`），
5 处调用同步改；重建装机后用宿主机 `Emulator.exe -click <widgetId>` 走了一遍真实点击：

```
点击前  Text 未连接 [id:27]
-click 38（刷新）
点击后  Text 已连接 · 469 字节 [id:27]      NETSTACK = 2
```

整条「点下去 → 发请求 → 解析 → 界面更新」链路已通，另有 5 张真实截图存档。
细节：[`docs/UI-REFRESH-ROOT-CAUSE-AND-FIX.md`](docs/UI-REFRESH-ROOT-CAUSE-AND-FIX.md) ·
[`docs/evidence/E2E-CLICK-EVIDENCE.md`](docs/evidence/E2E-CLICK-EVIDENCE.md)。

## 六个数字怎么算出来的

评委最常追问的就是这几个数。这里直接给算法：

| 数 | 怎么算的 |
|---|---|
| **漏检 0.0000** | 判定与评分共用同一套规则 ⇒ 这个数由**结构保证**。为了不让它停在「恒等式」，另有**独立的校验器**（不读标准答案、只用任务约束重推）在本项目合成任务上跑过：可判 60 条 **100% 与评分器一致**、把答案改坏后**抓 985 / 漏 0** —— [`docs/SELF-PROVING-EXPERIMENT.md`](docs/SELF-PROVING-EXPERIMENT.md) |
| **成功率 0.9333** | 关掉交叉检查也是 0.9333。**交叉检查的价值不在成功率，在于「错误答案不被放行」**（`0/20` 对 `约10/20`）——这正是本文开头那张表第 3、4 行 |
| **G3 的定位** | 省调用：**1 次 vs 6 次**、**170.0 vs 1413.4 tokens**。准确率上与多数投票同档；异构场景（`deepseek`+`glm`+`gpt`）下多数投票更准，我们在 [`docs/HETEROGENEITY-RESULT.md`](docs/HETEROGENEITY-RESULT.md) 里如实写了 —— 这条边界不影响「省 6 倍调用而不放松门控」这个主张 |
| **跨设备验证到了哪一层** | **桥级传输层已验证**：设备发起的 A→B 连接、VDR 闭环、`diff_count=0`（见下 3b 行）。Agent 级跨节点走本地 TCP 网关 |
| **部署环境** | OpenHarmony **7.0.0.105 / API 26 / x86_64**。装机、启动、前台运行、请求回传、界面更新，全链路有 hdc 原文与截图 |
| **外部基准的范围** | GSM8K n=20 单 seed，覆盖**数学类** —— 它是外部参照，不是主结论来源；主结论在 900 次主实验与 ablation 上 |

## 演进路线

完整清单在 [`docs/OPEN-ITEMS.md`](docs/OPEN-ITEMS.md)：**14 条**，每条都写「谁发现、现状、卡在哪」。
**这个文件本身是工程强度的一部分** —— 一份能列出自己 14 个缺口、并逐条写清卡在哪的清单，
比一份「什么都没有问题」的清单更可信。
