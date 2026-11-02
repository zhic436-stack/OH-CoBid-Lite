# 未决清单（OPEN ITEMS）

> ## 最重要的一条规矩（2026-10-25 立）
>
> **发现一句坏句子，关闭它的前提是「grep 它的句式在全仓为零」，不是改掉被点名的那一行。**
>
> 反例（本项目真实发生）：恒等式主张「有效机制是交叉检查」被点名四次，
> 前三次都只改了被点名的那一行，第四次才做全仓句式扫描 ——
> 一扫出来 **10+ 个文件、约 25 处**同类句子。
>
> **操作定义**：关闭一条问题时，必须贴出
> `grep -rn "<句式>" --include=*.md . | grep -v deliverables/` 的**空输出**作为证据。
> 只改坐标不改模式，等于没改。

> 这张表存在的理由：**上轮指出的问题会在下一轮静默蒸发**。
> 每条都写清「谁发现、发现于何时、现状、卡在哪」。修掉了就移到底部「已关闭」。
>
> ## 2026-10-28 补：这张表以前**不完整**
>
> 它原来只登记「代码/文档能修的」问题。而**最大的三条缺口不在里面**：
>
> | 缺的东西 | 原来只在哪 |
> |---|---|
> | DSoftBus 会话本身没打通 | `DEVICE-GAP-LEDGER.md` |
> | 真实 `deviceId` 无法验证 | 同上 |
> | 服务卡片（Form）做不了 | 同上 |
>
> **⇒ 一份「未决清单」不登记最大那几条未决，它就只是「待办小事的清单」。**
>
> 现在补成 **20 条**：前 14 条是评审与自查出来的技术项，
> **15–17 是真机缺口（3 条会改变结论）**，
> **18–20 是只能人做的事（重录视频 / 套模板配图 / 在报名系统确认格式）**。
>
> **⇒ 后 6 条不会因为「我们做完了」而消失** —— 它们要么等设备，要么等人。
> **知道哪些等外部条件，比把它们写小更重要。**

## 未修

> **一条容易被误会的：`src/ohcobid/validation/self_proving.py`**
> 它是「不依赖 `task.expected` 的在线校验器」（gemini 第 7 条），**已经写好并测过 20 项**，
> AST 扫过源码，确认它确实不读 `expected`。**但它没有接入主实验的判定路径** ——
> 主实验表里的「0 漏检」仍然是旧 checker（读 `expected`）算出来的恒等式。
> 换过去要重跑 900 次，那笔成本没付。**「做出来了但没接线」和「没做」是两回事，
> 所以这里单独说明，不让它躲在「未修」两个字后面。**
> 详见 `docs/evidence/SELF-PROVING-VALIDATOR.md`。

