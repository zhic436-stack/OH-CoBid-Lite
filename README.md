<div align="center">

<img src="docs/assets/banner.png" alt="OH-CoBid" width="100%">

# OH-CoBid-Lite

**面向 OpenHarmony 分布式环境的可信多 Agent 自主协商系统**

`OpenHarmony 7.0` · `ArkTS` · `Python` · `C` · `Apache-2.0`

> **多个 Agent 可以达成一致 —— 我们解决「达成一致之后，凭什么可以执行」。**

</div>

---

## 研究问题

多个大模型 Agent 共享上下文讨论同一问题时，**会迅速收敛到同一个答案**。
交叉检查因此形同虚设：三个 Agent 说同一句话，不是「互相验证」，是**一个人说三遍**。

这是分布式系统里最古老的一个假设失效：**多数一致 ≠ 正确**。
只不过这一次，失效的原因是**参与者失去了多样性**，而不是有人作恶 ——
**而它失效的代价是「错的被执行」。**

所以我们要做的不是「让多个 Agent 讨论」，
而是让**异议**具备「可验证、可追踪、可约束最终执行」的生命周期。

---

## 三项核心创新

| | 创新 | 一句话 | 代码 |
|---|---|---|---|
| **1** | **多 Agent 自主协商** | 按能力与成本竞价协调，不是把多个模型串起来当一个用 | `src/ohcobid/agents/` · `Bidding.ets` |
| **2** | **证据驱动的异议治理** | VDR 管理异议生命周期；**「放弃」≠「解决」**；高严重度不可验证 ⇒ `SUSPENDED` 暂缓 | `src/ohcobid/protocol/vdr.py` |
| **3** | **跨实现行为一致性** | Python / ArkTS / C 三套状态机，**迁移规则 + 行为语义**两层一致 | `vdr.py` · `VdrStateMachine.ets` · `vdr_state.c` |

<sub>与常见多 Agent 协商方式的逐维机制差异（含**「这个机制没有带来什么」**）→ [`docs/architecture/INNOVATION-COMPARISON.md`](docs/architecture/INNOVATION-COMPARISON.md)</sub>

---

## 主要结果

### 主结果表：900 次运行

<sub>30 题 × 5 seed × 6 方法，`deepseek-chat`，`temperature = 0`。**同一批 900 次有两套配置，两套都列，不挑。**</sub>

| 方法 | 成功率<br>(exploration **开**) | 成功率<br>(exploration **关**) | **未被发现的错误率** | LLM 调用 | 平均 tokens |
|---|---:|---:|---:|---:|---:|
| G0 单 Agent | 0.933 | 0.933 | 0.067 | 1 | 129.1 |
| G1 独立多 Agent | 0.927 | 0.933 | 0.073 | 3 | 522.5 |
| G2 Debate（1 轮） | 1.000 | 0.987 | 0.000 | 6 | 1,413.4 |
| **G3 OH-CoBid** | **1.000** | **0.933** | **0.000** | **1** | **170.0** |
| G3 关掉交叉检查 | 1.000 | 0.933 | **0.067**（关的那版）| 1 | 170.0 |

> ### 这张表要横着读，不是竖着读
>
> **① 成功率上我们没有优势。** exploration 关的那版 G3 = 0.933，**与单 Agent 持平**；
> 开的那版 1.000 是探索配额的功劳（关掉校准就回到 0.933）。
> **把 1.000 单独拿出来当卖点是挑数据，我们不做。**
>
> **② 真正的差异在「未被发现的错误率」：0.000 对 0.067。**
> 而且这一格**在 explore 开的那版里看不出**（关掉交叉检查也是 0.000）——
> 因为探索配额让每个 Agent 都上场，那两个错误本来就被校准抓住了。
> **交叉检查的价值要看 explore 关的那版：0.067 → 0.000。**
>
> **③ 成本是唯一在两个版本里都稳定的优势**：1 次调用对 6 次、170 对 1,413 tokens。
>
> **⇒ 准确的说法是「同等成功率下把调用压到 1 次，并让错答不进执行」，不是「成功率更高」。**

