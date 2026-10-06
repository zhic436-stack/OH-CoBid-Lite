# Evidence Cards（展示层，事实来自冻结 registry）

## CARD-VDC · VDC — REAL PROVIDER

- **state**: `LOCK_RESOLVED`
- **detail**: execution_allowed = true
- **proves**: 真实模型驱动的控制门确实运行并产出确定性锁状态
- **does NOT prove**: 不证明整机验收通过；不证明 OpenHarmony 上的执行
- badge: **REAL PROVIDER** / domain `COBID_DESK_ORCHESTRATION`

## CARD-PLAN · Planner — REAL PROVIDER

- **state**: `DISPATCH_READY`
- **detail**: 3 tasks generated; dispatch admitted
- **proves**: 真实规划产出经确定性校验后才被准入（非模板填充）
- **does NOT prove**: 不证明所有任务都被真实执行
- badge: **REAL PROVIDER** / domain `COBID_DESK_ORCHESTRATION`

## CARD-WORKER · Worker — REAL PROVIDER

- **state**: `T1 ONLY`（历史回放证据；**另见 r191 全链证据：全部必需任务 DONE → PROJECT SUCCESS → 闭包 R1–R11 24/24**）
- **detail**: 6 steps; rejected by runtime contract (empty deliverables)
- **proves**: 真实模型进入了执行阶段，且程序契约确实在拦截模型
- **does NOT prove**: T2/T3 未执行；ReviewGate 未观察到（Reviewer 调用 = 0）
- badge: **REAL PROVIDER** / domain `COBID_DESK_ORCHESTRATION`
