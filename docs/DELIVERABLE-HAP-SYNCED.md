# 交付包验证：`deliverables/` 里的 HAP 真的带本周功能（2026-10-25 18:55）

> **本文记录的是 2026-10-25 那次「交付包与代码不同步」事件。**
> **当前**交付包的大小与 sha256 以 `deliverables/HAP-INSTALL.md` 为准
> （`python tools/verify_headline_numbers.py` 会验它与 README 一致）。

## 一、修的问题：三个大小、三个哈希，全都不一致

| 位置 | 修之前 | 实际 |
| --- | --- | --- |
| `README.md` 说 | **89.3 KB** / `7095d28b…1b56` | 早就不是了 |
| `deliverables/*.hap` | **141.7 KB** / `73da7066…ddda` | 是 10 月 25 日凌晨那版 |
| **当时**的构建 | **217.9 KB** / `932ba868…985f` | 这一周做的都在这里 |

**后果**：评委按 README 的说明去 `hdc install`，
装到的是 **89.3 KB 的旧包** —— **没有 VDR 状态机、没有 MT19937、没有跨设备协商、没有 F5**。

## 二、修法

1. **用当前构建覆盖** `deliverables/OH-CoBid-Lite-terminal-unsigned.hap`
2. 三处文档同步：`README.md` / `deliverables/HAP-INSTALL.md` / `docs/evidence/ADAPTATION-EVIDENCE.md`
3. `HAP-INSTALL.md` 的「构建日期」也从 `2026-10-08` 改成 `2026-10-25`，并列出这一周新增的内容

**新值**：

```
大小    217.9 KB（223,120 字节）
sha256  932ba8685a44c6a11155863f66d9501217c4aa0a65ce24996a535ed13424985f
```

## 三、验证方式：装的是**交付包**，不是构建产物

```powershell
hdc uninstall com.ohcobid.lite.terminal
hdc install deliverables/OH-CoBid-Lite-terminal-unsigned.hap   # ← 就是这个文件
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
```

### 设备上的 hilog（原文）

```
10-25 18:55:09.434  26279 I A0c0b1/demo: stage=bridge ms=95
10-25 18:55:09.435  26279 I A0c0b1/demo: BridgeServer started, waiting for peer frames
10-25 18:55:09.436  26279 I A0c0b1/demo: mt19937 check: random=0.753466810348039
10-25 18:55:09.436  26279 I A0c0b1/demo: mt19937 check: uniform=0.05069336206960781
10-25 18:55:09.437  26279 I A0c0b1/demo: negotiation winner=agent_A bid=1 objections=2 weight=0 decision=lock
```

**这四行分别对应本周四件事**：

| 日志 | 对应 |
| --- | --- |
| `BridgeServer started` + `stage=bridge ms=95` | TCP 桥（跨设备协商的传输层） |
| `mt19937 check: random=0.753466810348039` | **A-4**：ArkTS 的 MT19937 与 Python 逐位一致 |
| `mt19937 check: uniform=0.05069336206960781` | A-2 Bid 用的抖动，同样逐位一致 |
| `negotiation winner=agent_A … decision=lock` | **B-7**：三 Agent 拓扑（Bid → 分配 → 异议 → 判定） |

另外确认：**桥在监听 9527**（`netstat` 有 `127.0.0.1:9527 LISTEN`），进程 pid 26279 存活。

## 四、证据

| 文件 | 内容 |
| --- | --- |
| `docs/evidence/hilog-deliverable-hap-verified-20261025.txt` | 该进程的 21 行 `A0c0b1` 日志 |
| `deliverables/OH-CoBid-Lite-terminal-unsigned.hap` | 217.9 KB 交付包 |

## 五、教训

**「交付物」和「构建产物」是两件事，必须显式同步。**

这一周我每天都在重编、装、删、再装，但**从来没有把构建产物覆盖回 `deliverables/`**。
`deliverables/` 里那份是 10 月 25 日凌晨的，之后所有的修复（编译 14→0 之后的每一行代码）
都不在里面。

**如果这周就这样交出去，评委装到的 App 会是「一周前」的状态。**
