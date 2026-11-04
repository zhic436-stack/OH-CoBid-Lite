# 框架层说明：这一层到底是什么

> 本文回应一个问题：赛道一考内核、驱动、框架等底层技术，这个项目算哪一层？
> 先给结论：**本作品落在框架层** —— 把多 Agent 的「结论怎么算成立」抽成一层与业务无关的协议，
> 打包成 HarmonyOS 共享包 `@ohcobid/framework`，别的鸿蒙应用写一行 `file:` 依赖就能接进来。

## 一之零、框架层证据：17 个 kit，跨 7 个框架域

框架包里的 7 个模块直接调用鸿蒙**框架层**的 kit，不是「把通用技术部署到鸿蒙上」：

| 框架域 | kit | 在框架包里做什么 |
| --- | --- | --- |
| **分布式服务** | `@kit.DistributedServiceKit` | 设备发现（`StartDeviceDiscover` 真调用）+ 跨设备传输（`net.socket` 设备发起的 A→B） |
| **网络** | `@kit.NetworkKit` | `net.socket` 双角色 TCP 桥（服务端 + 客户端） |
| **应用框架** | `@ohos.app.ability.*` · `@ohos.abilityAccessCtrl` · `@ohos.router` | `UIAbility` 生命周期、`DISTRIBUTED_DATASYNC` 权限、页面路由 |
| **语言 / UI** | `@kit.ArkTS` · ArkUI · `@ohos.util` | 分帧编解码（`TextEncoder`/`TextDecoder`）、声明式界面 |
| **安全** | `@kit.CryptoArchitectureKit` | SHA-512 驱动 MT19937 的种子派生（黄金向量逐位一致） |
| **DFX** | `@kit.PerformanceAnalysisKit` · `@ohos.hilog` · `hiTraceChain` · `hiTraceMeter` | 业务事件上报、`chainId` 贯穿一次协商、真实耗时打点 |
| **基础服务** | `@kit.BasicServicesKit` · `@ohos.resourceManager` | 随包资源读取 |

**合计 17 个 kit、跨 7 个框架域**，全部是框架层能力。

> `abilityConnectionManager`（会话创建）的实现在框架包里（`SessionHub`），但它需要 hichain 互信对端，
> 本轮环境跑不起来 —— **不列入主张**。逐项深度（声明 / 编译 / 运行）见
[`OHOS-SCOREBOARD.md`](evidence/OHOS-SCOREBOARD.md)：**9 个子系统家族 / 18 个 API，17 处运行级、1 处仅编译、0 处未实现**。

## 一、这一层解决什么问题

多个模型同时给结论时，真正难的不是「让它们说话」，是**怎么判定一句话可以放行**。我们把这套判定抽出来，做成三层：

| 层 | 代码位置 | 行数 | 职责 | 是否依赖网络 |
| --- | --- | --- | --- | --- |
| 协议层 | `src/ohcobid/protocol/`（11 个文件） | 2,374 行 | 竞标、分配、交叉检查、异议状态机、锁定判定 | 零依赖 |
| 传输层 | `src/ohcobid/transport/`（8 个文件） | 2,075 行 | 帧编解码、会话、设备名册、接收回执 | 仅 `dsoftbus.py` 用 socket |
| 端侧适配 | `ohos-app/ohcobid-framework/src/main/ets/DSoftBusGateway.ets` | 924 行 | 把同一套报文接到鸿蒙软总线 | ArkTS 侧 |

上层（实验、应用）只依赖协议层的接口，不关心底下是人跑的还是设备跑的。

## 二、为什么说这是「框架」而不是「一个应用」

**判据一：换传输不改协议。**

`src/ohcobid/transport/` 有两个实现：`loopback.py`（同一进程内直接投递）与 `dsoftbus.py`（跨设备）。两者都实现 `base.py`（385 行）里的同一组接口。验收方式是：同一份实验代码，改一行 transport 选择，跑出的协议行为一致。

**判据二：六个子包零网络依赖。**

