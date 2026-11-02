# 创新对比：与常见多 Agent 协商方式的机制差异

> **两个写作纪律**（外部评审 2026-10-31 明确要求）：
>
> 1. 「常见方式」只是**机制类别**，**不声称所有现有系统都存在这些缺陷**；
> 2. **不声称我们在准确率 / 可靠性 / 性能上全面优于其他方案** ——
> 除非有**同任务、同模型、同配置**的对照实验。我们没有那样的对照。
>
> **⇒ 本文只讲「机制长什么样」和「我们的机制带来了什么能力」，不讲「我们更好」。**

---

## 一、核心观点（先说这一句）

> **OH-CoBid-Lite 的创新重点，不是让多个 Agent 一起讨论，
> 而是让协商过程中的异议具备「可验证、可追踪、可约束最终执行」的生命周期。**
>
> 普通多 Agent Debate 解决的是「**怎么达成一致**」；
> 我们解决的是「**达成一致之后，凭什么可以执行**」——
> 这是两个不同的问题，而后者的后果更严重：**错的决策一旦执行，不可逆。**

---

## 二、机制差异表

| 比较维度 | **常见多 Agent 协商方式**（机制类别，非缺陷指控） | **OH-CoBid-Lite 的机制** | 对应证据 |
| --- | --- | --- | --- |
| **分歧处理** | 在对话中提出、投票表决、或取多数意见 | **独立的异议生命周期**（VDR）：`OPEN → VERIFYING → VALIDATED → RESOLVED / REJECTED / SUSPENDED → ARCHIVED`，非法迁移直接抛错 | `src/ohcobid/protocol/vdr.py`；`tests/test_vdr.py` |
| **证据约束** | 依赖模型自行判断对方说得对不对 | **主张必须带可重算的证据**才进入门控；证据可被第三方用同一份规则重算 | `src/ohcobid/protocol/evidence.py`；`docs/evidence/VDR-GATE-AUDIT.md`（18 条故障注入全部检出） |
| **未解决异议** | 可能随对话结束而丢失，或被后续轮次覆盖 | **高严重度但说不清的异议进入 `SUSPENDED`** —— 锁不上，等人补证据；**不能被归档绕过、不能被预算耗尽解除** | `tests/test_suspended_objection.py`（10 条） |
| **锁定判定** | 依赖最终答案或投票结果 | **综合四件事判定**：是否真解决、是否暂缓过、是否成立过（历史）、权重是否达阈值 | `tests/test_vdr_behavior_conformance.py`（15 条跨语言） |
| **并发处理** | 取决于具体实现 | **状态读取 / 合法性检查 / 状态写入 / 历史追加 + 退出原因**在**同一临界区**内原子完成 | `tests/test_concurrency_consistency.py`（10,000 轮） |
| **多语言落地** | 通常围绕单一运行时 | **Python / ArkTS / C 统一行为语义**，由同类输入对照验证 | `docs/architecture/CROSS-LANGUAGE-BEHAVIOR.md` |

---

## 三、这张表里最值钱的一行：**锁定判定**

**它不是一个「功能」，是一条不变量：**

> **「放弃」不等于「解决」。一条成立过、但没被真正解决的高权重异议，**持续挡住锁**。**

这一条挡住了三个具体漏洞：

| 漏洞 | 挡法 |
| --- | --- |
| 「修正失败 → 归档 → 自动放行」 | `is_genuinely_resolved` 要求 `exit_reason == RESOLVED`；`BUDGET_EXHAUSTED` / `REVISION_FAILED` 都不算 |
| 「暂缓后重开一次就解除」 | `SUSPENDED` 一旦进过 `history` 就无条件阻断，只有**真解决**才放行 |
| 「用归档绕过暂缓」 | 迁移表里 `SUSPENDED` 出度**只有** `{VERIFYING}`，`SUSPENDED → ARCHIVED` **非法** |

---

## 四、 这个机制**没有**带来什么（必须一起说）

| 不能声称 | 为什么 |
| --- | --- |
| **准确率更高** | 难题集上 G3 成功率 **0.40 = 单 Agent**（`README.md` 主表）。我们赢的是「错答不进执行」，不是「答得更对」 |
| **成本更低** | 主表 G3 **1 次调用 / 170 tokens**，但那是「Bid 由程序生成」的口径；模型生成 Bid 是 **4 次 / 744.6** |
| **异构更好** | 异构实验 `0.40 → 0.60`，**McNemar p = 0.2188 不显著（n=20）** |
| **对外部基准更优** | GSM8K n=20 单 seed：G3 **0.75 < G1 0.80** |
| **可靠性更高** | 并发测试是**单进程线程级**，不是分布式一致性；阈值敏感性只覆盖 `F1`/`F4` 两类错误 |

