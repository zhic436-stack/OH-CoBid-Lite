/**
 * VDR 状态机（ArkTS 移植版）—— GLM 清单 A-1【心】。
 *
 * **来源**：`src/ohcobid/protocol/vdr.py`。这是**语义移植**，不是重新设计：
 * 状态名、迁移表、阻断阈值、非法迁移的行为，全部与 Python 端一致。
 *
 * ## 为什么单独一个文件
 *
 * 端侧要能独立判断「一条异议该不该阻断锁定」。这个问题不需要模型、不需要网络、
 * 不需要设备间通信 —— **纯逻辑**，所以可以在 ArkTS 里完整实现。
 *
 * ## 与 Python 端的对齐点（评审会比对的）
 *
 * | 项 | Python | 本文件 |
 * |---|---|---|
 * | 状态常量 | `OPEN/VERIFYING/VALIDATED/REJECTED/RESOLVED/ARCHIVED` | **同名同值** |
 * | 迁移表 | `LEGAL_TRANSITIONS`（6 条规则）| **逐条照搬** |
 * | 阻断阈值 | `BLOCKING_THRESHOLD = 0.6` | **0.6** |
 * | 非法迁移 | 抛 `IllegalTransition` | **抛 `IllegalTransition`** |
 * | 同状态幂等 | 重复 `transition(same)` 是空操作 | **同** |
 * | `ARCHIVED` 可迁移 | 空集（不可复活）| **空集** |
 *
 * ## 四条不变量（对应 Python 的 10 条测试里最关键的 4 条）
 *
 * 1. **不可跳过验证**：`OPEN` 不能直接到 `RESOLVED`
 * 2. **不可复活**：`ARCHIVED` 出度为 0
 * 3. **同状态幂等**：`transition(x)` 在已是 x 时不抛错、不记录
 * 4. **非法迁移必炸**：不在白名单里的迁移抛 `IllegalTransition`
 *
 * ## 与 Python 端的一处**有意差异**
 *
 * Python 的 `is_resolved` 把 `ARCHIVED` 也算「已解决」（为保持既有实验语义）。
 * 本移植**同时提供两个**：
 * - `isResolved`：与 Python 一致（`RESOLVED` 或 `ARCHIVED`）
 * - `isGenuinelyResolved`：严格版（只认 `RESOLVED` 且有 `exitReason`）
 *
 * **评审 09 要求的「归档 ≠ 已解决」靠后者表达。**
 */

/** 异议生命周期状态（单向、不可回退）。 */
export class ObjectionStatus {
  static readonly OPEN: string = 'OPEN';
  static readonly VERIFYING: string = 'VERIFYING';
  static readonly VALIDATED: string = 'VALIDATED';
  static readonly REJECTED: string = 'REJECTED';
  static readonly RESOLVED: string = 'RESOLVED';
  static readonly ARCHIVED: string = 'ARCHIVED';
  /**
   * **暂缓**：证据不足以判断，但潜在影响严重 —— 锁不上。
   *
   * 与 Python `ObjectionStatus.SUSPENDED` 同名同值。
   * 出口只有一条：回到 `VERIFYING`（补充证据后重新验证）。
   * **不能**迁到 `ARCHIVED` —— 不许用归档绕过暂缓。
   */
  static readonly SUSPENDED: string = 'SUSPENDED';
}

/** 异议「退出阻断状态」的五种原因（评审 09）。 */
export class ExitReason {
  static readonly RESOLVED: string = 'resolved';
  static readonly EVIDENCE_REJECTED: string = 'evidence_rejected';
  static readonly UNVERIFIABLE: string = 'unverifiable';
  static readonly BUDGET_EXHAUSTED: string = 'budget_exhausted';
  static readonly RISK_ACCEPTED: string = 'risk_accepted';
}

/** 阻断阈值：有效反对的权重达到它才允许阻断 Lock。与 Python 端一致。 */
export const BLOCKING_THRESHOLD: number = 0.6;