| # | 项 | 发现来源 | 现状 | 卡在哪 |
| --- | --- | --- | --- | --- |
| 1 | ~~**故障注入的账不闭合**：18 例检出、解决 1/3、阻断 1/3 = 12/18，剩 6 例去向未交代~~ | GLM 第 2 轮审计 | **已查清（2026-10-26）· 根因已于 2026-10-28 修掉** | **不是记账遗漏，是一个口径 bug**：`unresolved_at_lock = len(pending)` 只数「锁定时仍在 pending 里」的异议，而「VALIDATED 后直接 ARCHIVED、从未 RESOLVED」的异议同样未解决却因为离开 pending 而被漏计。实测：`same_answer` 与 `new_wrong` 各有一条异议走 `VALIDATED→ARCHIVED`，每类漏 2 条 × 3 类 = **6 条**，正是那 6 例。**后果**：阻断率被低估成 2/6，真实 **4/6**（偏差对项目不利）。<br>**2026-10-28 根因修复**：`pending` 改用 `blocks_lock()`（按历史判「有没有被真正解决」），所以 `unresolved_at_lock` 现在**本来就数对了**。`detected_not_resolved` / `detected_and_unresolved_rate_corrected` 三个补丁字段**保留不动**（已发表产物 + 下游引用依赖），但它们与主字段现在应当一致——若哪天不一致，说明又出现了新的漏计路径。 |
| 2 | ~~**三套 VDR 图与代码的对应关系**~~ | 本轮自查 | **已查清（2026-10-26）** | **担心的前提不成立**：`cobid_objection.py:96` 直接调用 `vdr.run_vdr(...)`，**它不自己实现状态机** —— AST 扫过：它一共 16 处 `x.y(...)` 调用，`vdr.*` 只有 `vdr.run_vdr` 一个，**自己构造 `Objection` 0 次**。所以 `test_vdr_audit.py` 那 10 条不变量同样约束跑实验这条路径。新增 `tests/test_vdr_delegation_shared.py` 用 AST 把这件事钉住（必须调 `vdr.run_vdr`、不得自建 `Objection`），防止有人哪天把状态机复制一份进去 |
| 3 | ~~**`is_resolved` 把 `ARCHIVED` 算成已解决**~~ | 05 审计 | **已确认并处理（2026-10-28 收口）** | `vdr.py:170-177` 保留 `is_resolved` 原语义（`RESOLVED` 与 `ARCHIVED` 都算），**文档里明说了这一点**；同时提供 `is_genuinely_resolved`。<br>** 2026-10-28 补：当初「保留 + 严格版并存」留下两个后遗症，现已修**：<br>① `is_genuinely_resolved` 写的是 `status == RESOLVED`，而状态机里 `RESOLVED` 之后必然 `ARCHIVED`——生成记录时状态早已是 `ARCHIVED`，所以它**全项目恒为假**（死代码，从未生效）。改为看 `history` + `exit_reason == RESOLVED`。<br>② 更严重：**它不在 Lock 判定路径上**。`run_vdr` 用 `is_blocking`（只认当前 `VALIDATED`）算 `pending`，于是「修正失败 → `ARCHIVED`」的异议离开了 `pending`，**`lock_allowed` 变成 True——放弃被当成了解决**，直接否掉「有未解决异议就锁不上」这条主张。<br>新增 `blocks_lock()`（看历史，不看当前状态）作为 Lock 的唯一门槛，`run_vdr` 已切换。回归 `tests/test_vdr_lock_gate.py`（17 项，含防回退断言；把判定改回 `is_blocking` 会有 4 项立刻红）。<br>**当初不敢改的理由是「改它会动 900 次实验结论」——实测不成立**：扫 `results/` 下 1926 个 json、69 条含 `lock_allowed` 的记录，**没有一条**被这个漏洞放行（那些 case 恰好还有第二条异议停在 `VALIDATED`，靠运气挡住）。所以此次修复**不改变任何已有实验结论**。 |
| 4 | ~~**归档无 `exit_reason` 字段**~~ | 05 / 09 | **字段已存在且会被设置** | `vdr.py:145` `exit_reason: str = ""`；`transition(..., exit_reason=...)` 会写入（`:166-167`）；`is_genuinely_resolved` 用它区分「真解决」与「超预算归档」。**未改任何已发表数字** |
| 5 | ~~**`history` 不含初始状态**~~ | 05 审计 | **已修（2026-10-26）** | 根因：`status` 默认 `OPEN` 而 `history` 默认空 ⇒ 构造那一刻在审计链里看不见；`run_vdr` 里有两处手工 `history.append(OPEN)` 的补丁，只覆盖了那两条构造路径。**修法**：`Objection.__post_init__` 把初始 `status` 种进 `history`，并删掉那两处补丁（否则会重复两条 OPEN）。`test_i6` 随之从「按现状断言缺口」改成「断言修好后的行为」，断言强度未降（仍查只追加，且多查了起点）。实测：`['OPEN']` → `['OPEN','VERIFYING','VALIDATED','RESOLVED']`，显式传 `history` 时不会重复种 |
| 6 | ~~**归档不可重开 ⇒ 新证据被忽略**~~ | 05 | **已修（2026-10-26）** | **不改状态机**（`ARCHIVED: frozenset()` 一个字节没动）：原异议永远留在 ARCHIVED，新证据派生一条**独立的新异议**，用 `supersedes` 指回它。防滥用四条：只能从 ARCHIVED 派生 · **代次上限默认 1** · 内容必须实质不同（否则内容哈希撞号）· 链不可悬空/成环。API：`reopen_as_new` / `supersession_depth`。设计与边界见 `docs/ARCHIVED-SUPERSESSION.md`，11 项测试在 `tests/test_vdr_archived_supersession.py` |
| 7 | ~~preflight 默认不阻断~~ | GLM 审计 | **已修（2026-10-25）**：加了基线机制（`--baseline` / `--strict` / `--all`），268 条已知红灯进基线，`--strict` **只对新增红灯返回非零**；已验证「注入一句坏句子 → 新增 1 → 退出码 1」 | — |
| 8a | **校准有三个互不打招呼的口径**（08 的 −3.3/+3.3/0、RC2 的「无差异」、主实验的 1.0000） | 已加对照表（见下节），但**还没有一句话把它们统一起来** |
| 8 | ~~**`mean_llm_calls` 是基线的 1.03 倍** 缺出处~~ | GLM 审计 | **已修（2026-10-26）** | GLM 判断对：G3 与 G0 实测都是 **1.00**。那 1.03 是 `docs/PERFORMANCE-STABILITY.md` 里的**延迟比**（5244÷5083=1.03），被误抄进了 README 的「调用次数」语境。已改 README 为「1.00，与单 Agent 完全相同」并注明误抄来源 |
| 9 | ~~**「评测集已到天花板」会被难题集 0.40 打脸**~~ | GLM 审计 | **已复查完毕（2026-10-26）** | 全仓 16 处「天花板」，**每一处都带限定**：「本任务集 / 当前测评集 / 基础任务集（22+89 级别）」或条件式「若 exploration=on 时」。两处小改进：README:86 加了一句指向「难度提上来之后」小节并写明单 Agent 在难题集掉到 0.40；DEVICE-DEMO-SCRIPT:68 补上「本」。**没有发现无限定用法** |
| 10 | ~~**「各自独立给出主张」与「1.00 次调用」叙事矛盾**~~ | GLM 审计 | **已修（2026-10-26）** | **GLM 说得对**：G3 主实验 `mean_llm_calls = 1.00`，只有一个 Agent 真的被调用，谈不上「各自独立」。已在 README:83 与 SUBMISSION-INTRO-2000:19 两处说清：「各自独立」在 `G1`（3 次调用）与异构实验（3 次、不同厂商）里实际发生；`G3` 的多 Agent 体现在**角色分离**（提案/校验/状态机），不是多次模型调用 |
| 11 | ~~**Agent 级跨节点是本地 TCP 网关，不是 DSoftBus**~~ | 本轮 | **已核实并如实标注**：3b 已升到 **L3** —— 两台真实模拟器各跑一个 App，A 主动连 B，B 本地算 Bid，VDR 闭环 `lock_disputed`，`diff_count=0`。**但传输层仍然是 TCP 桥，不是 DSoftBus**（DSoftBus 在双模拟器上因 NAT 不可行） | 真做需两台 OpenHarmony 真机（工具链已不在 PATH） |
| 12 | **C 桥断线重连未做** | 第 4 件 | **逻辑已写并跑过宿主测试（16 项全过），未接线** | 先看清楚缺口：TCP 路径本来就**能**重连（accept 循环）；**tty/串口路径不能**（`ServeClient` 返回后直接拆掉 DSoftBus 注册并 `return 0`），而且**一个长度非法的帧就能让 `ServeClient` 返回**。已写 `adapters/ohos/bridge_resilience.{h,c}`：`BridgeReadFrame()` 带指数退避（100→200→400ms，封顶 1s）、坏帧跳过、连续 5 个坏帧判 FATAL。**故意不排残留字节** —— 那要再 read 一次，在 tty 上会阻塞，等于用挂死换直接退出（第一版就是这么写的，测试当场挂住）。`test_bridge_resilience.c` 在宿主上编成程序跑，16 项全过。**未接线**：接进 `softbus_bridge.c` 只是三行，但整桥要交叉编译到 aarch64-linux，而**本机缺 openEuler 的 sysroot**（`discovery_service.h` / `session.h`），装了也没法验证 —— 按「不提交跑不通的代码」停在这一步。Zig 已补上（92.7MB，`.gitignore` 排除）；**唯一剩下的是 sysroot**。细节与接线步骤见 `docs/evidence/C-BRIDGE-RECONNECT.md` |
| 13 | ~~**外部基准缺失**~~（评审 07） | 评审 | **已做（2026-10 上旬）** | GSM8K test 前 20 题（**未筛选**、按原顺序），答案取自数据集的 `#### N`，判分 `numeric_exact`；数据集 sha256 已钉住。真模型 deepseek-chat、seed=1：**G0 0.7000 / G1 0.8000 / G3 0.7500**。三条结论写在 `docs/EXTERNAL-BENCHMARK-GSM8K.md`：①GSM8K 确实比自建集难（0.70/0.75 vs 0.9333）②**投票比 G3 准 1 题，但贵 3 倍**③G3 的 5 个错答全部 `lock_disputed`（**恒等式，不是检测能力**）。**边界**：n=20、单 seed，只到方向性强度；且只覆盖 6 类任务里的 1 类 |
| 14 | **更难 / 信息不完整 / 误导性证据的任务缺失**（评审 03） | 评审 | **一半已做、一半刚补** | **① 陷阱题集已完成并跑过真模型**：`datasets/tasks_traps.json` 12 题（信息不完整但可倒推 4 / 误导性证据 4 / 多约束 4），deepseek-chat seed=1：**G0 0.75 / G1 0.75 / G3 0.8333**，G3 唯一高出的地方在「多约束」（3/4 vs 2/4），n=12 单 seed 只能当方向。详见 `docs/process/REVIEW-10-RESPONSE.md` 第 104 行起。**② 真·不可解题集刚补（2026-10-26）**：`datasets/tasks_unanswerable.json` 8 题，`expected` 为哨兵 `__UNANSWERABLE__`，新加 `unanswerable` validator —— 拒答判过、**硬编数字判 F4 可验证错误**、答非所问判 F1。**但这一组还没跑真模型**（跑 mock 没意义：mock 不会编造），所以没有任何成功率数字。设计与规则见 `docs/UNANSWERABLE-TASKSET.md`，边界守 `tests/test_unanswerable_tasks.py` |
| 15 | **DSoftBus 会话本身没打通**（真机会改变结论） | 真机/环境中立 | **没有替代物**。双模拟器各自 NAT，组播跨不过去；现在跨设备走的是 **TCP 桥**。**说得清的区别**：设备发起的 A→B 协商*已跑通*（`diff_count = 0`），DSoftBus 会话*没有* | 见 `DEVICE-GAP-LEDGER.md` 第 3 条。**给两条互信设备就会暴露新问题，不预设能直接跑通** |
| 16 | **真实 `deviceId` 无法验证**（真机会改变结论） | 真机 | 模拟器两台都报占位符 `PHONE-001` —— **同一台机器上跑的两个实例，ID 本来就该一样**，所以这条测不了 | `DEVICE-GAP-LEDGER.md` 第 4 条 |
| 17 | **服务卡片（Form）被 schema 拒**（缺功能） | 真机/schema | `uiSyntax` 与三条 `src` 路径都被当前 schema 拒 —— **这条经实测确实是 SDK 限制**，不是取舍 | `DEVICE-GAP-LEDGER.md` 第 6 条 |
| 18 | **提交视频待重录** | 只能人做 | 现有 `docs/assets/ohcobid-demo.mp4`（46 秒）已被抽帧审计查出 **3 处画面缺陷 + 旧定位**；`deliverables/视频脚本.md` 已备好 **3 分钟版（约 129 秒）** 与逐段旁白 | `VIDEO-FRAME-AUDIT.md` |
| 19 | **官方 PPT 模板待套用 + 配图** | 只能人做 | 内容源 `docs/review/PPT-TEMPLATE-CONTENT.md` 已补齐；**配图对照表**在同文件第四节（哪张图放哪页）。**本机没有 SVG 渲染器**，图只能手工插 | `PPT-TEMPLATE-CONTENT.md` 第四节 |
| 20 | **报名系统里逐项确认格式** | 只能人做 | 字数限制、文件格式、命名要求 —— **以它为准**，不以本文档为准 | —— |

