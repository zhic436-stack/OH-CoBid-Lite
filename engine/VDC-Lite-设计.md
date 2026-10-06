# VDC-Lite 设计稿（只设计，不写代码）

> 目标：把 OH-CoBid 的「有效异议驱动收敛」做成一个**可运行的下一代原型**，
> 同时不重蹈「不管什么问题先叫十个模型开会」的烧钱覆辙。
> 边界：独立目录，**不碰已冻结已提交的 `D:/OH-CoBid-Lite`**。

---

## 〇、先修正两处外部事实（已联网核原仓库）

### ponytail 的数字是真的，我上一轮的谨慎说法作废

官方 README 原文给的对照表（`ponytail` vs no-skill baseline）：

| 指标 | LOC | tokens | cost | time | safe |
|---|---|---|---|---|---|
| 降幅 | **-54%** | **-22%** | -20% | -27% | 100% |

口径写明：**12 个真实 feature task、Haiku 4.5、n=4**，跑在 tiangolo 的
`full-stack-fastapi-template`（真 FastAPI + React 仓库）上，按留下的 git diff 计分。
README 同时说明：**-54% 是均值**；**-94% 是「存在过度构建陷阱」时的最好情况**
（date picker 404→23 行、color picker 287→23 行）。所以 80–94% 那组是极值不是平均。

README 还钉了一条铁律，值得原样搬进我们的执行层：

> 规则从来不是「token 最少」。而是：**只写任务需要的东西**，且
> **绝不削减校验、错误处理、安全、无障碍**。

### freellmapi 的 fusion 是真的，而且它正好解我们的 429

官方 README 已实现的（可直接借接口设计）：

- **Fusion（multi-model synthesis）**：请求虚拟模型 `fusion`，router 把 prompt
  **并行**扇出到一组 diverse free models，再由 **judge model** 综合成一个答案。
- **Smart routing / 6 种策略**：按实时 speed / capability / reliability 排名选链。
- **429 / 5xx 自动 failover + cooldown + key rotation** —— 这正是我们实测撞到的两个
  问题（灵域 502 后 429、智谱 429）。
- **Unified models & profiles**：同一模型在多 provider 上合并成一条，命名降级链。
- **Per-key rate tracking**：RPM/RPD/TPM/TPD 计数器。
- **Prompt compression（opt-in）**：去重、过滤工具输出、压缩重复 JSON、裁陈旧上下文。

它自己声明：免费 provider 聚合适合个人实验与学习，**不应作为生产级稳定推理基础设施**。
→ 所以我们借**接口设计**，不把项目成败绑在「免费额度」上。

---

## 一、借哪一层（不混着抄）

| 来源 | 借的层 | 解决什么 |
|---|---|---|
| Cumora | **协调基础设施** | Agent 身份、并发、防撞车、任务认领。**这些必须由确定性调度层做，不能靠 AI 商量** |
| FreeLLMAPI | **异构模型网关** | 统一 base_url/key/model、路由、429 降级、并行扇出 |
| Ponytail | **最小化执行** | 收敛之后防止执行 Agent 把 30 行需求写成 500 行 |
| **OH-CoBid** | **可验证协商** | **不是聊天、不是投票、不是 judge，而是「有效异议驱动的可验证收敛」** |

一句话定位：

> 讨论阶段追求**多样性**，执行阶段追求**最小实现**，收敛只由**可验证的反对**驱动。

---

## 二、为什么这套东西比「投票」强（可直接用于答辩）

3 个模型都犯同一个错时，**3:0 也还是错**。投票与共识都有这个病。

我们的规则不是「多数同意」，而是：

> 有人提出「这里不对」，**必须给出可检验理由**；
> 检验成立 → 方案必须改；检验不成立 → 异议关闭。
> **不要求达成共识，只要求所有有效反对被解决。**

### 而且它比 OH-CoBid 主实验更强的一点，来自我们自己的实验

OH-CoBid 的 A2 阶段已经测过一个上界：
**异议的信息量 ≤ 校验器 reason 的信息量** —— 因为那里的异议由**规则校验器**产生。

这套设计里，**Critic 是模型，不是规则**。所以这个天花板被抬高了：
Critic 能提出规则校验器提不出的问题。**这正是相对主实验的关键升级。**

**但代价必须同时说清**：Critic 也可能幻觉出一个不存在的问题。
所以 Verifier 的判据要尽量落到 **Evidence Gate 的可执行物**上，
否则就退化成「模型说模型错」的循环论证。

