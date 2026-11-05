# 竞赛证据总表

> **冻结候选基线：`a53debecaa39bd9b8a836636118ca1dc0db95daa`（2026-10-31 01:14）**
>
> 这份表的原则：**每一格都要指到一个能打开的文件、能跑的命令、或能看到的原始数据。**
> 指不到的，写「未做」或「不能宣称」——**不拿项目简介里的一句话当证据。**

---

## 一、先说三个数字，以及它们**不能相加**

复核要求先做一次全局数字审计。以下是**现算**的真值：

| 数字 | 真值 | 口径（**三者不是一回事**） | 怎么算出来的 |
| --- | ---: | --- | --- |
| **272** | 是 | **原生 C 宿主测试**：三个测试二进制 76 + 89 + 107 | `python tools/test_native_host.py` |
| **889** | 是 | **pytest 收集的测试项**：77 个测试文件求和 | `pytest tests/ --collect-only -q` 逐文件求和 |
| **48** | 是 | **自动化闸门**：46 项检查 + 1 次全量测试 | `python tools/check_gate_count.py` |

### 不能说的话

- **「272 + 889 = 1161 项测试」** —— 宿主测试与 pytest 测试项是**两套东西**，
  前者是 C 层，后者是 Python 层，**机构不同、目的不同**；
- **「49 项检查通过」不等于「49 个测试通过」** —— 闸门里有一项**就是**跑全量测试；
- 不要把它们合成一个「测试总数」。**分开说，各自有口径，才经得起核。**

### 还有两个容易混的数字

| 概念 | 我们的值 | 出处 |
| --- | ---: | --- |
| **实验运行次数** | **900 次** | `results/` 里的主实验 per-task 结果 |
| **TLA+ 可达状态** | **440 个** | `docs/architecture/FORMAL-VERIFICATION.md`（**不是测试数**） |

**⇒ 这三个数字（测试项 / 运行次数 / 可达状态）没有可比性，任何相加都是错的。**

---

## 二、七个评审维度

### ① 赛道定位 —— ** 待强化**

| 项 | 内容 |
| --- | --- |
| **核心论点** | 面向 OpenHarmony 分布式环境的多 Agent 自主协商与**可信锁定** |
| **现状** | 有架构描述与适配说明，但「为什么是**系统**技术创新而不是应用层技巧」**没有一段能顶回去的论证** |
| **已有产物** | `README.md`（首屏一页纸）、`docs/architecture/WHY-HARMONY.md`（八项能力对照） |
| **缺什么** | 赛事要求 ↔ 实现的**逐条映射**（不是「我们用了什么」，是「要求第 X 条 ↔ 我们哪一行代码」） |
| **不能宣称** | 不能说「原生鸿蒙系统级创新」—— App 实测在**模拟器**上；DSoftBus 只在**兼容评估环境**打通，**OpenHarmony 硬件未验证** |

**⇒ 这一维是**最大风险**：技术证据够了，定位叙事还没收口。**

---

### ② 技术创新 —— ** 已有较强证据**

**只讲三个核心创新，其余作支撑。**

**⇒ 与常见多 Agent 协商方式的逐维机制差异，以及「这个机制没有带来什么」，
见 [`INNOVATION-COMPARISON.md`](../architecture/INNOVATION-COMPARISON.md)。**

#### 创新 1：面向分布式环境的多 Agent 自主协商

| 项 | 内容 |
| --- | --- |
| 论点 | 多 Agent 围绕**能力/成本**协商，而不是把多个模型串起来 |
| 代码 | `src/ohcobid/agents/agent.py::propose_bid`（规则竞价）、`src/ohcobid/agents/llm_bid.py::propose_bid`（模型竞价）、`src/ohcobid/protocol/allocator.py::allocate`；端侧对应 `ohos-app/ohcobid-framework/src/main/ets/Bidding.ets` |
| 证据 | 主实验 G0/G1/G2/G3 四臂对照（`results/`）；Bid 由 MT19937 确定性生成，与 CPython 逐位一致（`docs/process/A4-BID-VECTORS-REFERENCE.md`，9 条向量 diff=0） |
| 边界 | **主实验的三个 Agent 用同一个模型**；异构实验 n=20、McNemar **p=0.2188 不显著** |

#### 创新 2：证据驱动的异议治理与可信锁定