**⇒ 这张表论证的是「机制不同」，不是「机制更优」。**
**要论证「更优」，需要同任务、同模型、同配置的对照 —— 我们没做。**

---

## 五、OpenHarmony 赛道的定位：**机制的系统化落地**

创新在**机制**，赛道契合在**落地**。四层各有实际内容：

| 层 | 内容 | 状态 |
| --- | --- | --- |
| **Python** | 参考实现 + 实验与验证 | 主实验 900 次、1,264 条 per-task 结果 |
| **ArkTS** | OpenHarmony 应用侧实现（`@ohcobid/framework`） | 模拟器真编译真安装真前台 |
| **C** | 原生实现 + 宿主测试（272 项） | 含 ASan/UBSan |
| **跨实现行为对照** | 验证三套实现遵守**同一套可信锁定规则** | 15 条（5 场景 × 3 实现） |

### 不能写成什么

| 不能写 | 准确说法 |
| --- | --- |
| 「OpenHarmony 原生分布式协商验证通过」 | DSoftBus 在**兼容评估环境**已打通（非硬件）；跨设备协商另有一条路走 TCP 桥 —— **不是同一件事** |
| 「设备间通过 DSoftBus 通信」 | 同上 |
| 「真机验证」 | 全部实测在**模拟器**（OpenHarmony 7.0.0.105 / API 26 / x86_64） |

---

## 六、缺陷发现过程：**为什么行为级测试是必要的**

> 外部评审要求：**保留缺陷发现过程，不要只留最终的绿色报告。**

### 原来只测到哪一层

`tests/test_vdr_transition_conformance.py` 比的是**迁移表**（7×7 的边）。
它自己的文件头写着边界：

> 表一致**不代表**语义一致（比如「同状态幂等」是三份各自的行为）。

### 补上行为级之后，立刻炸了

新增 `tests/test_vdr_behavior_conformance.py`：同一组输入走完整生命周期，
比对 `history` / `is_genuinely_resolved` / `blocks_lock`。

**第一次运行（修复前）：**

```
A_resolved:         ArkTS isGenuinelyResolved()=False, Python=True
B_budget_exhausted: ArkTS blocksLock()=False,  Python blocks_lock=True
C_suspended:        ArkTS blocksLock()=False,  Python blocks_lock=True
D_suspended_then_resolved: ArkTS isGenuinelyResolved()=False, Python=True
（C 侧同样的四条）
```

**8 条红。** 两个缺陷：

| # | 缺陷 | 后果 |
| --- | --- | --- |
| 1 | ArkTS / C 的 `is_genuinely_resolved` 用 `status == RESOLVED` 判定 | 完整生命周期走完后 `status` 已是 `ARCHIVED`，判定取值为假。复现见 `tests/test_vdr_behavior_conformance.py` 场景 A |
| 2 | ArkTS / C 的 `blocks_lock` 用 `status == VALIDATED` 判定 | 异议归档后判定取值为假，核心不变量在设备端不成立。复现见同文件场景 B / C |

**根因**：Python 在 2026-10-28 修过缺陷 1（注释里写着「它永远返回 False」），
**ArkTS 与 C 当时都没同步**。

### 修复后

三套统一成同一判定顺序：

```
1. 真解决了 -> 放行
2. 曾经 SUSPENDED -> 无条件阻断
3. 历史里没有 VALIDATED -> 不阻断
4. 其余 -> 权重达阈值才阻断
```

**15 条全过。**

### 这个故事要说明什么

| 检查层次 | 能发现什么 | 这次 |
| --- | --- | --- |
| 状态定义一致 | 漏状态、命名不一致 | 早就做了 |
| 迁移规则一致 | 非法迁移、迁移遗漏 | 早就做了 |
| **行为语义一致** | **归档后绕过锁、解决判定失效** | **← 这次才做，一次抓出两个真 bug** |

**⇒ 如果只比迁移表，这两个 bug 永远发现不了 —— 因为迁移表是对的，判定函数是错的。**

### 边界

**15 条全过 = 这五种场景下三套实现行为一致。**
**不等于所有输入组合都已形式化证明等价**（本次覆盖 5 组输入，见 `tests/test_vdr_behavior_conformance.py` 的 `SCENARIOS`）。

---

## 七、复现

```bash
# 迁移表一致性（7×7 边）
pytest tests/test_vdr_transition_conformance.py -q

# 行为语义一致性（5 场景 × 3 实现）
OHCOBID_ZIG=<zig 路径> pytest tests/test_vdr_behavior_conformance.py -q
```

**缺 node 或 C 编译器的环境会 skip C/ArkTS 侧 —— 明示跳过，不假装通过。**
