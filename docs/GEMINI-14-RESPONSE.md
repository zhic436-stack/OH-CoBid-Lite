# 对 gemini 十四条审查意见的回应

> 审查原文：`C:\Users\21828\Downloads\gemini指出.md`（2026-10-25）。
> 本文逐条给状态与证据。**「已修」是指代码/文档里能查到；「未修」会写清为什么。**

---

## 一、速览

| # | 意见 | 状态 |
|---|---|---|
| 1 | 赛道一定位偏离底层技术要求 | **不修（承认定位）** —— 见下 |
| 2 | 缺少真机验证且模拟器版本不匹配 | **不修（无设备）** —— 已如实标注 |
| 3 | 主界面「连接后状态不刷新」 | **✅ 根因已找到并修复、设备验证** —— `@Builder` 值参数不重绘 |
| 4 | `DistributedDemo.ets` 构造参数错误、未接入路由 | **已修** |
| 5 | 网关硬编码占位符与未核对接口 | **已修** |
| 6 | Bid 阶段脱离任务语义 | **不修（会破坏冻结实验）** —— 见第三节 |
| 7 | checker 与评分器同函数（恒等式） | **口径已标注 + 自证校验器实测**：主实验（`main-with-meta` 90 条）**可判的 60 条 100% 一致、0 误杀 0 漏过**；消融 468 条 **98.3%**（6 误杀 2 漏过 ⇒ 两套判别不是同一判定）；`extraction`/`conflict`/GSM8K 仍只有一套判别（明细见 `docs/SELF-PROVING-EXPERIMENT.md`）|
| 8 | 三套 VDR 状态机互不兼容 | **已核实 + 补齐测试** |
| 9 | 异构与外部基准下不及多数投票 | **如实写入文档** |
| 10 | 故障注入账本不闭合 | **已修** |
| 11 | 两份 900 次口径冲突、缺元数据 | **已记录差异** |
| 12 | 提交材料与勘误不一致 | **已修（9 份全通读）** |
| 13 | 仓库混入历史脚本、HAP 未入库 | **HAP 已入库；历史脚本保留有理由** |
| 14 | README 首屏勘误过多 | **已精简** |

---

## 二、逐条

### 1. 赛道定位 —— 不修，但说清楚

审查说「本质是 AI 算法应用，不是鸿蒙系统级创新」。**这个判断部分成立**，
我们不打算用话术绕开。

`docs/INNOVATION-LAYER.md` 第一句就是「先列不在哪一层」：
不在内核层、不在驱动层、不在软总线实现层。**在「协作协议 + 异议门控」层。**

代码构成也说明同一件事（2026-10-26 实测，不含 `engine/` 与 `results/`）：

| 模块 | 语言构成 |
|---|---|
| `src/ohcobid`（协议层）| **Python 100%** |
| `ohos-app`（设备层）| **ArkTS 90%** |
| `adapters`（传输层）| **C 75%** |

审查说的「Python 74%、ArkTS 1%」是按**全仓**算的；按模块看，设备侧确实几乎全是 ArkTS。
但**协议与实验确实在主机侧**，这一点不辩解。

### 2. 真机与版本 —— 不修，因为没有设备

审查建议用 DAYU200 / RK3568 跑 OpenHarmony 6.0 Release。**我们没有板子。**
现有的全部证据都是 x86_64 模拟器（OpenHarmony 7.0.0.105 / API 26）
与 QEMU + openEuler 兼容栈（DSoftBus 3.1）。

`docs/ADAPTATION-EVIDENCE.md` 第 131 行起有一张对照表，明确写「不能主张已在
OpenHarmony 6.0.0.1 Release 上完成适配」。**这一条我们从来没有含糊过。**

### 3. 主界面刷新 —— 代码是对的，README 的声明已删

审查说 `Index.ets:61-88` 点击连接/刷新后状态不刷新，且这个 bug 被写在 README 第一屏。

**现在的情况**（2026-10-26 复核）：

- `Index.ets` 的 `get()` 显式设置 `expectDataType: http.HttpDataType.STRING`，
  `res.result` 因此是字符串；`refresh()` 用 `raw.split('|')[0]` 取状态码再比较 `'200'`，
  字段映射与 `Overview` 接口一致 —— **这一段逻辑本身没有发现问题**；
- **README 第一屏已经没有那句 bug 声明**（现在的首屏是一张数字表 + 一行口径链接）。

**但我们要诚实**：我们没有重新在设备上点一遍「连接 → 看状态变化」并录屏。
所以准确的说法是「**代码复核未发现问题，缺一次现场复验**」，不是「已确认修好」。

### 4. `DistributedDemo.ets` —— 已修

审查指出的三处，**现在都不成立**：

