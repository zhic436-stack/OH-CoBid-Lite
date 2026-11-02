# 鸿蒙端在系统里承担什么角色

> 对应评审第 09 条：「如果鸿蒙端只是展示主机产生的结果，评委可能认为它是演示界面。」
> **我们的答案：鸿蒙端是「查询与发起终端」，不是计算节点。** 这个边界我们在架构图里画了，本文给证据。

## 一、一句话定位

**Agent 与协商在主机侧；鸿蒙端负责「看」和「发起一次」，不负责「算」。**

这是**故意**的设计，不是能力不足：把 Agent 放到平板上需要 ArkUI 侧重写整个协议栈，
成本极高而收益只是"看起来更分布"。我们宁可**边界清晰**。

## 二、鸿蒙端做的每一件事，都有服务端日志

**关键证据**：`docs/evidence/harmonyos-access-log-20260916.json`

这是**服务端**记录的访问日志，不是前端截图。里面 4 条来自平板的请求：

| 路径 | 说明 | 来源 IP | User-Agent 关键片段 |
| --- | --- | --- | --- |
| `/` | 打开控制台首页 | `192.168.137.124` | `HarmonyOS; DBY-W09; HMSCore 6.16.2.342` |
| `/api/tasks` | 拉任务列表 | 同上 | 同上 |
| `/api/whoami` | 确认当前终端身份 | 同上 | 同上 |
| （第 4 条见原文件） | — | 同上 | 同上 |

> `DBY-W09` 是华为 MatePad 11 的机型码。**`user_agent` 是服务端记录的原文，不是前端自己写的标签。**
> 这就是评审要求的「服务端证据」——页面上的终端标识不算，服务端收到的请求才算。

补充证据：`docs/evidence/harmonyos-access-log-20260916-refresh2.json`（采集序号 2，11.7 KB，更完整）。

## 三、三项关键操作对应的真实行为

| 鸿蒙端操作 | 实际发生什么 | 证据 |
| --- | --- | --- |
| **连接主机、看状态** | App 用 `@ohos.net.http` 调 `GET /api/overview`，渲染 Transport / Agent 拓扑 / Consensus·Lock | `ohos-app/entry/src/main/ets/pages/Index.ets:65` + 截图 `harmonyos-terminal-02-topology.jpg` |
| **拉服务端访问留证** | 调 `GET /api/access-log`，把**服务端记录**显示出来（不是前端自述） | `Index.ets:93` + 截图 `harmonyos-terminal-01-identity.jpg` |
| **发起一次协商** | 二次确认后调 `GET /api/run-once?confirm=yes`，主机执行**固定命令**（`tools/demo_g3.py`，离线、零模型调用）并回显 `exit_code` | 截图 `harmonyos-terminal-03-replay.jpg` |

**界面上的数字来自真实运行**，不是静态模拟数据——因为它们是 `/api/overview` 的响应体，
而 `/api/overview` 读的是主机侧真实的结果文件。

## 四、展示链路 vs 计算链路（评审要的"明确区分"）

```
计算链路（主机侧 Python，全部已实现）
   任务 → 3 个 Agent → 投标 → 交叉检查 → 校验器 → 锁定 → 指标
                                          ↑
                                    Agent 在这里，不在平板上

展示链路（鸿蒙端 ArkTS，只读）
   平板 App  ──GET /api/overview──→  主机 HTTP 服务  ──读──→  results/*.json
             ──GET /api/access-log─→  （同一服务）  ──读──→  访问日志
             ──GET /api/run-once───→  （触发固定命令）──→  tools/demo_g3.py
```

**两条链路唯一的交叉点是 HTTP 接口**。平板**不参与**任何 Agent 决策、不做任何计算、不修改任何状态
（`/api/run-once` 执行的是**固定命令**，不是平板传参）。

## 五、分布式能力接口各自成不成功

| 能力 | 状态 | 证据 |
| --- | --- | --- |
| 应用安装到设备 | 成功 | `hdc install` → `install bundle successfully` |
| 应用启动与前台 | 成功 | `aa dump` → `state #FOREGROUND #ACTIVE` |
| **设备发现（DSoftBus）** | 在兼容栈上成功 | L3 证据：`hichain` 信任 + CoAP 发现 |
| **连接与数据交换（DSoftBus）** | 在兼容栈上成功 | L4：4 条 / 808 字节 / `broadcast_drops = 0` |
| 平板参与 DSoftBus 联调 | **未做** | 缺第二台互信设备（见 `docs/architecture/CROSS-DEVICE-CLAIMS.md`） |
| 平板上的 App 走 DSoftBus | **未做** | App 只用 HTTP，不走软总线 |

**注意**：设备发现与数据交换的成功是**兼容栈（QEMU + openEuler）**上的，**不是平板**。
平板走的是 HTTP，不是 DSoftBus。

## 六、尚未接通的功能（明确标注）

| 功能 | 状态 |
| --- | --- |
| 平板上运行 Agent | 未做，也不打算做 |
| 平板走 DSoftBus 与另一台设备直接通信 | 未做 |
| 平板修改主机状态（非固定命令） | 未做（`/api/run-once` 只执行固定脚本） |
| 平板端离线缓存历史 | 未做 |

## 七、对外怎么说

| 想说的 | 这样说 |
| --- | --- |
| 能说 | 「鸿蒙端是查询与发起终端：看状态、拉服务端留证、触发一次固定命令。」服务端访问日志见 `docs/evidence/harmonyos-access-log-20260916.json`，三次请求都记在里面 |
| 能说 | 「计算链路全在主机侧；两条链路唯一交叉点是 HTTP 接口」 |
| 不能说 | 「鸿蒙端运行 Agent」 |
| 不能说 | 「平板参与了分布式协商」——它走 HTTP，不走 DSoftBus |