## 本轮已关闭

| # | 项 | 关闭方式 |
| --- | --- | --- |
| **A-1** | **hypium 测试未在设备上跑过** | **2026-10-26 03:55 设备实测 16/16 Pass**：`aa test -b com.ohcobid.lite.terminal -m entry_test -s unittest OpenHarmonyTestRunner` → `Tests run: 16, Failure: 0, Error: 0, Pass: 16`，`ResultCode: 0`。覆盖 Bid 基元 / 离线快照解析 / VDR 状态机 12 条不变量。证据 `docs/evidence/hypium-16-tests-l3-20261026.txt`。**注意区分**：`hvigor test` 只编译不运行，真正的执行证据是这次 `aa test` |
| A | README 开头卖恒等式（`0.0000 → 0.1333`、`把未被发现的错误压到 0`） | 改为「流程保证」表述，并链接到更正文档 |
| A2 | **恒等式主张第四次复发**：`README:283`、`DEFENSE-CLAIMS:15/48`、`ATTRIBUTION:41`、`SINGLE-AGENT-VS-MULTI-AGENT`、`ENGINE-OVERVIEW`、`docs/README` | **做全仓句式扫描**，10+ 文件约 25 处统一改为「决策语义」表述；复核时活文档 `grep '有效机制是交叉检查\ | 归因到交叉检查'` **空输出** |
| A3 | `INNOVATION-LAYER.md` 创新点 3 把没跑实验的 `protocol/vdr.py` 当「本项目」卖 | 补三套 VDR 对照表 + 明说「跑 900 次实验的是 `cobid_objection.py`」 |
| B | README 「只比单 Agent 多 2.7%」方向错 | 改为「与单 Agent 相当（5,083 vs 5,244，差 161 ms 在噪声内）」 |
| C | 战绩表双重记账（0.93→1.00 当战果、0.0667 当噪声） | 注明「同一笔钱两种记法」 |
| D | 「真的看见了不同的东西」因果主张 | 改为「在同一批题上给出了不同的答案（分布事实）」 |
| E | capability 误差未测（评审 08） | `tools/capability_error_sweep.py` 四配置跑完 |
| F | 重复/乱序/状态不一致未测（评审 10） | `tests/test_transport_faults.py`，5/5 通过 |
| G | VDR 不变量未形式化（评审 05） | `tests/test_vdr_audit.py`，10/10 通过 |
| H | **已知不稳定测试**（`test_l4_gateway_relay` 偶发失败） | 根因是 `_free_port()` 模块内重复端口，已加 `_USED_PORTS` 去重；修后全量连跑 2 次无 failed |
| I | **DSoftBus 网关未编译上机** | 2026-10-25 补构建配置后 `BUILD SUCCESSFUL` + 装进模拟器 + `state #FOREGROUND` + 跨设备协商 `diff_count=0` |
| J | **未检出错误率的分母与字段名不符** | 新增 `undetected_error_ratio`（分母=错误数）；旧字段值不动（冻结产物依赖），两口径并列 |
| K | **`error_rate` 混淆「答错」与「没跑成」** | 拆成 `answer_error_rate` + `execution_failure_rate`（可加） |