> ### ⚠️ 独立单位是 30 道题，不是 900 次
>
> 900 = **30 题 × 5 seed × 6 方法**。5 个种子测的是**同一道题上的稳定性**，
> 不是 30 个独立样本之外的另外 870 个。
> **⇒ 配对检验的样本量是 n = 30（按题目聚合），不是 900。**
> 任何把它写成「900 个样本」的说法都会把显著性算高 —— 我们不做这种算法。

### 难集：20 道多步推理题，300 次运行

| 方法 | 成功率 | **未被发现的错误率**（s1 / s2 / s3） | 平均 tokens | 平均调用 | 单任务耗时 |
|---|---:|---|---:|---:|---:|
| `G0_single` | 0.40 | **0.65 / 0.55 / 0.60** | 157.7 | 1.00 | 5,244 ms |
| `G1_independent` | 0.40 | **0.60 / 0.60 / 0.60** | 567.6 | 3.00 | 15,534 ms |
| `G2_debate` | **0.483** | 0.517 | **1,901.3** | **6.00** | **31,603 ms** |
| **`G3_ohcobid_full`** | 0.40 | **0.0000 / 0.0000 / 0.0000** | **157.8** | **1.00** | **5,083 ms** |
| `G3_no_cross_check` | 0.40 | **0.60 / 0.55 / 0.65** | 157.8 | 1.00 | 5,018 ms |

> **全机制的定位是「最便宜 + 错不上路」**：157.8 tokens / 1.00 次调用 / 5,083 ms，
> 与单 Agent 持平；而 Debate 要 1,901 tokens、6 次调用、31.6 s —— **成本是 Debate 的 1/12**。
> **错误拦截是流程保证**：三个种子都是 **0.0000**，有错即 `lock_disputed`，不会静默放行。

### 端侧自证：**不读标准答案**的那一路

上面「错答进入执行 = 0」走的是 `run_validator(..., expected)` —— **评分器用的是同一个 `run_validator`**，
所以那个 0 是**结构保证**（同函数自证），**不构成检测能力**。
真正衡量检出能力的，是一个**完全不读 `expected`** 的校验器：只用题目自带的约束**重算**一遍再比。

| 数据集 | 覆盖率 | 其中错误 | **抓住** | **假杀** | 正确样本 |
|---|---|---:|---:|---:|---:|
| **15 题易集**（468 条）| **466/468 = 99.6%** | 60 | **60/60** | **0** | 406 |
| **20 题难集**（360 条）| **142/360 = 39.4%** | 137 | **136/137** | **0** | 5 |

> **三条必须一起说**：易集覆盖 99.6%、406 条正确样本 **0 假杀**；难集只覆盖 **39.4%**，
> 剩下 60% 诚实标 `unprovable`（判不了就不判）；**两个数据集假杀都是 0**（假杀比漏检致命）。

```bash
python tools/replay_self_prove.py     # 零 API 调用、零凭据
```

---

## 三个机制证据

| 证据 | 结论 | 复现 |
|---|---|---|
| **跨语言行为一致性** | 5 组生命周期输入 × 3 套实现 = **15 条全过**。修复前 ArkTS 与 C **各 4 条红** —— 它们的锁判定看当前状态而非历史，**导致归档后绕过锁定** | [`tests/test_vdr_behavior_conformance.py`](tests/test_vdr_behavior_conformance.py) |
| **并发原子性** | **10,000 轮零静默损坏**。变异测试：去掉锁后 10,000 轮出现 **298 次**损坏 | [`tests/test_concurrency_consistency.py`](tests/test_concurrency_consistency.py) |
| **异议不可绕过** | 归档**不解除**阻断（只有 `exit_reason == resolved` 才放行）；`SUSPENDED` 不能被归档绕过、不能被预算耗尽解除 | [`tests/test_vdr_lock_gate.py`](tests/test_vdr_lock_gate.py) · [`tests/test_suspended_objection.py`](tests/test_suspended_objection.py) |

<details>
<summary><b>三个数字，各有口径，<u>不可相加</u></b></summary>

| 数字 | 是什么 | 怎么算 |
|---:|---|---|
| **272** | 原生 C 宿主测试（**3 个二进制**：76 + 89 + 107）| `python tools/test_native_host.py` |
| **889** | pytest 收集的测试项（75 个测试文件）| `pytest tests/ --collect-only -q` |
| **48** | 自动化闸门（47 项检查 + 1 次全量测试）| `python tools/check_gate_count.py` |

