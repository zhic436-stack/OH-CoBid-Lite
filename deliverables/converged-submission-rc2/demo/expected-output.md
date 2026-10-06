# Expected Output（无网络、零 provider）

`run_demo.py --mode A` 应依次打印 9 步，每步带 `== SIMULATION ==` 或
`== ARCHITECTURE VISUALIZATION ==` 前缀，最后打印 4 条 BOUNDARY。

`--mode B` 应打印 4 张真实证据卡（均带 `== REAL PROVIDER EVIDENCE ==`），
其中 Worker 卡必须含 `T1 ONLY`（历史回放证据；**另见 r191 全链证据：全部必需任务 DONE → PROJECT SUCCESS → 闭包 R1–R11 24/24**），ReviewGate 卡必须含 `NOT OBSERVED`（历史回放证据；**另见 r191 全链证据：全部必需任务 DONE → PROJECT SUCCESS → 闭包 R1–R11 24/24**）。

`--mode C` 应打印 9 行静态屏幕序列。

**任何模式都不产生 provider 调用。**
