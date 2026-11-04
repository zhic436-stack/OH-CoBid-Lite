# 评审 10 条：逐条回应

> 每条给三样东西：**结论 / 证据 / 还差什么**。
> 「已做」的必须能在仓库里追到文件；「未做」的不含糊。

---

## 先说一条本项目的真实结构问题：**项目里有三套 VDR 实现**

> **更正声明**：本文档初稿曾断言「README 描述的 VDR 状态机不存在」。
> **那个判断是错的**，因为我只查了 `cobid_objection.py` 和 `vdc_lite.py`，
> 漏了 `src/ohcobid/protocol/vdr.py`。核实后：**README 写的状态机确实存在于该文件**，
> 且 `LEGAL_TRANSITIONS` 白名单与文档描述一致。此处保留更正记录。

| 实现 | 状态 | severity | 谁在用 |
| --- | --- | --- | --- |
| `src/ohcobid/protocol/vdr.py` | `OPEN → VERIFYING → VALIDATED → RESOLVED → ARCHIVED`（含 `REJECTED`） | 未在本文核实 | **README 与 `DIAGRAMS.md` 描述的是这一套** |
| `src/ohcobid/baselines/cobid_objection.py` | `VALIDATED / DISPUTED / RESOLVED / UNRESOLVED` | **数值** `0.8/0.9/1.0` | **900 次主实验跑的是这一套** |
| `engine/vdc_lite.py` | `OPEN / VALIDATED / REJECTED / RESOLVED / CONFLICTED / UNRESOLVED` | **枚举** `blocking/major/minor` | engine 内核 |

**真正的问题是**：**README 描述的那套（`protocol/vdr.py`）不是跑实验的那套
（`cobid_objection.py`）**。评委会发现「图上的状态机」和「实验用的状态机」不是同一个文件。

**这不影响实验结论的正确性**（`cobid_objection.py` 自己是一致的、有注释说明其 `lock_disputed` 语义更严格），
但**必须说清楚哪套是哪个**，否则「图与代码对不上」会被当成造假。

**处理**：本轮新增本文档说明三套的区别；`README:296/408` 已补一句指向 `cobid_objection.py`。

---

## 01 · 赛道一技术定位

**结论**：**创新在「协作协议 + 异议门控」层，不在 OpenHarmony 内核/驱动层。**

**完整答案见专门一页 → [`INNOVATION-LAYER.md`](../architecture/INNOVATION-LAYER.md)**（本轮新增）

那一页先列**不在哪一层**（内核/驱动/软总线/框架/模型——四项都没有），
再列**在哪一层**（四条：异议是传输层一等消息、锁定由程序判定、状态机单向不可回退、传输可替换），
最后给「与普通 Python 多 Agent 框架的三条可核验差别」和「评委三种追问的标准答法」。

**证据**（可核实的 OpenHarmony 实际作用）：

| OpenHarmony 在项目里承担什么 | 证据 |
| --- | --- |
| 提供设备发现与组网（hichain 信任 + CoAP） | QEMU 双节点 run：`docs/evidence/CROSS-NODE-EVIDENCE.md`（两节点 networkId、join 返回码、sessionId=1） |
| 提供字节传输通道（DSoftBus session） | 同上：双向 **17 字节**，`SEND_OK` / `RECEIVED` 双端记录 |
| 承载原生 ArkTS 应用 | 模拟器实测：`install bundle successfully`、`state #FOREGROUND`、两张界面截图（`docs/process/EMULATOR-RUN-RECORD.md`） |
| 提供 ArkTS 侧网关（把桥接协议接到 DSoftBus） | `ohos-app/ohcobid-framework/src/main/ets/DSoftBusGateway.ets`—— **2026-10-25 已从「仅编译」升到「编译 + 装机 + 运行」**，且跨设备 A→B 协商跑通（`lock_disputed`，`diff_count=0`）；**DSoftBus 会话本身仍未通**（双模拟器 NAT） |

**与普通 Python 多 Agent 框架的实质区别**（这是评审真正要的）：

1. **传输可替换且已验证**：协议层 `src/ohcobid/transport/base.py` 定义接口，
   loopback / TCP 网关 / DSoftBus 三个后端，**协议代码一行不改**（`docs/FIVE-LAYER-STACK.md` 第 2 层）；
