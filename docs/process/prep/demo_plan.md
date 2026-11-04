# 演示脚本（3 分钟）：OH-CoBid 协商机制可视化演示

**定位**：这是**协商机制的可视化演示**，不是性能宣称。
演示数字是单任务的现场截取，**不得当作实验结论**；实验结论见 [PHASE2A-REPORT.md](../../results/PHASE2A-REPORT.md) 与 [`../results/statistics_report.json`](../../../results/statistics_report.json)。

**入口**：[`../tools/demo_g3.py`](../../../tools/demo_g3.py)

---

## 0. 前置准备（演示前 5 分钟）

| 项 | 命令 / 检查 |
| --- | --- |
| 离线保险 | `python tools/demo_g3.py` ， 无需凭据，秒级，**先确认能跑通** |
| 真实模型（可选） | `python tools/demo_g3.py --real --task resource_001` ， 需 `.env`；先试一次确认可用 |
| 终端 | 字号调大；窗口高度够（单屏约 60 行）；关掉无关侧边栏 |
| 兜底 | **若现场网络不稳或 API 失败，直接用 mock 模式讲机制**（机制展示与模型无关）；性能数字改用已跑好的 artifact 页 |

**建议任务**：`resource_001`（真实模型下对照最明显）；`--task` 可换任意任务 id。

---

## 1. 时间轴

### 0:00–0:20 ｜ 问题（不上代码，先讲约束）

> 端侧设备算力与电量都受限。多 Agent 协作如果直接走"自然语言来回辩论"，
> 每多一个 Agent、每多一轮，就是成倍的大模型调用与 token 消耗，
> **而昂贵的是模型调用，不是消息本身。**

### 0:20–1:00 ｜ 三个 Agent 与 Bid

执行 `python tools/demo_g3.py`，停在第 [1/4]、[2/4] 段：

> 三个 Agent 绑定不同设备、能力画像不同：agent_A 高算力但过度自信，agent_B 低功耗但可靠，
> agent_C 存储节点、基本自知。**系统不信任任何单一 Agent 的自我评价**，所以第一步是各自出价（Bid）。

屏幕上的：
```
Bid agent_A = 1.0000 / agent_B = 0.6791 / agent_C = 0.7869
```

### 1:00–1:40 ｜ 协商四步（这是项目核心，讲慢一点）


```
Bid  →  Score（按能力×历史校准打分）
Allocation -> agent_A        （把任务分配给最合适的）
Cross-check agent_B -> pass  （其余 Agent 必须表态，不能默认同意）
Cross-check agent_C -> pass
Lock -> lock                 （锁定并出答案）
```

> 注意 Cross-check：**每个 Agent 都必须给出通过或异议**，系统不要求达成共识，
> 只要求所有有效反对都被解决。这是"可验证协作"的来源。

### 1:40–2:20 ｜ 同一个任务，换 Debate 对照

指第 [4/4] 段与最后的成本表：

```
G3_ohcobid_full   1 call   141 tok    4 msg
G2_debate         6 call  4136 tok    3 msg
```

> **同一个任务**：辩论要 6 次模型调用、4136 token；OH-CoBid 只要 1 次、141 token。

### 2:20–3:00 ｜ 收束（只讲一句）

> OH-CoBid 不减少所有通信，它减少的是**昂贵的大模型交互**。
> 结构化 Bid 与轻量验证通信增加了消息条数，但换来了模型调用与 token 的显著下降，
> 这正是端侧部署真正在意的成本。

**收尾可补一句证据等级**：
> 这不是单个任务的印象：900 runs 多 seed 主实验与 180 runs 真实复现轮都复现了同方向的成本优势，
> 报告在 docs/results/PHASE2A-REPORT.md。

---

## 2. 现场必问与回答

| 提问 | 回答 |
| --- | --- |
| 是不是减少通信？ | 不是。看数字：消息条数 G3 反而更多（4 vs 3）。优化目标是最小化**大模型调用**，不是消息条数。 |
| 这 1 vs 6 是跑出来的还是配置写的？ | 跑出来的。`llm_calls` 取自 LLM 客户端运行期用量计数器，数据文件里带 `actual_llm_calls` 与 `llm_calls_source="runtime_log"`。 |
| 跑在 OpenHarmony 真机上吗？ | **不是**。实验环境是 openEuler Embedded 22.03-LTS-SP4 + DSoftBus 3.1 兼容栈 + QEMU。跨设备通信能力另行验证（tag `bridge-channel-v1.0-verified`）。 |
| 质量有没有下降？ | 900 runs 主实验中 G3 与 Debate 正确率差**恰为 0**；Phase 2-A 单 seed 复现轮中 Debate 多对 1 个任务。**不宣称质量更优**，本项目的卖点是同质量下的成本。 |

---

## 3. 演示设备与口径（先说清楚）

桌面上的华为 MatePad 11 **仅作演示终端**，不是运行节点。标准表述：

> 本项目使用 HarmonyOS 商用设备作为演示终端，用于展示面向分布式设备场景的交互形态。
>
> 当前核心 Agent 协商逻辑与通信验证运行于 QEMU/openEuler Embedded + DSoftBus 兼容环境中，MatePad 11 不作为核心运行节点。

**不要在演示里说**：鸿蒙参与了运行 / Agent 跑在鸿蒙上 / 这是跨设备演示。

### 3.1 演示开场的一句话定位（对应 demo 输出的最后一段）

```
OpenHarmony 提供分布式设备基础设施
        ↓
多设备上的 Agent 形成协作网络
        ↓
本项目研究这种环境下如何降低 Agent 协商成本（LLM 调用与 token）
```

即：**DSoftBus 是基础设施，创新在 Agent 协商机制本身。**
不要说「用了 DSoftBus = 鸿蒙创新」，这一层经不起追问。

---



---

## 4. "通信能力"演示（**2026-10-26 已可做，不再是"可选"**）

> 这一节原来标的是「可选，时间充裕再做」。**现在有了两条可用的路径**：
>
> - **路径 A（推荐，最简单）**：两台模拟器 + 设备发起的 A→B 协商。
> `Emulator.exe -start "MatePad Pro 13"` 与 `-start "Mate X7"`，各装一份 App，
> `hdc -t 127.0.0.1:5557 fport tcp:29527 tcp:9527`，
> 再从 5555 的桥发一帧 `negotiate_peer`（`claim = 10.0.2.2`、`session_port = 29527`），
> 就能看到 A 本地 Bid → B 本地 MT19937 算 Bid 回传 → 跨设备 VDR 闭环判 `lock_disputed`。
> 完整命令与原文输出：`docs/evidence/dual-device-vdr-d24-20261026.txt`。
> - **路径 B**：QEMU 双节点（下面原文的流程，是通信底座那条线）。
>
> **口径不变**：无论哪条路径，**跨设备传输走的都不是 DSoftBus 会话**
> （双模拟器各自 NAT，`nStackX` 组播发现不通）；A 路径走 TCP 桥，B 路径走 QEMU 兼容栈。
> 算法实验仍全部是 loopback，两件事不能混。

单独做，**不要和上面这个混在一起**：

1. 起 QEMU 双节点 → `adapters/ohos/run_bridge_channel.ps1 -SendTest`
2. 展示 `evidence/qemu-runs/<run>/verdict.json` 的六项判据全 PASS
3. 展示两端原始 bridge 日志里的 `CALLBACK_ENTER` / `TTY_FORWARD_ATTEMPT`

口径：**这是通信底座验收演示，与算法实验是两件事**，算法实验仍是 loopback。
