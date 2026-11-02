# 主张—证据索引

> 每个对外结论都能定位到**具体文件、测试或运行记录**，而不是只写一句「已验证」。
> 用法：评委问哪条，直接翻到那一行的「证据」列。

---

## 零、口径声明（先读这一节）

> 这一节是 `docs/process/external-review-summary.md` 第 3.2 条承诺过的那份「全局声明」。
> **2026-10-25 补上并扩写** —— 原文声称已加入，实际没有，这里补齐。

### 1. `correct` / `task_success_rate` 不循环

`correct` = **答案与 `expected`（真值）比较**的结果。`expected` 不是本项目产出的，
所以这个指标**不构成自证**。

### 2. 两个「未检出」口径，分母不同

| 字段 | 分母 | 含义 |
| --- | --- | --- |
| `undetected_error_rate` | **全部运行数** | 未检出错误占全部运行的比例 |
| **`undetected_error_ratio`** | **错误数** | **错误中**未检出的比例（与「漏检率」三个字相符） |

**两者在错误率低时差别很大。** 完整性说明见 `docs/UNDETECTED-ERROR-TWO-DENOMINATORS.md`。

### 3. 「0 漏检」是恒等式，不是检测能力

checker 与评分器调用同一个 `run_validator`、同一份 `task.expected`，
所以「评分器说错 ⇒ checker 必然反对」。**`undetected = 0` 是结构保证，不能当检测能力证据。**

真正的检测能力只有 A3 实验能给出（弱校验器 `gap = 0.667`），且**只在那组任务上**。

### 4. 「零错误」与「零漏检」不是同一个 0

成功率 1.000 的方法，`undetected_error_rate = 0` 是**因为它没有错误**，
不是**因为它检出了**。新口径下这种情形填 `—`（`None`），**不填 0**。

### 5. `error_rate` 可加分解

```
error_rate = answer_error_rate（跑成了但答错）+ execution_failure_rate（根本没跑成）
```

**旧写法把两者混成一个数，一次网络故障会推高「模型错误率」。**

### 6. 对端不可达 ≠ 没有异议（F5）

`F3_execution`（对端在、执行失败）严重度低、不阻断 —— 合理，因为我们知道它没答案。
**`F5_unreachable`（对端完全联系不上）必须阻断** —— 我们**不知道**它有没有异议。

把 F5 记成 F3 会让**一次网络故障伪造出「一致同意」**。见 `docs/process/F5-UNREACHABLE-VS-F3.md`。

---

## 一、五条核心主张

| # | 技术主张 | 证据 | 不证明什么 |
| --- | --- | --- | --- |
| 1 | **未解决的有效异议会阻断锁定** | `docs/evidence/VDR-GATE-AUDIT.md`（G3/G4 两条路径的区别）；`tests/test_vdr.py` 40 项 + `tests/test_vdr_isolation.py` 11 项，全过；状态白名单在 `src/ohcobid/protocol/vdr.py:71` | **G3 主实验方法本身不设 VDR 门控**（设计如此），只有 G4 强制 |
| 2 | **交叉检查让「错误中未检出」从 1.00 压到 0.00**（按「全部运行」分母是 0.60 → 0.00） | `docs/ATTRIBUTION.md` 第一节表；原始数据 `results/h20-*/e2e.json`；复算 `tools/merge_h20.py`；机器可读 `results/h20-ATTRIBUTION.json` | 成功率**不变**（0.40，五个方法全一样）；不证明换模型成立 |
| 3 | **鸿蒙端应用真编、真装、真运行** | `docs/evidence/ADAPTATION-EVIDENCE.md`；原始记录 `docs/evidence/emulator-run-20261021.txt`（**OS 版本 `OpenHarmony-7.0.0.105` / API 26**；证据文件里的 `emulator 7.0.0.107` 是`const.product.software.version`，属另一个字段，见 `ADAPTATION-EVIDENCE.md` 版本澄清段。`install bundle successfully`、`state #FOREGROUND`）；截图 `docs/assets/emulator-ohcobid.jpg` | **不是 OpenHarmony 6.0.0.1 真机**；架构是 x86_64 模拟器，非 arm64 真机 |
| 4 | **通信层在兼容栈上跑通** | `results/l4-dsoftbus-formal-20261006.json`（4 条 / 808 字节 / `broadcast_drops = 0` / `criteria_passed = true`）；`adapters/ohos/evidence/qemu-runs/` 保留批次；证据登记 `adapters/ohos/evidence/citations.json`（6 条断言全核对通过） | **不是双机真机协商**；跨设备决策是 mock；900 次主实验全在 loopback |
| 5 | **结果可复现** | 冻结配置 `src/ohcobid/experiments/configs/frozen_v1.json`；任务集 `datasets/tasks_hard_v2.json` + 5 个切片；运行脚本 `tools/merge_h20.py`；离线测试 889 项；`tools/check_links.py` 与 `tools/check_evidence_citations.py` 均通过 | 复现需要模型 API 额度；同一模型（`deepseek-chat`）之外未验证 |

