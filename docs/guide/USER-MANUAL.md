# 使用手册（本项目怎么用）

> 原名：`使用手册.md`（2026-11-01 改名为 ASCII，内容未变）

> 环境：Windows + PowerShell（本手册命令均按 PowerShell 写；bash 等价写法见 §7）。
> 需要 Python **3.10+**。运行时序：先设 `PYTHONPATH`，再执行。
>
> **Windows 上的 `python` 可能不是真的 Python。**
> 如果执行任何命令只得到
> `Python was not found; run without arguments to install from the Microsoft Store`，
> 说明 `python` 命中的是 **Microsoft Store 的占位程序**，不是解释器。本手册所有
> `python …` 都要换成一个**确定能跑**的路径，例如：
> ```powershell
> $PY = "D:\python\python.exe" # 换成你机器上真实解释器的路径
> & $PY -c "import sys; print(sys.version)" # 先验证，能打印版本再用
> ```
> 后续命令里的 `python` 一律换成 `& $PY`。

---

## 0. 一次性准备

```powershell
cd D:\OH-CoBid-Lite
$env:PYTHONPATH = "src"
$env:PYTHONIOENCODING = "utf-8"     # 避免中文输出乱码
```

**真实模型凭据**：`.env`（**不入库**，已在 `.gitignore`）。字段参照 `.env.example`：
`OHCOBID_LLM_API_KEY` / `OHCOBID_LLM_BASE_URL` / `OHCOBID_LLM_MODEL`（DeepSeek 另配 `DEEPSEEK_*`）。

> 只想看系统怎么跑，**不需要凭据**，mock 模式完全离线。

---

## 1. 我想做什么 → 跑什么

| 我想…… | 命令 | 耗时 |
| --- | --- | --- |
| 30 秒看懂系统怎么协商 | `python tools/demo_g3.py` | 秒级 |
| 起端侧协同控制台（浏览器演示） | `python tools/dashboard_server.py` → 浏览器开 http://127.0.0.1:8000 | 秒级 |
| 看真实模型的现场效果 | `python tools/demo_g3.py --real --task resource_001` | ~1 分钟 |
| 确认代码没坏 | `python -m pytest -q` | <1 分钟 |
| 小规模跑一次实验 | `python -m ohcobid.experiments --name smoke --limit 1 --seeds 0 --transport loopback` | 秒级 |
| 跑真实模型实验 | 同上，加 `--real` | 视规模 |
| 严格按冻结口径跑 | 见 §3.3 | 视规模 |
| 检查提交包完整度 | `python tools/check_submission.py` | 秒级 |
| 重新生成图表 | `python tools/make_figures.py` | 秒级 |
| 生成统计报告 | `python tools/statistics_report.py` | 秒级 |
| 验证跨设备通信 | `adapters/ohos/run_bridge_channel.ps1 -SendTest` | 约 3 分钟 |
| 跑 L4 QEMU G3 | `adapters/ohos/run_l4_cross_device.ps1`（准备好双节点后） | mock 约数分钟；真实模型取决于 API |

---

## 2. 场景 A：看懂系统（最常用）

```powershell
python tools\demo_g3.py
```

打印内容：任务 → 三个 Agent 画像 → **G3 协商逐步展开**（Bid → 打分 → 分配 → 互检 → 出答案）→ 同一任务的 Debate 对照 → 成本表。

- `--task math_001` 换任务；`--real` 走真实模型；`--warmup-epochs N` 带校准热身。
- **这不是实验**：单任务数字不得当作实验结论（口径见 §8）。演示剧本见 [`demo_plan.md`](../process/prep/demo_plan.md)。

---

## 3. 场景 B：跑实验

### 3.1 冒烟（mock，秒级）

```powershell
python -m ohcobid.experiments --name smoke --limit 1 --seeds 0 --transport loopback
```

### 3.2 常用开关

| 开关 | 作用 |
| --- | --- |
| `--real` | 用真实模型（默认 mock） |
| `--limit N` | 只跑前 N 个任务（0 = 全部 30 个） |
| `--seeds 0,1,2` | 多 seed |
| `--no-ablation` | 只跑 4 组正式方法，跳过 2 个消融 |
| `--no-debate` | 跳过最耗时的 G2 Debate |
| `--debate-rounds 1` | Debate 轮数（1 = 6 calls/task，统一方案 §19） |
| `--output-dir` / `--trace-dir` | 结果 / 过程日志目录 |
| `--frozen <path>` | 冻结配置闸门：不一致**直接拒绝启动** |
| `--transport loopback\| dsoftbus` | Agent 间传输：同进程环回 / 经设备侧桥 |

### 3.3 按冻结口径跑（推荐用于正式数据）

