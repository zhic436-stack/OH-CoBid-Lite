# CoBid Demo Package V1

**核心信息**：即使模型想继续，程序也可以因为未解决的异议 **拒绝执行**。
这是 *AI organization governance*，不是 *multi-model chat*。

## 三种模式（现场必选其一，屏幕上必须显示）

| 模式 | 内容 | 依赖 |
|---|---|---|
| **Mode A — LIVE LOCAL** | 确定性本地演示：真实 VDC/Workboard/ReviewGate 代码路径 + 确定性 fake 模型 | 无网络、无 provider |
| **Mode B — RECORDED REAL EVIDENCE** | 播放已冻结的真实 provider 证据与证据卡 | 无网络 |
| **Mode C — STATIC FALLBACK** | 状态序列 / 截图 / 架构动画 | 无依赖 |

> 本阶段 `provider_calls = 0`。不为了现场材料重新消耗真实模型调用。

## 快速开始

```bash
python demo/run_demo.py --mode A          # 默认；本地确定性主故事
python demo/run_demo.py --mode B          # 真实 provider 证据卡
python demo/run_demo.py --mode C          # 静态状态序列
```

## 讲故事顺序（9 步，3–5 分钟）

1 任务进入 → 2 不同 Agent 独立判断 → 3 产生 blocking objection → 4 证据不足 →
5 `LOCK_DISPUTED` → 6 **程序拒绝执行** → 7 补足证据 / 使用预置 resolved 场景 →
8 `LOCK_RESOLVED` → 9 进入 planning / workboard / execution 可视化

> 第 5–6 步是本 demo 的灵魂：**模型没有最终执行权。**