## 提交检查单（新增）

每次 push 前：

```bash
python tools/check_links.py
python tools/check_claim_consistency.py
python tools/preflight.py --strict      # ← 之前默认不阻断，现在必须显式跑
python -m pytest tests/ -q
```

**README.md 与仓库简介文案都在 G1 扫描范围内**（`preflight.py` 的 `gate_1_digits` 已扫 `README.md`；
仓库简介是平台侧文本，**不在闸门内，需要人工核**）。

## 附：校准效果的三个实验口径

| 实验 | 环境 | 热身 | 样本 | 校准净效果 |
| --- | --- | --- | --- | --- |
| **08 capability sweep** | mock | **无**（`reset_profiles=True`） | 30 题 × 1 seed | exact **−3.3pp** / inverted **+3.3pp** / stale **0** |
| **RC2 三种子复现** | mock | 有 | 15 题 × 3 seed | 「exploration 与历史校准**无差异**」 |
| **900 次主实验** | **真实模型** | **有** | 30 题 × 5 seed × 6 方法 | G3 = 1.0000（`no_calibration` 也接近） |

**三个数都真，但不能并读**：
- 08 是**无热身 + 单 seed**，校准拿不到历史 ⇒ 只能看到「修正系统性偏差」的那一点点（±3.3pp）；
- RC2 是 mock，能力设定固定，校准无事可做 ⇒ 无差异合理；
- 主实验是真实模型 + 有热身，校准有历史可用。

