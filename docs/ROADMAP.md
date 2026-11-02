# 路线图

- ~~native OpenHarmony 端到端执行：目前未做~~ → **2026-10-25/26 已做一部分**：
  两台 OpenHarmony 7.0.0.105 模拟器上装了两份 App，设备 A 主动发起连接、
  设备 B 用本地 MT19937 算 Bid 回传、跨设备 VDR 闭环判出 `lock_disputed`，
  与 Python 独立验算 `diff_count = 0`（`docs/evidence/dual-device-vdr-d24-20261026.txt`）。
  **仍未做到**：真机（只有 x86_64 模拟器）、跨两台物理主机、DSoftBus 会话本身
  （双模拟器各自 NAT，`nStackX` 组播发现不通，实际跨设备走 TCP 桥）。
- 演示稿 PDF 导出（需外部 renderer）与像素级视觉 QA（人眼）。
- `engine/` 侧的下一步架构方向（VDC 候选竞争）：**设计已写、代码未实现**，只作为方向出现在叙事里。

| 时间 | 发生了什么 |
| --- | --- |
| 2026-09 | 通信底座冻结（tag `bridge-channel-v1.0-verified`）；A2/A3 单变量消融跑完；冷启动死锁修复（0.9333 → 1.0000） |
| 2026-09 | 900 次主实验完成（30 任务 × 5 种子 × 6 方法） |
| 2026-09-16 | QEMU 双节点 L3 通过：hichain 信任 + CoAP 发现 + 双向定向载荷 |
| 2026-09-21 | L4 最小 G3 通过（mock 决策） |
| 2026-10-06 | 引擎线在真实模型上跑通一次完整自主生命周期，闭包审计 **24/24**；同日复现 L3 并执行正式 L4（`criteria_passed = true`） |
| 2026-10-21 | HAP 首次装进 OpenHarmony 模拟器并前台运行（`state #FOREGROUND`），留证截图 |
| 2026-10-25 | 补构建配置，`ohcobid-framework` 首次进入构建图（`BUILD SUCCESSFUL`）；ArkTS 14 个类型错误清到 0；网关装机运行、真调到系统 API |
| 2026-10-25 | **修掉「假共识」bug**：对端 `force-stop` 后旧代码仍返回 `ok:true / lock`。加 F5（对端不可达，无条件阻断）+ 哨兵 `peerBid = -1` + `unverifiable` |
| 2026-10-26 | **两台模拟器跑通设备发起的 A→B 协商**（跨设备 VDR 闭环，`diff_count = 0`） |
| 2026-10-26 | **D-22 hiAppEvent 上机跑通（L3）**：`A0c0b1/appevent: reported OHCOBID_APP_START` |
| 2026-10-26 | **D-24 四条业务事件全部验证**：APP_START / OBJECTION / LOCK_DISPUTED / DISCONNECT |
| 2026-10-26 | **A-1 hypium 单测设备实测 16 / 16 Pass**（`aa test`，ResultCode 0） |
| 2026-10-26 | 代码里 `【待核对】` 标记清零；6 处逐一对照 SDK 声明文件核实 |
