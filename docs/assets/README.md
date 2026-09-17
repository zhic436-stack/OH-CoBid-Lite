# docs/assets —— README 里的截图

这四张图**全部由仓库内已有命令真实产出**，没有手绘、没有合成。

| 文件 | 内容 | 复现方式 |
|---|---|---|
| `demo_01_overview.png` | 只读控制台「系统总览」：3 个 Agent、Transport、Consensus 状态、拓扑 | `python tools/dashboard_v2_server.py --port 8791` → 打开 `http://127.0.0.1:8791/#/overview` |
| `demo_02_negotiation.png` | 「协商过程」：一次协商的六步 Bid → Score → Allocation → Cross-check → Lock | 同上，改 `#/negotiation` |
| `demo_03_vdr_lifecycle.png` | `demo_vdr.py` 场景 A：异议 `OPEN → VERIFYING → VALIDATED → RESOLVED → ARCHIVED`，判定「允许 Lock」 | `python tools/demo_vdr.py` |
| `demo_04_lock_disputed.png` | 同一 demo 的汇总表：逐场景对比 **G3 的 `lock_disputed`** 与 VDR 行为 | `python tools/demo_vdr.py` |

## 截图条件（写下来，避免「图是怎么来的」说不清）

- 控制台两张：服务器只读 `results/phase2A_baseline_v1/`，**不触发任何实验**；
- 终端两张：`demo_vdr.py` 离线运行，**不调用 LLM、不读写 `results/`、纯规则判定**；
- 渲染：chrome headless，`--force-device-scale-factor=2`，窗口尺寸写在截图脚本里。

## 边界

截图展示的是**本机 loopback 口径**下的运行结果；跨设备能力由冻结的 DSoftBus 桥单独主张，不由此页代表。
