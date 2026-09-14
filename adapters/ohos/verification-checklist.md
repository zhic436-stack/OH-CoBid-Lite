# OpenHarmony 上机验证清单

> **用途**：设备条件具备后照此逐项执行。每一步都写明**应该看到什么**，
> 所以它同时是验收标准与排错索引。
>
> **当前状态：尚未执行。** 本清单的存在前提是"设计已完成、只差环境"——
> 不要把它读成"已验证"。

---

## 零、先把"验证通过"定义清楚

含糊的验证标准等于没有标准。本项目把验证分成四级，**能到哪级就报哪级**：

| 级别 | 内容 | 状态 |
|---|---|---|
| **L1 桩验证** | 假网关 + Python 侧全链路 | ✅ **已通过**（8 项测试） |
| **L2 单机验证** | ArkTS 网关能编译、能起、能连本机 Python | ❌ 未做 |
| **L3 双机验证** | 两台设备发现 → 绑定 → 传一条消息 | ❌ 未做 |
| **L4 端到端** | 2–3 台设备跑通一次完整协商（G3 全流程） | ❌ 未做 |

**答辩时请如实报告到哪一级。** 把 L1 说成 L4 是最容易翻车的地方。

---

## 一、环境前提（缺一不可）

| 项 | 要求 | 不满足时会发生什么 |
|---|---|---|
| 设备 | **OpenHarmony 6.0.0.1 Release**（商用 HarmonyOS 不算） | DSoftBus API 不可用 |
| DevEco | 能编译并安装 HAP 到真机 | 无法验证 |
| 权限 | `ohos.permission.DISTRIBUTED_DATASYNC` 已声明 | 发现/绑定被拒 |
| 账号 | 参与协作的设备**登录同一账号** | 设备互相看不见 |
| 网络 | **同一局域网**（DSoftBus 不支持跨子网） | `discoverSuccess` 不触发 |
| 组网 | 已完成设备绑定认证 | 只能发现、不能通信 |
| 签名 | 部分版本要求**系统应用签名** | `reason=1008 DM_NOT_SYSTEM_APP` |

> ⚠️ **发现链路 ≠ 可信设备链路**。`startDiscovering` 成功只说明"看得见"；
> 真正能发消息必须 `bindTarget` 成功。这是本项目在 `DeviceInfo.trusted` 上
> 显式建模的原因，也是上机时最容易误判的一点。

---

## 二、L2 单机验证（不需要第二台设备）

**目的**：确认 ArkTS 代码能编译、网关能起、能跟本机 Python 说上话。
这一步就能排掉绝大部分 API 用法错误。

### 步骤

1. **建 DevEco 工程**，把 `DSoftBusGateway.ets` 放进 `entry/src/main/ets/`
2. **补齐 `【待核对】` 标记处**——它们是文档没说清、必须对着 API 声明文件确认的字段。
   建议直接在 IDE 里让类型检查报错，逐个改到不报错为止
3. **在 `module.json5` 声明权限**：
   ```json
   "requestPermissions": [
     { "name": "ohos.permission.DISTRIBUTED_DATASYNC",
       "reason": "$string:reason_datasync",
       "usedScene": { "abilities": ["EntryAbility"], "when": "always" } }
   ]
   ```
4. **在 `EntryAbility.onWindowStageCreate` 里启动网关**：
   ```ts
   const server = new BridgeServer(this.context);
   server.start();
   ```
5. **编译并安装到设备**，启动应用

### 预期结果

| 检查点 | 期望 |
|---|---|
| 编译 | 无错误（`【待核对】` 处全部落实） |
| 应用启动 | 无崩溃 |
| 端口监听 | `hdc shell netstat -an \| grep 9527` 能看到监听 |
| 本机 Python 连接 | Python 侧 `TcpGatewayClient.connect()` 成功，不抛 `GatewayUnavailable` |
| `discover` 往返 | Python 调 `discover()` 能拿到设备列表（可能为空，但不该超时） |