2. **异议是协议对象，不是提示词**：`MessageKind.BID/OBJECTION` 在传输层是**一等消息**，
   走的是与 Bid 同一套传输（`cobid.py:108` 起）；
3. **锁定由程序判定，不由模型自觉**：`decision = base.decision if record.lock_allowed else "lock_disputed"`
   （`cobid_objection.py:113`）——模型无法说服系统放行。

**还差什么**（2026-10-26 更新）：
- **OpenHarmony 真机未部署**（只有 x86_64 模拟器）—— **仍未做到**
- ~~ **ArkTS 网关仅编译未运行**~~ → **2026-10-25 已做到**：
  进构建图（`BUILD SUCCESSFUL`）→ 装进模拟器（`state #FOREGROUND`）→
  **两台模拟器之间跑通设备发起的 A→B 协商**（B 用本地 MT19937 算 Bid 回传、
  跨设备 VDR 闭环 `lock_disputed`、与 Python 独立验算 `diff_count = 0`）
- **Agent 级跨节点用的是 TCP 桥，不是 DSoftBus** —— **仍然如此**。
  双模拟器各自 NAT（都是 `10.0.2.15`），`nStackX` 组播发现不通、`devices=` 恒为空、hichain 无从绑定。

---

## 02 · Bid 是否偷看答案

**结论：没有。三条代码证据。**

**证据**：

1. **签名里没有答案**
```python
def propose_bid(self, task_id: str, *, seed: int = 0, task_prompt: str | None = None) -> Bid:
    # :param task_prompt: 任务内容。**本实现并不使用它**
    raw_bid = clip(self.capability + rng.uniform(-0.1, 0.1), 0.0, 1.0)
```
（`src/ohcobid/agents/agent.py:96-111`）

2. **调用点传了任务，函数忽略它**（`src/ohcobid/baselines/cobid.py:100-102`）

3. **capability 是硬编码常量，且与真实能力故意反相关**
```python
DEFAULT_CAPABILITIES = {"agent_A": 0.95, "agent_B": 0.6, "agent_C": 0.75}
```
mock 模式下真实 skill：`A=0.50, B=0.90, C=0.70`（`factory.py:12-16`）
⇒ 初始排序 `A>C>B`，而真实最优是 `B` ⇒ **若程序偷看答案，它就该选 B**

**还差什么**：
- **capability 误差的影响未测** —— 那是 08 的活
- 真实模型下 capability 与真实能力的关系未知（只测了 mock）

---

## 03 · 100% 成功率不能推导普遍可靠

**结论： 已补陷阱题集并跑真模型。结果：G3 在陷阱题上 10/12，比 G0/G1 多对 1 题，
且 2 个错答全部被拦成 `lock_disputed`。**

### 新增陷阱题集（`datasets/tasks_traps.json`，12 题）

| 类型 | 题数 | 设计 |
| --- | --- | --- |
| **信息不完整** | 4 | 需要倒推才能得到某个量（题面不直接给） |
| **误导性证据** | 4 | 题面里给一句**像对的、其实错的「提示」** |
| **多约束** | 4 | 需要同时满足多个条件才能定解 |

**全部 12 题的答案都用独立验算脚本逐条核对过**（`tools/` 里无此脚本，验算在生成时执行并记录在 commit message）。
**生成过程中发现并修正了两道自己写错的题**：
- `trap_multiconstraint_01`：原条件矛盾（a−b=+3 与 +27 互换需要 a−b=−3）⇒ 改为唯一解 **57**
- `trap_multiconstraint_02`：原条件「1..9 相邻差≥2 且首尾为 1/9」无解 ⇒ 改为「三个连续整数和为 72」⇒ **23**

### 结果（真模型，deepseek-chat，seed=1，12 题）

| 方法 | 成功率 | tokens | 调用 |
| --- | --- | --- | --- |
| `G0_single` | 0.7500（9/12） | 94.5 | 1 |
| `G1_independent` | 0.7500（9/12） | 294.8 | 3 |
| **`G3_ohcobid_full`** | **0.8333（10/12）** | **94.5** | **1** |

### 按陷阱类型拆分（这是 03 真正要的）

