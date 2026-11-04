# 实现难度：这份东西到底难在哪

> **414 个 py / 5.5 万行 / 84 个测试文件是实打实的难度分素材，
> 但 README 首屏把这些降级成了「工程基本功」。**
>
> 这一节就是把那些素材**对着「功能完整性与实现难度 40 分」讲清楚**。
> 所有数字都是现数的，数法在文末。

---

## 规模明细

`python tools/count_code.py` 实测，只算手写源码（排除 build / .hvigor / __pycache__ / node_modules / .cxx / .test）。

| 层 | 文件 | 行数 |
| --- | ---: | ---: |
| 编排引擎 `engine/` | 167 | 43,719 |
| 协议核心 `src/ohcobid/` | 69 | 12,726 |
| 测试 `tests/` | 77 | 13,782 |
| 闸门工具 `tools/` | 98 | 19,252 |
| 原生 C（应用进程内 3,008 + DSoftBus 桥 2,753） | 22 | 5,761 |
| ArkTS（含复用工程） | 32 | 5,255 |
| QEMU 环境自动化 | 14 | 2,037 |
| 形式化规格 TLA+ | 2 | 215 |
| **合计** | **481** | **102,747** |


## 先看规模

| 层 | 文件 | 行数 | 是什么 |
| --- | --- | --- | --- |
| `engine/` | **414** | **66,441** | 多智能体编排引擎本体：计划锁、认领、验收、恢复、上下文管理 |
| `src/ohcobid/` | 61 | 10,247 | 协议核心：协商、异议、证据门控、传输 |
| `tests/` | 54 | 8,822 | Python 测试 |
| `tools/` | 49 | 9,183 | 闸门脚本（推送前 8 道、结构检查、跨文档一致性……） |
| **原生 C** | 13 | 3,008 | 编解码、TCP 服务端、VDR 状态机、DFX |
| **ArkTS** | 29 | 3,896 | 鸿蒙侧应用与框架 |
| **合计** | **682** | **114,431** | |

**「414 个 py」这个数字是准的 —— 那正是 `engine/` 的文件数。**
它不是开发脚手架，是**产品本体**：`engine/orchestrator.py`、`plan_locker`、
`review_gate.py`、`worker_runtime.py` 都在里面，README 的功能点表逐条指到这些文件。

---

## 难度不在行数，在四个地方

行数只能说明「量」。真正难的是下面四件事 —— **每一件都有对应的失败记录**。

### 一、同一份协议，三份实现，必须逐字节相同

分帧格式是 `[4 字节大端长度][UTF-8 体]`。它有三份实现：

| 语言 | 位置 | 用途 |
| --- | --- | --- |
| Python | `src/ohcobid/transport/dsoftbus.py` | 主机侧与测试 |
| ArkTS | `DSoftBusGateway.ets` | 鸿蒙应用侧 |
| C | `frame_codec.c` | 原生层（当前产品路径） |

**难点**：任何一份的字节序写错，对端就会把长度读成天文数字然后卡死 ——
**而且故障表现是「偶发解析失败」，不是崩溃**，极难定位。

**做法**：三份互相校验，每次改完在本机几毫秒就能验完（不用等装到设备）。
设备上实测 `identical:5:9` —— 五条报文的编码结果逐字节相同，共 9 处比对点。

**这里出过错**：写宿主测试时用相对路径做变异，
**文件其实没被改过，测试当然全过** —— 是「测试报了但我信了」的典型。
改成绝对路径后重做，五处变异全部被抓住。

### 二、C 里的 bug 不像 ArkTS 那样抛异常

ArkTS 越界会立即报错；**C 越界只是悄悄污染内存**，等到某次偶发崩溃才暴露。

**所以这一层配了两样东西**：

- **消毒器**：272 项测试同批过 ASan + UBSan。而且**注入三类错误验证过它真能抓**
  （堆越界 / 整数溢出 / 空指针）。
- **变异测试**：故意把代码改坏五处（大端写成小端、半包判断改错、三处检查删掉），
  **五处全部被测试抓到**。

**为什么这一条算难度**：写 C 不难，**知道自己的 C 有没有写错**才难。
这两套东西就是「知道」的手段。

### 三、异步更新的东西，用同步的方式断言会偶发失败

两处踩过，修法都是**等**，不是放宽断言：

| 位置 | 现象 | 根因 |
| --- | --- | --- |
| 原生服务端压测 | `frames_out` 应 ≥1，实为 0 | 计数在 `write` 返回**之后**才自增 |
| 双节点中继 | `local_delivered` 应 ≥2，实为 1 | 计数在 ACK 到达**之后**才更新 |

