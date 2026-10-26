# GLM 清单 · 逐项索引（重建版）

> **这份索引是重建的，不是原文。**
>
> 原始清单在对话里，没有落成文件，本机也搜不到会话存档
> （`~/Downloads` 下那三个 `*-会话存档*.md` 现在都不在了）。
>
> 所以下面**每个编号都是从仓库里已有的证据文档反推的** ——
> 那些文档开头都引了 GLM 的原文，可以对着核。
>
> **这意味着：我只能列出「有文档的」那些项。**
> 原清单里如果有我没写过的项，这份索引里看不出来 —— 这是它的已知盲区，
> 不是「原清单只有这些」。

---

## 一、有文档的项（反推自 `docs/` 里的 GLM 编号文档）

| 编号 | GLM 要什么（引文档里的原文）| 证据文档 | 状态 |
|---|---|---|---|
| **A-1【心】** | VDR 状态机移植（`LEGAL_TRANSITIONS` 同语义、`IllegalTransition` 同行为）| [`A1-VDR-ARKTS-PORT.md`](A1-VDR-ARKTS-PORT.md) | ✅ ArkTS 侧实现 + **hypium 16/16 设备实测** |
| **A-2** | Bid / Calibration / Allocation / Lock 规则移植 | [`A2-BIDDING-ARKTS-PORT.md`](A2-BIDDING-ARKTS-PORT.md) | ✅ 已移植 |
| **A-3** | 消息契约 ArkTS 化：四种消息 schema + 与 Python 相同分帧 | [`A3-MESSAGE-CONTRACT.md`](A3-MESSAGE-CONTRACT.md) | ✅ 字节级验证 |
| **A-4** | 冻结 ≥50 条「消息序列 → 决策」向量过 ArkTS 实现 | [`A4-MT19937-FINDING.md`](A4-MT19937-FINDING.md) · [`A4-BID-VECTORS-REFERENCE.md`](A4-BID-VECTORS-REFERENCE.md) | ✅ 黄金向量逐位一致（0.977282 / 0.934738）|
| **B-7** | App 内三 Agent 拓扑（一人一机可演示全机制）| [`B7-THREE-AGENT-NEGOTIATION.md`](B7-THREE-AGENT-NEGOTIATION.md) | ✅ 已实现 |
| **C-12** | `DSoftBusGateway.ets` 真运行：session 收发打通 | [`C12-GATEWAY-RUN-RESULT.md`](C12-GATEWAY-RUN-RESULT.md) | ⚠️ **网关真跑起来、真调到系统 API**；**DSoftBus 会话未通**（双模拟器 NAT）|
| **C-13a** | `deviceManager` 设备发现：周边设备列表进 UI | [`C13-DEVICE-LIST-VERIFIED.md`](C13-DEVICE-LIST-VERIFIED.md) | ✅ 进 UI |
| **C-13b** | 上线 / 下线**实时刷新** | [`C13-REALTIME-REFRESH-BLOCKER.md`](C13-REALTIME-REFRESH-BLOCKER.md) | ⚠️ **机制通了**（`DeviceRoster` → `BridgeServer` → Demo 刷新）；**真实上下线触发验不了**（发现不到对端）|
| **C-14 / C-15** | 双模拟器组网 | [`C14-C15-DUAL-EMULATOR-RESULT.md`](C14-C15-DUAL-EMULATOR-RESULT.md) | ✅ **能起两台、能各自装 App**；❌ **互相发现不到** |
| **C-17** | 双模拟器组网探测，**无论成败出报告** | [`C17-DUAL-EMULATOR-PROBE.md`](C17-DUAL-EMULATOR-PROBE.md) | ✅ 报告已出（结论是「不通」）|
| **D-20** | HiLog 全面替换 `console`，domain / 标签规划成文 | [`D20-HILOG-MIGRATION.md`](D20-HILOG-MIGRATION.md) | ✅ 已替换，域 `0xC0B1` |
| **D-22** | 上报四类事件：断连 / 超时 / objection / lock_disputed | [`D22-HISYSEVENT-FINDING.md`](D22-HISYSEVENT-FINDING.md) | ✅ **`@ohos.hiSysEvent` 在 ArkTS 侧不存在**（已核实），改用 **`hiAppEvent`** 并在设备上跑通 |
| **D-24** | 四条业务事件全部落地 | `docs/evidence/hilog-appevent-l3-20261026.txt` | ✅ **四条全部设备验证**：APP_START / OBJECTION / LOCK_DISPUTED / DISCONNECT |
| **F-5** | （关系：对端不可达怎么算）| [`F5-UNREACHABLE-VS-F3.md`](F5-UNREACHABLE-VS-F3.md) | ✅ 拆出 F5，无条件阻断 |

## 二、只在别处提到、没有专门文档的编号

| 编号 | 在哪出现过 |
|---|---|
| **B-6** | 部分文档的行内引用 |
| **C-16 / C-19** | 行内引用 |
| **D-26** | 行内引用 |
| **G-3 / G-4 / G-5** | 行内引用 |
| **N-58 / N-63** | 行内引用 |

这几项**可能已经做了但没单独成文，也可能没做** —— 我无法从仓库判断。
穷尽办法是把原清单找回来。

## 三、这份索引的盲区（必须写清）

1. **原清单不在本机**。搜过 `~/Downloads`、`~/Desktop`、`D:\`、`E:\`，
   没有 `【心】/【融】/【探】` 这些 tier 标记，那三个会话存档文件也已经不在了；
2. **只能反推有文档的项**。原清单如果有 A-5..A-N、B-1..B-6、C-1..C-11 这些，
   仓库里没有对应文档，这份索引里也就没有；
3. **「状态」是我按文档内容判的**，不是 GLM 的验收结论。

## 四、怎么把盲区补上

1. **找回原清单**（最直接）—— 如果在别的机器 / 聊天记录里，贴给我；
2. **按编号扫仓库**：上面第二节那些编号，逐个 grep 看正文说了什么，
   能判出「做了 / 没做 / 做了但没验证」；
3. **按 theme 扫**：GLM 的分组似乎是 A=ArkTS 移植、B=端侧拓扑、C=分布式设备、
   D=DFX/可观测、G=?、N=?。**A/B/C/D 四组现在都有文档**，G 与 N 不明。
