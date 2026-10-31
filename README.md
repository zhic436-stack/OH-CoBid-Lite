![OH-CoBid](docs/assets/banner.png)

# OH-CoBid-Lite

### 面向 OpenHarmony 分布式环境的可信多 Agent 自主协商系统

**多个 Agent 可以达成一致 —— 我们解决「达成一致之后，凭什么可以执行」。**

---

## 研究问题

多个大模型 Agent 共享上下文讨论同一问题时，**会迅速收敛到同一个答案**。
交叉检查因此形同虚设：三个 Agent 说同一句话，不是「互相验证」，是**一个人说三遍**。

这是分布式系统里最古老的一个假设失效：**多数一致 ≠ 正确**。
只不过这一次，失效的原因是**参与者失去了多样性**，而不是有人作恶 ——
**而它失效的代价是「错的被执行」。**

> **所以我们做的不是「让多个 Agent 讨论」，
> 是「让异议具备可验证、可追踪、可约束最终执行的生命周期」。**

---

## 三项核心创新

| | 创新 | 一句话 |
|---|---|---|
| **1** | **多 Agent 自主协商** | 按能力与成本竞价协调，不是把多个模型串起来当一个用 |
| **2** | **证据驱动的异议治理** | VDR 管理异议生命周期；**「放弃」≠「解决」**；高严重度不可验证 ⇒ `SUSPENDED` 暂缓 |
| **3** | **跨实现行为一致性** | Python / ArkTS / C 三套状态机，**迁移规则 + 行为语义**两层一致 |

与常见多 Agent 协商方式的逐维机制差异（含**「这个机制没有带来什么」**）：
[`docs/INNOVATION-COMPARISON.md`](docs/INNOVATION-COMPARISON.md)

---

## 三个机制证据

| 证据 | 结论 | 复现 |
|---|---|---|
| **跨语言行为一致性** | 5 组生命周期输入 × 3 套实现 = **15 条全过**。修复前 ArkTS 与 C **各 4 条红** —— 它们的锁判定看当前状态而非历史，**导致归档后绕过锁定** | [`tests/test_vdr_behavior_conformance.py`](tests/test_vdr_behavior_conformance.py) |
| **并发原子性** | **10,000 轮零静默损坏**。变异测试：去掉锁后 10,000 轮出现 **298 次**损坏 | [`tests/test_concurrency_consistency.py`](tests/test_concurrency_consistency.py) |
| **异议不可绕过** | 归档**不解除**阻断（只有 `exit_reason == resolved` 才放行）；`SUSPENDED` 不能被归档绕过、不能被预算耗尽解除 | [`tests/test_vdr_lock_gate.py`](tests/test_vdr_lock_gate.py) · [`tests/test_suspended_objection.py`](tests/test_suspended_objection.py) |

<details>
<summary><b>三个数字，各有口径，<u>不可相加</u></b>（点开）</summary>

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

**缺的是哪个交叉点，画出来才像话：**

```
① 原生 App ↔ 原生 App      端点对，但走 TCP 桥      → 链路不是 DSoftBus
② 兼容栈节点 ↔ 兼容栈节点   链路对（真 DSoftBus）    → 端点不是原生 App
③ 原生 App ↔ 原生 App 走 DSoftBus   ← 缺的是这个
```

> **两条各自成立，但拼不成 ③。这是我们不声称的东西。**
>
> DSoftBus 那次的环境是 `openEuler Embedded 22.03 + DSoftBus 3.1` 的两个 QEMU 节点，
> 私网 `192.168.10.0/24` 互通 —— **是兼容评估环境，不是 OpenHarmony 硬件。**

逐条边界与四种网络模式的原始日志：[`docs/OPEN-ITEMS.md`](docs/OPEN-ITEMS.md) —— 未修表 **20 条**，按主编号计

---

## 从哪读起

| 你是 | 打开这个 | 里面有什么 |
|---|---|---|
| **评委 · 五分钟走查** | [`docs/FINAL-JUDGE-REVIEW.md`](docs/FINAL-JUDGE-REVIEW.md) | 按时间轴的自我压力测试 + 打分 + 问题清单 |
| **要核每个数** | [`docs/COMPETITION-EVIDENCE-MATRIX.md`](docs/COMPETITION-EVIDENCE-MATRIX.md) | 七个评审维度，每格指到文件 / 命令 / 原始数据 |
| **现场演示** | [`docs/DEMO-SCRIPT.md`](docs/DEMO-SCRIPT.md) | 30 秒版 + 三分钟四幕 + 翻车降级预案 |
| **答辩追问** | [`docs/DEFENSE-QA.md`](docs/DEFENSE-QA.md) | 八个高频问题，每题「结论 / 证据 / 边界」三层 |
| **怕我们夸大** | [`docs/FINAL-CLAIMS-CHECK.md`](docs/FINAL-CLAIMS-CHECK.md) | 可声称 / 必须带限定 / **绝对不能声称** |

**只想看要点、不想翻仓库？** → [`submission/README.md`](submission/README.md)（十个文件看完这个项目）

---

## 快速开始

```bash
# 全部闸门（48 项，约 200 秒，零 API）
python tools/presubmit.py

# 一条异议的生命周期（离线，不调模型）
python tools/demo_vdr.py

# 跨语言行为一致性（需要 node；C 侧需要 zig）
pytest tests/test_vdr_behavior_conformance.py -q
```

**可安装的包**（装得上那个）：

| 文件 | 大小 | sha256（前 8 / 后 4）|
|---|---:|---|
| [`OH-CoBid-Lite-terminal-signed.hap`](deliverables/OH-CoBid-Lite-terminal-signed.hap) | 3,102,301 字节 | `7ebf0a41…3b9a` |
| [`OH-CoBid-Lite-terminal-unsigned.hap`](deliverables/OH-CoBid-Lite-terminal-unsigned.hap)（只用于复现构建）| 2,960,851 字节 | `ea8b595f…2914` |

验签：`java -jar hap-sign-tool.jar verify-app -inFile <hap>` → `verify-app success`

<details>
<summary><b>在有设备的环境里跑</b>（点开）</summary>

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
<summary><b>架构全图</b>（点开）</summary>

![模块与功能全图](docs/assets/architecture.png)

</details>

---

## 仓库地图

| 目录 | 是什么 |
|---|---|
| `src/ohcobid/` | 协议层（VDR 状态机、锁定、交叉检查）+ Agent 与评测 |
| `ohos-app/` | 原生鸿蒙应用与 `@ohcobid/framework` 共享包（ArkTS + C 原生层）|
| `engine/` | 协商内核实现与运行证据 |
| `results/` | **实验原始输出** —— 每个数字都能追到这里 |
| `docs/` | 证据、边界、答辩材料（[索引](docs/README.md)）|
| `tools/` | 闸门、复现脚本、演示工具 |

---

## 许可与联系

**Apache-2.0** · 见 [`LICENSE`](LICENSE)

通信侧依赖并感谢：OpenHarmony / DSoftBus、openEuler Embedded、华为云 ModelArts 开发工具链。

**稚辰.** · 上海 · 本科在读 · 方向：AI 前沿与 Agent 系统
[1024111787@qq.com](mailto:1024111787@qq.com) · 更多见 [`CONTACT.md`](CONTACT.md)

---

<sub>README 上一版（1,043 行、38 个标题、两套并行的创新框架）在 git 历史里：
`git show 3309751:README.md`。**内容没删**，只是搬到了 `docs/` 各处。</sub>