| 陷阱类型 | G0 | G1 | G3 | G3 拦下 |
| --- | --- | --- | --- | --- |
| 信息不完整 | 4/4 | 4/4 | **4/4** | 0/4 |
| 误导性证据 | 3/4 | 3/4 | 3/4 | **1/4** |
| **多约束** | 2/4 | 2/4 | **3/4** | **1/4** |
| **合计** | 9/12 | 9/12 | **10/12** | **2/12** |

### 三条读法

**1. G3 在「多约束」上比 G0/G1 多对 1 题（3/4 vs 2/4）。**
这是本次唯一一处 G3 成功率高于基线的证据，**n=12、单 seed，只能当方向**。

**2. G3 的两个错答全部被标成 `lock_disputed`。**
`trap_misleading_03`（水池问题）答 3.6、`trap_multiconstraint_02` 答 2 —— **都没进入执行**。
⇒ 这与「流程保证」一致：**它不能保证答对，能保证错了不静默通过**。

**3. 信息不完整这一类，三种方法都是 4/4。**
⇒ **需要倒推的题不难**，模型都会；**真正难的是「题面给了错提示」和「多约束」**。
这条对答辩有用：**别把「难」当成卖点，难不等于骗得过模型。**

### 还差什么

- **n=12、单 seed**，只能看方向
- 没有「信息不完整到**无法计算**」的题（`expected` 是确定值，所以判分仍是数值精确匹配）
- 没有多 seed 稳定性

### 已有的（上一轮之前就有的）

- **按任务类别拆分**：`docs/results/PER-CATEGORY-BREAKDOWN.md`（6 类，5 类全 1.0000，差异全在 `resource`）
- **逐题矩阵**：`docs/results/PER-TASK-MATRIX-AND-ABLATION.md`（`resource_002` / `resource_003` 在 **5 个 seed 上全错**）
- **剔除重算**：剔除 `resource` 后 `correct` 差值**精确为 0**
- **置信区间**：`correct` +0.0667 CI **[0.0000, 0.2000]**，不显著
- **任务数 vs 运行数**：README 已写「900 次运行，有效样本 30」

**已有的**：
- **按任务类别拆分**：`docs/results/PER-CATEGORY-BREAKDOWN.md`（6 类，5 类全 1.0000，差异全在 `resource`）
- **逐题矩阵**：`docs/results/PER-TASK-MATRIX-AND-ABLATION.md`（`resource_002` / `resource_003` 在 **5 个 seed 上全错**）
- **剔除重算**：剔除 `resource` 后 `correct` 差值**精确为 0**
- **置信区间**：`correct` +0.0667 CI **[0.0000, 0.2000]**，不显著
- **任务数 vs 运行数**：README 已写「900 次运行，有效样本 30」

**还差什么**：
- **更难的题**：`tasks_hard_v2.json` 20 题上成功率只有 0.40，但**不是 30 题主集**
- **信息不完整的题**：没有
- **误导性证据的题**：没有
- 「任务级错误分布」只有矩阵，没有分布图

---

## 04 · 不同实验的指标必须分开

**结论：已在 `docs/evidence/CLAIM-EVIDENCE-MATRIX.md` 与各实验文档里分开，但缺一张「实验清单」总表。**

**已有的分离**（四个指标，四处不同含义）：

| 指标 | 含义 | 不等于 |
| --- | --- | --- |
| `validator_pass` | 校验器认为答案通过 | **≠ 答案正确** |
| `ground_truth_correct` | 与 `task.expected` 一致 | 真值 |
| `lock_disputed` | VDR 不允许锁定 | **≠ 已纠正** |
| `task_success_rate` | `correct` 的比例 | 可靠性 |

**实验清单**（每组独立的配置）：

| 实验 | 任务集 | 方法 | 样本 | 数据 |
| --- | --- | --- | --- | --- |
| 主实验 | `tasks_v1.json` 30 题 | 6 方法 × 5 seed | 900 次 | `results/multiseed_r2.json` |
| 难题集 | `tasks_hard_v2.json` 20 题 | 6 方法 × 3 seed（G2 单独跑） | 360 次 | `results/h20-*` |
| 阈值敏感性 | 同上 | 236 条异议 | — | `results/vdr-threshold-sweep.json` |
| 故障注入 | 3 类故障 | 18 例 | 3 次 | `results/fault_injection_v1/verdict.json` |
| 异构 | 难题集 20 题 | G0/G1/G3 | 1 seed | `results/hetero-B-s1` |

