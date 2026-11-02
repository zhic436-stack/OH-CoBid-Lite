<div align="center">
<img src="docs/assets/banner.svg" alt="OH-CoBid-Lite" width="100%">

# OH-CoBid-Lite

面向 OpenHarmony 的多 Agent 自主协商系统<br><sub>信任来自「有未解决的异议就锁不上」</sub>

[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-green)]()
[![Tests](https://img.shields.io/badge/tests-889-orange)]()
[![Gates](https://img.shields.io/badge/gates-48_zeroAPI-lightgrey)]()
[![Platform](https://img.shields.io/badge/OpenHarmony-7.0.0.105-blueviolet)]()

> 多个 Agent 容易达成一致。我们关心的是：达成一致之后，凭什么敢执行。

</div>

## 提交材料

**按赛事给定模板完成的两份：**

| 材料 | 文件 |
| --- | --- |
| **项目文档**（官方模板 · 六章结构） | [`开发设计文档-赛道一（脱敏）.docx`](deliverables/开发设计文档-赛道一（脱敏）.docx) · [`.md` 源](deliverables/开发设计文档-赛道一.md) |
| **答辩 PPT**（官方模板 · OpenAtom / OpenHarmony 版式） | [`OH-CoBid-答辩PPT-赛道一官方模板.pptx`](deliverables/OH-CoBid-答辩PPT-赛道一官方模板.pptx) |
其余：参赛作品简介 [`作品简介.md`](deliverables/作品简介.md) / [`作品简介.docx`](deliverables/作品简介.docx)；
展示 PPT [`OH-CoBid-展示PPT.pptx`](deliverables/OH-CoBid-展示PPT.pptx)（17 页，视觉设计版）；
可安装应用 [`terminal-signed.hap`](deliverables/OH-CoBid-Lite-terminal-signed.hap)（装机与验签见 [`HAP-INSTALL.md`](deliverables/HAP-INSTALL.md)）。
取舍说明见 [`deliverables/README.md`](deliverables/README.md)。

仓库：`https://atomgit.com/zhichen1024/OH-CoBid-Lite`（账号 `zhichen1024`）

---

## 这是什么

多个大模型 Agent 共享上下文讨论同一问题时，会迅速收敛到同一个答案。
交叉检查因此形同虚设：三个 Agent 说同一句话，相当于一个人说了三遍。

这次失效的原因不是有人作恶，而是参与者失去了多样性。
多数一致不等于正确，而它失效的代价是错误答案被执行。

所以这个项目做的不是让 Agent 多讨论几轮，而是给异议一条完整生命周期：
它要有可验证、可追踪的性质，能约束最终执行。

![异议生命周期](docs/assets/vdr-lifecycle.svg)

右边那三条硬约束不是注释，是写进迁移表的：
`SUSPENDED` 的出度只有 `VERIFYING` 一条，所以归档绕不过去。

## 快速开始

```bash
python tools/presubmit.py                          # 48 项闸门，约 200 秒，零 API
python tools/demo_vdr.py                           # 一条异议的生命周期，离线
python tools/replay_self_prove.py                   # 端侧自证重放，零凭据
pytest tests/test_vdr_behavior_conformance.py -q    # 跨语言行为一致性（需 node / zig）
```

可安装的包：

| 文件 | 大小 | sha256（前 8 / 后 4） |
| --- | ---: | --- |
| [`OH-CoBid-Lite-terminal-signed.hap`](deliverables/OH-CoBid-Lite-terminal-signed.hap) | 3,102,301 字节 | `7ebf0a41…3b9a` |
| [`OH-CoBid-Lite-terminal-unsigned.hap`](deliverables/OH-CoBid-Lite-terminal-unsigned.hap)（仅复现构建） | 2,960,851 字节 | `ea8b595f…2914` |

<details>
<summary>在有设备的环境里跑</summary>

```bash
hdc install deliverables/OH-CoBid-Lite-terminal-signed.hap
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
# 点「在设备上跑一次完整协商」后，决策显示 lock_disputed
hdc shell snapshot_display -f /data/local/tmp/x.jpeg
hdc file recv /data/local/tmp/x.jpeg shot.jpeg
```

设备侧自己算、自己判：贪心选 4 件总值 155，自己的 DP 重算最优 175。
判定不读标准答案，`python tools/check_no_expected_read.py` 输出 `真读次数 : 0`。

</details>

## 对应赛事的四个评审维度

赛事四个维度、四个分值。每一格都指到能核的东西，不靠形容词。

| 维度 | 分值 | 我们拿什么回应 |
| --- | ---: | --- |
| **功能完整性与实现难度** | **40** | 696 个文件 / 119,930 行，六层各自跑通：协议核心、编排引擎（414 个文件）、原生 C 2,941 行、ArkTS 3,896 行、闸门工具 49 个、测试 54 个。四个真难点与四条环境边界的实测见 [`IMPLEMENTATION-DIFFICULTY.md`](docs/IMPLEMENTATION-DIFFICULTY.md) |
| **技术创新性** | **30** | 三项核心创新（见上），外加与常见多 Agent 协商方式的逐维机制差异、以及「这个机制没有带来什么」的主动披露：[`INNOVATION-COMPARISON.md`](docs/architecture/INNOVATION-COMPARISON.md) |
| **性能优化与稳定性** | **20** | 编解码下沉 C 后同一帧 199 ns 对 6,030 ns（30.3x）；设备内 22,599 帧每秒；并发状态迁移 10,000 轮零损坏（去掉锁则 298 次）；框架本体单核当量 92~97%、RSS 恒定 31.5 MB、8 Agent P50 0.92 ms；同任务下 157.8 tokens、1 次调用，是 Debate 的 1/12 |
| **工程规范性** | **10** | 48 项自动化闸门（零 API、约 200 秒）、889 项测试、272 项 C 宿主测试过 ASan/UBSan、TLA+/TLC 穷尽 440 个可达状态；文档分四层，每个数字可溯源到 `results/` |

每一格的数字都能用一条命令复现，见「快速开始」与「口径与算法」。

---

## 结果

### 主结果表：900 次运行

30 题 × 5 seed × 6 方法，`deepseek-chat`，`temperature = 0`。
同一批 900 次有两套配置，两套都列。

| 方法 | 成功率（exploration 开） | 成功率（关） | 未被发现的错误率 | 调用 / tokens |
| --- | ---: | ---: | ---: | ---: |
| G0 单 Agent | 0.933 | 0.933 | 0.067 | 1 / 129.1 |
| G1 独立多 Agent | 0.927 | 0.933 | 0.073 | 3 / 522.5 |
| G2 Debate（1 轮） | 1.000 | 0.987 | 0.000 | 6 / 1,413.4 |
| **G3 OH-CoBid** | 1.000 | 0.933 | **0.000** | 1 / 170.0 |
| G3 关掉交叉检查 | 1.000 | 0.933 | 0.067 | 1 / 170.0 |
这张表的正确读法是横向对比 G3 与 G1。成功率上 G3 没有优势：exploration 关的那版是 0.933，
与单 Agent 持平；开的那版 1.000 来自探索配额，关掉校准就回到 0.933，
所以不能只拿 1.000 当卖点。真正的差异在未被发现的错误率，0.000 对 0.067，
而且这一格要看 explore 关的那版才有意义，因为 explore 开的时候每个 Agent 都上场，
那两个错误本来就被校准抓住了。成本是两版都稳定的优势：1 次调用对 6 次，
170 对 1,413 tokens。结论是同等成功率下把调用压到 1 次，并阻止错答进入执行。

> 独立单位是 30 道题，不是 900 次。900 = 30 题 × 5 seed × 6 方法，5 个种子测的是
> 同一道题上的稳定性，不是 30 个独立样本之外的另外 870 个。
> 配对检验的样本量是 n = 30，把它写成 900 个样本会高估显著性。

### 难集：20 道多步推理题，300 次运行

| 方法 | 成功率 | 未被发现的错误率（s1 / s2 / s3） | tokens / 调用 | 单任务耗时 |
| --- | ---: | --- | ---: | ---: |
| `G0_single` | 0.40 | 0.65 / 0.55 / 0.60 | 157.7 / 1.00 | 5,244 ms |
| `G1_independent` | 0.40 | 0.60 / 0.60 / 0.60 | 567.6 / 3.00 | 15,534 ms |
| `G2_debate` | 0.483 | 0.517 | 1,901.3 / 6.00 | 31,603 ms |
| **`G3_ohcobid_full`** | 0.40 | **0.0000 / 0.0000 / 0.0000** | 157.8 / 1.00 | 5,083 ms |
| `G3_no_cross_check` | 0.40 | 0.60 / 0.55 / 0.65 | 157.8 / 1.00 | 5,018 ms |

全机制的定位是最便宜加错不上路：157.8 tokens、1.00 次调用、5,083 ms，与单 Agent 持平；
而 Debate 要 1,901 tokens、6 次调用、31.6 秒，成本是它的 1/12。
错误拦截是流程保证，三个种子都是 0.0000，有错即 `lock_disputed`。

### 端侧自证

上面那个 0 走的是 `run_validator(..., expected)`，评分器用的是同一个 `run_validator`，
所以它是结构保证（同函数自证），不构成检测能力。
真正衡量检出能力的，是一个完全不读 `expected` 的校验器：
只用题目自带的约束重算一遍再比。

| 数据集 | 覆盖率 | 其中错误 | 抓住 | 假杀 | 正确样本 |
| --- | --- | ---: | ---: | ---: | ---: |
| 15 题易集（468 条） | **99.6%**（466/468） | 60 | 60/60 | **0** | 406 |
| 20 题难集（360 条） | **39.4%**（142/360） | 137 | 136/137 | **0** | 5 |

易集覆盖 99.6%，406 条正确样本零假杀；难集只覆盖 39.4%，剩下 60% 诚实标 `unprovable`，
判不了就不判。两个数据集假杀都是 0，而假杀比漏检致命，它会把正确答案判成错。

| 设备内的交互终端 | 另一个包名的 app，一行依赖 |
| --- | --- |
| ![设备上的交互终端，协商在主机侧、判定在设备内](docs/evidence/screens/05-full-negotiation.png) | ![发布审批应用走出 lock_disputed](docs/evidence/reuse-fixture-lock-disputed.jpeg) |
| 已连接，服务端访问记录可取证 | 决策 `lock_disputed`，票与证据证书逐条列出 |

右边那张是整个项目最直接的证据：**那个工程没有一行协议实现**，
门控、判定、异议、证据证书全部来自 `@ohcobid/framework`。

## 机制与证据

### 机制证据

| 证据 | 结论 | 复现 |
| --- | --- | --- |
| 跨语言行为一致性 | 5 组生命周期输入 × 3 套实现，15 条全过。修复前 ArkTS 与 C 各 4 条红，它们的锁判定看当前状态而非历史，导致归档后绕过锁定 | [`tests/test_vdr_behavior_conformance.py`](tests/test_vdr_behavior_conformance.py) |
| 并发原子性 | 10,000 轮零静默损坏。变异测试去掉锁后，10,000 轮出现 298 次损坏 | [`tests/test_concurrency_consistency.py`](tests/test_concurrency_consistency.py) |
| 异议不可绕过 | 归档不解除阻断，只有 `exit_reason == resolved` 才放行；`SUSPENDED` 不能被归档绕过，也不能被预算耗尽解除 | [`tests/test_vdr_lock_gate.py`](tests/test_vdr_lock_gate.py) · [`tests/test_suspended_objection.py`](tests/test_suspended_objection.py) |

### 实现边界

四层，状态各不相同，不能合成一句话。

| 层级 | 状态 |
| --- | --- |
| 原生 OpenHarmony App（模拟器） | ✅ 真实编译、安装并以前台运行（`install bundle successfully` → `#FOREGROUND`） |
| DSoftBus 兼容栈（QEMU 双节点） | ✅ 配对、会话、双向收发全链路 `ok: true` —— [`l3-report.json`](adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json) |
| 原生 App 之间的 DSoftBus | ❌ 没做成，缺的就是这个交叉点 |
| 跨设备协商（另一条路） | ✅ 走 TCP 桥，`diff_count = 0`，与 DSoftBus 不是同一件事 |
```
原生 App ↔ 原生 App      端点对，但走 TCP 桥      → 链路不是 DSoftBus
兼容栈节点 ↔ 兼容栈节点   链路对（真 DSoftBus）    → 端点不是原生 App
原生 App ↔ 原生 App 走 DSoftBus   ← 缺的是这个
```

两条各自成立，但拼不成第三行那个形状。
DSoftBus 那次的环境是 `openEuler Embedded 22.03 + DSoftBus 3.1` 的两个 QEMU 节点，
私网 `192.168.10.0/24` 互通，是兼容评估环境，不是 OpenHarmony 硬件。

### 三处边界

| 边界 | 实测 |
| --- | --- |
| 外部基准上不赢 | GSM8K n=20 单 seed，G3 0.75 低于 G1 0.80 |
| 难题集上成功率不占优 | G3 成功率 0.40 与单 Agent 持平，赢的是错答不进执行（0.0000 对 0.60 / 0.55 / 0.65） |
| 异构没有显著性 | n=20，McNemar p = 0.2188，只能说可行，不能说更好 |

说小了是诚实；说大了，上面三行会当场把它打回来。
逐条边界与四种网络模式的原始日志见 [`docs/OPEN-ITEMS.md`](docs/OPEN-ITEMS.md)，未修表 20 条。

## 实现

### 原生层

应用进程里写了 2,941 行 C，在 NAPI 之下承担通信数据面与安全门控状态机。

| 做了什么 | 数字 |
| --- | --- |
| 分帧编解码下沉到 C | 同一帧 C 199 ns，ArkTS 6,030 ns，30.3x。纯分帧微基准，不含 JSON/NAPI/socket |
| TCP 服务端在 C 里 | 自己 `socket/bind/listen` 加 `poll` 循环 |
| 异议状态机下沉到 C | `OPEN` 到 `RESOLVED` 在原生层走通，`RESOLVED` 到 `OPEN` 被拒 |
| 并发吞吐 | 设备上 8 连接 × 200 帧，22,599 帧每秒 |
| 测试 | 272 项宿主测试，不需要 SDK 和模拟器，秒级，且过 ASan/UBSan |

LLM 生成答案在主机侧，端侧没有 API key，密钥不该进 HAP。
判定与门控在设备上：投标、校准、分配、VDR 状态机，
以及端侧用规则校验器判答案并产出带证书的异议。

### 成本

省 token 靠三层设计。第一层少调用，一个任务一次模型调用，比一轮 Debate 的 6 次少 5 次。
第二层能不出网就不出网，调度层有 memo 复用，命中一次就是一次 0 token 的调用。
第三层不破坏供应商的前缀缓存，从不把已经发过的上下文挖掉重写（`prefix_stability_append_only` 可查，见 [`COST-LATENCY`](docs/COST-LATENCY.md)）。

不少项目会写缓存命中率 XX%，我们给不出这个数：供应商在 15 次调用里没有返回过
`cached_tokens`，所以报告中这一项是 `unknown`，而不是 0 或 95%。
引擎的纪律是 `fact` / `computed` / `estimated` 三级分开，供应商不给就写 `unknown`。

<details>
<summary>异构实验：先让参与者真的不同</summary>

认知差异是真实的：异构组（deepseek + glm + gpt）三家全同 3 题、全不同 9 题；
同构组（3 × deepseek）分别是 10 题和 4 题。正确率上异构 G3 是 0.6000（12/20），
同构 G3 是 0.4000（8/20），净 +4 题，但 McNemar p = 0.2188，n=20，不显著。
换成执行且错误这个口径，价差出来了：

| 指标 | G1 三模型投票 | G3 我们的机制 |
| --- | --- | --- |
| 答案正确 | 15/20 = 0.75 | 12/20 = 0.60 |
| 执行且错误 | 5/20 = 0.25 | 0/20 = 0.00 |
| 被拦下（无决策） | 0/20 | 8/20 = 0.40 |

G1 更会答对，G3 更会拦住错答。哪个更好取决于错误被执行和暂时没有答案哪个代价大，
这个判断留给评审。

详见 [`docs/architecture/HETEROGENEITY.md`](docs/architecture/HETEROGENEITY.md)。

</details>

## 目录结构

### 文档入口

| 文档 | 内容 |
| --- | --- |
| [`COMPETITION-EVIDENCE-MATRIX`](docs/review/COMPETITION-EVIDENCE-MATRIX.md) | 七个评审维度，每格指到文件、命令、原始数据 |
| [`FINAL-JUDGE-REVIEW`](docs/review/FINAL-JUDGE-REVIEW.md) | 按时间轴的自我压力测试与打分 |
| [`FINAL-CLAIMS-CHECK`](docs/review/FINAL-CLAIMS-CHECK.md) | 可声称 / 必须带限定 / 不能声称，三张清单 |
| [`DEMO-SCRIPT`](docs/guide/DEMO-SCRIPT.md) | 30 秒版、三分钟四幕、降级预案 |
| [`IMPLEMENTATION-DIFFICULTY`](docs/IMPLEMENTATION-DIFFICULTY.md) | 实现难度的四个具体来源 |

`docs/` 分四层，完整索引见 [`docs/README.md`](docs/README.md)；数字溯源见 [`NUMBER-PROVENANCE`](docs/evidence/NUMBER-PROVENANCE.md)，十个文件讲完全貌见 [`TEN-FILE-TOUR`](docs/review/TEN-FILE-TOUR.md)。

### 仓库地图

| 目录 | 是什么 |
| --- | --- |
| `src/ohcobid/` | 协议层（VDR 状态机、锁定、交叉检查）加 Agent 与评测 |
| `ohos-app/` | 原生鸿蒙应用与 `@ohcobid/framework` 共享包（ArkTS 加 2,941 行 C） |
| `engine/` | 协商内核实现与运行证据 |
| `results/` | 实验原始输出，每个数字都能追到这里 |
| `docs/` | 证据、边界、答辩材料，156 篇分 guide / review / architecture / evidence 四层（[索引](docs/README.md)） |
| `tools/` | 闸门、复现脚本、演示工具 |

<details>
<summary>架构全图：14 个模块 / 56 条功能点</summary>

![模块与功能全图](docs/assets/architecture.png)

左边七个是协商内核：团队组建与调度、异构认知约束、异议生命周期 VDR、计划权限与流程、
上下文与记忆纪律、调用契约与网关、可观测与台账。右边七个是 OpenHarmony 与交付：
传输与桥接协议、兼容栈、实验与统计复现、离线替身与质量门、审计与取证、
金丝雀与就绪预检、项目流水线与交付物。

</details>

<details>
<summary>口径与算法：六个数字怎么算出来的</summary>

| 数字 | 出处 |
| --- | --- |
| 900 次运行 | `results/real_5seeds_explore.json` 与 `results/real_5seeds_main.json` |
| 主结果表成功率 | 按任务聚合，配对 bootstrap 加 Bonferroni 校正，n = 30 |
| 272 项宿主测试 | `python tools/test_native_host.py`，76 + 89 + 107 |
| 889 项测试项 | `pytest tests/ --collect-only -q` 逐文件求和（75 个测试文件） |
| 48 项闸门 | `python tools/check_gate_count.py`，47 项检查加 1 次全量测试 |
| 440 个可达状态 | TLA+/TLC 穷尽枚举，见 [`docs/architecture/FORMAL-VERIFICATION.md`](docs/architecture/FORMAL-VERIFICATION.md) |

三者统计对象不同，不可相加：宿主测试是 C 层，测试项是 Python 层，
闸门里最后一项就是跑全量测试。

每个数的完整溯源见 [`docs/evidence/NUMBER-PROVENANCE.md`](docs/evidence/NUMBER-PROVENANCE.md)。

</details>

## 许可与联系

Apache-2.0，见 [`LICENSE`](LICENSE)。通信侧依赖并感谢 OpenHarmony / DSoftBus、
openEuler Embedded、华为云 ModelArts 开发工具链。

稚辰. 上海. 本科在读. 方向 AI 前沿与 Agent 系统
[1024111787@qq.com](mailto:1024111787@qq.com) · 更多见 [`CONTACT.md`](CONTACT.md)

<sub>README 精简自 1,043 行的旧版（`git show 3309751:README.md`）。引擎级细节已归入
[`docs/architecture/`](docs/architecture/) 与 [`docs/evidence/`](docs/evidence/)：
创新对比见 [`INNOVATION-COMPARISON`](docs/architecture/INNOVATION-COMPARISON.md)、
架构见 [`architecture`](docs/architecture/architecture.md)、
成本见 [`COST-LATENCY`](docs/COST-LATENCY.md)、
自证见 [`SELF-PROVING-EXPERIMENT`](docs/evidence/SELF-PROVING-EXPERIMENT.md)。</sub>