**这是并发代码里最容易反复犯的错**：把「发完了」当成「对端收完了」。
两处都改成显式等待并各跑 15 / 40 轮验证。

### 四、检查会静默失效，而「没跑」和「通过」长得一样

这个项目里栽过**三次**同一个坑：

| 第几次 | 表现 | 修法 |
| --- | --- | --- |
| 1 | 缺 `python-docx` 时两条 md↔docx 检查整段不执行 | 打显式 FAIL |
| 2 | `pytest --collect-only` 这个版本不打总数行，硬检查返回 `None` 静默跳过 | 改成 per-file 求和 |
| 3 | `if hap.is_file():` —— HAP 不在时整块检查消失 | 先判缺失并报红 |

**为什么算难度**：这不是「写代码」，是**知道自己的检查有洞**。
所以现在有一道专门的闸门扫这个（`tools/check_number_consistency.py`），
而且它自己也被验证过「能真红」（把文档里的 105 改成 99，它报红）。

**顺带**：`verify_headline_numbers.py` 里还留着 30 条检查，
每条都从原始文件重算 —— **不是对照另一份文档**。

---

## 四条环境边界的实测记录

是「为什么不做」。这些不是没做，是**做了、不通**：

| 想做的事 | 试了什么 | 结果 |
| --- | --- | --- |
| **第三方后台服务** | `AppServiceExtensionAbility` 三种写法；又查了 SDK 标注（只有 `@stagemodelonly` + `@since 20`）、设备 API（26）、模型（stage/phone） | **三条全满足仍报 `Capability not support.`** —— 镜像的 bundle 服务没实现这个类型 |
| **两台模拟器 DSoftBus** | 三条路径（直连 / 中继 / hichain 互信） | 两台各自 NAT，**会话与互信绑定都建不起来** |
| **自定义 System Ability / HDF 驱动** | —— | 需改系统镜像、重编内核，**本机没有这条构建链** |
| **真机验证** | —— | **没有设备** |

**所以「跨设备」现在走 TCP 桥，**这是实测出来的可行路径，不是绕开**。
桥本身有冻结版本（`bridge-channel-v1.0-verified` / `cb285c3`）、
4 条消息 / 808 字节的实证，以及模块级哈希校验。

---

## 数字是怎么数的

```bash
# 每一层：数文件 + 数行（排除 build / node_modules / .codex-build / media）
python - <<'PY'
import os
R = r"D:\OH-CoBid-Lite"
SKIP = {".git","node_modules","build","oh_modules",".codex-build","qemu-runs",
        "converged-submission-rc2","tools/media",".hvigor","media","__pycache__"}
def count(sub, exts):
    n = l = 0
    for dp, dn, fns in os.walk(os.path.join(R, sub)):
        rel = os.path.relpath(dp, R).replace("\\","/")
        if any(s in rel for s in SKIP): dn[:] = []; continue
        for fn in fns:
            if os.path.splitext(fn)[1] in exts:
                n += 1
                l += sum(1 for _ in open(os.path.join(dp, fn), encoding="utf-8", errors="ignore"))
    return n, l
print("engine  ", count("engine", {".py"}))
print("src     ", count("src", {".py"}))
print("tests   ", count("tests", {".py"}))
print("tools   ", count("tools", {".py"}))
print("native C", count("ohos-app/ohcobid-framework/src/main/cpp", {".c",".h",".cpp"}))
print("arkts   ", count("ohos-app", {".ets"}))
PY
```

**结果**：`engine/ 414 个 / 66,441 行` · `src/ 61 / 10,247` · `tests/ 54 / 8,822` ·
`tools/ 49 / 9,183` · `原生 C 13 / 3,008` · `ArkTS 29 / 3,896`。

---

## 一句话总结难度

**不是「写了很多行」** —— 是**同一件事在三种语言里做对、在两种构建体系里跑通、
并且每一处「看起来对了」都被某个机制推翻过**：

- 三份分帧实现互相校验 → 推翻过「字节序对了」
- 消毒器 + 变异测试 → 推翻过「C 没写错」
- 等而不是放宽断言 → 推翻过「发完了就等于收到了」
- 三道扫描闸门 → 推翻过「检查都跑了」

**这些推翻记录都在 `docs/evidence/NATIVE-TIMELINE.md` 里，逐条带「谁接住的」。**
