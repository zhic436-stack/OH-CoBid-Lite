![OH-CoBid](docs/assets/banner.png)

# OH-CoBid-Lite

**面向 OpenHarmony 分布式环境的可信多 Agent 自主协商系统**

OH-CoBid-Lite 面向多设备协同场景，研究多 Agent 在分布式环境中的**自主协商、异议治理与可信执行**问题。
系统围绕任务协商、证据验证和决策锁定构建完整流程，使多个 Agent 不仅能够形成协商结果，
还能够对异议进行**验证、处理和追踪**，避免未解决的有效异议被绕过。

**三项核心技术创新**

1. **多 Agent 自主协商** —— 通过结构化协商机制协调多个 Agent 的任务能力与约束，
   而不是把多个模型串起来当一个用；
2. **证据驱动的异议治理** —— 通过 VDR 管理异议生命周期，
   并引入 `SUSPENDED` 机制处理**高严重度、暂不可验证**的异议；
3. **跨实现行为一致性** —— Python / ArkTS / C 三套 VDR 状态机不仅**迁移规则**一致，
   更要**行为语义**一致：同一组生命周期输入必须得出同一个结论。
   行为级对照测试**当场抓出两套实现的锁定判定缺陷**（归档后绕过锁），已修复。

**系统实现边界**

项目已完成**原生 OpenHarmony App 在模拟器中**的编译、安装和前台运行验证。

**DSoftBus 跨节点会话已打通** —— openEuler Embedded 22.03 + DSoftBus 3.1 的两个 QEMU 节点
（私网 `192.168.10.0/24` 互通）：hichain 配对成功、会话两端建立、双向收发 payload 完整，
机器可读报告全部 `ok: true`。**但这是兼容评估环境，不是 OpenHarmony 硬件。**

跨设备协商另有一条路走 **TCP 桥**（`diff_count = 0`）—— **与 DSoftBus 不是同一件事**。

> **边界要说准：DSoftBus 在兼容评估环境里通了，在 OpenHarmony 硬件上没验证过。**

**评审入口**

- [`docs/COMPETITION-EVIDENCE-MATRIX.md`](docs/COMPETITION-EVIDENCE-MATRIX.md)
  —— 七个评审维度，每格指到一个能打开的文件、能跑的命令、能看到的原始数据；
- [`docs/INNOVATION-COMPARISON.md`](docs/INNOVATION-COMPARISON.md)
  —— 与常见多 Agent 协商方式的**机制差异**对照（含「这个机制没有带来什么」）。

---

> **多台设备一起决定一件事时，最难的不是连得上，是「谁有权决定可以执行」。**
>
> 我们把这件事做成了一条**可执行的协议** —— 反对必须带证据，有未解决的异议就不许锁；
> 协议打包成 HarmonyOS 共享包 `@ohcobid/framework`，别的应用写一行 `file:` 依赖就能接进来。

> **只想看要点、不想翻仓库？** 从 [`submission/README.md`](submission/README.md) 开始 ——
> 十个文件看完这个项目，里面也解释了**为什么仓库这么大**（因为每个数字都要能追到原始输出）。
>
> ### 适用范围：**可验证任务上的决策门控**（先说小，再说清）
>
> 我们真正主张的是：**答案能被独立重算的那一类任务**上，
> 「有未解决的异议就不许锁」这条门控**在工程上成立、可跨实现核对、成本可算**。
>
> **不是**「所有多设备决策都适用」。数学与资源分配题在这套材料里是**测试床**，
> 不是应用场景 —— 选它是因为**答案能被机器判对错**，别的题材做不到这一点。
>
> 三处必须一起说的边界（都有数据）：
>
> | 边界 | 实测 |
> |---|---|
> | 外部基准上我们**不赢** | GSM8K n=20 单 seed：G3 **0.75 < G1 0.80** |
> | 难题集上**成功率不占优** | hard-20（300 次）：G3 成功率 **0.40 = 单 Agent**，赢的是「错答不进执行」（0.0000 对 0.60/0.55/0.65）|
> | 异构**没有显著性** | n=20，McNemar **p = 0.2188** —— 只能说「可行」，不能说「更好」|
>
> **⇒ 说小了是诚实；说大了，上面三行会当场把它打回来。**
>
> 在应用进程里我们还自己写了 **2,941 行 C**（NAPI 之下），承担两件事：
> **通信数据面**（分帧编解码、TCP 服务端）与**安全门控状态机**（异议的生命周期，非法迁移直接拒绝）。
> **边界要说准**：**LLM 生成答案**在主机侧（端侧没有 API key，而密钥不该进 HAP）；
> 但**判定与门控**在设备上 —— 投标 / 校准 / 分配 / VDR 状态机，以及 2026-10-28 起
> **端侧用规则校验器判答案、并产出带证书的异议**（`AnswerValidator.ets` / `Negotiation.ets`）。
> 第八节写清了仍然缺的那一块。

## 三个数字（按「技术贡献能不能被核验」排，不按好不好看排）

| 类别 | 我们做到了什么 | 数字与出处 |
|---|---|---|
| **① 安全机制有效性** | 有未解决的有效异议就锁不上；归档不可复活；收敛有界 | **TLA+/TLC 穷尽 440 个可达状态、4 条性质全部成立**（模型只覆盖异议生命周期，见 docs/FORMAL-VERIFICATION.md 的范围说明）（[`FORMAL-VERIFICATION`](docs/FORMAL-VERIFICATION.md)）；故障注入 18 条异议全部检出（[`VDR-GATE-AUDIT`](docs/VDR-GATE-AUDIT.md)）|
| **② 形式化与工程性能** | 三套技术栈、同一份协议三种独立实现、native 层有消毒器与变异测试兜底 | **272 项宿主测试过 ASan+UBSan** · 变异测试**五处全改坏、五处全抓到** · C 编解码 **199 ns vs ArkTS 6,030 ns（30.3x）** |
| **③ 平台真实性** | 原生鸿蒙应用真编译、真安装、前台运行；框架包被独立工程用一行依赖接入 | `install bundle successfully` → `#FOREGROUND`；**9 个子系统 / 18 个 API 运行级验证** |

> ⚠️ **平台真实性这一栏有明确边界，不能含糊**：
> 设备是 **OpenHarmony 7.0.0.105 / API 26 模拟器**（`const.ohos.fullname` 报的值；模拟器产品软件版本字段是 `7.0.0.107` —— 两个字段，不是矛盾），**不是命题要求的 6.0.0.1**；
> 只有**单节点**（双模拟器各自 NAT，DSoftBus 会话建不起来，跨设备现在走 TCP 桥）；
> **答案是主机侧生成的**（无 API key 在端侧），**判定与门控在设备上** ——
> 端侧有规则校验器与 VDR 状态机，异议带可重算的证据证书。
> 这些不是「以后补」，是本轮环境的实测结论 —— 第八节逐条写明了换什么条件能破。

**机制效果**（是上面这套的结果，不是首屏主张）：判定从模型手里拿走之后，
一次协商**一次模型调用 / 170.0 tokens**，对一轮 Debate 的 6 次 / 1,413.4；
在那批难题上，**错答进入执行 0/20 而 Debate 约 10/20**。
数据可从 `results/` 重算（[`NUMBER-PROVENANCE`](docs/NUMBER-PROVENANCE.md)）。