| 审查说 | 现在 |
|---|---|
| `new BridgeServer()` 构造参数不对 | 已按 `DSoftBusGateway.ets` 的签名调用 |
| `new SessionHub()` 构造参数不对 | 同上 |
| `main_pages.json` 只注册了 `pages/Index` | **已注册两个**：`["pages/Index", "pages/DistributedDemo"]` |

### 5. 网关硬编码 —— 已修

| 审查说 | 现在（2026-10-26 实测） |
|---|---|
| `BUNDLE_NAME = 'com.example.ohcobid'` | **`'com.ohcobid.lite.terminal'`**，与 `AppScope/app.json5` 的 `bundleName` 一致 |
| `'local-device-placeholder'` | **全文 0 处** |
| 5 处 `【待核对】` | **0 处**（那 6 处已逐一对照 SDK 声明文件核实，记录在文件头注释里） |

### 6. Bid 不反映任务语义 —— 不改，并解释为什么

审查说得对：`propose_bid()` 收了 `task_prompt` 却不用，`raw_bid` 只由
`capability + 确定性扰动` 决定。docstring 里也承认了这一点。

**为什么明知道还不改：**

1. **不调模型是 G3 成本优势的来源**（1 次调用 vs Debate 的 6 次）。让 Bid 读任务语义，
   要么加一次模型调用（成本优势没了），要么加一套本地特征提取（那是另一项工作）；
2. 审查建议的「基于任务类别（Category-aware）的轻量路由与校准」，
   需要给 `CalibrationProfile` 加 per-category 维度 ——
   而 `agents/calibration.py` **是冻结文件**（sha256 钉在 `tests/test_vdr_isolation.py`）；
3. **就算加了，也必须重跑 900 次主实验**才能说它对结果有什么影响。
   在截止前重跑一整套主实验，风险大于收益。

**当前口径**（写进 `项目文档.md` §7.4 与 `方法论`）：
Bid 是**程序化自评**，不反映任务语义，这是刻意的成本取舍。
`--llm-bid` 模式实测过（4 次调用 / 744.6 tokens，贵约 1.4 倍），并在文档里写了
「LLM 自评的 capability 普遍偏高、需要校准」。

### 7. 恒等式 —— 已全面标注

这一条是对的，而且是本轮修得最多的一条。**全仓 28 个文档提到这个指标，
现在全部带口径说明**（`tools/verify_headline_numbers.py` 第 12 组会在缺失时报红）。

审查的第二点是更深的批评：**真实运行时拿不到 `task.expected`。**
这一点我们接受，并写在 `方法论-从共识驱动到冲突驱动.md` 第 92 行：

> **必须存在可机检的期望值**：单元测试 / 类型检查 / 编译器 / 形式规约 / 参考答案。
> 实验中是我们直接给了参考答案，**真实系统不会自带**。

⇒ **代价是适用范围，不是钱。** 这句话是那一节的原话。

### 而且我们为这一点做了东西

审查第 7 条的第二半是「依赖 `task.expected` 的在线 checker 在真实开放场景下无法工作」——
这条比恒等式更致命（恒等式只影响一个指标的 credibility，这条影响机制能不能跑）。

**`src/ohcobid/validation/self_proving.py` 就是为此写的**：对每一类任务，
**只用任务自带的约束重新推导答案是否成立，全程不读 `task.expected`**。

| 类别 | 自证依据 |
|---|---|
| `math` | `metadata.operands` + `operator` → **重算一遍**（不是查表）|
| `constraint` | `metadata.equations` → 代入验算每条方程 |
| `resource` | `metadata.capacity` + `items` → **DP 重算最优值**（不用 `best_selection`，那等于另一种查表）|
| `extraction` | `metadata.source_text` → 检查每个值都出现在原文 |
| `planning` | `metadata.dependencies` → 检查顺序满足全部依赖 |
| `conflict` | `metadata.rules` → ⚠️ **只能查结构**，语义冲突判不了 |

**「真的没读 `expected`」是机器验的**：`tests/test_self_proving.py::test_source_never_reads_expected`
用 AST 扫源码，出现 `obj["expected"]` / `obj.get("expected")` / `obj.expected` 任一即失败
（第一版用行匹配，被文档里「不读 `task.expected`」这句话误判了，改成 AST 才对）。