/** 硬上限 —— 不是可调参数，是终止性证明的一部分。 */
export const MAX_ROUNDS: number = 2;
export const RESOLUTION_BUDGET: number = 1;

/** 非法状态迁移 —— 出现即意味着审计链断了，必须立刻抛出。 */
export class IllegalTransition extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'IllegalTransition';
  }
}

/**
 * 只允许这些迁移，其余一律抛 `IllegalTransition`。
 *
 * 与 Python 的 `LEGAL_TRANSITIONS` 逐条对应：
 *   OPEN → VERIFYING → VALIDATED → RESOLVED → ARCHIVED
 *                    ↘ REJECTED  → ARCHIVED
 *                    ↘ ARCHIVED（修正失败，直接归档）
 * 明确禁止：ARCHIVED → OPEN（不得复活）、OPEN → RESOLVED（跳过验证等于没有证据）。
 */
// **导出**是为了让 `ohos-app/vdr-transitions.mjs` 能把这张表打出来，
// 供 `tests/test_vdr_transition_conformance.py` 与 Python / C 逐条比对。
// 少写一条边不会有任何编译错误 —— 只会在某次真实运行里表现为
// 「这台设备锁不上而另一台能锁」。
export function legalTargets(status: string): Array<string> {
  if (status === ObjectionStatus.OPEN) { return [ObjectionStatus.VERIFYING]; }
  if (status === ObjectionStatus.VERIFYING) {
    return [ObjectionStatus.VALIDATED, ObjectionStatus.REJECTED, ObjectionStatus.SUSPENDED];
  }
  if (status === ObjectionStatus.VALIDATED) {
    return [ObjectionStatus.RESOLVED, ObjectionStatus.ARCHIVED];
  }
  if (status === ObjectionStatus.REJECTED) { return [ObjectionStatus.ARCHIVED]; }
  if (status === ObjectionStatus.RESOLVED) { return [ObjectionStatus.ARCHIVED]; }
  // **SUSPENDED 只有一条出口**：回到 VERIFYING。刻意不给 ARCHIVED。
  if (status === ObjectionStatus.SUSPENDED) { return [ObjectionStatus.VERIFYING]; }
  if (status === ObjectionStatus.ARCHIVED) { return []; }
  return [];  // 未知状态：出度为 0，任何迁移都会被拒
}

/** 一条带生命周期的异议。 */
export class VdrObjection {
  objectionId: string = '';
  taskId: string = '';
  sourceAgent: string = '';
  targetAgent: string = '';
  severity: number = 0.5;
  status: string = ObjectionStatus.OPEN;
  /** 迁移历史（记录「目标状态」，与 Python 的 `history` 语义一致）。 */
  history: Array<string> = [];
  /** 退出阻断状态的原因（见 `ExitReason`）。空串表示尚未退出。 */
  exitReason: string = '';

  /**
   * 把**初始状态**也写进 `history`。
   *
   * 与 Python 侧同源的问题（`protocol/vdr.py` 的 `Objection.__post_init__`，
   * 2026-10-26 修的）：`status` 默认 `OPEN` 而 `history` 默认空 ⇒
   * 构造那一刻在审计链里看不见。之前靠调用方手工 push 第一格，
   * 换个入口就漏。
   *
   * **ArkTS 侧当时漏改了**，2026-10-26 补上 —— 两套实现必须同语义，
   * 否则同一个异议在 ArkTS 与 Python 里 `history` 长度不一样，
   * 「逐位一致」这句就只对 Bid 成立、对异议不成立。
   */
  constructor() {
    this.history.push(this.status);
  }

  /**
   * 状态迁移并留痕。
   *
   * 三条与 Python 一致的规则：
   * 1. **同状态幂等**：重复调用不抛错、不记录；
   * 2. **只允许白名单迁移**：否则抛 `IllegalTransition`；
   * 3. **迁移成功才记录**：`history` 追加的是**目标状态**。
   */
  transition(status: string, exitReason?: string): void {
    if (status === this.status) {
      return;  // 幂等
    }
    const allowed: Array<string> = legalTargets(this.status);
    if (allowed.indexOf(status) < 0) {
      throw new IllegalTransition(
        '非法状态迁移 ' + this.status + ' → ' + status + '（异议 ' + this.objectionId + '）');
    }
    this.status = status;
    this.history.push(status);
    if (exitReason !== undefined) {
      this.exitReason = exitReason;
    }
  }