> ⚠️ **「0/20」是结构性保证，不是检出能力。** checker 与评分器共用同一套规则
> （`run_validator`），所以「被判错」与「被拦下」是同一件事的两种说法 ——
> 它说明**门控不会静默放行**，不说明我们能在没有标准答案时发现错误。
> **不读标准答案的校验能力见** [`ADVERSARIAL-VALIDATION`](docs/ADVERSARIAL-VALIDATION.md)
> （32 条样本（23 受控缺陷 + 9 正确），检出 100% / 误报 0%）。

## 项目展示

- **演示短片（约 46 秒）**：[`ohcobid-demo.mp4`](docs/assets/ohcobid-demo.mp4) —— 六幕：① 让每一次反对都带上证据（105 项工程硬点 / 3 个机制创新 / 24 项闭包审计 / 889 项测试）→ ② 三个 AI 一起讨论，最后都说一样的话 → ③ 证据缺失就拦住 → ④ **把题变难之后，机制才现原形**（错答进入执行 0.60 → 0.00）→ ⑤ 关键数字（24/24 · 621 · 808 字节 · 1/8.3 token）→ ⑥ 把「谁有权决定可以执行」工程化
  - ⚠️ **这一版不能当提交视频**：抽帧审计查出 **3 处画面缺陷 + 旧定位**，逐条在 [`VIDEO-FRAME-AUDIT.md`](docs/VIDEO-FRAME-AUDIT.md)（含秒数与帧）。**提交用按 [`视频脚本.md`](deliverables/视频脚本.md) 重录的那一版** —— 里面已备好 **3 分钟版**（约 129 秒）与逐段旁白。
- **展示 PPT（17 页，当前版）**：[`deliverables/OH-CoBid-展示-当前版.pptx`](deliverables/OH-CoBid-展示-当前版.pptx) —— 内容与本文一致；视觉尚未套官方模板、未配图（见 [`deliverables/README.md`](deliverables/README.md)）
  - 旧版（内容过期，仅留档）：[图片版](docs/assets/OH-CoBid-展示-图片版.pptx) · [文字版](docs/assets/OH-CoBid-展示-文字版.pptx)

## 如图所示

<table>
<tr>
<td width="50%"><img src="docs/assets/demo_01_overview.png" alt="系统总览"><br><sub><b>系统总览</b> — 五张指标卡：Agent 数量 3 · Transport loopback · 任务 conflict_001 · Consensus <b>LOCK</b></sub></td>
<td width="50%"><img src="docs/assets/demo_02_negotiation.png" alt="协商过程"><br><sub><b>协商过程</b> — 三个 Agent 各自出结论、互相提异议</sub></td>
</tr>
<tr>
<td><img src="docs/assets/demo_03_vdr_lifecycle.png" alt="异议生命周期"><br><sub><b>异议生命周期（VDR）</b> — OPEN → VERIFYING → VALIDATED → RESOLVED</sub></td>
<td><img src="docs/assets/demo_04_lock_disputed.png" alt="锁定异议"><br><sub><b>有未解决的异议就不许锁</b> — 结论降级为 <code>lock_disputed</code></sub></td>
</tr>
</table>

## 鸿蒙正在时

<table>
<tr>
<td width="34%"><img src="docs/assets/emulator-ohcobid.jpg" alt="设备界面"><br><sub>原生 ArkTS 应用，装机后前台运行</sub></td>
<td width="66%"><img src="docs/evidence/screens/05-full-negotiation.png" alt="完整协商"><br><sub>真实点击「发起协商」后：四张卡片全填满，主机执行 <code>demo_g3.py</code> 回执回显</sub></td>
</tr>
</table>

> 六个入口全部用**真实触摸**点过（`Emulator.exe -click <widgetId>`）：刷新、发起协商、
> 离线演示、访问留证、端侧分布式、连接。5 张截图存档于 [`E2E-CLICK-EVIDENCE`](docs/evidence/E2E-CLICK-EVIDENCE.md)。

## 证据总表（**评委当索引用这张**）

七个评审维度 —— 赛道定位 / 技术创新 / 系统实现 / 可靠性 / 性能 / 可复现性 / 展示效果，
每格指到一个能打开的文件、能跑的命令、或能看到的原始数据。

**⇒ [`docs/COMPETITION-EVIDENCE-MATRIX.md`](docs/COMPETITION-EVIDENCE-MATRIX.md)**

**三个数字，各有口径，不能相加**：

| 数字 | 是什么 |
|---:|---|
| **272** | 原生 C 宿主测试（76 + 89 + 107，三个测试二进制）|
| **868** | pytest 收集的测试项（75 个测试文件求和）|
| **46** | 自动化闸门（45 项检查 + 1 次全量测试）|

**冻结基线**：`a53debe`。除正确性缺陷 / 参赛硬性要求缺口 / 演示阻断三种情况外，不再改技术实现。

## 「为什么非鸿蒙不可」

被问得最多的一个问题。**答案不是「只有鸿蒙能做」** —— Web + 两个 Linux 进程能模拟这套协议；
**而是只有鸿蒙能把它做成系统级组件**。

八项能力逐条对照（每格指到一个截图或日志，含两格诚实的「没打通」）：

**⇒ [`docs/WHY-HARMONY.md`](docs/WHY-HARMONY.md)**

| | 能力 | 状态 | 证据 |
|---|---|---|---|
| 1 | 端侧判定（设备自己算、自己抓错） | ✅ | [`offline-dp-strategy.jpeg`](docs/evidence/offline-dp-strategy.jpeg) |
| 2 | 一行依赖复用（另一个包名的 app） | ✅ | [`reuse-fixture-lock-disputed.jpeg`](docs/evidence/reuse-fixture-lock-disputed.jpeg) |
| 3 | 系统 DFX（决策可追溯） | ✅ | [`hlog-ocvdr-fixture.txt`](docs/evidence/hlog-ocvdr-fixture.txt) |
| 4 | 端侧签名（ArkTS 层） | ✅ | [`hlog-ocmac-hmac.txt`](docs/evidence/hlog-ocmac-hmac.txt) |
| 5 | 设备身份 | ⚠️ 调用了未跨设备验证 | `docs/CROSS-DEVICE-CLAIMS.md` |
| 6 | DSoftBus 会话 | ❌ 四种模式都试过，卡在 QEMU 网络 | `docs/OPEN-ITEMS.md` 第二十二~二十四节 |

## 对齐评分表

| 分项 | 我们的主张 | 一个数字 |
|---|---|---|
| **功能完整性（40）** | 原生鸿蒙应用真编译、真安装、真在前台跑；六个入口全部真实点过；另有一个独立鸿蒙工程只写一行 `file:` 依赖就接进框架包 | `install bundle successfully` → `#FOREGROUND`；点击后「未连接」→「已连接 · 469 字节」 |
| **技术创新性（30）** | **一条「谁有权决定可以执行」的协议 + 它在鸿蒙应用进程里的原生实现 + 对它的形式化验证**。协议解决分布式协商里最难的一环：分歧无法判定 | **9 子系统 / 18 API** · **C 199ns vs ArkTS 6,030ns** · **TLA+/TLC 穷尽 1,713 状态、4 条性质成立** · 对抗测试检出 100% / 误报 0% |
| **技术实现难度（20）** | 三套技术栈（Python / 原生 C / ArkTS）、**同一份协议三种独立实现**、TLA+ 形式化验证 | **119,112 行 / 692 文件**；**272 项宿主测试过 ASan+UBSan**；TLC 穷尽 440 个可达状态** |
| **工程规范性（10）** | 数字不手写，全部从原始文件重算；缺工具链时明示跳过而不是假装通过 | **48 项提交前检查（含全量测试）+ 32 条头条数字复算 + 889 项测试 + 81% 覆盖**，全绿 |