```powershell
python -m ohcobid.experiments --name phase2A_baseline_v1 --real `
    --frozen src/ohcobid/experiments/configs/frozen_phase2A_v1.json `
    --seeds 0 --output-dir results/phase2A_baseline_v1 `
    --trace-dir logs/phase2A_baseline_v1 --transport loopback
```

> 闸门会校验数据集哈希、任务数、seeds、方法集、模型名。**跑之前先写登记**，
> 例如 [`PHASE2A-REGISTRATION.md`](../results/PHASE2A-REGISTRATION.md)；跑完不改判据。

### 3.4 两个冻结配置（别用错）

| 文件 | 登记的是 | seeds / runs |
| --- | --- | --- |
| `configs/frozen_v1.json` | **900 runs 主实验** | 5 seeds / 900 |
| `configs/frozen_phase2A_v1.json` | **Phase 2-A 复现轮** | 1 seed / 180 |

**不要修改这两份**，它们是已登记的判据。要新口径就**另立一份**（Phase 2-A 就是这么做的）。

---

## 4. 场景 C：出产物与自检

```powershell
python tools/presubmit.py # 一条命令跑完全部检查（含全量测试，约 165 秒）
python -m pytest -q                 # 只跑离线测试
python tools/check_submission.py    # 提交包完整度（必需文件齐不齐、PPT 新旧、L3 证据边界）
python tools/make_figures.py        # 重新生成 deliverables/figures/*.svg
python tools/statistics_report.py   # 生成统计报告

# 首屏每一个头条数字，逐条从原始文件重算（24 条）：
python tools/verify_headline_numbers.py
```

---

## 5. 场景 D0：在鸿蒙模拟器上跑起来（**唯一实际验证过的设备路径**）

前置：本机装了 DevEco Studio。可用 AVD：`MatePad Pro 13` / `Mate X7` / `MateBook Pro` / `Mate 90 Pro`。

```powershell
$EMU  = "D:\DevEco Studio\tools\emulator\Emulator.exe"
$HDC  = "D:\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe"

# 起模拟器（约 10–45 秒后设备上线）
& $EMU -start "MatePad Pro 13"
& $HDC list targets                       # → 127.0.0.1:5555

# 装 App（未签名 HAP 被模拟器接受）并启动
& $HDC install -r deliverables\OH-CoBid-Lite-terminal-unsigned.hap
& $HDC shell aa start -a EntryAbility -b com.ohcobid.lite.terminal

# 看业务日志（域 0xC0B1）
& $HDC shell "hilog -x | grep -i C0B1 | head -20"
#   预期：gateway: startDiscovering issued / appevent: reported OHCOBID_APP_START / ability: bridge auto-start OK

# 跑单元测试（hypium，设备上真跑）
& $HDC install -r ohos-app/entry/build/default/outputs/ohosTest/entry-ohosTest-unsigned.hap
& $HDC shell "aa test -b com.ohcobid.lite.terminal -m entry_test -s unittest OpenHarmonyTestRunner -w 60"
#   预期：Tests run: 16, Failure: 0, Error: 0, Pass: 16 / ResultCode: 0

# 停
& $EMU -stop "MatePad Pro 13"
```

**要改鸿蒙侧代码时**（在 `ohos-app/` 下）：

```powershell
$env:PATH = "D:\DevEco Studio\tools\node;D:\DevEco Studio\tools\ohpm\bin;D:\DevEco Studio\tools\hvigor\bin;" + $env:PATH
$env:DEVECO_SDK_HOME = "D:\DevEco Studio\sdk"
cd ohos-app
cmd /c "node `"D:\DevEco Studio\tools\hvigor\bin\hvigorw.js`" assembleHap --mode module -p product=default --no-daemon > BUILD-CURRENT.log 2>&1"
```

> **必须 `cmd /c "… > log 2>&1"`**：PowerShell 的 `Tee-Object` 拿不到 hvigor 的 stderr，会漏掉真实错误。

**模拟器上的已知限制**：双模拟器各自 NAT（都拿到 `10.0.2.15`），`nStackX` 组播发现不通
⇒ DSoftBus 会话建不起来、hichain 无从绑定。跨设备要用 `hdc fport` + `10.0.2.2` 走 **TCP 桥**，
见 `docs/evidence/dual-device-vdr-d24-20261026.txt`。

---

## 5b. 场景 D：验证跨设备通信（QEMU 双节点）

前置：本机装了 QEMU；镜像在 `D:\oee-img\`；桥二进制已构建（`adapters/ohos/bin/softbus_bridge`）。

```powershell
cd adapters\ohos
.\run_bridge_channel.ps1 -SendTest
```

脚本有**陈旧产物守卫**：源码比二进制新会直接拒绝运行并打印重编命令。改过 `softbus_bridge.c` 后先重编：

```powershell
& "D:\OH-CoBid-Lite\adapters\ohos\build_probe_zig.ps1" `
    -Source "D:\OH-CoBid-Lite\adapters\ohos\softbus_bridge.c" `
    -Output "D:\OH-CoBid-Lite\adapters\ohos\bin\softbus_bridge"