**⇒ 三者统计对象不同，任何相加都是错的。**
「48 项闸门通过」也**不等于**「48 个测试通过」—— 闸门里最后一项**就是**跑全量测试。

</details>

---

## 系统实现边界

**四层，状态各不相同 —— 不能合成一句话。**

| 层级 | 状态 |
|---|---|
| **原生 OpenHarmony App（模拟器）** | ✅ 真编译、真安装、真前台（`install bundle successfully` → `#FOREGROUND`）|
| **DSoftBus 兼容栈（QEMU 双节点）** | ✅ **配对 + 会话 + 双向收发全链路 `ok: true`** —— [`l3-report.json`](adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json) |
| **原生 App 之间的 DSoftBus** | ❌ **没做成**（那个交叉点）|
| **跨设备协商（另一条路）** | ✅ 走 **TCP 桥**，`diff_count = 0` —— **与 DSoftBus 不是同一件事** |

```
① 原生 App ↔ 原生 App      端点对，但走 TCP 桥      → 链路不是 DSoftBus
② 兼容栈节点 ↔ 兼容栈节点   链路对（真 DSoftBus）    → 端点不是原生 App
③ 原生 App ↔ 原生 App 走 DSoftBus   ← 缺的是这个
```

> **两条各自成立，但拼不成 ③。这是我们不声称的东西。**
>
> DSoftBus 那次的环境是 `openEuler Embedded 22.03 + DSoftBus 3.1` 的两个 QEMU 节点，
> 私网 `192.168.10.0/24` 互通 —— **是兼容评估环境，不是 OpenHarmony 硬件。**

### 三处必须一起说的边界（都有数据）

| 边界 | 实测 |
|---|---|
| 外部基准上我们**不赢** | GSM8K n=20 单 seed：G3 **0.75 < G1 0.80** |
| 难题集上**成功率不占优** | G3 成功率 **0.40 = 单 Agent**，赢的是「错答不进执行」（**0.0000** 对 0.60/0.55/0.65）|
| 异构**没有显著性** | n=20，McNemar **p = 0.2188** —— 只能说「可行」，不能说「更好」|

**⇒ 说小了是诚实；说大了，上面三行会当场把它打回来。**

逐条边界与四种网络模式的原始日志 → [`docs/OPEN-ITEMS.md`](docs/OPEN-ITEMS.md)（未修表 **20 条**）

---

## 原生层：C 代码在设备上真跑

应用进程里自己写了 **2,941 行 C**（在 NAPI 之下），承担**通信数据面**与**安全门控状态机**。

| 做了什么 | 数字 | 证据 |
|---|---|---|
| **分帧编解码下沉到 C** | 同一帧 **C 199 ns vs ArkTS 6,030 ns = 30.3x**（纯分帧微基准，不含 JSON/NAPI/socket）| [`docs/architecture/NATIVE-LAYER.md`](docs/architecture/NATIVE-LAYER.md) |
| **TCP 服务端在 C 里** | 自己 `socket/bind/listen` + `poll` 循环 | 同上 |
| **异议状态机下沉到 C** | `OPEN→…→RESOLVED` 在原生层走通；`RESOLVED→OPEN` 被拒 | 同上 |
| **并发吞吐** | 设备上 8 连接 × 200 帧 = **22,599 帧/秒** | 同上 |
| **测试** | **272 项宿主测试**（不需要 SDK / 模拟器，秒级）+ 过 ASan/UBSan | `tools/test_native_host.py` |

> **边界要说准**：**LLM 生成答案**在主机侧（端侧没有 API key，密钥不该进 HAP）；
> 但**判定与门控**在设备上 —— 投标 / 校准 / 分配 / VDR 状态机，以及
> **端侧用规则校验器判答案、并产出带证书的异议**（`AnswerValidator.ets` / `Negotiation.ets`）。

---

## 异构：让它们「不同」，而不是让它们「都同意」

**① 认知差异是真实的**

| 三个 Agent 的答案 | 异构（deepseek+glm+gpt）| 同构（3 × deepseek）|
|---|---|---|
| **三家全同** | **3 题** | **10 题** |
| **三家全不同** | **9 题** | **4 题** |