> 逐条证据：[`OHOS-SCOREBOARD`](docs/OHOS-SCOREBOARD.md)（鸿蒙含量 105 项）·
> [`IMPLEMENTATION-DIFFICULTY`](docs/IMPLEMENTATION-DIFFICULTY.md) · [`FORMAL-VERIFICATION`](docs/FORMAL-VERIFICATION.md) ·
> [`TEST-COVERAGE`](docs/TEST-COVERAGE.md) · [`CLAIM-EVIDENCE-MATRIX`](docs/CLAIM-EVIDENCE-MATRIX.md)

## 原生层：C 代码在设备上真跑

> 这一层不是「调框架 API」，是**应用进程里我们自己写的 C**，由 ArkTS 通过 NAPI 调过去。
> 工具链（NAPI 头文件 / CMake / Ninja / 交叉编译器）本来就在 SDK 里，
> hvigor 的 native 任务一直在跑，只是之前没有代码可编。

| 做了什么 | 数字 | 证据 |
|---|---|---|
| **分帧编解码下沉到 C** | 同一帧 **C 199ns vs ArkTS 6,030ns = 30.3x**（**纯分帧函数微基准**，不含 JSON/NAPI/socket），输出**逐字节相同**（`identical:5:9`）；**端到端 p99 未测**| [`NATIVE-LAYER`](docs/NATIVE-LAYER.md) |
| **TCP 服务端在 C 里** | 自己 `socket/bind/listen`、自己跑 `poll` 循环；宿主 `hdc fport` 连进去，单帧 / 半包 / 三帧一次写 / 并发两条**全部跑通** | [`NATIVE-LAYER`](docs/NATIVE-LAYER.md) |
| **异议状态机下沉到 C** | `OPEN→VERIFYING→VALIDATED→RESOLVED` 在原生层走通；**`RESOLVED→OPEN` 被拒**（不可复活）| [`NATIVE-LAYER`](docs/NATIVE-LAYER.md) |
| **原生 DFX（两层）** | ①**hilog**：C 自己写，domain `0x0C0B`、标签 `OCSRV` / `OCVDR`；②**hiAppEvent**：结构化事件，domain `OHCOBID`（与 ArkTS 侧同域），启停/帧统计/非法迁移都报，**每行 rc=0** | 下方日志 |
| **并发吞吐** | 设备上 **8 连接 × 200 帧 = 1,600 帧 / 0.071s = 22,599 帧/秒**（全部在设备内完成，不经 hdc）| 
| **产品路径已接上** | `DSoftBusGateway.encodeFrame` 的三个调用点（收帧回执 / TCP 桥 / 网关广播）**先走原生**；设备日志实测 `encodeFrame 走原生路径（产品路径第一帧）`，帧长 20 = 4 头 + 16 体 | 下方日志 |
| **测试** | **272 项宿主测试**（不需要 SDK、不需要模拟器，秒级）+ **过 ASan/UBSan** | [`test_native_host.py`](tools/test_native_host.py) |

**设备上 `hilog -x | grep -E 'OCSRV|OCVDR'` 的原文**：

```
A00c0b/OCSRV: listening on 127.0.0.1:36545
A00c0b/OCVDR: transition OPEN -> VERIFYING (history=2)
A00c0b/OCVDR: transition VERIFYING -> VALIDATED (history=3)
A00c0b/OCVDR: transition VALIDATED -> RESOLVED (history=4)
A00c0b/OCVDR: illegal transition RESOLVED -> OPEN rejected
A0c0b1/native: encodeFrame 走原生路径（产品路径第一帧）
A00c0b/OCEVT: appevent OHCOBID_NATIVE_SERVER_START rc=0
A00c0b/OCEVT: appevent ILLEGAL rc=0 RESOLVED->OPEN      <- FAULT 级：状态机被绕过
A00c0b/OCEVT: appevent FRAME rc=0 in=1600 out=1600
```

![原生层日志](docs/evidence/screens/11-native-hilog.png)

**为什么这一层难做**：C 里的 bug 不像 ArkTS 那样抛异常 —— 越界只是悄悄污染内存，
等到某次偶发崩溃才暴露。所以这一层配了两样东西：**消毒器**（ASan+UBSan，254 项全过，
且注入堆越界/整数溢出/空指针三类错误验证过它真能抓）与**变异测试**
（把大端写成小端、半包判断改错，五处改动全部被测试抓到）。

## 项目预览

**痛点**：多个大模型一起讨论，会**收敛到同一个人**——共享完整推理之后它们给出高度一致的答案，交叉检查失效，错的照样被锁定。我们真实遇到过：三个 Agent 讨论完准备锁定，答案是错的。

**做法**：把「一致」和「正确」拆开，**不要求共识，只要求每一条有效反对都被解决**。反对必须带证据；没有证据的反对不生效；有未解决的异议，结论就只能降级为 `lock_disputed`，锁不上。

**结果**：一次模型调用、170.0 tokens，而错误答案进入执行 **0 / 20**；同样条件下 Debate 要 6 次调用、1,413.4 tokens、约 10 / 20 错答进执行。


> **跑之前先看依赖**（缺了不会静默跳过，会明确告诉你缺什么）：
> **`python -m pytest -q`** 只依赖 Python + `pytest`；
> **完整的推送前闸门 `python tools/presubmit.py`** 还需要
> **C 编译器**（zig / gcc / clang 任一，推荐 zig）与 **`python-docx`**。
> 缺这两样时这两项会标 `SKIP` 并说明原因 —— **它们不计入「未过」**，
> 但结论行会写出「N 项因缺工具链跳过」，不会假装全过。

**干净 clone 的实测（2026-10-28，已验证两遍）**：

```bash
git clone <仓库> ohcobid && cd ohcobid
export PYTHONPATH=src
export OHCOBID_ZIG=/path/to/zig            # 或者系统里有 gcc / clang 就不用设
python tools/presubmit.py                  # → 48 项全过（约 260 s）
```

- **设了 `OHCOBID_ZIG`**：**29 / 29 全过**（含 272 项宿主测试 + ASan / UBSan）。
- **没有任何 C 编译器**：**27 通过 + 2 明确跳过**，结论行写明跳过原因。

`OHCOBID_ZIG` 是 2026-10-28 加的 —— 在此之前 `find_compiler()` **只找仓库内的
`.codex-build/zig/`**，而那个目录是 gitignored 的，所以**任何 clone 都跑不了原生测试**。
「我本机能跑」和「你 clone 下来能跑」是两件事，这条让后者成立。


---

## 下载与安装

