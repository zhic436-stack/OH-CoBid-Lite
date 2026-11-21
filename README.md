<div align="center">
<img src="docs/assets/banner.svg" alt="OH-CoBid-Lite" width="100%">

# OH-CoBid-Lite

面向 OpenHarmony 的多 Agent 自主协商系统<br><sub>信任来自「有未解决的异议就锁不上」</sub>

[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE) [![Python](https://img.shields.io/badge/python-3.10%2B-green)]() [![Platform](https://img.shields.io/badge/OpenHarmony-7.0.0.105-blueviolet)]()
[![Tests](https://img.shields.io/badge/tests-889-orange)]() [![Gates](https://img.shields.io/badge/gates-54_zeroAPI-lightgrey)]()

> 多个 Agent 容易达成一致。我们关心的是：达成一致之后，凭什么敢执行。

[![49 秒演示视频](docs/assets/video-poster.jpg)](deliverables/OH-CoBid-Lite-演示视频.mp4)
▲ 点图看 49 秒演示：一句定位 → 现场跑一次协商 → 证据重算 → 三个数字 → 边界

</div>

## 一句话

难题集 20 道多步推理题 × 3 个种子，每个方法 60 次（五方法合计 300 次；Debate 另跑 60 次）：**错答进入执行 0 次，每次只调 1 次模型，成本是 Debate 的 1/12。**

| 20 题 × 3 seed | 我们 | 单 Agent | 独立多 Agent | Debate 一轮 |
|---|---:|---:|---:|---:|
| 错答进入执行的比率 | 0.0000 | 0.6000 | 0.6000 | 0.5167 |
| 每次调用 tokens | 157.8 | 157.7 | 567.6 | 1,901.3 |
| 模型调用次数 | 1 | 1 | 3 | 6 |
| 单任务耗时 | 5,083 ms | 5,244 ms | 15,534 ms | 31,603 ms |

同样的成功水平下，成本是 Debate 的 1/12、延迟 1/6；只有我们把错答拦在进入执行之前 —— 这是流程保证，不是概率波动。主实验另有 900 次运行，见下面结果一节。

## 提交材料

| 材料 | 文件 |
| --- | --- |
| 演示视频（49 秒 · 1920×1080） | [`OH-CoBid-Lite-演示视频.mp4`](deliverables/OH-CoBid-Lite-演示视频.mp4) — 一句定位 → 现场跑一次协商 → 证据重算 → 三个数字 → 边界 |
| **项目文档**（官方模板 · 六章结构） | [`开发设计文档-赛道一.docx`](deliverables/开发设计文档-赛道一.docx) · [`.md` 源](deliverables/开发设计文档-赛道一.md) |
| **答辩 PPT**（官方模板 · OpenAtom / OpenHarmony 版式） | [`OH-CoBid-答辩PPT-赛道一官方模板.pptx`](deliverables/OH-CoBid-答辩PPT-赛道一官方模板.pptx) |

另有：作品简介 [`作品简介.md`](deliverables/作品简介.md) / [`.docx`](deliverables/作品简介.docx) ·
展示 PPT [`OH-CoBid-展示PPT.pptx`](deliverables/OH-CoBid-展示PPT.pptx)（18 页）· 可安装应用见 [`HAP-INSTALL.md`](deliverables/HAP-INSTALL.md)。
仓库 `https://atomgit.com/zhichen1024/OH-CoBid-Lite`。

---

## 解决什么问题

多个大模型 Agent 共享上下文讨论同一问题时，会迅速收敛到同一个答案 ——
交叉检查因此形同虚设：三个 Agent 说同一句话，相当于一个人说了三遍。

这是分布式系统里最古老的一次假设失效：**多数一致不等于正确** ——
原因不是有人作恶，而是参与者失去了多样性，代价是错误答案被执行。

所以这个项目不做「让 Agent 多讨论几轮」，做的是**给异议一条能约束执行的完整生命周期**。

![异议生命周期](docs/assets/vdr-lifecycle.svg)

图里的 VDR 就是异议状态机。右边那两条硬约束不是注释，是写进迁移表的：
`SUSPENDED` 的出度只有 `VERIFYING` 一条，所以归档绕不过去；`ARCHIVED` 不解除阻断，因为放弃不等于解决。

## 快速开始

```bash
python tools/presubmit.py                          # 54 项闸门，约 200 秒，零 API
python tools/demo_vdr.py                           # 一条异议的生命周期，离线
python tools/replay_self_prove.py                  # 端侧自证重放，零凭据
pytest tests/test_vdr_behavior_conformance.py -q   # 跨语言行为一致性
```

**缺工具链会明说，不假装通过**：没有 C 编译器时 `presubmit` 明示跳过原生宿主测试与原生消毒器 2 项；
没有 node / zig 时一致性测试只跑 10 条。详见 [`REPRODUCE.md`](REPRODUCE.md) 第一节。

可安装的包（大小与 sha256 前 8 / 后 4）：

[`terminal-signed.hap`](deliverables/OH-CoBid-Lite-terminal-signed.hap) 3,102,301 字节（sha256 `7ebf0a41…3b9a`）·
[`terminal-unsigned.hap`](deliverables/OH-CoBid-Lite-terminal-unsigned.hap) 2,960,851 字节（sha256 `ea8b595f…2914`，仅复现构建）

<details>
<summary>在有设备的环境里跑</summary>
```bash
hdc install deliverables/OH-CoBid-Lite-terminal-signed.hap
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
# 点「在设备上跑一次完整协商」后，决策显示 lock_disputed
# lock_disputed = 有异议没走完验证，所以这个结论锁不上、不许执行
hdc shell snapshot_display -f /data/local/tmp/x.jpeg
hdc file recv /data/local/tmp/x.jpeg shot.jpeg
```

点下去会发生什么：设备内跑一道背包题（若干物品各有重量与价值，在重量上限内求最大总价值）。
Agent 用贪心给出「选 4 件、总价值 155」，设备侧用动态规划重算出最优是 175，于是判非最优、抛异议。

关键是设备没有偷看答案：它靠重算来判定，不读 `task.expected`，
所以 `python tools/check_no_expected_read.py` 输出 `真读次数 : 0`。

</details>

## 对应赛事的四个评审维度

| 维度 | 分值 | 我们拿什么回应 |
| --- | ---: | --- |
| **功能完整性与实现难度** | 40 | **476 个文件 / 101,898 行**，八个模块全部跑通（分层明细见「口径与算法」）。四个真难点见 [`IMPLEMENTATION-DIFFICULTY`](docs/IMPLEMENTATION-DIFFICULTY.md) |
| **技术创新性** | 30 | 六条机制差异，核心是三条：**异议有独立生命周期**（VDR 状态机，不是对话里的插话）、**主张必须带可重算的证据**、**锁定判定看历史而非当前状态**。逐维对比见 [`INNOVATION-COMPARISON`](docs/architecture/INNOVATION-COMPARISON.md) |
| **性能优化与稳定性** | 20 | 编解码下沉 C：同一帧 199 ns 对 6,030 ns（30.3x）；设备内 22,599 帧每秒；并发状态迁移 10,000 轮零损坏；框架本体单线程、占满一个核的 92~97%、RSS 恒定 31.5 MB。实测与复现命令见 [`DEVICE-PERFORMANCE`](docs/evidence/DEVICE-PERFORMANCE.md) 与 [`RESOURCE-BENCHMARK`](docs/evidence/RESOURCE-BENCHMARK-2026-10-30.md) |
| **工程规范性** | 10 | 54 项自动化闸门（零 API、约 200 秒）、889 项测试、272 项 C 宿主测试过 ASan/UBSan、TLA+/TLC 穷尽 440 个可达状态。逐项见 [`TEST-COVERAGE`](docs/results/TEST-COVERAGE.md) 与 [`FORMAL-VERIFICATION`](docs/architecture/FORMAL-VERIFICATION.md)，一条命令全跑 `python tools/presubmit.py` |

每一格后面都有入口链接，点进去是实测数据与复现命令；六个关键数字怎么算的见下面「口径与算法」。

## 结果

### 主结果表：900 次真实模型运行

30 题 × 5 seed × 6 方法，`deepseek-chat`，`temperature = 0`，同一批 900 次两套配置都列。

| 方法 | 成功率（exploration 开） | 成功率（关） | 错答进入执行的比率 | 调用 / tokens |
| --- | ---: | ---: | ---: | ---: |
| G0 单 Agent | 0.933 | 0.933 | 0.067 | 1 / 129.1 |
| G1 独立多 Agent | 0.927 | 0.933 | 0.073 | 3 / 522.5 |
| G2 Debate（1 轮） | 1.000 | 0.987 | 0.000 | 6 / 1,413.4 |
| **G3 OH-CoBid** | 1.000 | 0.933 | 0.000 | 1 / 170.0 |
| G3 关掉交叉检查 | 1.000 | 0.933 | 0.067 | 1 / 170.0 |

**这张表里最该看两列**：调用次数和错答率（我们用 1 次，Debate 用 6 次）。
错答：我们 **0.000**，G0 和 G1 都是 0.067；把交叉检查一关，我们立刻退回 0.067
（`results/real_5seeds_main.json` 的 `G3_ohcobid_no_cross_check`）。

成功率两套配置都摆着，exploration 开是 1.000、关是 0.933。1.000 来自探索配额，不当卖点；
**卖点是「同样的成功率，1/6 的调用，0 的错答」。**

> 独立单位是 30 道题。900 = 30 题 × 5 seed × 6 方法，5 个种子测的是同一道题上的稳定性，
> 不是 30 个独立样本之外的另外 870 个。配对检验的样本量 n = 30。

### 难集：20 道多步推理题，300 次运行

| 方法 | 成功率 | 错答进入执行的比率（s1 / s2 / s3） | tokens / 调用 | 单任务耗时 |
| --- | ---: | --- | ---: | ---: |
| `G0_single` | 0.40 | 0.65 / 0.55 / 0.60 | 157.7 / 1.00 | 5,244 ms |
| `G1_independent` | 0.40 | 0.60 / 0.60 / 0.60 | 567.6 / 3.00 | 15,534 ms |
| `G2_debate` | 0.483 | 0.517 | 1,901.3 / 6.00 | 31,603 ms |
| **`G3_ohcobid_full`** | 0.40 | 0.0000 / 0.0000 / 0.0000 | 157.8 / 1.00 | 5,083 ms |
| `G3_no_cross_check` | 0.40 | 0.60 / 0.55 / 0.65 | 157.8 / 1.00 | 5,018 ms |

难集才看得见机制。三个种子全部 **0.0000**，种子之间没有波动：
**有错就 `lock_disputed`，是流程而不是运气。**

成本上：157.8 tokens、1.00 次调用、5,083 ms，与单 Agent 持平，
是 Debate 的 **1/12 tokens 与 1/6 延迟**。最后一行关掉交叉检查，错答率立刻回到 0.60。

### 端侧自证：校验器不读标准答案

上面那个 0.0000 用的是评分器同一份标准答案，所以它属于**结构保证**（两边同源），
不等于检出能力。为了测检出能力，另外做了一个**完全不读标准答案的校验器**：
只用题目自带的约束重算一遍，再和答案比。

| 数据集 | 覆盖率 | 其中错误 | 抓住 | 假杀 | 正确样本 |
| --- | --- | ---: | ---: | ---: | ---: |
| 15 题易集（468 条）| 99.6%（466/468）| 60 | 60/60 | 0 | 406 |
| 20 题难集（360 条）| 39.4%（142/360）| 137 | 136/137 | 0 | 5 |

易集覆盖 99.6%，406 条正确样本零假杀；难集覆盖 39.4%，剩下 60% 明确标 `unprovable`，
**判不了就不判**。两个数据集假杀都是 0 —— 假杀比漏检致命，它会把正确答案判成错。

下面两张是设备侧实拍：

| 设备内的交互终端 | 另一个包名的 app，一行依赖 |
| --- | --- |
| ![设备上的交互终端，协商在主机侧、判定在设备内](docs/evidence/screens/05-full-negotiation.png) | ![发布审批应用走出 lock_disputed](docs/evidence/reuse-fixture-lock-disputed.jpeg) |
| 已连接，服务端访问记录可取证 | 决策 `lock_disputed`，票与证据证书逐条列出 |

右边那张是整个项目最直接的证据：**那个工程没有一行协议实现**，
门控、判定、异议、证据证书全部来自一行依赖 `@ohcobid/framework`。

## 机制与证据

### 三条机制证据

| 证据 | 结论 | 复现 |
| --- | --- | --- |
| 跨语言行为一致性 | 5 组生命周期输入 × 3 套实现 = 15 条全过。修复前 ArkTS 与 C 各红 4 条 —— 它们的锁判定看当前状态而非历史，归档后绕过了锁 | [`test_vdr_behavior_conformance`](tests/test_vdr_behavior_conformance.py) |
| 并发原子性 | 10,000 轮零静默损坏。变异测试去掉锁后，同样 10,000 轮出现几百次损坏（首次 298，随机器浮动） | [`test_concurrency_consistency`](tests/test_concurrency_consistency.py) |
| 异议不可绕过 | 归档不解除阻断，只有 `exit_reason == resolved` 才放行；`SUSPENDED` 不能被归档绕过，也不能被预算耗尽解除 | [`test_vdr_lock_gate`](tests/test_vdr_lock_gate.py) · [`test_suspended_objection`](tests/test_suspended_objection.py) |

### 实现边界：四层，状态各不相同

| 层级 | 状态 |
| --- | --- |
| 原生 OpenHarmony App（模拟器）| 真实编译、安装并以前台运行（`install bundle successfully` → `#FOREGROUND`）|
| DSoftBus 兼容栈（QEMU 双节点）| 配对、会话、双向收发全链路 `ok: true`，[`l3-report.json`](adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json) |
| 原生 App 之间的 DSoftBus | 两条路各自成立，缺的是这个交叉点 |
| 跨设备协商（另一条路）| 走 TCP 桥，`diff_count = 0`，与 DSoftBus 不是同一件事 |

```
原生 App ↔ 原生 App      端点对，但走 TCP 桥      → 链路不是 DSoftBus
兼容栈节点 ↔ 兼容栈节点   链路对（真 DSoftBus）    → 端点不是原生 App
原生 App ↔ 原生 App 走 DSoftBus   ← 缺的是这个
```

DSoftBus 那次的环境是 `openEuler Embedded 22.03 + DSoftBus 3.1` 的两个 QEMU 节点，
私网 `192.168.10.0/24` 互通，兼容评估环境，不是 OpenHarmony 硬件。

### 我们不声称的三件事

| 不声称 | 实测 |
| --- | --- |
| 在外部基准上领先 | GSM8K n=20 单 seed 0.75，这个规模不构成领先或落后结论 |
| 在难题集上成功率更高 | 0.40，与单 Agent 持平；收益在错答率与成本 |
| 异构一定优于同构 | n=20，McNemar p = 0.2188。方向为正，但样本量不足以支持结论 |

**这三条主动写在这里，是因为任何一条被当成结论引用，都会被原始数据打回来。**
逐条状态见 [`OPEN-ITEMS.md`](docs/OPEN-ITEMS.md)，未修 19 条。

## 实现

### 原生层：应用进程里 3,008 行 C

在 NAPI 之下承担通信数据面与安全门控状态机，不是把 ArkTS 调用包一层。

| 做了什么 | 数字 |
| --- | --- |
| 分帧编解码下沉到 C | 同一帧 **199 ns**，ArkTS **6,030 ns**，**30.3x** |
| TCP 服务端在 C 里 | 自己 `socket/bind/listen` 加 `poll` 循环 |
| 异议状态机下沉到 C | `OPEN` 到 `RESOLVED` 在原生层走通，`RESOLVED` 到 `OPEN` 被拒 |
| 并发吞吐 | 设备上 8 连接 × 200 帧，**22,599 帧每秒** |
| 测试 | **272 项宿主测试**，不需要 SDK 和模拟器，秒级，且过 ASan/UBSan |

LLM 生成答案在主机侧，**端侧没有 API key**，密钥不该进 HAP。
判定与门控在设备上：投标、校准、分配、VDR 状态机（VDR = Verifiable Disagreement Resolution，可验证分歧闭环），
以及端侧用规则校验器判答案并产出带证书的异议。

### 成本：三层设计把调用压到 1 次

第一层少调用，一个任务一次模型调用，比一轮 Debate 的 6 次少 5 次。
第二层能不出网就不出网，调度层有 memo 复用，命中一次就是一次 0 token 的调用。
第三层不破坏供应商的前缀缓存，不做上下文挖补（`prefix_stability_append_only`，见 [`COST-LATENCY`](docs/results/COST-LATENCY.md)）。

缓存命中率这一项我们写 `unknown`：供应商在 15 次调用里没有返回 `cached_tokens`。
引擎的纪律是 `fact` / `computed` / `estimated` 三级分开，**平台不给的数，就标 unknown，不猜。**

<details>
<summary>异构实验：先让参与者真的不同</summary>

认知差异是真实的：异构组（deepseek + glm + gpt）三家全同 3 题、全不同 9 题；
同构组（3 × deepseek）分别是 10 题和 4 题。正确率上异构 G3 是 0.6000（12/20），
同构 G3 是 0.4000（8/20）。换成「执行且错误」这个口径：

| 指标 | G1 三模型投票 | G3 我们的机制 |
| --- | --- | --- |
| 答案正确 | 15/20 = 0.75 | 12/20 = 0.60 |
| 执行且错误 | 5/20 = 0.25 | 0/20 = 0.00 |
| 被拦下（无决策）| 0/20 | 8/20 = 0.40 |

G1 更会答对，G3 更会拦住错答。这是两种不同的产品选择：
**用 8 次「暂时没有答案」换 5 次「错答案被执行」的消除。**

详见 [`HETEROGENEITY`](docs/architecture/HETEROGENEITY.md)。

</details>

## 目录结构

### 文档入口

| 想深入了解 | 文档 |
| --- | --- |
| 这些词是什么意思（Bid / VDR / 口径…）| [`GLOSSARY`](docs/engineering/GLOSSARY.md) |
| 两分钟看懂创新点 | [`WHY-THIS-WORKS`](docs/architecture/WHY-THIS-WORKS.md) |
| 为什么非鸿蒙不可 | [`WHY-HARMONY`](docs/architecture/WHY-HARMONY.md) |
| 形式化：440 个可达状态怎么穷尽的 | [`FORMAL-VERIFICATION`](docs/architecture/FORMAL-VERIFICATION.md) |
| 不读标准答案的校验器实测（1,264 个文件重评）| [`SELF-PROVING-EXPERIMENT`](docs/evidence/SELF-PROVING-EXPERIMENT.md) |
| 设备侧性能与稳定性实测 | [`DEVICE-PERFORMANCE`](docs/evidence/DEVICE-PERFORMANCE.md) |
| 实现难度的四个具体来源 | [`IMPLEMENTATION-DIFFICULTY`](docs/IMPLEMENTATION-DIFFICULTY.md) |
| 七个评审维度 → 每格证据 | [`COMPETITION-EVIDENCE-MATRIX`](docs/review/COMPETITION-EVIDENCE-MATRIX.md) |
| 每个数字的出处 | [`NUMBER-PROVENANCE`](docs/evidence/NUMBER-PROVENANCE.md) |
| 十个文件看完整个项目 | [`TEN-FILE-TOUR`](docs/review/TEN-FILE-TOUR.md) |

`docs/` 共 165 篇分九层，完整索引见 [`docs/README.md`](docs/README.md)。

### 仓库地图

| 目录 | 是什么 |
| --- | --- |
| `src/ohcobid/` | 协议层（VDR 状态机、锁定、交叉检查）加 Agent 与评测 |
| `ohos-app/` | 原生鸿蒙应用与 `@ohcobid/framework` 共享包（ArkTS + 3,008 行 C）|
| `engine/` · `results/` | 协商内核实现与实验原始输出，每个数字都能追到这里 |
| `docs/` | 证据、机制、边界，165 篇分九层（[索引](docs/README.md)）|
| `tools/` | 闸门、复现脚本、演示工具 |

<details>
<summary>架构全图：14 个模块 / 56 条功能点</summary>

![模块与功能全图](docs/assets/architecture.png)

左边七个是协商内核：组件组建与调度、异构认知约束、异议生命周期 VDR、计划权限、上下文纪律、调用契约、可观测台账。
右边七个是 OpenHarmony 与交付：传输桥接、兼容栈、实验复现、质量门、审计取证、就绪预检、交付流水线。

</details>

<details>
<summary>口径与算法：六个数字怎么算出来的</summary>

| 数字 | 出处 |
| --- | --- |
| 900 次运行 | `results/real_5seeds_explore.json` 与 `results/real_5seeds_main.json` |
| 主结果表成功率 | 按任务聚合，配对 bootstrap 加 Bonferroni 校正，n = 30 |
| 272 项宿主测试 | `python tools/test_native_host.py`，76 + 89 + 107 |
| 889 项测试项 | `pytest tests/ --collect-only -q` 逐文件求和 |
| 54 项闸门 | `python tools/check_gate_count.py`，53 项检查加 1 次全量测试 |
| 440 个可达状态 | TLA+/TLC 穷尽枚举，见 [`FORMAL-VERIFICATION`](docs/architecture/FORMAL-VERIFICATION.md) |

三者统计对象不同，不可相加：宿主测试是 C 层，测试项是 Python 层，
闸门里最后一项就是跑全量测试。

</details>

## 许可与联系

Apache-2.0，见 [`LICENSE`](LICENSE)。通信侧依赖并感谢 OpenHarmony / DSoftBus、
openEuler Embedded、华为云 ModelArts 开发工具链。

稚辰. 上海. 本科在读. 方向 AI 前沿与 Agent 系统
[zhichen1024@Outlook.com](mailto:zhichen1024@Outlook.com) · 更多见 [`CONTACT.md`](CONTACT.md)