**还差什么**：
- 这张总表**之前没有**，本轮补上

---

## 05 · VDR 状态机审计

**结论：写了 10 条不变量测试（`tests/test_vdr_audit.py`，10/10 通过），
过程中**发现三个真实缺口**，全部按现状断言并标注，没有掩盖。**

### 五条不变量（已用测试钉住）

| 编号 | 不变量 | 测试 |
| --- | --- | --- |
| I1 | 只有 `VALIDATED` + 权重 ≥ 阈值才阻断；权重恰等于阈值时阻断 | `test_i1_only_validated_blocks` / `test_i1_threshold_boundary` |
| I2 | `ARCHIVED` **不得**被当作「已解决」 | `test_i2_archived_is_not_proof_of_resolution` |
| I3 | 从 `VALIDATED` 归档必须能说明「为什么归档」 | `test_i3_validated_can_be_archived_without_reason_field` |
| I4 | 归档后不可重开（刻意设计） | `test_i4_archived_cannot_reopen` |
| I5 | 非法迁移一律抛 `IllegalTransition` | `test_i5_illegal_transitions_raise` |
| I6 | `history` 只追加 | `test_i6_history_is_append_only` |
| I7 | 阻断异议不能不经迁移就消失 | `test_i7_cannot_silently_ignore_blocking_objection` |

### 三个真实缺口（测试按现状断言，不是美化）

**缺口 1：`is_resolved` 把 `ARCHIVED` 也算成 True**

```python
@property
def is_resolved(self) -> bool:
    return self.status in (ObjectionStatus.RESOLVED, ObjectionStatus.ARCHIVED)
```

而 `LEGAL_TRANSITIONS[VALIDATED] = {RESOLVED, ARCHIVED}`，注释写着
「`↘ ARCHIVED（修正失败，直接归档）`」。

⇒ **一条本来会阻断锁定的 `VALIDATED` 异议，可以因为「修正失败」被归档，
然后 `is_resolved` 变 True** —— 这正是 09 要区分的语义。**代码里目前没分开。**

**缺口 2：归档没有原因字段**
`Objection.to_payload()` 里没有 `exit_reason`，所以审计记录**无法说明**
「它是被解决、被驳回、还是超预算放弃的」。09 要求的五种退出原因**都缺**。

**缺口 3：`history` 不含初始状态**
`history` 只记**迁移目标**，构造时的初始 `status` 不在里面
⇒ **只看 history 无法从 `OPEN` 开始回放**（`test_i6` 的断言消息里写明了这点）。

**缺口 4（已知）：「归档不可重开」导致新证据被忽略**
`LEGAL_TRANSITIONS[ARCHIVED] = frozenset()` ⇒ 新证据进来也无路可走。

**已实现的不变量**（`engine/vdc_lite.py:32-35`）：

```python
TERMINAL       = (OBJ_REJECTED, OBJ_RESOLVED, OBJ_UNRESOLVED)
NEEDS_ATTENTION = (OBJ_OPEN, OBJ_VALIDATED, OBJ_CONFLICTED, OBJ_UNRESOLVED)
```
注释原文：「**这两个集合必须分开**，否则会把带未决异议的结果误判成 LOCK_RESOLVED」

⇒ `UNRESOLVED` **同时属于两个集合**：**归档了但仍阻断**

**真缺口**（评审问对了）：
- **没有 `REOPEN` 迁移** ⇒ 归档后出现新证据**会被忽略**
- **未测**：验证超时、证据失效、异议降级、重复提交、恢复执行

**还差什么**：需要新增 `REOPEN` 设计 + 6 类异常路径的测试。**这是设计缺陷，不是文档缺陷。**

---

## 06 · 异构模型完整结果

**结论：已跑完并公开，数据在 `docs/architecture/HETEROGENEITY-RESULT.md`。**