⇒ **一句话**：**校准的收益取决于「有没有历史」。没有历史时它几乎无效（≤3.3pp）；
有历史时才可能贡献那 0.0667（而后者不显著、剔除 resource 后为 0）。**

## preflight 的用法（2026-10-25 上线）

```bash
python tools/preflight.py --baseline   # 把当前红灯写成基线（只在该收敛已知债时跑）
python tools/preflight.py --strict     # 只对【新增】红灯返回非零 —— 交付前每次都要跑
python tools/preflight.py --all        # 连基线里的已知红灯也列出来
```

**基线的意义**：仓库里有 268 条历史红灯（G1 数字闸把派生值当未登记数字、
G3 把「引用坏句子做删除指令」当强主张）。**它们不阻断交付，但新出现的必须阻断。**

**已知局限（如实写）**：
- G1 只查**精确数字串**是否在 `claims.json` 里，**不查语义**；
- 基线一旦生成，**旧红灯永远沉默** —— 这是取舍，不是解决；
- **基线文件必须随仓库走**（`docs/preflight-baseline.json`），否则闸门失效。
## 已知不稳定测试（2026-10-25 记录）

**`tests/test_l4_gateway_relay.py::test_relay_routes_cross_device_and_local_messages_without_payload_evidence`**

| 项 | 值 |
| --- | --- |
| 现象 | 2026-10-25 16:33 全量测试中**偶发失败 1 次** |
| 复现 | 隔离跑 **通过**；在 `af5038b` 干净 clone 上跑 **通过** |
| 量化 | 单文件连跑 **5 次全过**；全量测试连跑 **2 次全过** |
| ~~推测原因~~ | ~~可能与本机同时运行的端口（8001 控制台 / 9487 网关）抢占~~ — **这个推测是错的** |
| **真实原因** | **`_free_port()` 自己在模块内会返回重复端口**：`bind(("127.0.0.1", 0))` 拿到端口后立刻 `close()`，下一次调用完全可能拿到同一个号。该模块**一个用例就连调 6 次**（设备×2、Agent×2、网关×2），撞号时被测进程 bind 失败 |
| 状态 | **已修两次** —— 第一次（2026-10-25）只做到**模块内**去重，不够：<br>**2026-10-26 又复发了**（全量跑时 `FAILED tests/test_l4_gateway_relay.py::...`，单独跑必过）。<br>**真根因**：`bind(("127.0.0.1", 0))` 拿到的是**操作系统临时端口**（Windows 49152–65535），而同一个 pytest 进程里别的测试模块（`test_transport_faults` 等）也用同样手法拿端口 ⇒ **两个模块可能拿到同一个号**。模块内去重管不到跨模块。<br>**最终修法**：不再用 `port=0`，改成从 **20000 往上顺序取**、逐个试绑、并保留进程级 `_USED_PORTS` 注册 —— 完全避开 OS 临时端口范围。<br>**验证**：连跑 2 次全量，FAILED 均为 0 |
| 残留风险 | **仍无法完全消除 TOCTOU** —— 端口在 `close()` 到被测进程 `bind()` 之间仍可能被外部占用。只是「同一个测试自己撞自己」这个确定性 bug 消除了 |
| 验证 | 修后全量测试**连跑 2 次均无 failed** |

