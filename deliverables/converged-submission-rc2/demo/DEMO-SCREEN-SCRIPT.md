# Demo Screen Script（逐屏）

| # | 屏幕显示 | 操作员动作 | 讲述（要点） | 时间 | 失败切换 |
|---|---|---|---|---|---|
| 1 | 任务进入 + 架构图 | 运行 `--mode A` | "一个任务如何进入系统" | 20s | Mode C |
| 2 | 两个 critic 独立判断 | 无（自动） | "共享事实，不共享脑子" | 25s | Mode C |
| 3 | blocking objection 亮起（amber） | 无 | "异议是一等对象" | 20s | Mode C |
| 4 | Evidence Gate: kind=none 被拒 | 无 | "没有证据的主张永不生效" | 25s | Mode C |
| 5 | **LOCK_DISPUTED（red）** | **停顿** | "存在未解决的阻塞异议" | 20s | Mode C |
| 6 | **execution_allowed = false** | **停顿 2 秒** | **"模型想继续，程序拒绝了"** | 25s | Mode B |
| 7 | 补足证据 | 无 | "修复是有界的" | 20s | Mode C |
| 8 | LOCK_RESOLVED（green） | 无 | "所有有效反对已解决" | 20s | Mode B |
| 9 | 执行控制链可视化 | 切 `visuals/execution-pipeline.svg` | "权限属于程序" | 40s | 静态图 |

**总时长 ≈ 3.5 分钟。** 屏幕级标识全程可见（REAL / SIMULATION / ARCHITECTURE VISUALIZATION）。
