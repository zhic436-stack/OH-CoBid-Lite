# 目标系统适配证据

> 本文回答一个问题：**这个项目到底在什么系统上跑过、什么系统上没跑过。**
> 结论先给：已在 **HarmonyOS 模拟器（API 26）** 上完成真编、真装、真运行；**没有在 OpenHarmony 6.0.0.1 Release 真机上验证过**。
> 我们不对后者做任何暗示。

## 一、实际运行的系统（实测记录，2026-10-21）

| 项 | 值 | 来源 |
|---|---|---|
| 系统名称 | **HarmonyOS**（模拟器镜像） | `hdc shell param get` 系列 |
| 系统版本 | **emulator 7.0.0.107 (SP8DEVC00E16R1P1)** | 设备参数 |
| API 级别 | **26** | 设备参数 |
| 机型标识 | `emulator` | 设备参数 |
| 目标架构 | **x86_64**（模拟器镜像） | 镜像类型 |
| 应用包名 | `com.ohcobid.lite.terminal` | `AppScope/app.json5` |
| 安装结果 | `install bundle successfully` | `hdc install -r ...` |
| 启动结果 | `start ability successfully` | `hdc shell aa start -a entry -b ...` |
| 运行态 | `state #FOREGROUND #ACTIVE` | `aa dump` |
| 界面截图 | `docs/assets/emulator-ohcobid.jpg`（1920×2880） | 随包 |

原始记录：[`docs/evidence/emulator-run-20261021.txt`](evidence/emulator-run-20261021.txt)

## 二、在这台设备上完成过的操作

| 类别 | 完成情况 |
|---|---|
| 真编 | ✅ HAP 从源码构建（未签名包被设备接受） |
| 真装 | ✅ `install bundle successfully` |
| 真启 | ✅ `aa start` 成功，Ability 处于前台 |
| 核心交互 | ✅ 连接主机只读控制台、看 Transport / Agent 拓扑 / Consensus·Lock、拉服务端访问留证、离线演示、发起一次协商（需主机 `--allow-run`） |
| 异常处理 | ⚠️ 部分：`uinput` 注入点击无界面变化（记录在案）；断网与主机不可达时的降级路径有实现，未在真机逐项留证 |
| 日志留存 | ✅ 安装/启动/运行态输出与截图已入库 |

## 三、与比赛要求的目标系统对照

比赛命题要求的目标是 **OpenHarmony 6.0.0.1 Release**。逐项对照：

| 项 | 要求 | 我们的状态 |
|---|---|---|
| 系统 | OpenHarmony 6.0.0.1 Release | ❌ **未验证** —— 环境里没有该版本的可运行设备/镜像 |
| API 兼容 | 目标版本 API 可用 | ❌ **未验证** —— 只在 API 26 上运行过 |
| 依赖 | 目标版本依赖齐全 | ⚠️ 部分：应用只依赖 `@ohos.net.http`（API 12 起可用），理论上向后兼容，**但未实测** |
| 架构 | arm64（真机） | ❌ **未验证** —— 模拟器是 x86_64 |

**结论**：本项目**不能主张「已在 OpenHarmony 6.0.0.1 上完成适配」**。
能主张的是：**同一份 ArkTS 源码在 HarmonyOS API 26 上真编、真装、真运行通过**。

## 四、三份测试报告（按要求分开）

### 4.1 主机侧算法测试

```
python -m pytest tests/ -q            -> 363 passed
python ohos-app/verify-structure.py   -> 87 项 / 0 失败（含鸿蒙工程结构）
python ohos-app/contract-test.py      -> 15 项 / 0 失败（App 与主机接口契约）
node ohos-app/logic-test.mjs          -> 10 项 / 0 失败（App 逻辑层）
```

覆盖：协议层判定、异议状态机、校验器、实验编排、传输层。
**不覆盖**：真实设备交互（需设备在线）。

### 4.2 鸿蒙端应用测试

| 检查 | 命令 | 结果 |
|---|---|---|
| 工程完整性 | `python ohos-app/verify-structure.py` | 87 项，0 失败 |
| 接口契约 | `python ohos-app/contract-test.py` | 15 项，0 失败 |
| 逻辑层真执行 | `node ohos-app/logic-test.mjs` | 10 项，0 失败 |
| 装机启动 | `hdc install` + `aa start` | 成功（见第一节） |

### 4.3 跨节点通信测试

| 项 | 结果 | 证据 |
|---|---|---|
| 桥接通道 | 4 条 / 808 字节 / 零丢包 | `results/l4-dsoftbus-formal-20261006.json` |
| L3 双端 | 信任 + 发现 + 双向 17 字节 | `adapters/ohos/evidence/qemu-runs/` 中保留批次 |
| 故障注入 | 三类故障 18 条异议全部检出 | `results/fault_injection_v1/verdict.json` |

**边界**：以上是 **QEMU + openEuler Embedded 兼容栈**上的验证，**不是真机**。

## 五、未验证清单（不美化）

1. OpenHarmony 6.0.0.1 Release 上未部署、未运行
2. arm64 真机未验证（模拟器为 x86_64）
3. 目标版本 API 差异未逐项核对
4. 双机软总线联调未完成（缺第二台互信设备）
5. 断网 / 额度耗尽等异常在设备上的表现未逐项留证

## 六、第三方如何复现本文结论

```bash
# 1) 需要：HarmonyOS 模拟器（API 26）已启动，hdc 可连
hdc list targets                       # 应看到 127.0.0.1:5555

# 2) 装未签名 HAP
hdc install -r ohos-app/entry/build/default/outputs/default/entry-default-unsigned.hap

# 3) 启动并确认前台
hdc shell aa start -a entry -b com.ohcobid.lite.terminal
hdc shell aa dump -a | grep -A2 ohcobid    # 应看到 state #FOREGROUND

# 4) 三项静态/契约检查（无需设备）
python ohos-app/verify-structure.py
python ohos-app/contract-test.py
node ohos-app/logic-test.mjs
```

**复现出来的是「HarmonyOS API 26 上跑通」，不是「OpenHarmony 6.0.0.1 上跑通」** ——两者不能混为一谈。
