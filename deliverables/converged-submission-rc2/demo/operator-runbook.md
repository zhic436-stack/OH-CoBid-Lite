# Operator Runbook（现场操作手册）

## 开场前 5 分钟
1. `python demo/run_demo.py --mode A --fast` 跑一遍确认无报错；
2. 确认投影上能看到屏幕级标识（REAL / SIMULATION / ARCHITECTURE VISUALIZATION）；
3. 打开 `presentation/CoBid-Competition-Presentation-V1.pptx` 备用；
4. **不要**在演示中打开真实 provider 调用（本阶段 provider_calls = 0）。

## 演示中
- 第 5–6 步（`LOCK_DISPUTED` → 执行被拒绝）**必须停顿**并重复核心信息：
  「模型想继续，但程序拒绝了。」
- 任何被问到"这是真的在 OpenHarmony 上跑吗" → 用统一口径回答（见 cheat sheet）。

## 出问题时的切换
| 症状 | 切换 |
|---|---|
| 脚本报错 | `--mode C`（静态序列） |
| 现场需要更强证据感 | `--mode B`（真实 provider 证据卡） |
| 投影分辨率问题 | 直接播放 `visuals/*.svg` 全屏 |

## 绝对禁止
- 把 Mode A/C 说成真实 provider 运行；
- 把 host relay 说成跨设备真实通信；
- 声称 native OpenHarmony 已运行。
