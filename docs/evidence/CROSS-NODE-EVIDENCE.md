# 跨节点通信证据：节点标识 / 消息追踪 / 双向收发

> 多 Agent 跨节点通信的证据：**节点标识、消息追踪 ID、收发日志**。
> 这些日志**一直在仓库里**（`adapters/ohos/evidence/qemu-runs/run-20260916-092052/`），
> 之前只是没有整理成文。本文逐行引用。

## 一、节点标识

| 项 | node1 | node2 |
| --- | --- | --- |
| 角色 | **server**（`isServer=1`） | **client**（`isServer=0`） |
| IP | `192.168.10.2` | `192.168.10.3` |
| SN | `OHCOBID-NODE-1` | `OHCOBID-NODE-2` |
| 发现到的 **networkId** | **`0AA77018940B57EA55B81CCAA50B9970FAC5E9B58FD1240F93F23F1DF9BA984F`** | **`F676676DB57D1B9D1155BBF0CFA1AD15C17509A48510F321C933433E4C7913BD`** |
| 组网后 networkId | — | **`d018c9cb7207f7796cbdf2fd60fe2be3416554f42470e49d4248da3942f06e82`** |
| 对端 deviceName | `openEuler` | `openEuler` |

**两个 networkId 不同 → 确实是两个独立节点**（不是同一个进程自环）。

## 二、消息追踪：sessionId + payload

| 环节 | node1（server） | node2（client） |
| --- | --- | --- |
| 建会话 | `[TRAN]CreateSessionServer ok: ret=0`<br>`SESSION_SERVER result=0` | 同左 |
| 发布服务 | `PUBLISH_OK id=123`<br>`PUBLISH_REQUEST result=0` | 同左 |
| 发现设备 | `DEVICE_FOUND networkId=0AA7…` | `DEVICE_FOUND networkId=F676…` |
| 组网 | — | `JOIN_DONE networkId=d018c9cb… result=0` |
| 开会话 | `TransOnSessionOpened: sessionName=ohcobid_session, isServer=1` | `OpenSession ok: sessionId=1, channelId=0` |
| 会话就绪 | `SESSION_OPENED id=1 result=0` | `SESSION_OPENED id=1 result=0` |

**追踪键就是 `sessionId=1` + `payload=OHCOBID_L3_PROBE`**，两端一致。

## 三、双向收发（这是最硬的一段）

### node1（server）收到的

```
RECEIVED id=1 len=17 payload=OHCOBID_L3_PROBE
[TRAN]SendBytes: sessionId=1
SEND_OK id=1 len=17 result=0
```

### node2（client）收到的

```
[TRAN]SendBytes: sessionId=1
SEND_OK id=1 len=17 result=0
RECEIVED id=1 len=17 payload=OHCOBID_L3_PROBE
```

⇒ **两个节点都有 `SEND_OK` 和 `RECEIVED`** ⇒ **双向 17 字节定向载荷**
⇒ **两端 payload 完全相同**（`OHCOBID_L3_PROBE`）

## 四、与「4 条 / 808 字节」的关系（别混淆）

| 批次 | 内容 | 量级 |
| --- | --- | --- |
| **`run-20260916-092052`（本文）** | L3：信任 + 发现 + **双向 17 字节定向载荷** | 1 个会话、2 条报文 |
| `20261006` 正式 L4 | G3 决策链路的广播 | **4 条 / 808 字节** |

**两个是不同批次的实验，不要混着说。**
本文核验的是「**两个独立节点能发现、组网、建会话、双向收发**」；
L4 那批核验的是「**决策链路能通过 DSoftBus 广播**」。

## 五、这一格的真实状态

| 必须留下的证据 | 状态 |
| --- | --- |
| 节点标识 | **有**（server/client 角色 + SN + 两个不同 networkId） |
| 消息追踪 ID | **有**（`sessionId=1` + `payload=OHCOBID_L3_PROBE`） |
| 收发日志 | **有**（两端各有 `SEND_OK` + `RECEIVED`，长度都是 17） |

⇒ **这一格可以标「已完成（单会话级）」。**

## 六、边界（必须一起说）

1. **只有 1 个会话、2 条报文** —— 不是持续运行的压力测试；
2. **没有节点状态机**、**没有重连**、**没有去重**（见 `DISTRIBUTION-BOUNDARY.md`）；
3. **决策是 mock** —— 这一轮验证的是传输链路，不是分布式协商；
4. **两个节点都是 QEMU**，不是真机；
5. node1 日志末尾有 `[CONN]tcp recv data fail errno[0]` —— 是**会话关闭时**的正常收尾，不是故障。

## 七、原始文件

```
adapters/ohos/evidence/qemu-runs/run-20260916-092052/
  node1-probe-server.log     接收方（isServer=1）
  node2-probe-active.log     发送方（isServer=0）
  node1-hichain-host.log     互信主机侧
  node2-hichain-join.log     互信加入侧
  l3-report.json             L3 判定
  node{1,2}-provision.log    IP/SN 配置
  node1-listeners.log        端口监听快照
  deploy-*.log               产物部署（SHA256 校验，6 份）
```

**共 14 个文件，全部在仓库里。**
