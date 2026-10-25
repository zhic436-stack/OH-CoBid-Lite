import { BidConfig, proposeBid, allocate } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/Bidding";
import type { Bid } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/Bidding";
import { VdrObjection, ObjectionStatus, BLOCKING_THRESHOLD } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/VdrStateMachine";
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
        /** 一次协商的结果。 */
    }
}
let bjccovmvo8se1t = new BjcCov({ version: "bjc v1.0.0", versionCode: 10000, path: "ohcobid-framework/src/main/ets/Negotiation.ets", hash: "d8ac251c61c011bd7cb7f8d57b5a8d8e9021a24c3d7ecc928b15163bd41b2a6e", lineCnt: 166, count: 0, projectPath: "", projectPathHash: "abc3e1700e88ece1f74c43b47d284bd3f5ff2bc17747e00ac8eaa361c0768f54", functions: { 0: { name: "defaultAgents", count: 0, regions: { 0: { startLoc: { line: 68, col: 1 }, endLoc: { line: 81, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 72, col: 3 }, endLoc: { line: 79, col: 4 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 80, col: 3 }, endLoc: { line: 81, col: 2 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 0 }, 1: { name: "negotiate", count: 0, regions: { 0: { startLoc: { line: 92, col: 1 }, endLoc: { line: 165, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 100, col: 3 }, endLoc: { line: 107, col: 4 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 114, col: 24 }, endLoc: { line: 117, col: 4 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 123, col: 3 }, endLoc: { line: 125, col: 4 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 124, col: 48 }, endLoc: { line: 124, col: 73 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 134, col: 3 }, endLoc: { line: 158, col: 4 }, count: 0, ignored: 0 }, 6: { startLoc: { line: 135, col: 48 }, endLoc: { line: 135, col: 61 }, count: 0, ignored: 0 }, 7: { startLoc: { line: 136, col: 48 }, endLoc: { line: 136, col: 61 }, count: 0, ignored: 0 }, 8: { startLoc: { line: 146, col: 20 }, endLoc: { line: 146, col: 34 }, count: 0, ignored: 0 }, 9: { startLoc: { line: 147, col: 20 }, endLoc: { line: 147, col: 34 }, count: 0, ignored: 0 }, 10: { startLoc: { line: 155, col: 25 }, endLoc: { line: 157, col: 6 }, count: 0, ignored: 0 }, 11: { startLoc: { line: 161, col: 3 }, endLoc: { line: 165, col: 2 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 114, col: 7 }, endLoc: { line: 114, col: 22 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 124, col: 9 }, endLoc: { line: 124, col: 46 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 2: { startLoc: { line: 126, col: 33 }, endLoc: { line: 127, col: 37 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 3: { startLoc: { line: 135, col: 9 }, endLoc: { line: 135, col: 46 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 4: { startLoc: { line: 136, col: 9 }, endLoc: { line: 136, col: 46 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 5: { startLoc: { line: 146, col: 9 }, endLoc: { line: 146, col: 18 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 6: { startLoc: { line: 147, col: 9 }, endLoc: { line: 147, col: 18 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 7: { startLoc: { line: 155, col: 9 }, endLoc: { line: 155, col: 23 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 8: { startLoc: { line: 163, col: 21 }, endLoc: { line: 163, col: 62 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 1 }, 2: { name: "anonymous_0", count: 0, regions: { 0: { startLoc: { line: 109, col: 13 }, endLoc: { line: 109, col: 105 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 109, col: 41 }, endLoc: { line: 109, col: 105 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 109, col: 73 }, endLoc: { line: 109, col: 104 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 2 } }, exeLine: { 0: 34, 1: 35, 2: 38, 3: 39, 4: 40, 5: 41, 6: 42, 7: 46, 8: 48, 9: 50, 10: 52, 11: 54, 12: 56, 13: 58, 14: 60, 15: 68, 16: 69, 17: 70, 18: 71, 19: 72, 20: 73, 21: 74, 22: 75, 23: 76, 24: 77, 25: 78, 26: 80, 27: 92, 28: 93, 29: 94, 30: 96, 31: 99, 32: 100, 33: 101, 34: 102, 35: 103, 36: 104, 37: 105, 38: 106, 39: 109, 40: 110, 41: 113, 42: 114, 43: 115, 44: 116, 45: 118, 46: 119, 47: 122, 48: 123, 49: 124, 50: 126, 51: 127, 52: 132, 53: 133, 54: 134, 55: 135, 56: 136, 57: 138, 58: 139, 59: 140, 60: 141, 61: 142, 62: 143, 63: 145, 64: 146, 65: 147, 66: 148, 67: 151, 68: 152, 69: 153, 70: 155, 71: 156, 72: 161, 73: 162, 74: 163, 75: 164 } });
/** 一个 Agent 的端侧身份。 */
export class LocalAgent {
    agentId: string = '';
    deviceId: string = '';
    capability: number = 0.5;
    baseCost: number = 100;
}
/** 一次协商的结果。 */
export class NegotiationOutcome {
    /** 赢家 agentId */
    winner: string = '';
    /** 赢家的 bid 值 */
    winningBid: number = 0;
    /** 全部竞价（按 agentId 排序，便于比对） */
    bids: Array<Bid> = [];
    /** 异议数量 */
    objectionCount: number = 0;
    /** 是否有阻断级异议 */
    blocked: boolean = false;
    /** 锁定判定：`lock` 或 `lock_disputed` */
    decision: string = '';
    /** 阻断级异议的严重度总和 */
    blockingWeight: number = 0;
}
/**
 * 三个默认 Agent（与 Python 的 `DEFAULT_CAPABILITIES` 一致）。
 *
 * **刻意反相关**：能力高的技能低 —— 这是 Python 端的设计，端侧照抄。
 */
export function defaultAgents(seed: number): Array<LocalAgent> {
    bjccovmvo8se1t.instrumentFunction(0);
    const caps: Array<number> = [0.95, 0.6, 0.75];
    const ids: Array<string> = ['agent_A', 'agent_B', 'agent_C'];
    const out: Array<LocalAgent> = [];
    for (let i = 0; i < 3; i++) {
        bjccovmvo8se1t.instrumentRegion(0, 1);
        const a = new LocalAgent();
        a.agentId = ids[i];
        a.deviceId = 'local-dev-' + seed + '-' + i; // B-7：三个 Agent 在**同一台设备**上
        a.capability = caps[i];
        a.baseCost = 100 + i * 10;
        out.push(a);
    }
    bjccovmvo8se1t.instrumentRegion(0, 2);
    return out;
}
/**
 * 一次完整协商的「决策部分」。
 *
 * @param taskId 任务 ID
 * @param seed 随机种子
 * @param agents 参与协商的 Agent
 * @param answerQuality 每个 Agent 的「答案质量」（0..1）。**这是外部给的，不是算出来的** ——
 *        因为真正的答案质量要靠 LLM + 校验器，本文件不做那一步。
 */
export function negotiate(taskId: string, seed: number, agents: Array<LocalAgent>, answerQuality: Array<number>): NegotiationOutcome {
    bjccovmvo8se1t.instrumentFunction(1);
    const result = new NegotiationOutcome();
    // ① 三个 Agent 各自竞价（规则化，零模型调用）
    const bids: Array<Bid> = [];
    for (let i = 0; i < agents.length; i++) {
        bjccovmvo8se1t.instrumentRegion(1, 1);
        const cfg = new BidConfig();
        cfg.agentId = agents[i].agentId;
        cfg.deviceId = agents[i].deviceId;
        cfg.capability = agents[i].capability;
        cfg.baseCost = agents[i].baseCost;
        bids.push(proposeBid(taskId, seed, cfg));
    }
    // 按 agentId 排序，便于两端比对
    bids.sort((a: Bid, b: Bid): number => { bjccovmvo8se1t.instrumentFunction(2); return a.agent_id < b.agent_id ? (bjccovmvo8se1t.instrumentBranch(2, 0, true), -1) : (bjccovmvo8se1t.instrumentBranch(2, 0, false), (a.agent_id > b.agent_id ? (bjccovmvo8se1t.instrumentBranch(2, 1, true), 1) : (bjccovmvo8se1t.instrumentBranch(2, 1, false), 0))); });
    result.bids = bids;
    // ② 分配：赢家
    const winner: Bid | null = allocate(bids);
    if (winner === null) {
        bjccovmvo8se1t.instrumentBranch(1, 0, true);
        bjccovmvo8se1t.instrumentRegion(1, 2);
        result.decision = 'lock_disputed';
        return result;
    }
    else {
        bjccovmvo8se1t.instrumentBranch(1, 0, false);
    }
    result.winner = winner.agent_id;
    result.winningBid = winner.bid;
    // ③ 找赢家的下标，看它的答案质量
    let winnerIdx: number = -1;
    for (let i = 0; i < agents.length; i++) {
        bjccovmvo8se1t.instrumentRegion(1, 3);
        if (agents[i].agentId === winner.agent_id) {
            bjccovmvo8se1t.instrumentBranch(1, 1, true);
            bjccovmvo8se1t.instrumentRegion(1, 4);
            winnerIdx = i;
            break;
        }
        else {
            bjccovmvo8se1t.instrumentBranch(1, 1, false);
        }
    }
    const winnerQuality: number = (winnerIdx >= 0 && winnerIdx < answerQuality.length)
        ? (bjccovmvo8se1t.instrumentBranch(1, 2, true), answerQuality[winnerIdx]) : (bjccovmvo8se1t.instrumentBranch(1, 2, false), 0.0);
    // ④ 未胜者对赢家提异议（规则化）：
    //    如果赢家的答案质量低于某个 Agent 的自我评估，那个 Agent 就提异议。
    //    这一条是**规则**，不是模型判断 —— 端侧零成本。
    let blockingWeight: number = 0.0;
    let objectionSeq: number = 0;
    for (let i = 0; i < agents.length; i++) {
        bjccovmvo8se1t.instrumentRegion(1, 5);
        if (agents[i].agentId === winner.agent_id) {
            bjccovmvo8se1t.instrumentBranch(1, 3, true);
            bjccovmvo8se1t.instrumentRegion(1, 6);
            continue;
        }
        else {
            bjccovmvo8se1t.instrumentBranch(1, 3, false);
        }
        if (agents[i].capability <= winnerQuality) {
            bjccovmvo8se1t.instrumentBranch(1, 4, true);
            bjccovmvo8se1t.instrumentRegion(1, 7);
            continue;
        }
        else {
            bjccovmvo8se1t.instrumentBranch(1, 4, false);
        } // 自己也不比赢家强，不提
        objectionSeq++;
        const o = new VdrObjection();
        o.objectionId = 'obj-' + seed + '-' + objectionSeq;
        o.taskId = taskId;
        o.sourceAgent = agents[i].agentId;
        o.targetAgent = winner.agent_id;
        // 严重度：按「自我评估 - 赢家质量」的差距折算，clamp 到 [0.5, 1.0]
        let sev: number = agents[i].capability - winnerQuality;
        if (sev < 0.5) {
            bjccovmvo8se1t.instrumentBranch(1, 5, true);
            bjccovmvo8se1t.instrumentRegion(1, 8);
            sev = 0.5;
        }
        else {
            bjccovmvo8se1t.instrumentBranch(1, 5, false);
        }
        if (sev > 1.0) {
            bjccovmvo8se1t.instrumentBranch(1, 6, true);
            bjccovmvo8se1t.instrumentRegion(1, 9);
            sev = 1.0;
        }
        else {
            bjccovmvo8se1t.instrumentBranch(1, 6, false);
        }
        o.severity = sev;
        // 异议走状态机：OPEN → VERIFYING → VALIDATED（规则校验认为有道理）
        o.transition(ObjectionStatus.VERIFYING);
        o.transition(ObjectionStatus.VALIDATED);
        result.objectionCount++;
        if (o.blocksLock()) {
            bjccovmvo8se1t.instrumentBranch(1, 7, true);
            bjccovmvo8se1t.instrumentRegion(1, 10);
            blockingWeight += o.severity;
        }
        else // ⑤ 锁定判定
         {
            bjccovmvo8se1t.instrumentBranch(1, 7, false);
        }
    }
    bjccovmvo8se1t.instrumentRegion(1, 11);
    // ⑤ 锁定判定
    result.blockingWeight = blockingWeight;
    result.blocked = blockingWeight >= BLOCKING_THRESHOLD;
    result.decision = result.blocked ? (bjccovmvo8se1t.instrumentBranch(1, 8, true), 'lock_disputed') : (bjccovmvo8se1t.instrumentBranch(1, 8, false), 'lock');
    return result;
}
