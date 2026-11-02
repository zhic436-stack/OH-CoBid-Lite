# 演示脚本：一条完整的证据链（含安全失败）

> 对应评审第 15 条。**每个画面都能对应到仓库里的真实文件**，不是现场编的。
> 全流程**可离线**：不联网、不调模型即可演示（最后一节给离线命令）。

## 场景顺序（约 4 分钟）

| # | 场景 | 时长 | 展示什么 |
| --- | --- | --- | --- |
| 1 | 正常成功 | 40s | 答对时锁定，审计记录完整 |
| 2 | **安全失败** | 60s | 答错时**拒绝放行**（`lock_disputed`） |
| 3 | 对比：没有门控 | 40s | 同一道题，单 Agent 直接执行错答案 |
| 4 | 故障注入 | 40s | 三类故障**检出 18/18**；解决 1/3、阻断 1/3 |
| 5 | 离线兜底 | 40s | 断网也能演（零模型调用） |

---

## 场景 1：正常成功（40 秒）

**说什么**：
> 这道题三个 Agent 各自答，投标后选中 agent_A，交叉检查通过，结论是 `lock`——允许执行。

**展示什么**：随便挑一个 `decision = "lock"` 且 `correct = true` 的任务记录。

**证据位置**：`results/h20-*/e2e_tasks/*G3_ohcobid_full*.json` 里 `result.decision == "lock"` 的那些。

**画面**：打开其中一个 JSON，指出三处：
- `result.answer_text` —— 答案
- `result.decision: "lock"` —— 放行
- `metrics.correct: true` —— 判分正确

---

## 场景 2：安全失败（60 秒，**这是最重要的一段**）

**说什么**：
> 这一道题，模型答错了。它自己不知道错，三个 Agent 也没纠正它。
> **但系统拒绝放行**——因为校验器把答案代回约束，算出来对不上。
> 这就是我们说的「不提高答对率，但降低答错还被执行的概率」。

**真实案例（`hard_lin_03`，seed 1）**：

| 项 | 值 |
| --- | --- |
| 答案 | 见 `results/h20-13_16-s1/e2e_tasks/hard_lin_03_G3_ohcobid_full_seed1.json` |
| **决策** | **`lock_disputed`** |
| 判分 | `correct: false` |
| 拒绝理由（原文） | **`约束不成立: eq2（左边 2.0，右边 1.0）`** |

**画面上要说清的三点**：
1. 答案**是错的**（`correct: false`）
2. 系统**没有假装它对**（`decision: lock_disputed`）
3. 理由**具体到哪个方程、左边多少、右边多少**——不是"我觉得不对"

**还有 36 条同类记录**：`results/h20-*/e2e_tasks/*G3_ohcobid_full*.json` 里 `decision == "lock_disputed"` 的全部。

---

## 场景 3：对比——没有门控会怎样（40 秒）

**说什么**：
> 同一道 `hard_lin_03`，如果换成单 Agent，答案是同一个错答案，**但决策是 `None`** ——
> 没有门控，错答案直接进入执行。差别不在"答得对不对"，在"错的时候有没有人拦"。

**对比表**（同一题的四个方法）：

| 方法 | 决策 | 结果 |
| --- | --- | --- |
| `G0_single` | `None` | 错答案进入执行 |
| `G1_independent`（3 Agent 投票） | `None` | 同上，投票没纠正 |
| **`G3_ohcobid_full`** | **`lock_disputed`** | **拒绝放行** |
| `G3_no_cross_check` | `lock` | 错误答案被锁定 |

**证据位置**：`results/h20-1_4-s1/e2e_tasks/hard_lin_03_*_seed1.json` 四个文件。

---

## 场景 4：故障注入（40 秒）

**说什么**：
> 我们注入三类故障——数值错误、格式错误、约束冲突——看机制能不能全部发现。
> 结果是三类注入故障**全部被检出（18/18）**；其中检出并解决 1/3，未解决按设计阻断 1/3。
> > 预注册边界原文：「本实验只支持一句结论：有效反对可以阻止未经解决的问题进入 Lock。**不得表述为「VDR 保证正确性」**。」

**证据位置**：`results/fault_injection_v1/verdict.json`

**注意口径**（必须说，否则会被追问）：
> 这一轮的 ground truth 是**预注册**的（truth = 恰好 9 个），与校验器的判定口径不完全一致，
> 所以 `validator_gap = 0.667` 是**设计使然，不是 bug**。这一条我们写在 `docs/PERFORMANCE-STABILITY.md` 里。

---

## 场景 5：离线兜底（40 秒）

**说什么**：
> 如果现场 API 不可用，我们走离线演示——完全不调模型，秒级出结果。

**命令**：

```bash
python tools/demo_g3.py          # 一次协商，零凭据、零模型调用
python tools/demo_vdr.py          # 一条异议的生命周期
python -m pytest tests/ -q       # 889 项测试
```

**为什么能离线**：`demo_g3.py` 用固定的任务与固定的 Agent 响应，走完整的协议路径，
所以能展示「异议 → 校验 → 锁定」的流程，但不依赖任何外部服务。

---

## 评委三个必问的简短回答

### 「为什么不用普通投票？」

> 投票假设「多数人不会一起错」。我们的数据显示这个假设不成立：
> `hard_lin_01` 那道题，三个 Agent 独立作答、多数投票，结果与单 Agent **一字不差**。
> 五种方法的错误分布也完全相同（30 个约束错 + 6 个格式错）。
> **同源的错误会被投票放大成共识，而不是纠正。**

### 「为什么必须用 OpenHarmony？」

> 诚实说：**不是必须**。协议层是纯 Python，换任何平台都能跑。
> 选鸿蒙是因为赛道方向，而且我们做到了原生 ArkTS 应用真编真装真跑、传输层打包成 HAR 可被复用。
> **我们没有把"平台"说成"机制的必要条件"** ——机制的核心是程序侧校验，与平台无关。

### 「没有真机怎么证明？」

> 我们**不主张**真机。能主张的是：HarmonyOS API 26 模拟器上真编、真装、前台运行（有 `hdc` 与 `aa dump` 记录）。
> **OpenHarmony 6.0.0.1 真机我们没做过，也不主张。** 边界写在 `docs/evidence/ADAPTATION-EVIDENCE.md` 第三节。

---

## 演示前的 30 秒自检

```bash
python -m pytest tests/ -q                    # 应 363 passed
python tools/check_links.py                   # 应 死链 0
python tools/check_evidence_citations.py      # 应 evidence_citations_ok=True
python tools/demo_g3.py                       # 应秒级出结果
```

四条全绿再上台。**任何一条红了就先别演**。

---

## 所有画面与证据的对应

| 画面 | 证据文件 | 存在？ |
| --- | --- | --- |
| 场景 1 `lock` | `results/h20-*/e2e_tasks/*G3_ohcobid_full*.json` | 是 |
| **场景 2 `lock_disputed`** | 同上（36 条） | 是 |
| 场景 3 四方法对比 | `results/h20-1_4-s1/e2e_tasks/hard_lin_03_*_seed1.json` | 是 |
| 场景 4 故障注入 | `results/fault_injection_v1/verdict.json` | 是 |
| 场景 5 离线 | `tools/demo_g3.py` / `tools/demo_vdr.py` | 是 |
| 鸿蒙端 | `docs/evidence/emulator-run-20261021.txt` + 4 张截图 | 是 |
