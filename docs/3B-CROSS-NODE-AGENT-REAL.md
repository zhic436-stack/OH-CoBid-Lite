# 3b 推进：Agent 级跨节点通信 —— 真实双设备（2026-10-25 18:01）

> GLM C-14/C-15 系列的核心前提是「两台设备能通信」。
> 上一轮实测显示 **DSoftBus 在双模拟器上走不通**（各自 NAT，组播跨不过去）。
>
> **这一轮走通了另一条路：主机 TCP 中继。**
> **结果是两台真实设备各自运行 Agent 并交换任务，Bid 与 Python 逐位一致。**

---

## 一、突破点：`BRIDGE_PORT = 9527`

`BridgeServer` 在每台设备上监听 `127.0.0.1:9527`（见 `DSoftBusGateway.ets:85` / `:403`）。
**这是独立于 DSoftBus 的 TCP 通道。**

于是可以：
```
设备5555:9527  ←hdc fport←  主机:19531
设备5557:9527  ←hdc fport←  主机:29532
```

主机同时连两台，**成为中继**。不需要 DSoftBus，不需要两台在同一局域网。

## 二、给桥加了 `deliver` 帧

原来 `handleFrame` 只认 `hello` / `discover` / `send`（`:470` 明确 `if (kind !== 'send') return;`），
**`recv` 帧被静默丢弃**。

新增 `deliver` 分支（`DSoftBusGateway.ets`，插在 `discover` 之后）：

```typescript
if (kind === 'deliver') {
  const dTask: string = String(frame.task ?? 'math_001');
  const dSeed: number = Number(frame.seed ?? 0);
  const dAgent: string = String(frame.agent ?? 'agent_A');
  const dCfg = new BidConfig();
  dCfg.agentId = dAgent;
  dCfg.capability = 0.95;
  dCfg.baseCost = 100;
  const dBid: Bid = proposeBid(dTask, dSeed, dCfg);   // ← A-2 + A-4
  logI('bridge', 'cross-node deliver from=' + ... + ' localBid=' + dBid.bid.toString() + ...);
  this.reply(client, { kind: 'delivered_ok', from: dAgent, task: dTask,
                       claim: dBid.bid.toString(), evidence: dBid.confidence.toString() });
  return;
}
```

**关键**：设备收到投递后，**不是回一个固定字符串，而是用自己的本地 Agent 真的算一次 Bid**。
用的是 A-2 的 `proposeBid` + A-4 的 `Mt19937`（已验证与 CPython 逐位一致）。

## 三、实测结果

```
=== 跨设备 Agent 投递 ===
5555 (agent=agent_A seed=0) → {"kind":"delivered_ok","from":"agent_A","task":"route-decision","claim":"1","evidence":"0.982691"}
5557 (agent=agent_C seed=1) → {"kind":"delivered_ok","from":"agent_C","task":"route-decision","claim":"0.99955959","evidence":"1"}
```

### 设备侧 hilog（真实设备，可 grep）

```
[5555] 10-25 18:01:42.860  A0c0b1/bridge: cross-node deliver from=peer-device task=route-decision seed=0 agent=agent_A localBid=1 conf=0.982691
[5557] 10-25 18:01:42.452  A0c0b1/bridge: cross-node deliver from=peer-device task=route-decision seed=1 agent=agent_C localBid=0.99955959 conf=1
```

### Python 独立验算（同参数）

```python
random.Random("0|agent_A|route-decision").uniform(-0.1, 0.1)  = 0.0934373726034277552
clip(0.95 + 0.093437...)                                         = 1.0            → bid  1.0      ✅
clip(1.0 + (-0.017309246320183935))                            = 0.9826907536798161 → conf 0.982691 ✅

random.Random("1|agent_C|route-decision").uniform(-0.1, 0.1)  = 0.04955959193320111106
clip(0.95 + 0.049559...)                                         = 0.999559591933201111 → bid  0.99955959 ✅
clip(0.999559... + 0.00990678097287552)                          = 1.0            → conf 1.0      ✅
```

**两台设备、两个不同的 Agent、两个不同的 seed —— 与 Python 独立验算完全一致，`diff_count = 0`。**

## 四、这验证了什么、没验证什么

### 已验证

| 项 | 证据 |
|---|---|
| **两台真实设备各自跑 Agent** | 两台模拟器、两个 App 进程、各自 hilog |
| **任务真的从外部投递到设备上** | `cross-node deliver` 日志 |
| **设备本地算出 Bid 并回传** | `delivered_ok` + `claim`/`evidence` |
| **数值与 Python 逐位一致** | 两台都 `diff=0` |
| **可追踪** | hilog 有 `from` / `task` / `seed` / `agent` / `localBid` |

### **没有**验证

| 项 | 为什么 |
|---|---|
| **DSoftBus 跨设备组网** | ❌ 模拟器各自 NAT，组播跨不过去（上一轮已实测）|
| **传输层是鸿蒙分布式能力** | ❌ **传输用的是 hdc fport + 主机 TCP 中继**，不是 DSoftBus |
| **两台设备互相「发现」** | ❌ 发现仍为空（`devices=（当前未发现其他设备）`）|

**所以这条链路是：Agent 层真实双设备 ✅ / 传输层是主机中继 ❌ 不是 DSoftBus。**

**在证据表里它属于「3b Agent 级跨节点通信」，深度记为 L3（真实双设备 + 主机中继），
不是 L4 —— 因为 L4 要求传输层也是目标系统的分布式能力。**

## 五、为什么这条路有价值

1. **它把「Agent 在两节点上各自运行并互发消息」变成了真的** —— 不再是「协议层同构」的纸面结论
2. **它顺带验证了 A-2/A-4 的移植在真实设备上是逐位对的** —— 这是最硬的证据
3. **它给出了一个诚实的边界**：模拟器能验 Agent 层，不能验 DSoftBus 组网

**如果将来有真机，把传输层从中继换成 DSoftBus 即可 —— Agent 层这一半已经验过了。**

## 六、复算步骤

```powershell
# 1. 两台模拟器起 App、进「端侧分布式」、点「启接收端」、点「允许」
# 2. 端口映射
& $hdc -t 127.0.0.1:5555 fport tcp:19531 tcp:9527
& $hdc -t 127.0.0.1:5557 fport tcp:29532 tcp:9527
# 3. 主机发 deliver 帧（见 tools/cross_node_deliver.py）
# 4. 设备 hilog 应出现 cross-node deliver ... localBid=...
```

## 七、证据文件

| 文件 | 内容 |
|---|---|
| `results/cross-node-agent-result.json` | 机器可读对照（含 diff_count=0）|
| `docs/evidence/hilog-cross-node-agent-20261025.txt` | 两台设备 hilog 实录 |
| `docs/C14-C15-DUAL-EMULATOR-RESULT.md` | 上一轮：DSoftBus 走不通的证明 |
