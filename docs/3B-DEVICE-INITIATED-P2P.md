# 设备发起的 A→B 连接：真实双设备 P2P（2026-10-25 18:05）

> 上一轮打通的是「主机中继」：主机连两台，转发。**主机是编排者。**
> 这一轮打通的是「**设备自己连设备**」：A 主动 connect B，拿回 B 算的结果。**主机只是路由器。**

## 一、链路

```
设备 5555 (A)                                     设备 5557 (B)
   │                                                  │
   │  socket.constructTCPSocketInstance()             │
   │  connect("10.0.2.2", 29532)                      │
   └──────────────► hdc fport tcp:29532              │
                    ──► 设备 5557 的 127.0.0.1:9527 ◄─┘
                    （BridgeServer 监听的端口）
```

**`10.0.2.2` 是 QEMU 给 guests 的宿主别名，映射到主机 `127.0.0.1`**
—— 而 `hdc fport` 正好绑在 `127.0.0.1`，两边对上了。

## 二、协议

| 帧 | 方向 | 内容 |
|---|---|---|
| `ping_peer` | 主机 → A | `{claim:"10.0.2.2", session_port:29532, task, seed, agent}` |
| `deliver` | A → B | A 自己构造并发送（设备发起！）|
| `delivered_ok` | B → A | B 用自己的本地 Agent 算的 bid |
| `ping_peer_ok` | A → 主机 | `{ok:true, from:"agent_B", claim:"0.858105"}` |

## 三、实测

```
=== 让设备 5555 主动连设备 5557 (via 10.0.2.2:29532) ===
  收到: {"kind": "ping_peer_ok", "ok": true, "from": "agent_B", "claim": "0.858105", "task": "route-decision"}
```

### 两台设备的 hilog（可 grep）

```
[5555] A0c0b1/bridge: ping-peer OK dest=10.0.2.2:29532 seed=5 peerBid=0.858105
[5557] A0c0b1/bridge: cross-node deliver from=probe task=route-decision seed=5 agent=agent_B localBid=0.858105 conf=0.814403
```

**5555 记了「我连上了，对端回了 0.858105」；5557 记了「有人投递了任务，我算出来 0.858105」。**

### Python 独立验算

```python
random.Random("5|agent_B|route-decision").uniform(-0.1, 0.1) = -0.09189489498499198
clip(0.95 + (-0.09189...))                                   = 0.858105105015008  → bid 0.858105 ✅
```

**逐位一致。**

## 四、这比上一轮强在哪

| | 上一轮（主机中继）| 这一轮（设备发起）|
|---|---|---|
| 谁发起连接 | 主机 | **设备自己** |
| 主机角色 | 编排 + 转发 | **只做 TCP 端口转发（路由器）** |
| 协议在谁之间 | 主机↔A、主机↔B | **A↔B 直连** |
| 离「真实分布式」的距离 | 中 | **更近** |

## 五、仍然没证明什么（必须说清）

| 项 | 状态 |
|---|---|
| **传输层是 DSoftBus** | ❌ 是 `hdc fport` + TCP |
| **两台设备互相「发现」** | ❌ 发现仍为空 |
| **跨机（两台物理主机）** | ❌ 两台模拟器在同一台主机上 |

**所以这是「真实双设备 + 设备发起的 TCP 直连」，不是「鸿蒙分布式软总线跨设备」。
深度记 L3，不是 L4。**

**但它把「Agent 在两节点各自运行并互发消息」从纸面变成了可复现的实测。**

## 六、一个小坑（记录）

`tcp.connect()` 的参数是 `TCPConnectOptions`，其中 **`address` 是 `NetAddress` 对象而不是字符串**：

```typescript
// ✗ 编译报 "Type 'string' is not assignable to type 'NetAddress'"
await tcp.connect({ address: host, port: port, family: 1 });

// ✓
await tcp.connect({ address: { address: host, port: port, family: 1 }, timeout: 3000 });
```

见 `@ohos.net.socket.d.ts:1762-1770`（`TCPConnectOptions.address: NetAddress`）。

## 七、证据

| 文件 | 内容 |
|---|---|
| `results/device-initiated-p2p.json` | 机器可读（含 Python 验算 + diff_count=0）|
| `docs/evidence/hilog-device-initiated-p2p-20261025.txt` | 两台 hilog |
| `docs/3B-CROSS-NODE-AGENT-REAL.md` | 上一轮：主机中继版 |
| `docs/C14-C15-DUAL-EMULATOR-RESULT.md` | DSoftBus 走不通的证明 |
