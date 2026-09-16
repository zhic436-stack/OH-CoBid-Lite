# 文档导航

> 本文件是 `docs/` 的**入口**。项目主 README 在仓库根目录：[`../README.md`](../README.md)。
> 目的：让第一次打开仓库的人，**在 5 分钟内知道该先读什么**——而不是从头翻 13 篇文档。

---

## 先读这一段：口径边界

以下三条是写死的，任何文档、PPT、答辩都**不得越界**：

1. 运行环境是 **openEuler Embedded 22.03-LTS-SP4 + DSoftBus 3.1 兼容栈 + QEMU + LD_PRELOAD shim**，
   **不是 OpenHarmony 真机**。不得宣称"已在 OH 兼容栈验证（非真机）"。
2. `results/phase2A_baseline_v1` 的 `transport=loopback`（同进程环回），
   **不得表述为跨设备实验**。跨设备能力由 tag `bridge-channel-v1.0-verified` **单独主张**。
3. Phase 2-A 是**单 seed**，不做统计推断。科学结论由 900 runs 多 seed 主实验承担。

---

## 如果你只有 5 分钟

1. [`../README.md`](../README.md) —— 项目是什么、三层架构、实验结果
2. [`architecture.md`](architecture.md) —— 系统架构说明
3. 跑一次演示：`python tools/demo_g3.py` —— 一个任务走完一次协商，并当场对比成本

---

## 一、第一次了解这个项目

| 文档 | 内容 |
|---|---|
| [`../README.md`](../README.md) | 主 README：是什么 / 三层架构 / 传输层可插拔 / 实验设计 / 指标 / 设计取舍 / 实验结果 / 快速开始 / 目录结构 / 状态 |
| [`architecture.md`](architecture.md) | 架构说明：模块边界与数据流 |
| [`../tools/demo_g3.py`](../tools/demo_g3.py) | 3 分钟单任务演示（Bid → 打分 → 分配 → 互检 → 出答案 + 同任务成本对照） |
| [`ohos_native_design.md`](ohos_native_design.md) | 把 OpenHarmony 的能力用起来（而不只是"适配"） |

## 二、想验证实验结论

| 文档 | 内容 |
|---|---|
| [`experiment_spec.md`](experiment_spec.md) | 实验规范：方法臂、指标、判据定义 |
| [`phase2A-registration.md`](phase2A-registration.md) | Phase 2-A 预登记（**跑前登记，跑完不改**） |
| [`phase2A-report.md`](phase2A-report.md) | Phase 2-A 报告：配置 / 环境与版本绑定 / 指标表 / 与 900 runs 比较 / 失败分析 / **限制说明** |
| [`../results/README.md`](../results/README.md) | 实验结果索引 |
| [`../results/phase2A_baseline_v1/README.md`](../results/phase2A_baseline_v1/README.md) | Phase 2-A artifact 结构（180 个逐运行记录 + 派生视图） |
| [`protocol.md`](protocol.md) | 协议说明：协商协议与 cross-check 规则 |

## 三、想了解通信可靠性

| 文档 | 内容 |
|---|---|
| [`openharmony关联证据.md`](openharmony关联证据.md) | **面向 OpenHarmony 的关联证据**：用了什么 / 设计未实现什么 / 不得怎么说 / 答辩问答预案 |
| [`鸿蒙终端接入证据.md`](鸿蒙终端接入证据.md) | **真机接入证据**：MatePad 11 的 UA 原文、访问日志、网络拓扑、口径边界 |
| [`通信底座冻结-v1.0.md`](通信底座冻结-v1.0.md) | **主入口**：冻结范围 7 项 / 六项预登记判据 / 实测数字链 / 四层根因分类 / 遗留项 / 引用规则 |
| [`handoff_to_dsh.md`](handoff_to_dsh.md) | OpenHarmony 侧交接说明（设备侧适配与桥的来龙去脉） |
| [`retrospective-l3.md`](retrospective-l3.md) | L3 复盘（第 48–50 次会话）：双节点 DSoftBus 第一次打通的完整过程 |
| `../adapters/ohos/evidence/qemu-runs/*-bridge/` | 验收证据目录：`verdict.txt` / `verdict.json` / `build_id.txt` / 两端原始 bridge 日志 |

## 四、准备答辩 / 写材料

| 文档 | 内容 |
|---|---|
| [`phase2A-report.md`](phase2A-report.md) | 本轮最适合进 PPT 的三个亮点 + 正确措辞（含"不要怎么写"） |
| [`通信底座冻结-v1.0.md`](通信底座冻结-v1.0.md) | 工程故事主线：四层根因 + 两次观测层假象 |
| [`合规缺口清单.md`](合规缺口清单.md) | 合规对照与剩余缺口 |
| [`../deliverables/`](../deliverables) | 作品简介 / 视频脚本 / 项目文档（**答辩 pptx 草稿为内部产物，不入库**，见 `deliverables/README.md`） |
| [`../WORKLOG.md`](../WORKLOG.md) | 全程过程记录（追加式**不改历史**），需要"当时为什么这么决定"时查这里 |

## 五、开发与协作（历史归档）

| 文档 | 内容 |
|---|---|
| [`execution_status.md`](execution_status.md) | 阶段计划与当前进度 |
| [`openharmony-base-plan.md`](openharmony-base-plan.md) | 命题底座可行性评估与本机构建机方案 |
| [`外部会诊交接.md`](外部会诊交接.md) | 给外部技术参谋的自包含背景（项目口径、已完成事实、当前卡点） |

---

## 按文件名查（全量清单）

```
docs/
├── README.md                  ← 本文件（导航入口）
├── architecture.md            架构说明
├── experiment_spec.md         实验规范
├── protocol.md                协议说明
├── phase2A-registration.md    Phase 2-A 预登记（跑前登记）
├── phase2A-report.md          Phase 2-A 报告
├── 通信底座冻结-v1.0.md          通信底座冻结清单与验收证据
├── ohos_native_design.md      OpenHarmony 能力利用设计
├── openharmony-base-plan.md   底座可行性评估与构建机方案
├── execution_status.md        阶段与进度
├── handoff_to_dsh.md          OpenHarmony 侧交接说明
├── retrospective-l3.md        L3 复盘（会话 48–50）
├── 合规缺口清单.md              合规对照
└── 外部会诊交接.md              外部参谋上下文
```

**本文件只做导航，不移动任何历史文档**（移动会放大 diff、打断既有引用）；分层是导航问题，不是文件位置问题。
