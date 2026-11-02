# 跨设备 VDR 闭环：真实双设备（2026-10-25 18:10）

> 第 61 轮：主机中继。第 62 轮：设备发起的 A→B 直连。
> **这一轮：把 VDR 闭环接进去 —— 两台设备各自算 Bid、选赢家、提异议、判定。**

## 一、协议

`negotiate_peer` 帧（主机 → A）：

```json
{"kind":"negotiate_peer","claim":"10.0.2.2","session_port":29532,
 "task":"route-decision","seed":7,"agent":"agent_A","vdr":"agent_B"}
```

A 收到后：

1. **本地算自己的 Bid**（`proposeBid`，用 `Mt19937`）
2. **主动连 B**（`probePeerAsync` → `deliver` 帧）拿回 B 算的 Bid
3. **`allocate([myBid, peerBid])`** 选赢家
4. **输家按 VDR 状态机提异议**：`OPEN → VERIFYING → VALIDATED`
   severity = `clip(loserBid - 0.2, 0, 1)`（0.2 是假设的赢家答案质量）
5. **`blocksLock()`** 判定 → `lock` / `lock_disputed`

## 二、实测（两例，全部一致）

### seed = 7

```
设备回: {"kind":"negotiate_ok","ok":true,"from":"agent_A","claim":"0.977282",
         "evidence":"lock_disputed","task":"route-decision","seed":7,"vdr":"0.7347379999999999"}
```

```
Python 期望: bidA=0.977282 bidB=0.934738 winner=agent_A severity=0.734738 → lock_disputed  ✅
```

### seed = 11

```
设备回: {"kind":"negotiate_ok","ok":true,"from":"agent_A","claim":"1",
         "evidence":"lock_disputed","task":"route-decision","seed":11,"vdr":"0.6963090000000001"}
```

```
Python 期望: bidA=1.0 bidB=0.896309 winner=agent_A severity=0.696309 → lock_disputed  ✅
```

## 三、两端的 hilog（这是最硬的证据）

```
[5555] A0c0b1/bridge: negotiate probe peer=agent_B peerBid=0.934738
[5555] A0c0b1/bridge: negotiate result winner=agent_A myBid=0.977282 peerBid=0.934738
                           severity=0.7347379999999999 weight=0.7347379999999999 decision=lock_disputed
[5557] A0c0b1/bridge: cross-node deliver from=probe task=route-decision seed=7 agent=agent_B
                           localBid=0.934738 conf=0.893284
```

**5555 记了「我算 0.977282、对端算 0.934738、赢家是我、异议严重度 0.7347、判定 lock_disputed」。
5557 记了「有人投递了任务，我算出来 0.934738」。**

**两台设备、同一条链路的两个视角，数字互相印证。**

## 四、这验证了什么

| 项 | 证据 |
| --- | --- |
| **两台真实设备各自跑 Agent** | 两个进程、两份 hilog |
| **设备发起的 A→B 连接** | 5555 主动 connect 5557 |
| **Bid 计算逐位一致** | 两例 my_bid/peer_bid 与 Python 全等 |
| **allocate 跨设备生效** | winner 判定正确 |
| **VDR 闭环跨设备生效** | 异议 severity 0.734738 / 0.696309 ≥ 0.6 → lock_disputed |
| **决策可追踪** | 两端 hilog 都有完整字段 |

**这是 B-7（三 Agent 拓扑）的跨设备版本** —— 之前是同一台设备上的三个 Agent，
**现在是两台设备上的两个 Agent，走真实的网络链路。**

## 五、没验证什么（必须说清）

| 项 | 状态 |
| --- | --- |
| **传输层是 DSoftBus** | 是 `hdc fport` + TCP |
| **跨两台物理主机** | 同一台主机上的两台模拟器 |
| **赢家答案质量是真的** | 假设值 0.2（端侧不算答案质量） |

**深度记 L3（真实双设备 + 设备发起 + VDR 闭环），不是 L4。**

## 六、顺手修的一个真 bug

第 63 轮加完 `negotiate_peer` 后，**两台设备都起不来桥了**：

```
startReceiver failed: Failed to execute the function.
```

**根因**：`BridgeServer.start()` 里 `roster.startDiscovering()` 抛错，
**把 TCP 桥的启动一起带崩了**（App 被强制停止后 DHDM 可能残留发现会话）。

**修法**：把 `roster.init()` 和 `roster.startDiscovering()` 各自用 try/catch 包住 ——
**发现失败不应该让桥起不来**。桥（TCP）与发现（DHDM）是两条独立通道。

修完两台立刻恢复：`stage=bridge ms=36` / `ms=20`。

**这个 bug 之前一直潜伏着** —— 只是没在「强制停止后立刻重启」的路径上暴露过。

## 七、证据

| 文件 | 内容 |
| --- | --- |
| `results/cross-device-vdr.json` | 机器可读（含 diff_count=0） |
| `docs/evidence/hilog-cross-device-vdr-20261025.txt` | 两台 hilog |
| `docs/process/3B-DEVICE-INITIATED-P2P.md` | 上一轮：A→B 直连 |
| `docs/process/B7-THREE-AGENT-NEGOTIATION.md` | 同机的三 Agent 版 |