---

## 三、主流程（七层）

```text
用户任务
   │
   ▼
① Planner（主方案）
   │
   ├──────────────┐
   ▼              ▼
Critic A        Critic B        ← 必须不同模型族，独立审查，互不可见
   └──────┬───────┘
          ▼
② 异议账本 Objection Ledger
   OPEN / VALIDATED / REJECTED / RESOLVED / CONFLICTED
          │
          ▼
③ Evidence Gate（声明式，零模型调用）
   │                      │
  能（有可执行证据）      不能
   ▼                      ▼
编译/测试/规则          独立 Verifier（第 3 个模型）
   └──────────┬───────────┘
              ▼
     所有有效异议已解决？
        │            │
        是           否 → 回到 ① 修订（只重验相关项）
        │
        ▼
④ Task Decomposer
        ▼
   Capability Gate（确定性程序判断）
        ▼
⑤ Agent 分派
        ▼
⑥ 最小化执行（Ponytail 思想）
        ▼
⑦ 独立验收
```

---

## 四、状态机（这是要定死的东西）

### 4.1 异议状态

| 状态 | 含义 | 出口 |
|---|---|---|
| `OPEN` | 已提出，未判定 | → VALIDATED / REJECTED / CONFLICTED |
| `VALIDATED` | 独立判定为**成立且可核查** | → 触发修订；修订并重验后 → RESOLVED |
| `REJECTED` | 判定为不成立，或无法核查 | 终态（关闭，不再重开） |
| `RESOLVED` | 原方案已按此异议修正并通过重验 | 终态 |
| `CONFLICTED` | 两个判定者结论相左 | → 升级第 3 判定者；仍相左 → `UNRESOLVED` |
| `UNRESOLVED` | **升级到上限仍未判定** | 终态，**不阻断，但必须随结果一起输出** |

> ⚠️ **这是我加的、你原稿里缺的最关键一条**：`CONFLICTED` 必须有出口，
> 否则流程会无限升级、无限烧钱。

### 4.2 终止条件（硬约束）

```json
{
  "max_escalation": 1,
  "max_repair_rounds": 2,
  "on_exhausted": "LOCK_DISPUTED"
}
```

- `max_escalation = 1`：CONFLICTED 只允许升一级（2 Critic → 1 Verifier），不再往上堆。
- `max_repair_rounds = 2`：同一异议最多触发 2 轮修订，再多就是没修对，直接落 `UNRESOLVED`。
- `LOCK_DISPUTED`：**带未决异议锁定**。复用 OH-CoBid 已有的概念，
  结果文件里必须同时给出「未决异议清单」，不许静默 Lock。

### 4.3 运行状态

`CREATED → PLANNING → CRITIQUING → GATING → REPAIRING → DECOMPOSING → ASSIGNED → EXECUTING → VERIFYING → LOCKED / LOCK_DISPUTED / ABORTED`

每一步落盘，`run_id` 可续跑（原因见 §7）。

---

## 五、数据结构

### 5.1 Agent Manifest（你的版本我加两个字段）

```json
{
  "agent_id": "critic_glm",
  "model": "glm-4.6",
  "family": "zhipu-gl",
  "base_url_ref": "ZHIPU_BASE_URL",
  "key_ref": "ZHIPU_API_KEY",
  "capabilities": ["critique", "math", "zh_writing"],
  "tools": ["filesystem"],
  "constraints": ["no_gui", "no_network"],
  "cost_tier": 1,
  "rpm_limit": 0,
  "enabled": true
}
```

**我加的两个字段都是硬的**：

- `family`：**模型族**。因为我们要的异构性是「错误不相关」，同族做不到。
- `rpm_limit`：来自我们实测——灵域 502 后连续 429。没有这个字段，
  降级策略无从触发。

**注意：凭据只写 `ZHIPU_API_KEY` 这种引用名，真值只存在于 `.env`。**

### 5.2 Task Spec

```json
{
  "task_id": "T03",
  "goal": "实现 parse_config 并覆盖异常路径",
  "requires": ["python", "unit_test"],
  "required_tools": ["filesystem"],
  "evidence": { "kind": "command", "cmd": "python -m pytest tests/test_cfg.py -q" }
}
```

**资格判断是确定性的**：

```
eligible(agent, task) = requires(task) ⊆ capabilities(agent)
                      ∧ required_tools(task) ⊆ tools(agent)
                      ∧ constraints(agent) ∩ forbidden(task) = ∅
```