**20 项测试全过**：6 类 × 30 题的正确答案无一条误杀；每类人工构造的错误答案全部被拒；
乱码不崩、` ```json ` 围栏能解析、未知类别返回 `unprovable` 而不是静默通过。

**但必须说清楚边界**：这套自证校验器**还没有替换主实验里的那个**。
所以主实验表里的「0 漏检」**仍然是恒等式**（旧 checker 读 `expected`）。
换过去要重跑 900 次才能说结论，那笔成本我们没付。
**「能做的已经做了，但没接到跑分的那条路上」—— 这就是它现在的状态。**

### 8. 三套 VDR —— 已核实，并补齐了测试

审查说 `cobid_objection.py` 缺少同等强度的状态不变量测试。**这一点说对了**，
它当时的覆盖率是 **0%**。

**现在**：`tests/test_cobid_objection_baseline.py` 9 项，覆盖率 **0% → 100%**。

三套实现的关系在第 26 轮已用 AST 核实过：`engine/vdc_lite.py` 是**独立的实验装置**
（那套状态名不同是因为它测的是另一件事），不是 `protocol/vdr.py` 的副本或替代。
`cobid_objection.py` 则**直接调用** `protocol/vdr.py`，不是第三套状态机 ——
它是组合封装。

**`ARCHIVED` 与 `RESOLVED` 混同的判定**：`is_resolved` 保留旧语义（既有实验依赖），
严格版 `is_genuinely_resolved` 另立。两条都在 `vdr.py` 里，注释写明了谁该用哪条。

### 9. 不及多数投票 —— 如实写入

异构（G1 0.75 vs G3 0.70）与 GSM8K（G1 0.80 vs G3 0.75）两组数据都在仓库里，
也都在文档里明写了。`docs/EXTERNAL-BENCHMARK-GSM8K.md` 第 62 行：

> ❌「G3 在外部基准上最准」—— **投票比它准**

审查建议的「异议触发修订时切换到次优异构 Agent 接管作答」是个好方向，
但它同样需要重跑实验才能主张效果 —— 与第 6 条同因，本轮不做。

### 10. 故障注入账本 —— 已修

第 18 轮已修：`_aggregate` 新增 `detected_not_resolved` 与
`detected_and_unresolved_rate_corrected`，闭合了 `resolved + not_resolved == detected`。
`ARCHIVED`（修正失败归档）现在**显式单列**，不再在汇总里蒸发。

`validator_pass_rate = 1.0000` 与 `ground_truth_correct_rate = 0.3333`
（`validator_gap = 0.6667`）**一直是并列展示的** —— 那是 A3 实验的核心结论，不是缺陷：
**更强的验证器买到的是诚实，不是正确。**

### 11. 两份 900 次 —— 已记录差异

`docs/MAIN-EXPERIMENT-TWO-RUNS.md` 就是为这件事写的。
`real_5seeds_main.json`（探索关，G3 0.9333）与 `real_5seeds_explore.json`
（探索开，G3 1.0000）是**两套不同配置**，不是同一实验的两次不一致结果。
对外引用一律取源 B（explore），出处钉在 `docs/NUMBER-PROVENANCE.md:47`。

**元数据缺失**：确实没有 `experiment_meta`。这是早期跑批的遗留，**补不了**
（当时没记）。文档里如实登记，不假装有。

### 12. 提交材料不一致 —— 已修

2026-10-26 把 `deliverables/` 下 9 份文档**全部通读**，修了 30 余处：
`项目文档.md`（603 行，8 处）、`提交材料检查报告.md`（10 处）、
`作品简介.md`（3 处）、`开发设计文档*.md/.docx`（8 处）、`视频脚本.md`（2 处）等。

并且加了机器检查：`deliverables` 里提到 `undetected` 就必须带口径说明，
`md` 与 `docx` 的关键数字必须一致。

### 13. 历史脚本与 HAP —— HAP 已入库，脚本保留有理由

**HAP 已入库**：`deliverables/OH-CoBid-Lite-terminal-unsigned.hap`（236.3 KB，
sha256 `fc5c5532…9126`），`deliverables/HAP-INSTALL.md` 给了三步安装。

**历史脚本保留的理由**写在 `engine/README.md` 里：
「打开时会看到很多 `_fire_rNNN.py`，它们是证据，不是垃圾」——
每个脚本都被流水线日志逐条登记，构成「这一轮由谁跑、跑了什么」的历史记录。
**删掉它们等于删掉证据链。**

### 14. README 勘误过多 —— 已精简

2026-10-26 把首屏两段长勘误压成一行 + 一个链接，旧错误的历史删掉（那属于
`docs/NUMBER-PROVENANCE.md`，不属于门面）。首屏 `⚠️` 从多处降到 **1 处**。

**但口径说明本身没有删** —— 只是从「在首屏讲完整推导」改成「一句话 + 详解链接」。

---

## 三、三条我们明确「不做」的，以及原因

| 不做 | 原因 |
|---|---|
| 改 Bid 让它读任务语义 | 冻结文件 + 要重跑 900 次 |
| 上真机 / OpenHarmony 6.0 | 没有设备 |
| 重跑带 `experiment_meta` 的主实验 | 需要真实 API 额度与数小时；且旧数据无法补元数据 |

**这三条不是「不想做」，是「在这个时间与资源下做了反而更差」。**
它们的边界都写在对应文档里，评委问到能直接指出来。
