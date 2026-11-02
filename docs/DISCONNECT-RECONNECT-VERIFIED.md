# 断连 / 重连 / 节点退出：真实双设备实测（2026-10-25 18:15）

> 证据表第 4 行「异常与恢复」原本有三格是 未验证。**这一轮补齐了。**

## 一、先发现了一个真 bug：网络故障下的假共识

**场景**：对端进程被 `force-stop`，A 发起协商。

**当时的返回**：
```json
{"kind":"negotiate_ok","ok":true,"from":"agent_A","claim":"0.988736","evidence":"lock","vdr":"0"}
```

**`ok: true` + `decision: lock`** —— **对端根本联系不上，A 却宣布「共识达成」。**

**根因**：
```
probePeerAsync 收不到帧 → 返回空字符串 ''
Number('') === 0        → 看起来像一个合法的 peerBid = 0
→ A 的 0.988736 > 0     → A 赢
→ 对端没有异议（因为它不存在）→ 判 lock
```

**这正是 VDR 原则要防的事**：「没收到反对」有两种原因 ——
①对端真的没意见 ②对端根本联系不上。**这两者业务上完全不同，绝不能混为一谈。**

## 二、修法（三处）

| 处 | 改法 |
| --- | --- |
| `probePeerAsync` 返回点 | 收不到帧返回哨兵 **`-1`**，不返回空串 |
| 探测逻辑 | **重试 3 次**（间隔 800ms），每次失败留日志 |
| 判定逻辑 | `peerBidValue < 0` → **`decision = 'unverifiable'`**，绝不 `lock` |

## 三、实测：断连

```
设备回: {"kind":"negotiate_ok","ok":false,"from":"agent_A","claim":"0.85129",
         "evidence":"unverifiable","task":"route-decision","seed":31,"vdr":"0"}
耗时 9.5s
```

```
A hilog:
  negotiate probe retry attempt=1 err=empty-or-sentinel(-1)
  negotiate probe retry attempt=2 err=empty-or-sentinel(-1)
  negotiate probe retry attempt=3 err=empty-or-sentinel(-1)
  negotiate probe GAVE UP after 3 attempts, lastErr=empty-or-sentinel(-1)
  negotiate result winner=agent_A myBid=0.85129 peerBid=-1 severity=0 weight=0 decision=unverifiable
```

**`ok:false` + `unverifiable`，3 次重试全记录。9.5s ≈ 3 × (2.5s 超时 + 0.8s 间隔)。**

## 四、实测：重连

把 B 重新装、启动、启接收端，**A 不重启**，再协商一次：

```
设备回: {"kind":"negotiate_ok","ok":true,"from":"agent_B","claim":"1",
         "evidence":"lock_disputed","task":"route-decision","seed":31,"vdr":"0.6512899999999999"}
耗时 2.9s
```

```
A hilog:
  negotiate probe OK attempt=1 peer=agent_B peerBid=1
  negotiate result winner=agent_B myBid=0.85129 peerBid=1
                   severity=0.6512899999999999 decision=lock_disputed
B hilog:
  cross-node deliver from=probe task=route-decision seed=31 agent=agent_B localBid=1 conf=1
```

**Python 独立验算**：
```
bidA=0.85129  bidB=1.0  winner=agent_B  severity=0.65129  decision=lock_disputed
```
**完全一致。**

## 五、最有说服力的一点

**同一个 A 进程（pid 32324）**：

| 时间 | 判定 |
| --- | --- |
| 18:14:47 | `peerBid=-1` → **`unverifiable`** |
| 18:15:24 | `peerBid=1` → **`lock_disputed`**（winner 从 A 变成 B） |

**这是「恢复」，不是「另一个进程碰巧成功」。**

而且 **winner 从 agent_A 变成 agent_B** —— 因为恢复后 B 的 bid（1.0）确实高于 A（0.85129）。
**`allocate` 在真实网络链路上正确工作。**

## 六、证据表第 4 行现在的状态

| 项 | 之前 | 现在 |
| --- | --- | --- |
| 超时 | 是 | 是 |
| **断连** | 未验证 | **实测：`unverifiable`** |
| **重连** | 未实现 | **已实现并实测** |
| **节点退出** | 未验证 | **实测：桥随进程消失** |

## 七、证据

| 文件 | 内容 |
| --- | --- |
| `results/disconnect-reconnect.json` | 两个场景的机器可读结果 + bug 记录 |
| `docs/evidence/hilog-disconnect-reconnect-20261025.txt` | 两台 hilog |
| `docs/CROSS-DEVICE-VDR-LOOP.md` | 上一轮：正常路径的闭环 |