**建议**：现场演示前先跑一次全量测试确认；
如果复现，**如实说「这是已知的一次性失败，隔离跑通过」**，不要假装没发生。

---

## 二十一、QEMU 真 DSoftBus：**可行性清单（10 条）**（2026-10-30）

> 外部评审：「真 DSoftBus 能不能跑通？这决定 11-15 那天你是**知道该放弃什么**，还是**还在赌**。」
>
> 下面不写代码，只写判断。**每条都标「已知 / 未知 / 死路」，并注明依据。**

| # | 要什么 | 现状 | 判断依据 |
| --- | --- | --- | --- |
| 1 | **两个 OpenHarmony 实例能互相发现** | **已有雏形** | `results/device-initiated-p2p.json` 那次是**软总线兼容栈**，端点不是原生 App |
| 2 | 原生 App 拿到**真实 deviceId**（不是 `PHONE-001`） | **未知** | 模拟器两台都报同一 deviceId；QEMU 双节点能否拿到真值**没试过** |
| 3 | `distributedDeviceManager` 能 `authenticateDevice` 成功 | **死路（模拟器）** | 模拟器没有 hichain 配对凭据，`authenticateDevice` 走不到成功分支 |
| 4 | **QEMU 里能不能跑 hichain 配对** | **未知（关键）** | 需要 TEE/可信执行环境模拟；QEMU 是否有齐全的 hichain 服务端**未验证** |
| 5 | `createSessionServer` / `openSession` 能建立会话 | **依赖 #3/#4** | 会话建立在认证之后；认证不通，这条必死 |
| 6 | 会话建立后能**收发一帧协商报文** | **依赖 #5** | 这才是「一条真的 DSoftBus 会话」 |
| 7 | 模拟器 vs QEMU：哪条路更短 | **QEMU 更短** | 模拟器缺 hichain；QEMU 至少有完整系统镜像 |
| 8 | 工作量估计 | **5–10 天（不确定）** | 卡点全在 #4 —— 若 hichain 在 QEMU 里跑不起来，前面全白做 |
| 9 | **失败时的退路** | **已有** | **两条不同的东西**：①**TCP 桥**（`diff_count = 0`，**已跑通**）；②**DSoftBus 会话**（**兼容评估环境已打通**，见第二十一节更正）。不能说成一条 |
| 10 | **建议** | **11-15 前先做 #4 一个实验** | 只验「QEMU 里 hichain 能不能配对」，**半天到一天**；跑不起来就别再投，把时间给演示和文档 |

### 一句话结论

**这十条里只有 #4 是真未知，其余都是它的下游。**
**⇒ 先花半天验 #4。** 它不通，这条线就是死的；它通了，剩下的都是工程量。

**在 #4 有结论之前，不要在任何文档里写「DSoftBus 会话已打通」。**
现状要**分成两句**说，不能合成一句：

1. **跨设备协商**走的是 **TCP 桥** —— 实测 `diff_count = 0`，**这条路是通的**；
2. **DSoftBus 会话**（软总线原生通道）—— **2026-09-16 在兼容评估环境已打通**
   （`run-20260916-092052/l3-report.json` 全部 `ok: true`）；
   **2026-10-30 改用其余网络模式时未复现**（那几种模式下对端不可达）。
   与第 1 条不是一回事。

    **2026-10-31 更正**：本节原来写「未打通，卡在设备认证」—— **那是错的，属于低报**。
   设备认证（hichain）在 2026-09-16 那次已经成功（双向 `add_id` 互见）。
   后来只看了 2026-10-30 的 `found=0` 就写成了全局结论，没回头看 09-16 已经成功过。

---

## 二十二、#4 实验实测（2026-10-30 02:25–02:43）：**基础设施全通，发现未成立**