> 原则：**AI 可以提出任务，但 AI 没资格决定自己够不够格执行。**

多候选时的排序（**第一版必须定死，否则又变主观**）：

```
rank = (专长覆盖度 desc, cost_tier asc, 当前负载 asc)
```

`历史可靠度` 在 VDC-Lite 第一版**没有数据**，按上面第三顺位占位、默认全 1.0；
等 §8 的历史校准做完再插到第一位。

### 5.3 异议对象

```json
{
  "objection_id": "O-0007",
  "run_id": "r-20260919-01",
  "target_scheme": "S1",
  "raised_by": "critic_glm",
  "claim": "第 3 步把 1.05 当成球拍价，与总价 1.10 矛盾",
  "severity": "high",
  "evidence_hint": { "kind": "rule", "id": "arithmetic_check" },
  "status": "VALIDATED",
  "verdicts": [
    { "by": "critic_lingyu_a", "verdict": "VALIDATED", "reason": "..." }
  ],
  "repair_round": 1
}
```

### 5.4 运行结果（必须同时输出，缺一不可）

```json
{
  "run_id": "r-20260919-01",
  "state": "LOCKED",
  "final_scheme": "S1",
  "unresolved_objections": [],
  "objections_total": 3,
  "objections_resolved": 3,
  "calls": 6,
  "tokens": { "in": 0, "out": 0 },
  "per_agent": { "critic_glm": { "calls": 2, "tokens": 0 } }
}
```

`calls` 与 `tokens` **不是可选项**——「省 token」这个主张的唯一证据来源就是它。

---

## 六、调用预算（把下限算准，不许含糊）

你原稿写「简单任务 3～5 次」。**实际下限是 3，但那只是走到异议账本**。

| 路径 | 调用数 | 拆解 |
|---|---|---|
| 无异议 | **3** | Planner 1 + Critic 2 → 直接 Lock |
| 有异议并修好 | **5 起** | + 修订 1 + 重验 1；每多一条需重验的异议再 +1 |
| 判定冲突 | **6 起** | + 升级第 3 判定者 1 |
| 无法客观验证 | **5～7** | 无 Evidence，全部走独立 Verifier |

结论：**下限 3，典型 5～6，硬上限＝按 §4.2 的终止条件封顶**。
（这比「20～30 次」诚实，也比「3～5 次」诚实。）

---

## 七、现场会咬人的三件事（都来自我们自己的实测）

1. **429 会打断 8～12 次的长流程** → 必须 `run_id` + 每步落盘 + 可续跑，
   否则一次限流就白跑。
2. **弱模型会退化复读** → glm-4-flash 实测陷死循环复读同一段十几遍。
   `collapse()` 这类拦截必须在内核层，不能靠 prompt。
3. **同族模型不算异构** → 我们现况是：灵域 = GPT 系（12 个）、智谱 = GLM 系。
   **只有 2 族。** 所以硬约束是：
   > 两个 Critic **必须不同族**；`族数 < 2` 时**禁止进入双 Critic 模式**
   > （降级为单 Critic + 显式标注「异构性不足」），不许假装有异构。

---

## 八、不做清单（第一版）

- ❌ 不接 34 个 provider（先把 2 族跑通）
- ❌ 不做历史校准（它需要长期数据，最后做）
- ❌ **不做任务分派**（§三 的 ④⑤ 第一版先留接口不实现）
- ❌ 不做 Web UI、不做聊天界面（Cumora 那层只借协议，不借壳）
- ❌ **不碰 `D:/OH-CoBid-Lite`**

**第一刀只做这一条闭环**：

> Planner → 两个异构 Critic 独立提「可验证异议」 → Verifier 判定
> → Planner 修订 → 全部 VALIDATED 异议 RESOLVED 后 Lock。

> 理由：这是整个设想里**最独特、最容易演示、也最能证明「多模型确实比单模型有意义」**的那一段。

---

## 九、待你拍板的三件事

1. **模型族够不够**：现在只有 2 族（GPT 系 + GLM 系）。要不要我把智谱从
   `glm-4-flash` 换到 `glm-4.6` / `glm-5.x` 当 Critic？（额度恢复后各试一次，不反复试）
2. **Evidence Gate 的声明式设计**（§三 ③）你认不认？我坚持它不能由模型判断——
   那是唯一能让「验证」两个字站得住的地方。
3. **`LOCK_DISPUTED` 这个终态**你认不认？它等于承认「有些异议我们解决不了」，
   我认为这正是这套系统比「投票」诚实的地方。