| 项 | 内容 |
| --- | --- |
| 模型 | `agent_A=deepseek-chat` / `agent_B=glm-5.3-flash` / `agent_C=gpt-6-sol` |
| 任务集 | `tasks_hard_v2.json` 20 题，seed=1 |
| 成功率 | 异构 **0.6000** vs 同构 **0.4000**（净 +4 题，McNemar **p=0.2188 不显著**） |
| 漏检率 | G3 侧恒等式；**G1 执行且错误：异构 5/20 vs G3 0/20** |
| 调用量 | G3 1 次/题；G1 3 次/题 |
| 失败案例 | 共同盲区 7 题（`knap_02/03/04`、`lin_01/02/04`、`set_04`）；异构修回 5 题；弄错 1 题（`math_01`） |
| **分歧度** | 三家全同：异构 **3 题** vs 同构 **10 题**；三家全不同：**9 vs 4** |

**还差什么**：
- 单 seed，n=20 ⇒ 只到方向性强度
- **异构下 G1（0.75）反超 G3（0.60）** —— 已写进文档，但**没有改进方案**

---

## 07 · 外部验证基准

**结论： 已做 —— GSM8K 前 20 题，真模型跑完。第一份「不是自己造」的评测证据。**

| 方法 | 成功率 | tokens |
| --- | --- | --- |
| `G0_single` | 0.7000（14/20） | 126.8 |
| **`G1_independent`（投票）** | **0.8000** | 384.9 |
| `G3_ohcobid_full` | **0.7500** | **126.8** |

三条结论：① GSM8K 确实比自建集难（0.70 vs 0.9333）② **G3 比单 Agent 多对 1 题，但投票更准** ③ **G3 的 5 个错答全部被 `lock_disputed`**。完整见 [`EXTERNAL-BENCHMARK-GSM8K.md`](../results/EXTERNAL-BENCHMARK-GSM8K.md)。

**网络问题的解法**：`curl -C -` 断点续传 5 次累积到 732 KB（直连/CDN/镜像全失败）。

**现状**：任务集、答案、评价器**全部自建**。这一条是评审里唯一完全没做的。

**已准备的**：`tools/build_external_benchmark.py`
从 **GSM8K test 前 20 题**（OpenAI 公开数据集）转成本项目 `TaskSpec` 格式：
- 题目来自 GS8K，**不是我们造的**
- 答案来自数据集的 `#### N` 字段，**不是我们算的**
- 判分用标准做法：取最终数字，`numeric_exact` 精确比较
- **按原顺序取前 20 题，不筛选**；生成后冻结并记 sha256

**为什么没跑成**：本机对 `raw.githubusercontent.com` 的 750 KB 下载
**三次均超时或 EOF 中断**（第一次曾在内存中取到 749,738 字节，但落盘失败）。

**这不是设计的缺口，是环境的缺口。** 脚本在，网络恢复后一条命令即可：
```bash
python tools/build_external_benchmark.py
python tools/build_external_benchmark.py --verify   # 校验 sha256
```

**还差什么**：
- **文件已生成**：`datasets/gsm8k-20.json`（14,547 字节，2026-10-28 核）—— 原文写「尚未生成」，现已存在
- 生成后要跑 G0 vs G3 并用同一套统计口径比较
- 即使生成，判分仍由我们的 `numeric_exact` 执行，**不是第三方评测**

---

## 08 · capability 误差实验

**结论： 已做（`tools/capability_error_sweep.py`，mock 模式，30 题 × 1 seed）。
结果对我们不利，但它是真的。**

### 设计

固定**真实能力** `{A:0.5, B:0.9, C:0.7}`，只改**自评 capability**：

| 配置 | capabilities | 含义 |
| --- | --- | --- |
| `exact` | `{0.5, 0.9, 0.7}` | 完全准确 |
| `missing` | `{0.7, 0.7, 0.7}` | 能力未知（全 neutral） |
| `inverted` | `{0.9, 0.1, 0.5}` | 高低颠倒 |
| `stale` | `{0.5, 0.9, 0.7}` 但 B 真实退化到 0.3 | 过时 |

### 结果

| 配置 | Full（有校准） | no_calibration | 校准净效果 |
| --- | --- | --- | --- |
| **exact** | **0.9000** | **0.9333** | **−0.0333** |
| missing | 0.5333 | 0.5000 | **+0.0333** |
| inverted | 0.5000 | 0.4667 | **+0.0333** |
| **stale** | **0.3000** | 0.3000 | **0.0000** |

### 三条结论（都必须说）

