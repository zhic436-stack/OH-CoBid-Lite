class BjcCov {
    coverage: {
        [key: string]: string | number;
    };
    constructor(covData: object) {
        const gcv = "__coverage__";
        let coverage = globalThis[gcv] || (globalThis[gcv] = {});
        if (!coverage[covData.path] && true) {
            coverage[covData.path] = covData;
        }
        this.coverage = coverage[covData.path];
    }
    instrumentFunction(func: number) {
        this.coverage.functions[func].count++;
        this.coverage.functions[func].regions[0].count++;
    }
    instrumentRegion(func: number, region: number) {
        this.coverage.functions[func].regions[region].count++;
    }
    instrumentReturn(func: number, retIdx: number) {
        this.coverage.functions[func].returnes[retIdx].count++;
    }
    instrumentBranch(func: number, branch: number, trueOrFalse: boolean) {
        if (trueOrFalse) {
            this.coverage.functions[func].branches[branch].trueCount++;
            for (let r of Object.values(this.coverage.functions[func].branches[branch].group)) {
                if (r !== branch) {
                    this.coverage.functions[func].branches[r as number].falseCount++;
                }
            }
        }
        else {
            this.coverage.functions[func].branches[branch].falseCount++;
        }
    }
}
let bjccovmvo8se0w = new BjcCov({ version: "bjc v1.0.0", versionCode: 10000, path: "ohcobid-framework/src/main/ets/VdrStateMachine.ets", hash: "2be9576c0781aa366da2291f7541b9a2b33e49dc275be2fbfd34f28394233951", lineCnt: 193, count: 0, projectPath: "", projectPathHash: "abc3e1700e88ece1f74c43b47d284bd3f5ff2bc17747e00ac8eaa361c0768f54", functions: { 0: { name: "IllegalTransition.constructor", count: 0, regions: { 0: { startLoc: { line: 68, col: 3 }, endLoc: { line: 71, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 69, col: 5 }, endLoc: { line: 71, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 0 }, 1: { name: "legalTargets", count: 0, regions: { 0: { startLoc: { line: 83, col: 1 }, endLoc: { line: 95, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 84, col: 40 }, endLoc: { line: 84, col: 79 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 85, col: 45 }, endLoc: { line: 87, col: 4 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 88, col: 45 }, endLoc: { line: 90, col: 4 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 91, col: 44 }, endLoc: { line: 91, col: 82 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 92, col: 44 }, endLoc: { line: 92, col: 82 }, count: 0, ignored: 0 }, 6: { startLoc: { line: 93, col: 44 }, endLoc: { line: 93, col: 58 }, count: 0, ignored: 0 }, 7: { startLoc: { line: 94, col: 3 }, endLoc: { line: 95, col: 2 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 84, col: 7 }, endLoc: { line: 84, col: 38 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 85, col: 7 }, endLoc: { line: 85, col: 43 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 2: { startLoc: { line: 88, col: 7 }, endLoc: { line: 88, col: 43 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 3: { startLoc: { line: 91, col: 7 }, endLoc: { line: 91, col: 42 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 4: { startLoc: { line: 92, col: 7 }, endLoc: { line: 92, col: 42 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 5: { startLoc: { line: 93, col: 7 }, endLoc: { line: 93, col: 42 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 1 }, 2: { name: "VdrObjection.constructor", count: 0, regions: { 0: { startLoc: { line: 122, col: 3 }, endLoc: { line: 124, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 123, col: 5 }, endLoc: { line: 124, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 2 }, 3: { name: "VdrObjection.transition", count: 0, regions: { 0: { startLoc: { line: 134, col: 3 }, endLoc: { line: 148, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 135, col: 33 }, endLoc: { line: 137, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 139, col: 38 }, endLoc: { line: 142, col: 6 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 145, col: 35 }, endLoc: { line: 147, col: 6 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 135, col: 9 }, endLoc: { line: 135, col: 31 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 139, col: 9 }, endLoc: { line: 139, col: 36 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 2: { startLoc: { line: 145, col: 9 }, endLoc: { line: 145, col: 33 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 3 }, 4: { name: "VdrObjection.isResolved", count: 0, regions: { 0: { startLoc: { line: 151, col: 3 }, endLoc: { line: 154, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 152, col: 5 }, endLoc: { line: 154, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 4 }, 5: { name: "VdrObjection.isGenuinelyResolved", count: 0, regions: { 0: { startLoc: { line: 157, col: 3 }, endLoc: { line: 159, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 158, col: 5 }, endLoc: { line: 159, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 5 }, 6: { name: "VdrObjection.blocksLock", count: 0, regions: { 0: { startLoc: { line: 162, col: 3 }, endLoc: { line: 165, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 163, col: 5 }, endLoc: { line: 165, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 6 }, 7: { name: "VdrObjection.toPayload", count: 0, regions: { 0: { startLoc: { line: 168, col: 3 }, endLoc: { line: 179, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 169, col: 5 }, endLoc: { line: 179, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 7 } }, exeLine: { 0: 41, 1: 42, 2: 43, 3: 44, 4: 45, 5: 46, 6: 47, 7: 51, 8: 52, 9: 53, 10: 54, 11: 55, 12: 56, 13: 60, 14: 63, 15: 64, 16: 67, 17: 68, 18: 69, 19: 70, 20: 83, 21: 84, 22: 85, 23: 86, 24: 88, 25: 89, 26: 91, 27: 92, 28: 93, 29: 94, 30: 98, 31: 99, 32: 100, 33: 101, 34: 102, 35: 103, 36: 104, 37: 106, 38: 108, 39: 122, 40: 123, 41: 134, 42: 135, 43: 136, 44: 138, 45: 139, 46: 140, 47: 141, 48: 143, 49: 144, 50: 145, 51: 146, 52: 151, 53: 152, 54: 153, 55: 157, 56: 158, 57: 162, 58: 163, 59: 164, 60: 168, 61: 169, 62: 170, 63: 171, 64: 172, 65: 173, 66: 174, 67: 175, 68: 176, 69: 177, 70: 178, 71: 183, 72: 184, 73: 185, 74: 186, 75: 187, 76: 188, 77: 189, 78: 190, 79: 191 } });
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
        bjccovmvo8se0w.instrumentFunction(0);
        bjccovmvo8se0w.instrumentRegion(0, 1);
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
function legalTargets(status: string): Array<string> {
    bjccovmvo8se0w.instrumentFunction(1);
    if (status === ObjectionStatus.OPEN) {
        bjccovmvo8se0w.instrumentBranch(1, 0, true);
        bjccovmvo8se0w.instrumentRegion(1, 1);
        return [ObjectionStatus.VERIFYING];
    }
    else {
        bjccovmvo8se0w.instrumentBranch(1, 0, false);
    }
    if (status === ObjectionStatus.VERIFYING) {
        bjccovmvo8se0w.instrumentBranch(1, 1, true);
        bjccovmvo8se0w.instrumentRegion(1, 2);
        return [ObjectionStatus.VALIDATED, ObjectionStatus.REJECTED];
    }
    else {
        bjccovmvo8se0w.instrumentBranch(1, 1, false);
    }
    if (status === ObjectionStatus.VALIDATED) {
        bjccovmvo8se0w.instrumentBranch(1, 2, true);
        bjccovmvo8se0w.instrumentRegion(1, 3);
        return [ObjectionStatus.RESOLVED, ObjectionStatus.ARCHIVED];
    }
    else {
        bjccovmvo8se0w.instrumentBranch(1, 2, false);
    }
    if (status === ObjectionStatus.REJECTED) {
        bjccovmvo8se0w.instrumentBranch(1, 3, true);
        bjccovmvo8se0w.instrumentRegion(1, 4);
        return [ObjectionStatus.ARCHIVED];
    }
    else {
        bjccovmvo8se0w.instrumentBranch(1, 3, false);
    }
    if (status === ObjectionStatus.RESOLVED) {
        bjccovmvo8se0w.instrumentBranch(1, 4, true);
        bjccovmvo8se0w.instrumentRegion(1, 5);
        return [ObjectionStatus.ARCHIVED];
    }
    else {
        bjccovmvo8se0w.instrumentBranch(1, 4, false);
    }
    if (status === ObjectionStatus.ARCHIVED) {
        bjccovmvo8se0w.instrumentBranch(1, 5, true);
        bjccovmvo8se0w.instrumentRegion(1, 6);
        return [];
    }
    else {
        bjccovmvo8se0w.instrumentBranch(1, 5, false);
    }
    bjccovmvo8se0w.instrumentRegion(1, 7);
    return []; // 未知状态：出度为 0，任何迁移都会被拒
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
        bjccovmvo8se0w.instrumentFunction(2);
        bjccovmvo8se0w.instrumentRegion(2, 1);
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
        bjccovmvo8se0w.instrumentFunction(3);
        if (status === this.status) {
            bjccovmvo8se0w.instrumentBranch(3, 0, true);
            bjccovmvo8se0w.instrumentRegion(3, 1);
            return; // 幂等
        }
        else {
            bjccovmvo8se0w.instrumentBranch(3, 0, false);
        }
        const allowed: Array<string> = legalTargets(this.status);
        if (allowed.indexOf(status) < 0) {
            bjccovmvo8se0w.instrumentBranch(3, 1, true);
            bjccovmvo8se0w.instrumentRegion(3, 2);
            throw new IllegalTransition('非法状态迁移 ' + this.status + ' → ' + status + '（异议 ' + this.objectionId + '）');
        }
        else {
            bjccovmvo8se0w.instrumentBranch(3, 1, false);
        }
        this.status = status;
        this.history.push(status);
        if (exitReason !== undefined) {
            bjccovmvo8se0w.instrumentBranch(3, 2, true);
            bjccovmvo8se0w.instrumentRegion(3, 3);
            this.exitReason = exitReason;
        }
        else /** 与 Python 的 `is_resolved` 一致：`RESOLVED` 与 `ARCHIVED` 都算。 */ {
            bjccovmvo8se0w.instrumentBranch(3, 2, false);
        }
    }
    /** 与 Python 的 `is_resolved` 一致：`RESOLVED` 与 `ARCHIVED` 都算。 */
    isResolved(): boolean {
        bjccovmvo8se0w.instrumentFunction(4);
        bjccovmvo8se0w.instrumentRegion(4, 1);
        return this.status === ObjectionStatus.RESOLVED
            || this.status === ObjectionStatus.ARCHIVED;
    }
    /** 严格版：只有 `RESOLVED` 且写明了 `exitReason` 才算真的解决。 */
    isGenuinelyResolved(): boolean {
        bjccovmvo8se0w.instrumentFunction(5);
        bjccovmvo8se0w.instrumentRegion(5, 1);
        return this.status === ObjectionStatus.RESOLVED && this.exitReason.length > 0;
    }
    /** 该异议是否应当阻断锁（`VALIDATED` 且严重度达到阈值）。 */
    blocksLock(): boolean {
        bjccovmvo8se0w.instrumentFunction(6);
        bjccovmvo8se0w.instrumentRegion(6, 1);
        return this.status === ObjectionStatus.VALIDATED
            && this.severity >= BLOCKING_THRESHOLD;
    }
    /** 导出为普通对象（供日志/网络传输）。用 class 是为了避开 ArkTS 字面量限制。 */
    toPayload(): VdrObjectionPayload {
        bjccovmvo8se0w.instrumentFunction(7);
        bjccovmvo8se0w.instrumentRegion(7, 1);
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