**② 异构提升了正确率（但不显著）**

| 组 | 成功率 |
|---|---|
| 同构 G3 | 0.4000（8/20）|
| **异构 G3** | **0.6000（12/20）** |

净 **+4 题**；**McNemar p = 0.2188，不显著**（n=20）。

**③ 换成「执行且错误」这个口径，价差出来了**

| 指标 | G1 三模型投票 | G3 我们的机制 |
|---|---|---|
| 答案正确 | **15/20 = 0.75** | 12/20 = 0.60 |
| **★ 执行且错误** | **5/20 = 0.25** | **0/20 = 0.00** |
| 被拦下（无决策）| 0/20 | **8/20 = 0.40** |

> **G1 更会「答对」，G3 更会「不把错的执行」。**
> 哪个更好，取决于「答错被执行」和「暂时没答案」哪个代价大 —— **这个问题我们不替评委回答。**

三个硬约束，都写在代码里，不是提示词里的建议：**同轮批评者互不可见** ·
**强制异构模型家族** · **异议必须带证据，没证据的反对不生效**。

---

## 同样的活，更少的 token

省 token 是三层工程，不是喊口号：

1. **少调用** —— 一个任务一次模型调用（G3 = 1 次），比一轮 Debate 的 6 次少 5 次；
2. **能不出网就不出网** —— 调度层 memo 复用，命中一次就是**一次 0 token 的调用**；
3. **不破坏供应商的前缀缓存** —— 从**不把已发过的上下文挖掉重写**。

> 市面上爱写「缓存命中率 XX%」。我们写不了 —— 供应商在现有 15 次调用里**一次都没返回**
> `cached_tokens`，所以这一项在我们的报告里是 `unknown`，**不是 0，也不是 95%**。
> 引擎的纪律是：`fact` / `computed` / `estimated` 三级分开，供应商不给就写 `unknown`。

---

## 从哪读起

| 你是 | 打开这个 | 里面有什么 |
|---|---|---|
| **评委 · 五分钟走查** | [`docs/review/FINAL-JUDGE-REVIEW.md`](docs/review/FINAL-JUDGE-REVIEW.md) | 按时间轴的自我压力测试 + 打分 + 问题清单 |
| **要核每个数** | [`docs/review/COMPETITION-EVIDENCE-MATRIX.md`](docs/review/COMPETITION-EVIDENCE-MATRIX.md) | 七个评审维度，每格指到文件 / 命令 / 原始数据 |
| **现场演示** | [`docs/guide/DEMO-SCRIPT.md`](docs/guide/DEMO-SCRIPT.md) | 30 秒版 + 三分钟四幕 + 翻车降级预案 |
| **答辩追问** | [`docs/review/DEFENSE-QA.md`](docs/review/DEFENSE-QA.md) | 八个高频问题，每题「结论 / 证据 / 边界」三层 |
| **怕我们夸大** | [`docs/review/FINAL-CLAIMS-CHECK.md`](docs/review/FINAL-CLAIMS-CHECK.md) | 可声称 / 必须带限定 / **绝对不能声称** |

**只想看要点？** → [`submission/README.md`](submission/README.md)（十个文件看完这个项目）

---

## 快速开始

```bash
# 全部闸门（48 项，约 200 秒，零 API）
python tools/presubmit.py

# 一条异议的生命周期（离线，不调模型）
python tools/demo_vdr.py

# 端侧自证重放（零 API、零凭据）
python tools/replay_self_prove.py

# 跨语言行为一致性（需要 node；C 侧需要 zig）
pytest tests/test_vdr_behavior_conformance.py -q
```

**可安装的包**（装得上那个）：

| 文件 | 大小 | sha256（前 8 / 后 4）|
|---|---:|---|
| [`OH-CoBid-Lite-terminal-signed.hap`](deliverables/OH-CoBid-Lite-terminal-signed.hap) | 3,102,301 字节 | `7ebf0a41…3b9a` |
| [`OH-CoBid-Lite-terminal-unsigned.hap`](deliverables/OH-CoBid-Lite-terminal-unsigned.hap)（只用于复现构建）| 2,960,851 字节 | `ea8b595f…2914` |

<details>
<summary><b>在有设备的环境里跑</b></summary>