```

判定看证据目录，不看控制台摘要：

```
adapters/ohos/evidence/qemu-runs/<时间戳>-bridge/
  ├── verdict.txt / verdict.json     ← 六项判据
  ├── build_id.txt                   ← 这次跑的到底是哪个产物
  ├── bridge-log-12346.log / -12347.log  ← 两端原始日志（判定以此为准）
  └── host-bridge.json               ← 宿主侧计数与坏帧取证
```

> 运行脚本的控制台摘要**只显示部分行**，看不到某条探针 ≠ 探针没发生。**判定一律看证据目录里的原始日志。**

---

## 6. 产物在哪

| 目录 | 内容 |
| --- | --- |
| `results/<实验名>.json` | 主结果：`experiment_meta`（版本绑定）/ `summary` / `metrics[]` |
| `results/<实验名>_tasks/*.json` | **逐运行记录**：input / expected / result / messages / metrics / build_id |
| `logs/<实验名>.{log,jsonl}` | 过程日志（jsonl 可增量恢复） |
| `results/phase2A_baseline_v1/` | 已封版的 Phase 2-A artifact（见其 README） |
| `adapters/ohos/evidence/` | 通信验收证据 |

### 6.1 L4 QEMU G3（单独口径）

L4 使用每 Agent 端点配置 [`../adapters/ohos/l4_transport.json`](../../adapters/ohos/l4_transport.json)。
可让脚本创建一对全新的 QEMU、完成信任并运行 mock gate：

```powershell
cd adapters\ohos
.\run_l4_cross_device.ps1 -StartQemuPair -ResultName l4-dsoftbus-mock-<stamp> -WarmupEpochs 0
```

已准备双节点时，也可传入两台设备的 AUTH session port 而不启动新节点。脚本不会杀掉
现有 QEMU 或 Python 进程。它会把三名宿主 Python Agent 分配到两台
QEMU DSoftBus 桥，生成新名称的 `results/l4-dsoftbus-*.json`、中继元数据和两端桥日志；
`tools/check_l4_evidence.py` 必须通过。这个结论是“跨设备通信参与 G3 协商”，不是设备侧
运行 Agent，更不是 OpenHarmony 真机结论。

---

## 7. 常见坑

1. **PowerShell 里不能写 bash 的 `PYTHONPATH=src python ...`**。用 `$env:PYTHONPATH="src"` 先设，再执行。
   （bash / Git Bash 等价写法：`PYTHONPATH=src python -m ohcobid.experiments ...`）
2. **中文乱码**：先 `$env:PYTHONIOENCODING="utf-8"`。
3. **`.env` 不要提交**。已在 `.gitignore`；`check_submission.py` 也会检查是否跟踪了凭据文件。
4. **不要改已登记的冻结配置**（`frozen_v1.json` / `frozen_phase2A_v1.json`）。新口径另立文件。
5. **不要动已冻结的通信底座**（tag `bridge-channel-v1.0-verified`）：DSoftBus session、listener 存储期、发送缓冲所有权、回调→tty 转发、宿主帧解析。
6. **`--limit` 会破坏冻结闸门**：闸门校验任务数，`--limit 1` 会被判不一致。要冒烟就别加 `--frozen`。

---

## 8. 口径边界（用的时候别说过头）

1. 运行环境有两条，别混：
   - **算法实验**：openEuler Embedded 22.03-LTS-SP4 + DSoftBus 3.1 兼容栈 + QEMU；
   - **端侧 App**：**OpenHarmony 7.0.0.105（API 26）x86_64 模拟器**。
   两者**都不是 OpenHarmony 真机**（我们没有真机）。
2. **跨设备传输不是 DSoftBus 会话**：模拟器双机因各自 NAT 走 TCP 桥，QEMU 双机走兼容栈。DSoftBus 会话本身在模拟器上没打通。
3. `results/phase2A_baseline_v1` 的 `transport=loopback`，**不是跨设备实验**；跨设备由 tag `bridge-channel-v1.0-verified` 单独主张。
4. Phase 2-A 是**单 seed**，不做统计推断；科学结论由 900 runs 多 seed 主实验承担。

---

相关：[文档导航](README.md) ｜ [演示剧本](../process/prep/demo_plan.md) ｜ [Phase 2-A 报告](../results/PHASE2A-REPORT.md) ｜ [通信底座冻结](../TRANSPORT-BASE-FREEZE-V1.0.md)