| 项 | 内容 |
| --- | --- |
| 论点 | 异议有生命周期；**未解决的有效异议锁不上**；「放弃」不等于「解决」 |
| 代码 | `src/ohcobid/protocol/vdr.py`（`blocks_lock` / `is_genuinely_resolved`） |
| 证据 | `docs/evidence/VDR-GATE-AUDIT.md`（18 条故障注入全部检出）；`tests/test_vdr_lock_gate.py`（17 条） |
| **关键不变量** | `ARCHIVED` **不解除阻断** —— 只有 `exit_reason == RESOLVED` 才放行。**代码位置 `vdr.py:216`（`is_genuinely_resolved`）** |
| 边界 | 异议只在**被锁定的结论**无效时进入门控 —— 这是「提案者有效性门控」，**不是「投票聚合」**（见 `ohos-app-reuse-fixture/README.md`） |

#### 创新 3：跨实现一致性与可验证的系统可靠性

| 项 | 内容 |
| --- | --- |
| 论点 | **同一份协议三套独立实现**（Python / ArkTS / C），且行为一致 |
| 代码 | `vdr.py` / `VdrStateMachine.ets` / `vdr_state.c` |
| 证据 | **两层**：① 迁移表 `tests/test_vdr_transition_conformance.py`（穷举 7×7）；② **行为语义** `tests/test_vdr_behavior_conformance.py`（5 组生命周期 × 3 套实现 = 15 条） |
| 边界 | **比的是迁移表，不是运行时语义**（文件头自己写着） |

---

### ③ 系统实现 —— ** 需明确边界**

| 项 | 内容 |
| --- | --- |
| 论点 | 协议层与 OpenHarmony 能力**相接**，不是纯 Python 脚本 |
| 代码 | ArkTS 端：`ohos-app/ohcobid-framework/src/main/ets/`（11 个模块）；原生层：`src/main/cpp/`（3,008 行 C） |
| 证据 | 模拟器实拍：`docs/evidence/offline-dp-strategy.jpeg`（设备自己算 + 自己判）、`reuse-fixture-lock-disputed.jpeg`（另一个包名的 app 一行依赖） |
| **必须区分的东西** | 见下表 |

| 层级 | 状态 | 不能混成什么 |
| --- | --- | --- |
| **原生 OpenHarmony App（模拟器）** | 真编译、真安装、真前台（`install bundle successfully` + `#FOREGROUND`） | 不是真机 |
| **QEMU openEuler + DSoftBus 兼容栈** | softbus 服务能起、publish/subscribe 返回 0 | **不是原生鸿蒙系统** |
| **DSoftBus 会话（跨节点）** | **兼容评估环境已打通**（`adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json` 全部 `ok:true`）； **OpenHarmony 硬件未验证**；2026-10 改用其余网络模式时未复现 | **不能说「跨设备已打通」** |
| **跨设备协商** | 走 **TCP 桥**，`diff_count = 0` | **不是 DSoftBus**（两条不同的东西） |

**依据**：`docs/OPEN-ITEMS.md` 第二十二~二十四节（四种模式原始日志）。

---

### ④ 可靠性 —— ** 已有较强证据**

| 子项 | 断言 | 产物 | 复现 |
| --- | --- | --- | --- |
| **并发安全** | 状态迁移「读-查-写」原子 | `tests/test_concurrency_consistency.py` | 10,000 轮；**修复前几百次静默损坏（首次观测 298）→ 修复后 0** |
| **阈值稳健** | 0.6 落在平台区 `[0.4, 0.8]` | `docs/evidence/THRESHOLD-SENSITIVITY.md` | `python tools/threshold_sensitivity.py`（零 API） |
| **异议不可绕过** | 归档不解阻断；暂缓不能归档 | `tests/test_vdr_lock_gate.py`、`tests/test_suspended_objection.py` | pytest |
| **收敛有界** | 轮次 ≤ min(max_rounds, budget+1) | `vdr.py` 的 `run_vdr` | `tests/test_vdr.py` |

**⇒ 这一维的证据链最完整。** 但注意：**并发测试是单进程线程级**，不是分布式一致性证明。

---

### ⑤ 性能 —— ** 已有证据（但要说清是哪一层的性能）**

| 层 | 指标 | 值 | 产物 |
| --- | --- | --- | --- |
| **框架本体** | 2/4/8 Agent 的 CPU / RSS / 延迟 | 单核当量 92–97%、RSS 31.5MB 恒定、8 Agent P50 0.92ms | `docs/evidence/RESOURCE-BENCHMARK-2026-10-30.md` |
| **协商成本** | 调用次数 / tokens | G3 **1 次 / 170.0** vs Debate **6 次 / 1413.4** | `README.md` 主表 |
| **原生编解码** | C vs ArkTS | **199 ns vs 6,030 ns（30.3x）** | `docs/architecture/NATIVE-LAYER.md` |

