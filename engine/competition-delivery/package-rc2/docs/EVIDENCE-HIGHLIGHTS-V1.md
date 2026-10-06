# Evidence Highlights V1（比赛展示用，非全量清单）

> 只挑最值得展示的证据。每项给出：Claim / Evidence / **它证明了什么** / **它没有证明什么**。

---

## H1 — VDC 真实控制门（CD-001）
- **Claim**：在一次冻结的真实模型 canary 中，观察到真实模型驱动的 VDC 控制门完成
  （`LOCK_RESOLVED`，`execution_allowed = true`）。
- **Evidence**：冻结 canary 的真实调用台账（逐次记录）+ board transition 记录。
- **证明了什么**：协商与证据门控**在真实模型上真的会运行并产出确定性锁状态**。
- **没有证明什么**：不证明整个系统验收通过；不证明 OpenHarmony 上的执行。

## H2 — Planner 真实生成 + dispatch 准入（CD-002）
- **Claim**：同一次 canary 中，真实 Planner 生成任务且 dispatch 准入成功，产出 3 个任务。
- **Evidence**：Planner 输出 + 确定性校验结果（`DISPATCH_READY`）。
- **证明了什么**：**规划不是模板填充**——真实模型产出经过程序校验后才被准入。
- **没有证明什么**：不证明所有任务都被真实执行（见 H3 限制）。

## H3 — 首层 Worker 真实执行（CD-003）
- **Claim**：真实 Worker 执行了**首层任务 T1**（6 步），随后被 `worker_runtime` 程序契约打回
  （交付物为空）。
- **Evidence**：worker 执行日志 + 程序契约拒绝记录 + 资源锁记录。
- **证明了什么**：**真实模型确实进入了执行阶段；且程序契约真的在拦截模型**。
- **没有证明什么**（**必须同时说明，不得省略**）：
  - （历史回放）**仅 T1 执行**；**T2/T3 未执行**；**现已跑通** **r191 全链**：T1–T4 全 DONE → canonical PROJECT SUCCESS → 冻结闭包 R1–R11 **24/24**（ReviewGate 真实裁决 reviewer=[1,1,1,1]）；
  - **Review Gate 未观察到**（Reviewer 调用 = 0）；
  - 不构成"完整自主执行链已跑通"。

## H4 — 已实现的执行控制机制（架构级）
- **Claim**：`Plan Lock → DAG → Workboard → Resource Lock → Worker → Review Gate`
  的权限分离控制链已实现，并有自动化测试覆盖。
- **Evidence**：源码 + 测试套件。
- **证明了什么**：**权限边界是程序级的**，不是模型自觉。
- **没有证明什么**：架构存在 ≠ 真实环境端到端运行已证明。

## H5 — 兼容适配工程资产（ENV-002 / ENV-003）
- **Claim**：存在 AARCH64 openEuler **SDK sysroot**；存在 AARCH64 DSoftBus 库与 shim（`fixbind.so`）。
- **Evidence**：文件存在性 + ELF 架构解析（全部 AARCH64）+ 静态 `DT_NEEDED` 字符串级近似
  （未发现缺失 soname）。
- **证明了什么**：**适配层工件真实存在且架构一致**——这不是纸面设计。
- **没有证明什么**：`SDK_SYSROOT_EXISTS ≠ BOOTABLE_ROOTFS_EXISTS`；
  静态依赖近似 ≠ 运行时加载验证；**工件存在 ≠ 运行时执行已证明**。

## H6 — 宿主 QEMU 与启动可行性（ENV-001 / ENV-004 / ENV-005）
- **Claim**：宿主存在 QEMU 可执行文件（已知绝对路径，不在 PATH）；
  在**已检查的项目资产范围内**未发现可启动 kernel；现有 sysroot 为 SDK-only（无 `/bin`、shell、init）。
- **Evidence**：路径存在性 + 有界扫描结果 + 目录内容检查。
- **证明了什么**：环境恢复的**真实缺口已被精确定位**（缺 kernel 与可启动 rootfs/init）。
- **没有证明什么**：**不**推断为"整机不存在 kernel"；**不**意味着无法恢复（只是成本被判定为较高）。

## H7 — 证据纪律本身（工程可信度）
- **Claim**：正式 L4 G3 **已于 2026-10-06 执行并 verified**（mock 决策，`criteria_passed=true`、`problems=[]`；证据 `adapters/ohos/evidence/qemu-runs/20261006-100822-l4`）；
  我们拒绝用 host relay 替代正式环境，也拒绝把 validator 契约测试当作真实通信证据。
- **Evidence**：机械 preflight 报告、fail-closed 判定、机械 validator 的契约测试（正例 + 4 负例）。
- **证明了什么**：**在能拿到漂亮结果的位置，我们选择了不造假。**
- **没有证明什么**：这**不是** L4 成功，也不是 L4 失败（运行根本没发生）。

---

## 使用建议
- PPT / 答辩优先用 **H1–H3**（真实模型路径）与 **H7**（工程纪律）；
- **H3 的三条限制必须与结论同屏出现**；
- H5/H6 用于说明 OpenHarmony 方向的**真实工程投入**，但必须带 caveat；
- 任何场合都不要把 H5/H6 表述为"已完成 OpenHarmony 适配"。
