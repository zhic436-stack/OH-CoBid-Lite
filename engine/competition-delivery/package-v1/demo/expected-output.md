# Expected Output（无网络、零 provider）

`run_demo.py --mode A` 应依次打印 9 步，每步带 `== SIMULATION ==` 或
`== ARCHITECTURE VISUALIZATION ==` 前缀，最后打印 4 条 BOUNDARY。

`--mode B` 应打印 4 张真实证据卡（均带 `== REAL PROVIDER EVIDENCE ==`），
其中 Worker 卡必须含 `T1 ONLY`，ReviewGate 卡必须含 `NOT OBSERVED`。

`--mode C` 应打印 9 行静态屏幕序列。

**任何模式都不产生 provider 调用。**