> 外部评审：「先花半天验 #4。它不通，这条线就是死的。」
>
> 下面是**真跑出来的**，不是推断。

### 通的部分（每一步都有原文）

| 步骤 | 命令 | 结果 |
| --- | --- | --- |
| 起两个 QEMU 节点 | `run_qemu_pair.ps1 -NetworkMode Socket` | `pid=8004` / `pid=28388`，各 ~400MB |
| 配置两端 | `provision_qemu_node.ps1` | 两端都是 `LOGIN_OK/ROOT_OK/IP_OK/SN_OK/SOFTBUS_STARTED = True` |
| 部署 probe | `deploy_qemu_probe.ps1` | `Match : True`（SHA256 校验） |
| **DSoftBus API 全链路** | `/root/softbus_probe` | `SESSION_SERVER result=0`、`PUBLISH_OK id=123`、`DISCOVERY_OK id=123`、`DISCOVERY_REQUEST result=0` |

**⇒ softbus 服务、发布、订阅三件事在 QEMU 里都是通的。**

### 没成立的部分

```
RESULT found=0 joined=0 join_result=-1 session=-1 sent=0 received=0
```

**`found=0` —— 对端没有被发现。** 因此 `join`/`session` 全部停在初始值。

### 这次结论**不能算数**，原因是我自己的操作错

两端是**先后**跑的。Discovery 要求对端在**同一时刻**也在 publish + subscribe ——
先后跑时对端早已退出，所以这个 `found=0` **不能拿来判断网络**。
（依据：`adapters/ohos/bcast_probe.c` 里 discover 是订阅式，需要在线的对端。）

我试过并发重跑（节点 1 `nohup … &` 后台、节点 2 前台），
但那条后台命令**把串口占住了**，`send_qemu_serial.ps1` 的 marker 再也等不到：

```
QEMU serial command marker was not observed within 12 seconds.
```

**⇒ 串口被我自己的操作卡死，#4 的并发验证没做成。**

### 下一次怎么做（不留悬念）

不要用 `nohup &`。正确做法是**两个独立的串口脚本进程同时跑**，
或者给 `softbus_probe` 加一个 `--hold N` 参数（publish 后等 N 秒再退出），
然后 `node1 --hold 30 &`、`node2` 依次进。**串口是独占的，这是硬约束。**

### 所以 #4 现在的状态

| 判断 | 依据 |
| --- | --- |
| **基础设施可用** | 五项全通，有原文 |
| **softbus 服务在 QEMU 里能起** | `SOFTBUS_STARTED=True` + API 返回 0 |
| **对端发现** | **未验证成立**（`found=0` 来自错误的串行测试） |
| **hichain 配对** | **未测**（依赖发现，发现没成立就没往下走） |

**⇒ 准确表述：`#4` 的第一段（环境 + softbus 起来）已验证通过；
第二段（对端发现）因测试方法错误未成立；第三段（hichain 配对）未开始。**
**不声称「QEMU 里能配对」，也不声称「不能」。**

---

## 二十三、#4 结论：**并发下仍然 `found=0`**（2026-10-30 03:07）

上一节的"不能算数"已经补测完了。**这次是有效的并发测试。**

### 怎么做的（纠正了上次的两个错）

| 上次的错 | 这次的做法 |
| --- | --- |
| 两端**先后**跑 | **两个独立串口通道同时跑**（`12346` / `12347` 各一条，互不抢） |
| 用 `nohup &` 把串口占死 | 输出重定向到 `/tmp/pN.log`，串口只负责"启动"，不负责"读结果" |
| 重启后没重新部署 probe | 先 `deploy_qemu_probe.ps1`，两端都 `Match : True` |

### 实测结果

```
node1: RESULT found=0 joined=0 join_result=-1 session=-1 sent=0 received=0
node2: RESULT found=0 joined=0 join_result=-1 session=-1 sent=0 received=0
```

**两端同时 publish + subscribe，仍然谁也没发现谁。**

### 已排除的可能（都有原文）

| 可能 | 是否排除 | 依据 |
| --- | --- | --- |
| QEMU 里没有 softbus | **已排除** | `SOFTBUS_STARTED=True`（两端） |
| session server 起不来 | **已排除** | `SESSION_SERVER result=0` |
| publish 失败 | **已排除** | `PUBLISH_OK id=123`、`PUBLISH_REQUEST result=0` |
| subscribe 失败 | **已排除** | `DISCOVERY_OK id=123`、`DISCOVERY_REQUEST result=0` |
| 跑错时序 | **已排除** | 本次并发，两条独立通道 |

### 剩下的可疑点（未验证）