## 二、支撑性主张

| 技术主张 | 证据 | 不证明什么 |
| --- | --- | --- |
| **异构 Agent 的认知差异是真实的** | 三家全同：异构 3 题 vs 同构 10 题；三家全不同：异构 9 题 vs 同构 4 题（`docs/architecture/HETEROGENEITY-RESULT.md`，n=20 单 seed） | 不依赖显著性，但 n=20 只能当方向 |
| **异构提升正确率但不显著** | 0.40 → 0.60（+4 题），McNemar **p=0.2188** | **不显著**，不能当结论 |
| **异构下「错不上路」有价差** | 执行且错误：G1 5/20=0.25 vs G3 0/20=0.00；G3 另有 8/20 被拦为 `lock_disputed` | n=20 单 seed；G3 的代价是 40% 无决策 |
| **本机 LLM 可跨三家厂商** | `deepseek-chat`(官方) / `glm-5.3-flash` / `gpt-6-sol`(中转) 三者冒烟测试全通；按模型前缀分派凭据见 `openai_compatible.py` | 中转站的 `deepseek-v4.1-flash` 返回非 JSON，未启用 |

| 框架层已可被第三方复用 | `ohos-app/ohcobid-framework/`（`ohos-app/ohcobid-framework/src/main/module.json5` 里 `"type": "har"`）；`ohos-app/entry/oh-package.json5` 真实依赖；`es2abc` 编译 exit=0（`docs/FRAMEWORK-LAYER.md`） | 没有打包成 `.har` 文件发到 ohpm；依赖方式是本地 `file:` |
| 契约与逻辑检查全绿 | `python ohos-app/verify-structure.py` → 87/0；`ohos-app/contract-test.py` → 15/0；`ohos-app/logic-test.mjs` → 10/0 | 静态/契约检查不等于设备上逐项交互验证 |
| 注入故障 **检出 18/18（100%）**；其中**检出并解决 1/3、未解决按设计阻断 1/3**。预注册边界：**「本实验只支持一句结论：有效反对可以阻止未经解决的问题进入 Lock；不得表述为 VDR 保证正确性」** | `results/fault_injection_v1/verdict.json`（预注册判据 + 逐条记录） | 该实验的 ground truth 设计有已知争议（见 `docs/PERFORMANCE-STABILITY.md`） |
| 性能：全机制比独立多 Agent 快 3.06 倍 | `docs/PERFORMANCE-STABILITY.md`；`results/h20-*/e2e.json` 的 `mean_duration_ms` | 延迟数据来自 loopback，不是真实网络 |
| 成本：+0.1 tokens（+0.1%） | `docs/ATTRIBUTION.md` 第三节 | 只测了 `deepseek-chat` 一家 |

## 三、每条主张的核验命令

```bash
# 主张 1：门控
python -m pytest tests/test_vdr.py tests/test_vdr_isolation.py -q

# 主张 2：归因
python tools/merge_h20.py
cat results/h20-ATTRIBUTION.json

# 主张 3：鸿蒙端
python ohos-app/verify-structure.py        # 104/0
python ohos-app/contract-test.py           # 15/0
node ohos-app/logic-test.mjs               # 10/0
cat docs/evidence/emulator-run-20261021.txt

# 主张 4：通信
python tools/check_evidence_citations.py   # evidence_citations_ok=True

# 主张 5：可复现
python -m pytest tests/ -q                 # 477 passed
python tools/check_links.py                # 死链 0
python tools/verify_headline_numbers.py    # 12 条头条数字逐条重算
```

## 四、明确不主张的事（一条都不写进材料）

1. 我们没有在 **OpenHarmony 6.0.0.1 Release** 上部署过
2. 我们没有在 **arm64 真机**上运行过
3. 我们没有完成**双机软总线联调**
4. 我们的机制**不提升成功率**
5. ~~我们的跨设备决策是 **mock**~~ → **2026-10-25 更新：已不是 mock。** 两台模拟器上各跑一个 App，A 主动发起 TCP 连接、B 用本地 MT19937 算 Bid 回传，跨设备 VDR 闭环判出 `lock_disputed`，与 Python 独立验算 `diff_count=0`。**但传输层是 `hdc fport`+TCP，不是 DSoftBus**（见第 3 条与 `C14-C15-DUAL-EMULATOR-RESULT.md`）；**且只有一台物理主机上的两个模拟器实例**，不是跨机器。
6. 我们没有**内核模块或驱动**

## 五、维护方式

新增任何对外数字时，必须同时在本文对应行加上「证据文件路径」与「不证明什么」两列内容，
否则三处会拦下来：`tools/check_links.py`（死链）、`tools/check_claim_consistency.py`（同一说法在不同文档里不一致）、以及人工评审。