**L2 通过 = ArkTS 代码至少是"能跑起来"的**，这已经比"只有骨架"强很多。

---

## 三、L3 双机验证

### 步骤

1. 两台设备各装一份应用、登录同一账号、连同一 Wi-Fi
2. 都启动网关
3. 设备 A 的 Python 侧调 `discover()` → 应能看到设备 B
4. 在 A 上触发 `bindTarget(B)` → 两台设备都会弹 PIN 确认框，两边都要点确认
5. 绑定成功后，A 的 Python 侧发一条消息给 B 上的 agent → B 的 Python 侧应收到

### 预期结果

| 检查点 | 期望 |
|---|---|
| 互相发现 | 两边 `discover()` 都能看到对端 |
| 绑定 | `bindTarget` 回调无错误；`DeviceInfo.trusted` 变 `true` |
| 定向发送 | B 收到消息，`payload` 完整（含中文不乱码） |
| 发送回执 | A 收到 `send_ok: ok=true` |
| 未绑定就发 | `send_ok: ok=false`（**必须如实回 false**，这是丢包可见性的来源） |

---

## 四、L4 端到端（一次完整协商）

三台设备（或两台 + 本机 loopback 一个节点）跑 `--real` 模式的一次 G3 全流程。

**关键观测点**（用本项目已有的指标口径）：

```bash
# 在每台设备上跑一个 agent，Python 侧指向各自本机网关
OHCOBID_DSOFTBUS_HOST=127.0.0.1 OHCOBID_DSOFTBUS_PORT=9527 \
PYTHONPATH=src python -m ohcobid.experiments --real --seeds 0 --limit 6 --name oh_e2e
```

| 指标 | 期望 |
|---|---|
| `messages_sent` | > 0（真的跨了设备） |
| `broadcast_drops` | 记录到实际丢包（不再恒为 0） |
| `undetected_error_rate` | 与 loopback 下同量级 |
| `task_success_rate` | 与 loopback 下同量级 |

**这才是"面向 OpenHarmony"的实证。** 到此才算真正跑通命题要求。

---

## 五、失败排查表

| 现象 | 可能原因 | 处理 |
|---|---|---|
| `reason=1008 DM_NOT_SYSTEM_APP` | 非系统应用签名 | 换系统签名或改调试方案 |
| `discoverSuccess` 不触发 | 不在同一局域网 / 未登录同账号 / 发现窗口已过（2 分钟） | 核对网络与账号，重新 `startDiscovering` |
| 看得见但 `bindTarget` 失败 | 用户拒绝 PIN / 认证服务未开 | 重试并确认两端都点确认 |
| 发现到 99 台后不再更新 | 单次发现上限 99 台 | 重开发现 |
| `sendData` 抛错 | 会话未建立 / 对端断开 | 检查 `SessionHub.hasSession`，重开会话 |
| 消息能发但 Python 收不到 | 分帧对不上（字节序/长度含义） | 跑 `tests/test_dsoftbus_framing.py` 定位 |
| 中文乱码 | 长度按字符数而非字节数算 | 同上 |
| 小消息正常、大消息偶挂 | 半包处理缺失 | 同上（`test_one_byte_at_a_time_never_loses_a_frame`） |

---

## 六、当前可离线验证的部分

上机之前，这些**已经**被验证过（跑 `python -m pytest -q` 可复现）：

| 能力 | 覆盖 |
|---|---|
| Python 侧桥接（TCP、路由、ACK、广播语义、降级） | 8 项测试 |
| 分帧规格（大端 / 半包 / 粘包 / 中文 / 超长） | 9 项测试 |
| ArkTS 算法与 Python 实现的**行为一致性** | 同上（逐行转写交叉验证） |
| 断包恢复 | 9 项测试 |

**未验证的**：ArkTS 能否编译、DSoftBus 能否发现/绑定/传输——**即 L2/L3/L4 全部**。