| | |
|---|---|
| **安装包（已签名，装得上）** | [`deliverables/OH-CoBid-Lite-terminal-signed.hap`](deliverables/OH-CoBid-Lite-terminal-signed.hap) · **3,102,301 字节** |
| **sha256** | `7ebf0a41e71056d0399c99bf87a04a7448ecda50738d94b2d55410304a053b9a` |
| **环境** | OpenHarmony 7.0.0.105 / API 26 / x86_64 |
| **装法** | `hdc install -r <hap>` → `aa start -a EntryAbility -b com.ohcobid.lite.terminal` |
| **实测** | `install bundle successfully` + `start ability successfully`（2026-10-29）|
| **替代包** | release 被拒时装 [`…-debug-signed.hap`](deliverables/OH-CoBid-Lite-terminal-debug-signed.hap)（**先 `hdc uninstall`**）|
| **未签名包** | [`…-unsigned.hap`](deliverables/OH-CoBid-Lite-terminal-unsigned.hap)（`ea8b595f…572914`）—— 只用于复现构建 |

从当前源码重建应当逐字节一致（已实测），命令见 [`HAP-INSTALL.md`](deliverables/HAP-INSTALL.md)。

## 常见问题导航

| 问题 | 地址 |
|---|---|
| 用了哪些鸿蒙 API、到哪一层 | [`OHOS-SCOREBOARD`](docs/OHOS-SCOREBOARD.md) |
| 原生层做过什么、踩过什么 | [`NATIVE-TIMELINE`](docs/NATIVE-TIMELINE.md)（总账）|
| **设备侧性能与稳定性实测** | [`DEVICE-PERFORMANCE`](docs/DEVICE-PERFORMANCE.md)（启动 / 内存 / 吞吐 / 断连 / 长时运行）|
| **实现难度具体难在哪** | [`IMPLEMENTATION-DIFFICULTY`](docs/IMPLEMENTATION-DIFFICULTY.md)（114,431 行怎么分布 / 四个真难点 / 四条边界实测）|
| 某个数字怎么来的 | [`NUMBER-PROVENANCE`](docs/NUMBER-PROVENANCE.md) |
| 十条主张的证据对照 | [`CLAIM-EVIDENCE-MATRIX`](docs/CLAIM-EVIDENCE-MATRIX.md) |
| 消融与机制归因 | [`PER-TASK-MATRIX-AND-ABLATION`](docs/PER-TASK-MATRIX-AND-ABLATION.md) |
| 架构图（两张） | [`ARCHITECTURE-TWO-DIAGRAMS`](docs/ARCHITECTURE-TWO-DIAGRAMS.md) |
| 一个完整真实案例 | [`WHY-THIS-WORKS`](docs/WHY-THIS-WORKS.md) |
| 外部评审怎么回的 | [`外部评审意见汇总`](docs/外部评审意见汇总.md) |
| 自己跑一遍 | [`REPRODUCE.md`](REPRODUCE.md)（三条命令，不需要 API 额度）|
| 安装到设备 | [`ohos-app/README-BUILD.md`](ohos-app/README-BUILD.md) |
| 工程与流程细节 | [`OPEN-ITEMS`](docs/OPEN-ITEMS.md)（20 条，每条写清现状与卡点）|
| 术语（漏检 / 协商 / 软总线）| 本文末尾 [术语对照](#术语对照ctrl-f-用这个) |

## 参赛定位

本作品参赛 **2026 开源鸿蒙大学生创新大赛 · 赛道一（系统与技术创新赛道）**。

### 先划边界：我们没有修改框架层

**本作品没有动内核、驱动、系统服务，也没有提交 OpenHarmony 补丁。**
所以这一节**不按「站在栈的哪一层」论高低** —— 调 kit 不等于扩展框架，写 C 也不自动等于系统级创新。

那贡献在哪？**四件能单独核对的事**（逐条展开见 [`作品简介` §一](deliverables/作品简介.md)）：

| # | 贡献 | 为什么调 kit 得不到 | 证据 |
|---|---|---|---|
| **①** | **可复用协议**：`@ohcobid/framework` 被一个**包名故意不同**的独立工程用一行 `file:` 依赖接进去 | 它是与业务无关的协议，不是某个 App 的逻辑 | `ohos-app-reuse-fixture` |
| **②** | **设备生命周期适配**：发现服务必须挂在 `onWindowStageCreate` 之后，否则冷启动时系统直接拒 | 时序由系统决定，改配置绕不过 | `docs/C14-C15-DUAL-EMULATOR-RESULT.md` |
| **③** | **故障语义**：F1–F5 五类，F5 由传输层显式注入且**无条件阻断** | 分类会改变控制流，不注入就等于把网络故障当成「没异议」 | `docs/F5-UNREACHABLE-VS-F3.md` |
| **④** | **执行权限门控**：有未解决的有效异议 → `lock_disputed`，锁不上 | 没有哪个 kit 提供「这次结论允不允许被执行」的判定 | `docs/THREAT-MODEL.md` |

> **④ 的精确措辞**：这是**执行资格的门控**，不是操作系统级沙箱隔离 ——
> 它决定结论能不能被执行，不限制进程能访问什么资源。两者不混用。

**下面这张表说明的是「接得有多宽」，不是「创新有多深」。**
框架包里的 7 个模块，每一个都直接调用鸿蒙**框架层**的 kit：

| 框架域 | 用到的 kit | 在框架包里做什么 |
|---|---|---|
| **分布式服务** | `@kit.DistributedServiceKit` | **设备发现**（`StartDeviceDiscover` 真调用，取本机 deviceId）+ **跨设备传输**（`net.socket` 设备发起的 A→B 连接，VDR 闭环）|
| **网络** | `@kit.NetworkKit` | `net.socket` 双角色 TCP 桥：服务端 + 客户端 |
| **应用框架** | `@ohos.app.ability.*` · `@ohos.abilityAccessCtrl` · `@ohos.router` | `UIAbility` 生命周期、`DISTRIBUTED_DATASYNC` 权限、页面路由 |
| **语言 / UI** | `@kit.ArkTS` · ArkUI · `@ohos.util` | 分帧编解码（`TextEncoder`/`TextDecoder`）、声明式界面 |
| **安全** | `@kit.CryptoArchitectureKit` | **SHA-512** 驱动 MT19937 的种子派生（黄金向量逐位一致）|
| **DFX** | `@kit.PerformanceAnalysisKit` · `@ohos.hilog` · `hiTraceChain` · `hiTraceMeter` | 业务事件上报、`chainId` 贯穿一次协商、真实耗时打点 |
| **基础服务** | `@kit.BasicServicesKit` · `@ohos.resourceManager` | 随包资源读取 |

**合计 17 个 kit、跨 7 个框架域** —— 全部是框架层能力，没有一个是纯应用层 UI 调用。

> **这个数字度量的是「适配广度」**（说明协议不是只在一个 kit 上跑得通），
> **不是「创新程度」的标尺。** 真正的标尺是上面表里那四条能不能被独立核对。
> 同理，下面那一层 C 的 2,941 行度量的是**下沉深度**，也不是创新程度的标尺。

> `abilityConnectionManager`（会话创建）的代码也在框架包里（`SessionHub`），它需要 hichain 互信对端，
> 本轮环境跑不起来，所以**不列入上表的主张**。

框架包对外 5 个出口、7 个模块（传输 / 异议状态机 / Bid 校准 / 协商 / 确定性随机 / 事件 / 日志），
约 **64 KB ArkTS**，被本仓库的 `entry` 模块真实依赖。

### 载体的另一半：应用进程内的 C（同样不是创新层级的论证）

上表说的是「调用框架层 kit」。**在此之上，本作品还往框架 API 之下走了一层** ——
在应用进程里自己写 C，由 ArkTS 通过 NAPI 调过去。这一层在鸿蒙栈里的位置是：

```
别的应用    ArkTS 业务代码
                        ↕  （只调 kit）
框架层      @ohcobid/framework  ← 上表那 17 个 kit 在这一层被调用
                        ↕
原生层      libohcobid_native.so  ← 我们自己写的 C：编解码 / TCP 服务端 / 状态机 / DFX
                        ↕  （NAPI）
系统层      内核 / 驱动 / 系统服务  ← **没有做**，见下方「边界」
```

**为什么这算往下一层**：调用 kit 是本赛道里所有作品都在做的事；
而在同一进程里自己实现编解码、自己 `socket/bind/listen` 跑 `poll` 循环、
自己往 `hilog` 与 `hiAppEvent` 写日志，**是把手伸进了系统调用的那一侧**。

**这一层的设备实测**（x86_64 模拟器 / OpenHarmony 7.0.0.105 / API 26）：

- 编解码 **C 199ns vs ArkTS 6,030ns = 30.3x**（单函数微基准；**端到端 p99 未测**），输出逐字节相同
- 8 连接并发 **22,599 帧/秒**（设备内测，不经 hdc 转发）
- 异议状态机在 C 里跑通，`RESOLVED → OPEN` 被拒
- 原生自己写 hilog（domain `0x0C0B`）与 hiAppEvent（domain `OHCOBID`）

详见 [`NATIVE-LAYER`](docs/NATIVE-LAYER.md) 与 [`DEVICE-PERFORMANCE`](docs/DEVICE-PERFORMANCE.md)。

### 边界：内核 / 驱动 / 系统服务**没有做**

赛道一鼓励的是「内核、驱动、**框架**等底层技术创新」——
本作品落在**框架层**，并且在同一进程里下沉到原生层；**内核、驱动、系统服务不做**。

**这不是取舍，是环境边界**（每一条都有实测记录）：

| 想做的 | 实测结果 |
|---|---|
| 自定义 System Ability | 需要改系统镜像、重编内核，本机没有这条构建链 |
| HDF 驱动 | 同上 |
| 第三方后台服务（`appService`） | 三种写法 + 三条排查（SDK 标注 / API 26 / stage phone）全满足，系统仍报 `Capability not support.` |
| 服务卡片（Form） | **系统支持**（`FormMgr` 在），但工程配置到卡片源文件那一步没打通，已如实记录并回退 |
| 真机验证 | 没有设备 |

三条可核验的框架性证据（协议-传输解耦、六个子包零网络依赖、只读契约可换前端）见
[`FRAMEWORK-LAYER`](docs/FRAMEWORK-LAYER.md)。

**鸿蒙侧的量化证据**：

| 检查 | 命令 | 结果 |
|---|---|---|
| 工程完整性 | `python ohos-app/verify-structure.py` | **105 项**，0 失败 |
| App 与主机接口契约 | `python ohos-app/contract-test.py` | 15 项，0 失败 |
| App 逻辑层真执行 | `node ohos-app/logic-test.mjs` | 10 项，0 失败 |
| 端侧真跑 | `hdc install` / `aa start` | 装机成功、前台运行 |

## 性能

一次协商：单 Agent 5,244 ms，三个 Agent 各自跑 15,534 ms，**全机制 5,083 ms** ——
比多 Agent 方案快约 3 倍，与单 Agent 相当。通信开销 1,475 字节/任务，广播零丢弃。

故障注入实验（预注册判据）：3 类 × 3 次 × 每类 2 条异议 = **18 条异议全部检出**。
（这个数从 `results/fault_injection_v1/verdict.json` 的 `aggregate_c1[*].detected` 求和得到 ——
以前这里写的是「5 次 / 30 条」，与数据不符：那份数据里每类 `runs = 3`。）
明细见 [`PERFORMANCE-STABILITY`](docs/PERFORMANCE-STABILITY.md)。

## 安装

零运行时依赖，Python 3.10 以上即可。

```bash

#只跑测试/演示（推荐）

git clone <本仓库地址> && cd OH-CoBid
python -m pytest -q                # 全量：363 项，约 2 到 3 分钟（本机实测 153 秒；含真实桥接等待，正常）
python -m pytest -q --ignore=tests/test_bridge_channel_evidence.py --ignore=tests/test_robustness.py --ignore=tests/test_l4_gateway_relay.py   # 快集：跳过需要真实等待的 3 个文件，本机实测 53 秒

#当作包安装（开发模式）

pip install -e .

#连测试工具一起装

pip install -e ".[dev]"
```

Windows PowerShell 下若直接跑脚本，先设一次路径：

```powershell
$env:PYTHONPATH = "src"
```

<details>
<summary><b>快速开始</b>（点开）</summary>



```bash

# 一次协商怎么跑完（零凭据、秒级）

python tools/demo_g3.py

# 看一条异议的生命周期（离线、不调模型）

python tools/demo_vdr.py

```

> **⚠️ RC2 那个包里的演示，别当当前状态读。**
> `deliverables/converged-submission-rc2/demo/run_demo.py` 能跑，
> 但它打印的 `BOUNDARY` 一行是 **RC2 冻结快照当时**的口径 ——
> 里面写着「native 端到端执行尚未被证明 | 正式 L4 run 未启动」，**这两句今天已经不成立**。
>
> 那个包整体是**冻结快照**（`RC2-FROZEN.json` 里有哈希），所以**不去改它**；
> 但**当前状态的演示用上面那两条**（`demo_g3.py` / `demo_vdr.py`）。
> 想跑 RC2 的演示也可以：`cd deliverables/converged-submission-rc2 && python demo/run_demo.py --mode A`。

只读控制台（数据来自仓库内已有 JSON，不重跑实验）：

```bash
python tools/dashboard_server.py        # v1
python tools/dashboard_v2_server.py     # v2（展示层升级版）
```


</details>

## 战绩

| 数字 | 是什么 | 证据 |
|---|---|---|
| **24 / 24** | 只读闭包审计 R1 到 R11 全过。真实模型上走完一次完整自主生命周期：全部必需任务 DONE，进入终态 `PROJECT SUCCESS`，且只提交一次 | [`engine/EVIDENCE-RUNS/r191/closure-24of24.log`](engine/EVIDENCE-RUNS/r191/closure-24of24.log) |
| **900** | 30 个任务、5 个种子、6 种方法，`deepseek-chat`，`temperature = 0`；按任务聚合，配对 bootstrap + Bonferroni 校正 | [`RC2-EXPERIMENT-CLAIMS.md`](deliverables/converged-submission-rc2/docs/RC2-EXPERIMENT-CLAIMS.md) |
| **1 对 6** | 同样的成功率，G3 一个任务调一次模型，一轮 Debate 调六次 | 同上主结果表 |
| **170.0 对 1413.4** | 平均 tokens，G3 约为 G2 Debate 的 **1/8** | 同上主结果表 |
| **0.9333 提升到 1.0000** | 冷启动死锁修复前后：修复前 30 个任务、2 个种子共 60 次任务全被同一个 Agent 抢走，修完参与分布正常 | 同上 |
| **鸿蒙端已实际运行** | **原生 ArkTS 应用**（ArkUI + `@ohos.net.http`，无 WebView）**依次真编、装机、前台运行**在 **OpenHarmony 7.0.0.105(26.0.0) 鸿蒙镜像**（`hdc list targets` = `127.0.0.1:5555`；`aa dump` = `state #FOREGROUND`）。功能：连接主机只读控制台、看 Transport / Agent 拓扑 / Consensus·Lock、一键拉**服务端访问留证**、**离线演示**（随包真实快照 + 六行真实对比条）、**发起一次协商**（需主机 `--allow-run`，二次确认，主机侧留审计）。工程自检：结构 **87** · 契约 **15** · 逻辑 **10** 全绿；`canonical pytest -q` **709 passed** | [`DEVICE-RUN-EVIDENCE.md`](deliverables/converged-submission-rc2/DEVICE-RUN-EVIDENCE.md) · [`evidence/harmonyos-offline-demo.png`](deliverables/converged-submission-rc2/evidence/harmonyos-offline-demo.png) · [`evidence/`](deliverables/converged-submission-rc2/evidence) |
| **跨设备证据 ①：原生双模拟器**（链路是 **TCP 桥**，**不是** DSoftBus） | 两个 OpenHarmony 模拟器各装一份原生 App，**设备 A 自己发起 `connect`** 到 B；对端结论与独立 Python 验算 **`diff_count = 0`** | [`results/cross-node-agent-result.json`](results/cross-node-agent-result.json) |
| **跨设备证据 ②：QEMU 兼容栈**（链路是**真 DSoftBus**，但端点**不是**原生 App） | hichain 互信 + CoAP 发现 + 定向投递；**4 条 / 808 字节 / `broadcast_drops = 0`**，`criteria_passed = true` | [`results/l4-dsoftbus-formal-20261006.json`](results/l4-dsoftbus-formal-20261006.json) · [`adapters/ohos/evidence/qemu-runs/`](adapters/ohos/evidence/qemu-runs) |
| **⚠️ 这两条拼不成一句话** | **没有任何一条同时满足「两端都是原生 App」且「链路是 DSoftBus」**。缺的正是这个交叉点。逐条边界见 [`CROSS-DEVICE-CLAIMS.md`](docs/CROSS-DEVICE-CLAIMS.md) | 同上 |

主结果表。**同一批 900 次有两套配置，两套都列，不挑**：

| 方法 | 成功率<br>(exploration **开**) | 成功率<br>(exploration **关**) | **未被发现的错误率** | LLM 调用 | 平均 tokens |
|---|---|---|---|---|---|
| G0 单 Agent | 0.933 | 0.933 | 0.067 | 1 | 129.1 |
| G1 独立多 Agent | 0.927 | 0.933 | 0.073 | 3 | 522.5 |
| G2 Debate（1 轮） | 1.000 | 0.987 | 0.000 | 6 | 1413.4 |
| **G3 OH-CoBid** | **1.000** | **0.933** | **0.000** | **1** | **170.0** |
| G3 关掉交叉检查 | 1.000 | 0.933 | **0.067**（关的那版）| 1 | 170.0 |

> **这张表要横着读，不是竖着读。三条必须一起说：**
>
> 1. **成功率上我们没有优势。** exploration 关的那版 G3 = 0.933，**与单 Agent 持平**；
>    开的那版 1.000 是探索配额的功劳（关掉校准 `no_calibration` 就回到 0.933）。
>    **把 1.000 单独拿出来当卖点是挑数据，我们不做。**
> 2. **真正的差异在「未被发现的错误率」：0.000 对 0.067。**
>    而且这一格**在 explore 开的那版里看不出**（关掉交叉检查也是 0.000）——
>    因为探索配额让每个 Agent 都上场，那两个错误本来就被校准抓住了。
>    **交叉检查的价值要看 explore 关的那版：0.067 -> 0.000。**
> 3. **成本是唯一在两个版本里都稳定的优势**：1 次调用对 6 次、170 对 1,413 tokens。
>
> 所以准确的说法是：**「同等成功率下把调用压到 1 次，并让错答不进执行」**，
> 不是「成功率更高」。归因细节见 `docs/ATTRIBUTION.md`。

> ### ⚠️ **独立单位是 30 道题，不是 900 次**
>
> 900 = **30 题 × 5 seed × 6 方法**。5 个种子测的是**同一道题上的稳定性**，
> 不是 30 个独立样本之外的另外 870 个。
>
> **⇒ 配对检验的样本量是 n = 30（按题目聚合），不是 900。**
> 任何把它写成「900 个样本」的说法都会把显著性算高 —— 我们不做这种算法。
>
> 同理，**异构实验只有 n = 20**（McNemar p = 0.2188，**不显著**），
> 它只是「异构可行」的可行性证据，不是「异构更好」的结论。

> 主结果表（900 次运行、5 seed）出自 `results/real_5seeds_explore.json` 与 `results/real_5seeds_main.json`，
> 两份都在仓库里。另有一套 180 次运行的管线复现数据，出处见 [`docs/NUMBER-PROVENANCE.md`](docs/NUMBER-PROVENANCE.md)。

### 自证校验器：**不读标准答案**的那一路，真实数据上的覆盖率

上面那张主结果表里，「错答进入执行 = 0」走的是 `run_validator(..., expected)` ——
**评分器用的是同一个函数**，所以那个 0 是**结构性保证**，不是检出能力（见文末「我们没做到的」）。

真正衡量检出能力的，是一个**完全不读 `expected`** 的校验器：
它只用题目自带的约束（物品表、容量、方程组）**重算**一遍再比。

| 数据集 | 覆盖率 | 其中错误 | **抓住** | **假杀** | 正确样本 |
|---|---|---|---:|---:|---:|
| **15 题易集**（468 条）| **466/468 = 99.6%** | 60 | **60/60** | **0** | 406 |
| **20 题难集**（360 条）| **142/360 = 39.4%** | 137 | **136/137** | **0** | 5 |

**三条必须一起说**：

1. **易集覆盖 99.6%、406 条正确答案 0 假杀** —— 校验器可用的直接证据；
2. **难集只覆盖 39.4%** —— 剩下 60% 诚实标 `unprovable`（形状判不了就不判），
   这比硬判可信；137 条错误抓住 136（漏 1）；
3. **两个数据集假杀都是 0** —— 假杀比漏检致命，它会把正确答案判成错。

```bash
python tools/replay_self_prove.py     # 零 API 调用、零凭据
```

### 难度提上来之后

我们另做了一套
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

1. **全机制的定位是「最便宜 + 错不上路」**：**157.8 tokens / 1.00 次调用 / 5,083 ms**，
   与单 Agent 持平（157.7 / 1.00 / 5,244 ms）；而 Debate 要 **1,901 tokens、6 次调用、31.6 s**。
   **同样一件事，成本是 Debate 的 1/12。**
2. **错误拦截是流程保证**：全机制三个种子都是 **0.0000** —— **有错即 `lock_disputed`，不会静默放行**。
   另有一个**不读标准答案、只用任务约束重推**的独立校验器，在合成任务上实测：
   可判 60 条与评分器 **100% 一致**，把答案改坏后 **抓 985 / 漏 0** ——
   [`docs/SELF-PROVING-EXPERIMENT.md`](docs/SELF-PROVING-EXPERIMENT.md)。
3. **成功率提升的归因**：0.9333 → 1.0000 来自**历史校准**，关掉校准（`G3_no_calibration`）回到基线。
   逐项拆解见 [`docs/PER-TASK-MATRIX-AND-ABLATION.md`](docs/PER-TASK-MATRIX-AND-ABLATION.md)。

成本上，全机制 tokens 与单 Agent 持平（157.8 对 157.7），而独立多 Agent 要多花 **3.6 倍** tokens、
**3.05 倍**时间。


### 检测能力：校验器强度是可以测出来的

「有错必被拦」是流程保证；**能拦下多少种错，由校验器强度决定** —— 这是我们实测的一个量：

| 单元（`results/validator_strength_v1/`） | 在环校验器通过率 | 真值正确率 | **gap** |
|---|---|---|---|
| `ill_posed` / **base**（在环用弱校验器） | **1.0** | **0.333** | **0.667 —— 2/3 的错误直接进 Lock** |
| `ill_posed` / **truth**（加真值复校） | **0.333** | — | 真值复校把错误拦在门外 |

**这张表的价值在于它把「检测能力」变成了可观测的量**：弱校验器 gap 0.667，加强之后降到 0.333。
这正是我们把「判定从模型手里拿走」的理由 —— 校验器弱，门就是漏的；校验器强，门才关得住。

**G2 的成功率最高（0.4833），但贵 12 倍**（1,901 vs 158 tokens、6 vs 1 次调用、31.6s vs 5.1s）。
**G3 的定位是「最便宜 + 错不上路」** —— 完整五组对比见 [`docs/HARD20-FIVE-ARM.md`](docs/HARD20-FIVE-ARM.md)。

完整数据见 [`results/hard-20-ANALYSIS-3SEED.md`](results/hard-20-ANALYSIS-3SEED.md)。

## 机制归因（四组消融，真实模型）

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

**结论（3 seed 复现）：交叉检查的作用是「让错的被拦下」。** 关掉它，错误不再被拦成 `lock_disputed`、会直接进入执行；开着时全部被拦下 —— 这就是 `0.1333 → 0.0000` 的来源。
`exploration`（探索）与历史校准在本子集上**无差异**。代价 **+8.2 tokens（约 +7.5%）**、调用仍为 **1 次**
（对比 `G1`：1 次对 3 次、117.2 对 531.7 tokens，约 1/4.5）。

> **同一批 900 次有 exploration 开 / 关两个版本**：开（`real_5seeds_explore`）G3 = **1.0000**，
> 关（`real_5seeds_main`）G3 = 0.9333。差别全部来自 exploration 开关 ——
> 见 [`docs/MAIN-EXPERIMENT-TWO-RUNS.md`](docs/MAIN-EXPERIMENT-TWO-RUNS.md)。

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

## 创新点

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

<details>
<summary><b>其余工程细节（不在首屏展开）</b>（点开）</summary>



首屏只讲四个机制创新（反对闭环 / 异构认知 / 两套权限 / 协议解耦）。
资源锁、回放保真、指纹锁、计量纪律等实现细节统一收在 [`docs/IMPLEMENTATION-NOTES.md`](docs/IMPLEMENTATION-NOTES.md)，它们**是工程基本功，不当作创新点**。

（原「十六个硬点」整段已移入上述文档，内容一字未删。）


</details>

## 异质认知：让它们「不同」，而不是让它们「都同意」

> **2026-10-25 更新：异构实验已跑完**（20 题，`agent_A=deepseek-chat` / `agent_B=glm-5.3-flash` / `agent_C=gpt-6-sol`）。
> 主实验那 900 次仍是同构的（三个 Agent 全 `deepseek-chat`）；异构是**单独一批对照**。
> 完整数据：[`docs/HETEROGENEITY-RESULT.md`](docs/HETEROGENEITY-RESULT.md)

### 三组数字

**① 认知差异是真实的**

| 三个 Agent 的答案 | 异构（deepseek+glm+gpt）| 同构（3 × deepseek）|
|---|---|---|
| **三家全同** | **3 题** | **10 题** |
| **三家全不同** | **9 题** | **4 题** |

⇒ 不同训练数据的模型**在同一批题上给出了不同的答案**（分布事实，非因果主张），不是话术。

**② 异构提升了正确率**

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
异议由规则校验器产生，**不多花模型调用**：实测 `mean_llm_calls = 1.00`。
> 延迟对比见 [`docs/PERFORMANCE-STABILITY.md`](docs/PERFORMANCE-STABILITY.md)。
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
| 缓存命中率 | 供应商未返回该字段，就记为 `unknown`，不填数 |
| token | 只给表格与来源，不给百分比 |
| 主实验 | 900 次运行在 loopback 上完成，跨设备能力由冻结的桥单独主张 |

## 仓库地图

| 位置 | 内容 |
|---|---|
| [`ENGINE-OVERVIEW.md`](ENGINE-OVERVIEW.md) | 引擎一页说明（机制、证据、边界） |
| [`engine/`](engine) | 引擎全量：源码、测试、报告、[`competition-delivery/`](engine/competition-delivery)、[`competition-evidence-audit/`](engine/competition-evidence-audit)、[`results/`](engine/results) |
| [`deliverables/converged-submission-rc2/`](deliverables/converged-submission-rc2) | **RC2 冻结快照（历史，不是当前交付物）** —— 当前交付物是本目录下的 `*.md`。快照口径见 [`SUBMISSION-INDEX.md`](deliverables/converged-submission-rc2/SUBMISSION-INDEX.md) |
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

<details>
<summary><b>配置</b>（点开）</summary>



想接真实模型时才需要配置。复制 `.env.example` 为 `.env`，填三个键：

| 键 | 用途 |
|---|---|
| `DEEPSEEK_API_KEY` | 模型访问凭据（**不要提交到仓库**） |
| `OHCOBID_LLM_BASE_URL` | 模型网关地址（可指向自建中转） |
| `OHCOBID_LLM_MODEL` | 模型名 |

不配也能跑：上面「快速开始」里的演示与测试全部离线，`provider_calls = 0`。


</details>

<details>
<summary><b>项目结构</b>（点开）</summary>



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


</details>

<details>
<summary><b>文档索引</b>（点开）</summary>



修订记录见 [`CHANGELOG.md`](CHANGELOG.md)。这里是精选入口；**完整文档索引（35 篇）见 [`docs/README.md`](docs/README.md)**。

| 文档 | 看什么 |
|---|---|
| [REPO-INTRO.md](docs/REPO-INTRO.md) | 仓库介绍（一句话 / 短版 / 长版 / 关键词） |
| [ENGINE-OVERVIEW.md](ENGINE-OVERVIEW.md) | 引擎一页说明 |
| [docs/architecture.md](docs/architecture.md) | 系统结构 |
| [docs/protocol.md](docs/protocol.md) | 协商协议 |
| [docs/experiment_spec.md](docs/experiment_spec.md) | 实验规格（怎么跑的 900 次） |
| [docs/execution_status.md](docs/execution_status.md) | 执行状态板（含 L3/L4 复现记录） |
| [docs/使用手册.md](docs/使用手册.md) | 完整操作手册 |
| [docs/retrospective.md](docs/retrospective.md) | 复盘 |
| [docs/通信底座冻结-v1.0.md](docs/通信底座冻结-v1.0.md) | 通信底座冻结说明 |
| [docs/ohos_native_design.md](docs/ohos_native_design.md) | OpenHarmony 侧设计 |
| [engine/0-1A-Token-Accounting.md](engine/0-1A-Token-Accounting.md) | token 计量层与数据分级纪律 |
| [engine/0-1B-Token-Budget-Shadow.md](engine/0-1B-Token-Budget-Shadow.md) | 影子预算 |
| [engine/P0-可恢复Run.md](engine/P0-可恢复Run.md) | 可恢复 run |
| [engine/P1A-Plan-Lock-DAG.md](engine/P1A-Plan-Lock-DAG.md) | 计划锁定到 DAG |
| [engine/P1D-交叉验收.md](engine/P1D-交叉验收.md) | 交叉验收 |
| [deliverables/converged-submission-rc2/SUBMISSION-INDEX.md](deliverables/converged-submission-rc2/SUBMISSION-INDEX.md) | 提交面单源口径 |


</details>

## 复现实验与校验

仓库自带证据校验器，它们不改任何东西，只检查：

```bash
python tools/check_submission.py            提交材料自检
python tools/check_l4_evidence.py           L4 证据自检
python tools/check_evidence_citations.py    证据引用自检
python tools/check_claim_consistency.py   对外表述一致性（0 处冲突）
python tools/verify_headline_numbers.py    首屏 12 个数字逐条从原始文件重算
pwsh -File tools/run_artifact_checks.ps1        产物检查（含演示稿主张核验）
```

QEMU 侧复现步骤（起两节点 → 重建信任 → L3 自检 → 正式 L4）见
[`deliverables/converged-submission-rc2/docs/RC2-OHOS-L4-PREREQUISITES.md`](deliverables/converged-submission-rc2/docs/RC2-OHOS-L4-PREREQUISITES.md)；
主实验的配置与判定见 [`docs/experiment_spec.md`](docs/experiment_spec.md)。

<details>
<summary><b>更多</b>（点开）</summary>



路线图 [`docs/ROADMAP.md`](docs/ROADMAP.md) · 常见问题 [`docs/FAQ.md`](docs/FAQ.md) · 参与与反馈 [`CONTRIBUTING.md`](CONTRIBUTING.md) · 修订记录 [`CHANGELOG.md`](CHANGELOG.md)


</details>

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

<details>
<summary><b>测试口径：两个测试集合</b>（点开）</summary>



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

# 口径与算法

> 上面是能力；这一节是**边界**。放在文末不是藏，是因为它要在你了解能力之后才有意义。


</details>

<details>
<summary><b>鸿蒙端</b>（点开）</summary>



**鸿蒙端定位**：协商在主机侧运行，鸿蒙端是**交互控制台 + 分布式传输通道**；已装机、前台运行、请求往返、界面刷新全链路实测。适配能力的五格证据见 [`docs/ADAPTATION-EVIDENCE.md`](docs/ADAPTATION-EVIDENCE.md)。


**界面状态刷新**：定位到根因（ArkUI 的 `@Builder` 用值参数时父组件状态变化不重建），
改成传对象后修复，并用真实点击验证 —— 点击后界面从「未连接」变成「已连接 · 469 字节」。实测日志：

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


</details>

## 六个数字怎么算出来的

评委最常追问的就是这几个数。这里直接给算法：

| 数 | 怎么算的 |
|---|---|
| **漏检 0.0000** | 判定与评分共用同一套规则 ⇒ 这个数由**结构保证**。另有**独立的校验器**（不读标准答案、只用任务约束重推）在本项目合成任务上跑过：可判 60 条 **100% 与评分器一致**、把答案改坏后**抓 985 / 漏 0** —— [`docs/SELF-PROVING-EXPERIMENT.md`](docs/SELF-PROVING-EXPERIMENT.md) |
| **成功率 0.9333** | 关掉交叉检查也是 0.9333。**交叉检查的价值不在成功率，在于「错误答案不被放行」**（`0/20` 对 `约10/20`）——这正是本文开头那张表第 3、4 行 |
| **G3 的定位** | 省调用：**1 次 vs 6 次**、**170.0 vs 1413.4 tokens**。准确率上与多数投票同档；异构场景（`deepseek`+`glm`+`gpt`）下多数投票更准，我们在 [`docs/HETEROGENEITY-RESULT.md`](docs/HETEROGENEITY-RESULT.md) 里如实写了 —— 这条边界不影响「省 6 倍调用而不放松门控」这个主张 |
| **跨设备验证到了哪一层** | **桥级传输层已验证**：设备发起的 A→B 连接、VDR 闭环、`diff_count=0`（见下 3b 行）。Agent 级跨节点走本地 TCP 网关 |
| **部署环境** | OpenHarmony **7.0.0.105 / API 26 / x86_64**。装机、启动、前台运行、请求回传、界面更新，全链路有 hdc 原文与截图 |
| **外部基准的范围** | GSM8K n=20 单 seed，覆盖**数学类** —— 它是外部参照，不是主结论来源；主结论在 900 次主实验与 ablation 上 |

## 术语对照（Ctrl+F 用这个）

同一个概念在本仓库里有几种写法，**搜哪一个都能找到**，先在这里对齐：

| 你可能会搜 | 本仓库的写法 | 一句话定义 |
|---|---|---|
| **漏检** / 漏检率 | **未被发现的错误率**（代码里 `undetected_error_rate`）| 模型答错、而系统没有拦下的比例 |
| 漏检 / 未检出（分母版）| `undetected_error_ratio` | 同上，但分母是**错误数**而不是全部运行；两个口径都标了出处 |
| 协商 / 谈判 | **协商** | 三个 Agent 各自出结论、互相提异议，走到 lock 或 lock_disputed |
| 软总线 | **DSoftBus** | OpenHarmony 的分布式通信能力；本项目在 ArkTS 侧直调其管理 API |
| 真机 | **真机** | 物理鸿蒙设备。本仓库实测在 **x86_64 / OpenHarmony 7.0.0.105** 环境完成 |

**搜「漏检」= 搜「未被发现错误率」= 搜「undetected」，指的是同一件事。**

## 演进路线

完整清单在 [`docs/OPEN-ITEMS.md`](docs/OPEN-ITEMS.md)：**20 条**，每条都写「谁发现、现状、卡在哪」。
**这个文件本身是工程强度的一部分** —— 一份能列出自己 14 个缺口、并逐条写清卡在哪的清单，
比一份「什么都没有问题」的清单更可信。