  /** 与 Python 的 `is_resolved` 一致：`RESOLVED` 与 `ARCHIVED` 都算。 */
  isResolved(): boolean {
    return this.status === ObjectionStatus.RESOLVED
      || this.status === ObjectionStatus.ARCHIVED;
  }

  /**
   * 严格版：**曾经走到 `RESOLVED`，且原因写明是「修正通过」**。
   *
   * ⚠️ **2026-10-31 修正了一个与 Python 侧同源的缺陷。**
   *
   * 原实现是 `status === RESOLVED && exitReason.length > 0` —— 看**当前状态**。
   * 但状态机里 `RESOLVED` 之后必然 `ARCHIVED`（`legalTargets(RESOLVED) = [ARCHIVED]`），
   * 所以完整生命周期走完后 `status` 已经是 `ARCHIVED`，
   * 这个函数**恒为 false**。
   *
   * **Python 侧 2026-10-28 修过同一个 bug**（`vdr.py` 的 `is_genuinely_resolved`：
   * 「它永远返回 False」），但 **ArkTS 侧当时没同步** ——
   * 直到 2026-10-31 的跨语言行为一致性测试才暴露出来
   * （见 `tests/test_vdr_behavior_conformance.py`）。
   *
   * **改法：看 `history` 不看当前状态。**
   */
  isGenuinelyResolved(): boolean {
    return this.history.indexOf(ObjectionStatus.RESOLVED) >= 0
      && this.exitReason === ExitReason.RESOLVED;
  }

  /**
   * 该异议是否应当阻断锁 —— **与 Python `blocks_lock` 同语义**。
   *
   * ⚠️ **2026-10-31 修正（同一个缺陷的另一半）。**
   *
   * 原实现是 `status === VALIDATED && severity >= 阈值` —— 看当前状态。
   * 后果：一条 **VALIDATED 之后被 ARCHIVED 的高权重异议**，
   * `status` 不再是 `VALIDATED`，于是**不再阻断**。
   *
   * **那正是本项目核心不变量要挡的东西：「放弃」不等于「解决」。**
   * 在 ArkTS 实现上，这条不变量之前**根本不成立**。
   *
   * 判定顺序与 Python 一致：
   * 1. 真解决了 -> 放行；
   * 2. 曾经 `SUSPENDED` -> **无条件阻断**；
   * 3. 历史里没有 `VALIDATED` -> 不阻断；
   * 4. 其余 -> 权重达阈值才阻断。
   */
  blocksLock(): boolean {
    if (this.isGenuinelyResolved()) {
      return false;
    }
    if (this.history.indexOf(ObjectionStatus.SUSPENDED) >= 0) {
      return true;
    }
    if (this.history.indexOf(ObjectionStatus.VALIDATED) < 0) {
      return false;
    }
    return this.severity >= BLOCKING_THRESHOLD;
  }

  /** 导出为普通对象（供日志/网络传输）。用 class 是为了避开 ArkTS 字面量限制。 */
  toPayload(): VdrObjectionPayload {
    const p = new VdrObjectionPayload();
    p.objection_id = this.objectionId;
    p.task_id = this.taskId;
    p.source_agent = this.sourceAgent;
    p.target_agent = this.targetAgent;
    p.severity = this.severity;
    p.status = this.status;
    p.history = this.history;
    p.exit_reason = this.exitReason;
    return p;
  }
}

/** `VdrObjection.toPayload()` 的返回类型。 */
export class VdrObjectionPayload {
  objection_id: string = '';
  task_id: string = '';
  source_agent: string = '';
  target_agent: string = '';
  severity: number = 0;
  status: string = '';
  history: Array<string> = [];
  exit_reason: string = '';
}