实测：`protocol/`、`evaluation/`、`tasks/`、`experiments/`、`agents/`、`baselines/` 六个子包，网络相关 import 为 **0 处**。
网络只出现在两个可替换的边界上：模型客户端（`llm/openai_compatible.py`，走 HTTP）与软总线传输（`transport/dsoftbus.py`，走 socket）。
这意味着判定逻辑可以完全离线复跑——这也是我们能给出 900 次实验可复现结论的前提。

**判据三：端侧只读，不侵入。**

鸿蒙端不实现协商逻辑，只通过 HTTP 只读接口消费结果（`ohos-app/entry/src/main/ets/common/contract.ets` 里只声明只读端点）。
换一个前端、换一类任务，协议层一行不改。

## 三、这一层已经打包成可被别的应用引用的 HAR

协议与传输这一层不是只躺在仓库里的示例代码，它被做成了 HarmonyOS 的共享包 `@ohcobid/framework`：

```
ohos-app/ohcobid-framework/
├── oh-package.json5              # 包名 @ohcobid/framework，main 指向 index.ets
├── src/main/module.json5         # type: har
├── src/main/ets/DSoftBusGateway.ets   # 实现（软总线网关）
└── src/main/ets/index.ets        # 出口：五个符号
```

出口只有五项：`encodeFrame`、`FrameReader`、`DeviceRoster`、`SessionHub`、`BridgeServer`。
别的鸿蒙应用在 `oh-package.json5` 里写一行依赖就能用：

```json5
"dependencies": { "@ohcobid/framework": "file:../ohcobid-framework" }
```

**编译验证不依赖 DevEco**：用 OpenHarmony SDK 自带的 `es2abc` 把两个 `.ets` 编成 `.abc`，实测通过：

```
DSoftBusGateway.ets  →  DSoftBusGateway.abc  12,216 字节  exit=0
index.ets            →  index.abc               564 字节  exit=0
```

本仓库的 `entry` 模块已经真的依赖它（`oh-package.json5` 里一行 file: 依赖，演示页直接 `import ... from '@ohcobid/framework'`），
原先复制到 `entry/common/` 的那份副本已删除——这是「框架被别的模块用起来」的实证。

结构检查里新增 9 项专门覆盖这个 HAR（目录、包描述、模块类型、出口符号、登记状态），
`python ohos-app/verify-structure.py` 现在跑 **87 项 / 0 失败**。

## 四、我们没做的部分（不回避）

- **没写内核模块**：没有驱动、没有系统调用、没有内核补丁。
- **没做真机迁移**：鸿蒙侧证据来自 OpenHarmony 7.0.0.105 模拟器（API 26）上的真编、真装、真运行，不是 OpenHarmony 真机。
- **没上架应用市场**：这是赛道三的要求，不是赛道一的。
- **双机软总线联调未完成**：代码与页面已就绪，缺第二台互信设备；当前证据是单机运行 + 桥接通道实测（4 条 / 808 字节 / 零丢包）。

## 五、如果评委问「框架层凭什么算底层创新」

三条可当场验证的答复：

1. **接口稳定性**：新增一种传输只实现 `base.py` 的接口，上层代码不动。仓库里那两个实现就是这条的证明。
2. **可离线验证**：协议层不碰网络，所以 离线单测（889 项，零凭据可跑）能覆盖全部判定逻辑，不依赖设备与环境。
3. **可被复用**：这一层不假设任务类型、不假设模型供应商。`tasks/` 里 6 类任务与 6 个校验器是**配置**，不是硬编码。

## 六、复跑方式

```bash
# 协议层离线全量测试
python -m pytest tests/ -q

# 传输层测试（含桥接通道证据校验）
python -m pytest tests/test_transport.py tests/test_dsoftbus_transport.py -q

# 鸿蒙侧三项检查
python ohos-app/verify-structure.py     # 87 项
python ohos-app/contract-test.py        # 15 项
node ohos-app/logic-test.mjs            # 10 项
```
