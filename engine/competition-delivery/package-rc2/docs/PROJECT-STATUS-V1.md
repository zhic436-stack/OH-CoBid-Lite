# Project Status V1 —"你们到底做到哪了？"

> 这份文档的唯一用途：**一次性回答进度问题，口径与冻结 registry 完全一致。**

## ✅ BUILT（已构建，平台无关）
- VDC 自主协商：候选、盲批判、证据门控、有界修复、确定性锁状态
  （`LOCK_RESOLVED` / `LOCK_DISPUTED`）
- Planner：任务分解 + 确定性校验 + Plan Lock
- Workboard：确定性状态机、依赖、租约、阻塞传播
- Resource Lock：显式资源获取；零资源需求为一致空操作
- Worker Runtime：权威任务认领（claim）+ 执行
- Review Gate：**唯一 DONE 权威**
- 崩溃恢复：安全边界续跑 + 副作用不明确 fail-closed + 不可变 checkpoint
- 能力约束：`role-scoped-execution-capabilities@1`（能力分类 ≠ 运行时可用性）

## 🟢 REAL-PROVIDER OBSERVED（真实模型上观察到）
- VDC 控制门完成（`LOCK_RESOLVED`，`execution_allowed = true`）
- Planner 真实生成任务 + dispatch admission 成功（3 个任务）
- **首层任务 T1 的真实 Worker 执行**（6 步）
> 累计真实模型调用 **36 次**，全部有台账记录。

## 🧪 TESTED（有自动化测试覆盖）
- 上述控制链的状态机、租约、依赖、恢复、审查裁决
- 证据流水线的机械 validator（契约测试：正例 + 4 个负例，含 fail-closed 行为）

## 🧩 COMPATIBILITY ASSETS（OpenHarmony 方向，资产已存在）
- AARCH64 **openEuler SDK sysroot**（交叉编译用；**非** bootable rootfs）
- AARCH64 DSoftBus 库（`libsoftbus_client/server/adapter/utils.z.so`）
- shim：`fixbind.so`（AARCH64）
- bridge / probe 相关工程脚本与源码（`adapters/ohos/`）
- 宿主 QEMU 可执行文件（绝对路径已知，不在 PATH）
- 静态 `DT_NEEDED` 字符串级近似：未发现缺失 soname（**静态近似，非运行时验证**）

## ❌ NOT YET PROVEN（明确未证明——不得在任何材料中越过）
- **native OpenHarmony 端到端执行**
- **native OpenHarmony L4 双端通信闭环**（历史 `CHAIN_CLOSED = 0`）
- **正式 L4 G3 已于 2026-10-06 执行并 verified**（mock 决策；`criteria_passed=true`）
- **Review Gate 的真实 provider 路径**（Reviewer 调用 = 0）
- **完整自主执行链**（历史回放：T2/T3 未执行；**现已跑通** **r191 全链**：T1–T4 全 DONE → canonical PROJECT SUCCESS → 冻结闭包 R1–R11 **24/24**（ReviewGate 真实裁决 reviewer=[1,1,1,1]））
- **exactly-once 语义**（代码内 `EXACTLY_ONCE_CLAIM = False`）
- **token 效率改善数字**（无可靠 A/B；仅作为设计目标）
- **MatePad 作为 native OpenHarmony 执行节点**（其定位是演示/交互终端）
- **可启动 guest 环境**（已检查的项目资产范围内未发现 kernel；sysroot 为 SDK-only）

## 🔭 FUTURE
1. 补齐可启动 guest 环境（kernel + rootfs/init）并验证 harness 启动契约；
2. 执行**保留的唯一一次**正式 L4 evidence run（`max_formal_runs = 1`，compatibility-stack 域，成败皆留）；
3. 打通 T2/T3 与 Review Gate 的真实模型路径；
4. 独立评估 native OpenHarmony 设备落地（证据不与 compatibility-stack 混用）。

---

## 一句话回答

> **协作内核（协商 / 规划 / 执行控制 / 审查 / 恢复）已构建并有测试，
> 在真实模型上观察到协商→规划→首层执行三段；OpenHarmony 侧完成了适配层工程资产，
> 但 native 端到端执行与 L4 闭环尚未被证明——我们保留了一次正式验证的额度，并拒绝用替代品冒充它。**