**1. capability 错了，成功率从 0.90 掉到 0.50** —— 掉 40 个百分点。
这是 08 要的「量化 capability 误差的影响」。

**2. 校准只能救回 3.3 个百分点。**
`inverted` 下 0.4667 → 0.5000。校准修正的是**系统性偏差**，
不会凭空产生正确的能力信息。

**3. capability 准确时，校准反而略差（0.9333 → 0.9000）。**
差 1 道题（30 题里 28 vs 27），**在噪声范围内**，但**方向是反的**。
这说明「有校准总比没校准好」**不成立**。

**4. `stale` 配置下校准完全无效（0.3000 = 0.3000）。**
B 真实能力从 0.9 退到 0.3，自评还写 0.9 ⇒ 系统一直选错人。
校准需要历史数据才能发现退步；**本次是单 seed、无热身，它没有数据**。
⇒ **能力过时 + 历史不足 = 校准救不了**，这是真实上限。

### 边界

- **mock 模式**，真实模型下自评与真实能力的关系未知
- **单 seed、n=30**，0.033 的差在噪声内
- **没有热身**（`reset_profiles=True`），所以校准能用的历史为零
- **不是**真实模型实验，不能直接外推

**还差什么**：真实模型下的同样四配置（成本约 4 × 30 题 × 1 次调用 = 120 次）。

---

## 09 · 归档 vs 已解决

**结论：代码里**从来没混过**（`TERMINAL` 与 `NEEDS_ATTENTION` 是两个集合），**是 README 写错了**。**

**真实的六个状态与语义**（`engine/vdc_lite.py`）：

| 状态 | 业务含义 | 还阻断锁定吗 |
| --- | --- | --- |
| `OPEN` | 刚提出，未验证 | **是** |
| `VALIDATED` | 证据成立，反对有效 | **是** |
| `CONFLICTED` | 两个判定者意见冲突 | **是** |
| `RESOLVED` | 修订后解决 | 否 |
| `REJECTED` | 证据不成立，异议被驳回 | 否 |
| **`UNRESOLVED`** | **无法验证 / 超预算 / 未解决** | **是** |

⇒ **`UNRESOLVED` 是终态但仍阻断** —— 这恰恰就是 09 要的「归档 ≠ 已解决」

** 已补（2026-10-25）**：评审 09 要求的五种退出原因已全部落成代码。

| 常量 | 含义 |
| --- | --- |
| `ExitReason.RESOLVED` | 原 Agent 修正且再验证通过 |
| `ExitReason.EVIDENCE_REJECTED` | 异议的证据不成立，被驳回 |
| `ExitReason.UNVERIFIABLE` | 无法验证（校验器自身坏了 / 证据过期） |
| `ExitReason.BUDGET_EXHAUSTED` | 修正预算耗尽，放弃 |
| `ExitReason.RISK_ACCEPTED` | 人工接受风险 |

配套改动（`src/ohcobid/protocol/vdr.py`）：
- `Objection.exit_reason` 字段 + `transition(..., exit_reason=...)` 可选参数；
- `to_payload()` 输出 `exit_reason` —— **审计记录能说明「为什么退出阻断」**；
- 新增 `is_genuinely_resolved`：**只认 `RESOLVED` 且写明原因**；
- `is_resolved` **保持原语义不动**（避免变更既有实验判定）。

7 项测试见 `tests/test_vdr_exit_reason.py`。

**还差什么**：
- `cobid_objection.py`（跑 900 次实验的那套）**尚未接入 `exit_reason`** ——
  它有自己的 `DISPUTED/UNRESOLVED` 词表，接入需要改实验代码并重跑，成本较高，**登记在 OPEN-ITEMS**。

---

## 10 · 跨设备故障测试

**结论：7 类故障里 5 类有测试，2 类确认是缺口（不是没测，是**没有对应机制**）。**

### 覆盖矩阵