** 三条不能混：**

- 「Lite」指的是**调用次数**（1 vs 6），**不是 CPU**；
- 30.3x 是**纯 framing 微基准**，不含 JSON/NAPI/socket，**端到端 p99 没测**；
- 资源基准是**A 组（Mock，零模型调用）**，**B 组（真实模型）没做**（无凭据）。

---

### ⑥ 可复现性 —— ** 待总检**

| 项 | 状态 |
| --- | --- |
| Git 基线 | `a53debe` |
| 一条命令跑全部闸门 | `python tools/presubmit.py`（54 项，~200s） |
| 零 API 的离线复现 | 阈值敏感性 / 资源基准 / 自证重放 / 扩展一致性 |
| 原始数据 | `results/`（1,264 条 per-task）、`results/resource-bench/` |
| **缺** | **没有 Git tag**； 干净 clone 的完整验证没有写成一页 |

**⇒ 待总检的具体动作**：打 tag、写一页「clean clone → 46 项全过」的说明。

---

### ⑦ 展示效果 —— ** 待核验**

| 项 | 状态 |
| --- | --- |
| 演示卡 | `docs/process/prep/DEMO-CARD.md`（30 秒四步 + 三个必问的答法） |
| 离线演示 | 实拍（`offline-dp-strategy.jpeg`）：设备算 155 → 自己判非最优 → `lock_disputed` |
| 复用演示 | 实拍（`reuse-fixture-lock-disputed.jpeg`）：另一个包名、一行依赖 |
| **缺** | 录屏； 评委视角的完整 walkthrough |

---

## 三、三个核心创新的一句话版（**答辩第一段就用这个**）

> **OH-CoBid-Lite 做的是：多台设备一起决定一件事时，「有未解决的有效异议就锁不上」。**
>
> 三个技术支柱：
> 1. **多 Agent 自主协商** —— 按能力/成本竞价，不是把多个模型串起来；
> 2. **证据驱动的异议治理** —— 异议有生命周期，「放弃」不等于「解决」，归档不解除阻断；
> 3. **跨实现一致性** —— 同一份协议 Python / ArkTS / C 三套实现，
> **迁移表 + 行为语义**两层对照；行为级测试抓出过两套实现的锁定判定缺陷。

**支撑证据（不是核心创新）**：资源开销、阈值平台区、30.3x 编码加速、900 次运行。

---

## 四、冻结基线的三份清单

### A. 代码基线

| 项 | 值 |
| --- | --- |
| commit | `a53debecaa39bd9b8a836636118ca1dc0db95daa` |
| 时间 | 2026-10-31 01:14:30 +0800 |
| 三套状态机 | `src/ohcobid/protocol/vdr.py`<br>`ohos-app/ohcobid-framework/src/main/ets/VdrStateMachine.ets`<br>`ohos-app/ohcobid-framework/src/main/cpp/vdr_state.c` |

### B. 数字口径（**冻结后不许漂**）

| 数字 | 值 | 命令 |
| --- | ---: | --- |
| 宿主测试 | **272** | `python tools/test_native_host.py`（76+89+107） |
| pytest 测试项 | **889** | `pytest tests/ --collect-only -q` 求和 |
| 自动化闸门 | **46** | `python tools/check_gate_count.py` |
| 主实验运行 | **900** | `results/` |
| TLA+ 可达状态 | **440** | `docs/architecture/FORMAL-VERIFICATION.md` |

### C. 允许打破冻结的三种情况（**仅此三种**）

1. **正确性缺陷** —— 状态机 / 锁定 / 异议 / 并发出现真实漏洞；
2. **参赛硬性要求缺口** —— OpenHarmony 要求证据不足；
3. **演示阻断** —— 评委无法运行、复现或理解核心功能。

**其余（再加 Agent、再做消融、再优化几个百分点）—— 不做。**

---

## 五、这份表自己的边界

1. **「已有较强证据」不等于「已被外部核验」** —— 本表是自评，标注的是**证据强度**，不是**评审结论**；
2. **三套实现一致 ≠ 语义一致** —— 一致性测试只比迁移表；
3. **可靠性的并发测试范围是单进程线程级** ——测试用 `threading.Thread` 而不是多进程/多设备，该文件头部写明了这条边界（见 [`tests/test_concurrency_consistency.py`](../../tests/test_concurrency_consistency.py)）；
4. **性能只覆盖框架本体** —— B 组（真实模型）未做。