```bash
# 装 + 起
hdc install deliverables/OH-CoBid-Lite-terminal-signed.hap
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal

# 点「在设备上跑一次完整协商」→ 决策显示 lock_disputed
hdc shell snapshot_display -f /data/local/tmp/x.jpeg
hdc file recv /data/local/tmp/x.jpeg shot.jpeg
```

设备侧**自己算、自己判**：贪心选 4 件总值 155，自己的 DP 重算最优 175 ——
**判定不读标准答案**（`python tools/check_no_expected_read.py` 输出 `真读次数 : 0`）。

</details>

---

## 截图

| 离线现场演示 | 复用：另一个包名的 app |
|---|---|
| ![设备自己算出 155、自己的 DP 判非最优](docs/assets/device-offline-demo.png) | ![另一个包名、一行依赖、走出 lock_disputed](docs/evidence/reuse-fixture-lock-disputed.jpeg) |
| **判定在设备内完成**，不是读常量 | **可复用**，不是定制 |

<details>
<summary><b>架构全图：14 个模块 / 56 条功能点</b></summary>

![模块与功能全图](docs/assets/architecture.png)

左边七个是协商内核（团队组建与调度 / 异构认知约束 / 异议生命周期 VDR / 计划权限与流程 /
上下文与记忆纪律 / 调用契约与网关 / 可观测与台账）；右边七个是 OpenHarmony 与交付
（传输与桥接协议 / 兼容栈 / 实验与统计复现 / 离线替身与质量门 / 审计与取证 /
金丝雀与就绪预检 / 项目流水线与交付物）。

</details>

---

## 仓库地图

| 目录 | 是什么 |
|---|---|
| `src/ohcobid/` | 协议层（VDR 状态机、锁定、交叉检查）+ Agent 与评测 |
| `ohos-app/` | 原生鸿蒙应用与 `@ohcobid/framework` 共享包（ArkTS + 2,941 行 C）|
| `engine/` | 协商内核实现与运行证据 |
| `results/` | **实验原始输出** —— 每个数字都能追到这里 |
| `docs/` | 证据、边界、答辩材料（[索引](docs/README.md)，149 篇）|
| `tools/` | 闸门、复现脚本、演示工具 |

<details>
<summary><b>口径与算法：六个数字怎么算出来的</b></summary>

| 数字 | 出处 |
|---|---|
| 900 次运行 | `results/real_5seeds_explore.json` · `results/real_5seeds_main.json` |
| 主结果表成功率 | 按任务聚合，配对 bootstrap + Bonferroni 校正，n = 30 |
| 272 项宿主测试 | `python tools/test_native_host.py`（76 + 89 + 107）|
| 889 项测试项 | `pytest tests/ --collect-only -q` 逐文件求和 |
| 48 项闸门 | `python tools/check_gate_count.py` |
| 440 个可达状态 | TLA+/TLC 穷尽枚举，见 [`docs/architecture/FORMAL-VERIFICATION.md`](docs/architecture/FORMAL-VERIFICATION.md) |

**每个数的完整溯源** → [`docs/evidence/NUMBER-PROVENANCE.md`](docs/evidence/NUMBER-PROVENANCE.md)

</details>

---

## 许可与联系

**Apache-2.0** · 见 [`LICENSE`](LICENSE)

通信侧依赖并感谢：OpenHarmony / DSoftBus、openEuler Embedded、华为云 ModelArts 开发工具链。

**稚辰.** · 上海 · 本科在读 · 方向：AI 前沿与 Agent 系统
[1024111787@qq.com](mailto:1024111787@qq.com) · 更多见 [`CONTACT.md`](CONTACT.md)

<sub>README 精简自 1,043 行的旧版（`git show 3309751:README.md`）。旧版里的引擎级细节
已分别归入 `docs/`：创新对比 → [`INNOVATION-COMPARISON`](docs/architecture/INNOVATION-COMPARISON.md)、
架构 → [`architecture`](docs/architecture/architecture.md)、异构 → [`HETEROGENEITY`](docs/architecture/HETEROGENEITY.md)、
成本 → [`COST-LATENCY`](docs/COST-LATENCY.md)、自证 → [`SELF-PROVING-EXPERIMENT`](docs/evidence/SELF-PROVING-EXPERIMENT.md)。</sub>