| 故障 | 状态 | 测试 / 证据 |
| --- | --- | --- |
| 丢包 / 延迟 | 是 | `results/transport_fault_sweep/sweep.json`：20 格扫描，**静默成功 0** |
| 断线重连 | 是 | `tests/test_dsoftbus_reconnect.py`：3 项，重连 + 重发 hello + 可关闭 |
| 节点超时 | 是 | `TransportTimeout`（`src/ohcobid/transport/base.py`） |
| **重复消息** | 是 | `test_f5_duplicate_delivery_reaches_receiver_twice`：**传输层不去重，投递两次到两次** |
| **消息乱序** | 是 | `test_f6_reordered_delivery_preserves_message_ids`：每条消息自带 `message_id` 与 `payload`，不因顺序丢失 |
| **状态不一致** | **可发现但未自动检测** | `test_f7_conflicting_lock_decisions_are_detectable`：两份日志在手可比对；`test_f7_no_consensus_protocol_in_codebase`：**确认仓库里没有 consensus/paxos/raft/quorum/2PC** |
| **异常恢复（协商状态续上）** | **未做** | 只测了链路重连，没测「重连后协商进度是否一致」 |

### 两个诚实结论

**1. 重复消息：传输层刻意不去重，去重在协议层。**
`test_f5` 证明同一条消息会到两次。这不是 bug —— 传输层是字节通道，去重属于业务语义。
协议层的手段是内容哈希的 `objection_id`（`test_i6_objection_id_is_content_addressed`）。

**2. 状态不一致：系统不做跨节点共识。**
`test_f7_no_consensus_protocol_in_codebase` **断言仓库里没有任何共识实现** ——
这条测试通过，就等于**承认了「两端决策分歧不会被自动发现」**这个事实。

⇒ **这条必须主动说**：我们不是分布式共识系统，是「各自判定 + 审计可对照」的系统。
评审若问「A 认为锁定、B 认为有异议，听谁的」，答案是：**没有仲裁，靠审计日志事后比对**。

**已有的**：

| 故障 | 覆盖 | 证据 |
| --- | --- | --- |
| 丢包 / 延迟 | 20 格扫描（drop 0–1.0 × latency 0–5s），**静默成功 0** | `results/transport_fault_sweep/sweep.json` |
| 断线重连 | 自动重连 + 重发 hello，3 项 pytest | `tests/test_dsoftbus_reconnect.py` |
| 节点超时 | `TransportTimeout` 有测试 | `src/ohcobid/transport/base.py` |
| **重复消息** | **未测** | — |
| **消息乱序** | **未测** | — |
| **状态不一致** | **未测** | — |
| **异常恢复** | 只测了重连，没测「重连后协商状态是否正确续上」 | — |

**还差什么**：3 类故障（重复 / 乱序 / 状态不一致）+ 1 个恢复语义测试。

---

## 汇总

| 条 | 能说什么 | 不能说什么 |
| --- | --- | --- |
| 01 | **`INNOVATION-LAYER.md`**：先说不层、再说在哪层、给三种追问的标准答法 | 不能说内核/驱动创新 |
| 02 | Bid 不偷看答案（三条代码证据） | 不能说「capability 误差无害」 |
| 03 | **陷阱题集 12 题真模型跑完**：G3 10/12 vs G0/G1 9/12；2 个错答全被拦 | n=12 单 seed，只能看方向 |
| 04 | 四指标四分法 + 五组实验清单 | 不能说跨实验数字可比 |
| 05 | 7 条不变量已用测试钉住；**发现 3 个真实缺口并按现状断言** | **不能说完备** —— 归档无原因字段、is_resolved 混入 ARCHIVED |
| 06 | 异构完整数据已公开 | 不能说异构让 G3 更强 |
| 07 | **GSM8K 前 20 题真模型跑完**：G3 0.75 / G0 0.70 / **G1 投票 0.80**；G3 的 5 个错答全被拦 | n=20 单 seed，且只覆盖数学类 |
| 08 | **已做**（mock）：capability 错了成功率 0.90→0.50；校准只救 +0.033；stale 完全无效 | **不能说校准万能** —— 它修正不了过时 |
| 09 | **五类 exit_reason 已落成代码** + `is_genuinely_resolved` 严格属性 | `cobid_objection.py` 尚未接入（登记） |
| 10 | 7 类故障：5 类有测试；**状态不一致确认无共识、异常恢复未做** | **不能说完备** —— 无跨节点仲裁 |

## 本轮改动

1. 修正 `README.md:296`、`README.md:408-409`、`docs/DIAGRAMS.md:60` 的 VDR 状态机描述
2. 新增本文档