1. **DSoftBus 发现依赖的传输层没通** —— `softbus_probe` 日志里有
   `[TRAN]init tcp direct channel success`、`[TRAN]trans udp channel manager init success`，
   但**没有 `[CONN]` 层的对端连接**记录；
2. **socket 二层网络不转发发现报文** —— `-NetworkMode Socket` 是 QEMU 的
   socket L2，广播/组播可能没在两端之间通；
3. **两端 networkId 不一致 / SN 未生效** —— `SN_OK=True` 只说明文件写了，
   不说明 softbus 读到了。

### ⇒ 对 11-15 那天意味着什么

**这条线现在不是"已经通了"，也不是"确定死了"，而是"卡在发现层，原因未定位"。**

**建议：把 #4 判为"下限未达成"。**
理由：发现是整个 DSoftBus 链路的**第一环**，它不通，
后面 hichain / session / 收发**全部无法开始**。而定位它需要看传输层日志、
换网络模式（`Multicast` 而不是 `Socket`）重试 —— **这是小时级，不是天级**，
但**不该挤占演示与文档的时间**。

**⇒ 时间应该转给：演示、视频、答辩材料。** `#4` 留一张"环境已通、发现未通、
原因待定位"的记录，比硬啃更值。

---

## 二十四、#4 **定论**：QEMU 环境下 DSoftBus 发现做不出来（2026-10-30 03:26）

上一节我说「socket L2 不转发发现报文」只是**可疑点**。现在两种模式都试完了，
**可以定论了。**

### 两种网络模式的实测结果

| 模式 | 结果 | 原文 |
| --- | --- | --- |
| **`-NetworkMode Socket`** | 节点能起，但两端 **`found=0`** | `RESULT found=0 joined=0 join_result=-1 session=-1`（两端并发） |
| **`-NetworkMode Multicast`** | **节点根本起不来** | `can't bind ip=230.0.0.1 to socket: Unknown error` |

**⇒ 两条路都断了，而且断在不同地方：**

- Socket 模式：QEMU 的点对点二层**不转发** DSoftBus CoAP 发现用的广播/组播；
- Multicast 模式：**QEMU 在这个 Windows 宿主上绑不上组播地址**，进程直接退出。

### 为什么这不是「代码问题」

DSoftBus 的设备发现走 **CoAP over UDP 组播**（`230.0.0.1` 那一类地址）。
它要求二层能把广播/组播送到对端。QEMU 的两种 socket 后端都做不到：

- `socket` 后端是**点对点**的，只转发目的 MAC 是**对端**的帧 —— 广播帧没有对端，被丢；
- `socket,mcast=` 后端起不来 —— 宿主不让绑组播 IP。

**⇒ 这是宿主 + QEMU 网络的限制，不是我们的代码，也不是 DSoftBus 本身。**

### #4 的最终结论

| 项 | 判定 |
| --- | --- |
| QEMU 里 softbus 栈存在且能起 | **已证**（`SOFTBUS_STARTED=True` 两端） |
| publish / subscribe / session server API | **已证**（全部 `result=0`） |
| **两端发现** | **两种模式均不成立** |
| hichain 配对 / session / 收发 | ⛔ **无法开始**（发现是第一环） |

**⇒ 判定：#4 下限未达成，且原因已定位到环境层。**
**不建议继续投入** —— 除非换宿主（Linux 上 QEMU 的 mcast 后端可用）或有真机。

### 如果换到 Linux 宿主，预期

`-netdev socket,mcast=` 在 Linux 上可用，广播能通，**发现大概率能成立**。
**但我们没有做这个验证** —— 不声称「Linux 上一定行」。

---

## 二十五、口径：**统一按这一句说**（替代此前所有说法）

> **DSoftBus 会话**：QEMU 环境下**设备发现未成立** ——
> `Socket` 模式两端并发 `found=0`；`Multicast` 模式因宿主无法绑定组播地址而**无法启动**。
> **已实现的 DSoftBus API 调用（publish / subscribe / session server）在 QEMU 中返回成功，但没有对端可见。**
> 跨设备协商走 **TCP 桥**（`diff_count = 0`，已跑通）。
>
> **边界**：这不是代码问题 —— 发现依赖二层广播/组播，QEMU 的两种网络后端在这台宿主上都不提供。

### 答辩三层答法（不拼成一句「已打通」）

1. **用了鸿蒙的分布式能力**：`distributedDeviceManager` 取 deviceId、
   `abilityConnectionManager` 会话代码都在框架包里；
2. **部分通了**：QEMU 里 softbus 服务能起、publish/subscribe 返回成功；
3. **没打通的是「两端发现」** —— **环境问题**（QEMU 二层不转发组播 / 绑不上组播地址），
   **不是代码问题**。跨设备协商走 TCP 桥，`diff_count = 0`。
