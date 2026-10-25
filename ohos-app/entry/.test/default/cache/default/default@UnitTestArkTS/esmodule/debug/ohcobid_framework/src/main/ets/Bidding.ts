import { Mt19937 } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/Mt19937";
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
let bjccovmvo8se13 = new BjcCov({ version: "bjc v1.0.0", versionCode: 10000, path: "ohcobid-framework/src/main/ets/Bidding.ets", hash: "4468a7d83c8831c8042ab3548d8f5fe414a9978d4fb0f3b234a02b0644e151de", lineCnt: 163, count: 0, projectPath: "", projectPathHash: "abc3e1700e88ece1f74c43b47d284bd3f5ff2bc17747e00ac8eaa361c0768f54", functions: { 0: { name: "clip", count: 0, regions: { 0: { startLoc: { line: 45, col: 1 }, endLoc: { line: 49, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 46, col: 15 }, endLoc: { line: 46, col: 29 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 47, col: 15 }, endLoc: { line: 47, col: 29 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 48, col: 3 }, endLoc: { line: 49, col: 2 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 46, col: 7 }, endLoc: { line: 46, col: 13 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 47, col: 7 }, endLoc: { line: 47, col: 13 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 0 }, 1: { name: "DeterministicRng.constructor", count: 0, regions: { 0: { startLoc: { line: 63, col: 3 }, endLoc: { line: 72, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 66, col: 5 }, endLoc: { line: 70, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 71, col: 5 }, endLoc: { line: 72, col: 4 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 71, col: 18 }, endLoc: { line: 71, col: 42 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 1 }, 2: { name: "DeterministicRng.next", count: 0, regions: { 0: { startLoc: { line: 75, col: 3 }, endLoc: { line: 82, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 76, col: 5 }, endLoc: { line: 82, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 2 }, 3: { name: "DeterministicRng.uniform", count: 0, regions: { 0: { startLoc: { line: 85, col: 3 }, endLoc: { line: 87, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 86, col: 5 }, endLoc: { line: 87, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 3 }, 4: { name: "round6", count: 0, regions: { 0: { startLoc: { line: 108, col: 1 }, endLoc: { line: 110, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 109, col: 3 }, endLoc: { line: 110, col: 2 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 4 }, 5: { name: "proposeBid", count: 0, regions: { 0: { startLoc: { line: 127, col: 1 }, endLoc: { line: 143, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 132, col: 3 }, endLoc: { line: 143, col: 2 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 5 }, 6: { name: "allocate", count: 0, regions: { 0: { startLoc: { line: 150, col: 1 }, endLoc: { line: 162, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 151, col: 26 }, endLoc: { line: 151, col: 42 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 153, col: 3 }, endLoc: { line: 160, col: 4 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 155, col: 27 }, endLoc: { line: 157, col: 6 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 157, col: 12 }, endLoc: { line: 159, col: 6 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 157, col: 66 }, endLoc: { line: 159, col: 6 }, count: 0, ignored: 0 }, 6: { startLoc: { line: 161, col: 3 }, endLoc: { line: 162, col: 2 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 151, col: 7 }, endLoc: { line: 151, col: 24 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 155, col: 9 }, endLoc: { line: 155, col: 25 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 2: { startLoc: { line: 157, col: 16 }, endLoc: { line: 157, col: 64 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 6 } }, exeLine: { 0: 39, 1: 41, 2: 42, 3: 45, 4: 46, 5: 47, 6: 48, 7: 60, 8: 61, 9: 63, 10: 65, 11: 66, 12: 67, 13: 69, 14: 71, 15: 75, 16: 76, 17: 77, 18: 78, 19: 79, 20: 80, 21: 81, 22: 85, 23: 86, 24: 91, 25: 92, 26: 93, 27: 94, 28: 95, 29: 99, 30: 100, 31: 101, 32: 102, 33: 103, 34: 104, 35: 108, 36: 109, 37: 127, 38: 132, 39: 133, 40: 134, 41: 136, 42: 137, 43: 138, 44: 139, 45: 140, 46: 141, 47: 142, 48: 150, 49: 151, 50: 152, 51: 153, 52: 154, 53: 155, 54: 156, 55: 157, 56: 158, 57: 161 } });
export const BID_JITTER: number = 0.1;
export const CONFIDENCE_JITTER: number = 0.05;
/** clip 到 [lo, hi]（与 Python 的 `clip` 同义）。 */
function clip(x: number, lo: number, hi: number): number {
    bjccovmvo8se13.instrumentFunction(0);
    if (x < lo) {
        bjccovmvo8se13.instrumentBranch(0, 0, true);
        bjccovmvo8se13.instrumentRegion(0, 1);
        return lo;
    }
    else {
        bjccovmvo8se13.instrumentBranch(0, 0, false);
    }
    if (x > hi) {
        bjccovmvo8se13.instrumentBranch(0, 1, true);
        bjccovmvo8se13.instrumentRegion(0, 2);
        return hi;
    }
    else {
        bjccovmvo8se13.instrumentBranch(0, 1, false);
    }
    bjccovmvo8se13.instrumentRegion(0, 3);
    return x;
}
/**
 * 一个**确定性**的 PRNG。
 *
 * **这不是 Python 的 MT19937** —— 只是一个在 ArkTS 里能用的、
 * 由字符串种子确定的伪随机序列（xorshift32 + 简单的 FNV-1a 种子混合）。
 *
 * 它保证：同一个种子 → 同一串数（两端各自可复现）。
 * 它**不**保证：与 Python 的 `random.Random` 给出相同的数。
 */
export class DeterministicRng {
    private state: number = 0;
    constructor(seedText: string) {
        bjccovmvo8se13.instrumentFunction(1);
        // FNV-1a 32 位哈希
        let h: number = 0x811c9dc5;
        for (let i = 0; i < seedText.length; i++) {
            bjccovmvo8se13.instrumentRegion(1, 1);
            h = h ^ seedText.charCodeAt(i);
            // h * 16777619，用位移避免精度损失
            h = (h + (h << 1) + (h << 4) + (h << 7) + (h << 8) + (h << 24)) >>> 0;
        }
        bjccovmvo8se13.instrumentRegion(1, 2);
        this.state = h === 0 ? (bjccovmvo8se13.instrumentBranch(1, 0, true), 0x9e3779b9) : (bjccovmvo8se13.instrumentBranch(1, 0, false), h);
    }
    /** [0, 1) 的浮点数。 */
    next(): number {
        bjccovmvo8se13.instrumentFunction(2);
        bjccovmvo8se13.instrumentRegion(2, 1);
        let x: number = this.state;
        x = (x ^ (x << 13)) >>> 0;
        x = (x ^ (x >>> 17)) >>> 0;
        x = (x ^ (x << 5)) >>> 0;
        this.state = x;
        return x / 4294967296;
    }
    /** [lo, hi) 的浮点数（对应 Python 的 `uniform(lo, hi)`）。 */
    uniform(lo: number, hi: number): number {
        bjccovmvo8se13.instrumentFunction(3);
        bjccovmvo8se13.instrumentRegion(3, 1);
        return lo + (hi - lo) * this.next();
    }
}
/** 一个 Agent 的竞价配置（对应 Python 的 `capability` / `base_cost` / `device_id`）。 */
export class BidConfig {
    agentId: string = '';
    deviceId: string = '';
    capability: number = 0.5;
    baseCost: number = 100;
}
/** 一次竞价的结果（对应 Python 的 `Bid`）。 */
export class Bid {
    agent_id: string = '';
    bid: number = 0;
    confidence: number = 0;
    estimated_cost: number = 0;
    reason: string = '';
}
/** 保留 6 位小数（与 Python 的 `round(x, 6)` 同义）。 */
function round6(x: number): number {
    bjccovmvo8se13.instrumentFunction(4);
    bjccovmvo8se13.instrumentRegion(4, 1);
    return Math.round(x * 1000000) / 1000000;
}
/**
 * 给出对当前任务的竞价。
 *
 * **与 Python 的 `propose_bid` 结构一致**：
 * 1. 用 `(seed, agentId, taskId)` 做种子；
 * 2. `raw_bid = clip(capability + uniform(-0.1, 0.1), 0, 1)`；
 * 3. `confidence = clip(raw_bid + uniform(-0.05, 0.05), 0, 1)`；
 * 4. 输出 `bid` / `confidence` 保留 6 位小数，`estimated_cost = baseCost`。
 *
 * **不读任务内容** —— 这正是 G3 成本优势的来源（Bid 阶段零 LLM 调用）。
 *
 * @param taskId 任务 ID
 * @param seed 随机种子（与 Python 端同义）
 * @param cfg Agent 的配置
 */
export function proposeBid(taskId: string, seed: number, cfg: BidConfig): Bid {
    bjccovmvo8se13.instrumentFunction(5);
    bjccovmvo8se13.instrumentRegion(5, 1);
    // 用 Mt19937（CPython 的精确移植）而不是自写的 xorshift32。
    // 2026-10-25 设备验证：`new Mt19937('0|agent_A|math_001').uniform(-0.1, 0.1)`
    // = 0.05069336206960781，与 Python 的 `random.Random(...).uniform(-0.1, 0.1)` **逐位相同**。
    // 所以下面的 rawBid 与 Python 端算出来的**完全一致**。
    const rng = new Mt19937(seed.toString() + '|' + cfg.agentId + '|' + taskId);
    const rawBid: number = clip(cfg.capability + rng.uniform(-BID_JITTER, BID_JITTER), 0.0, 1.0);
    const confidence: number = clip(rawBid + rng.uniform(-CONFIDENCE_JITTER, CONFIDENCE_JITTER), 0.0, 1.0);
    const out = new Bid();
    out.agent_id = cfg.agentId;
    out.bid = round6(rawBid);
    out.confidence = round6(confidence);
    out.estimated_cost = cfg.baseCost;
    out.reason = cfg.deviceId + ' 上的本地信息评估';
    return out;
}
/**
 * 从一组竞价里选出胜者 —— 对应 Python 的 Allocation 规则（按 bid 降序、同分按 agentId）。
 *
 * 平局用 `agentId` 字典序打破，保证确定性。
 */
export function allocate(bids: Array<Bid>): Bid | null {
    bjccovmvo8se13.instrumentFunction(6);
    if (bids.length === 0) {
        bjccovmvo8se13.instrumentBranch(6, 0, true);
        bjccovmvo8se13.instrumentRegion(6, 1);
        return null;
    }
    else {
        bjccovmvo8se13.instrumentBranch(6, 0, false);
    }
    let best: Bid = bids[0];
    for (let i = 1; i < bids.length; i++) {
        bjccovmvo8se13.instrumentRegion(6, 2);
        const b: Bid = bids[i];
        if (b.bid > best.bid) {
            bjccovmvo8se13.instrumentBranch(6, 1, true);
            bjccovmvo8se13.instrumentRegion(6, 3);
            best = b;
        }
        else {
            bjccovmvo8se13.instrumentBranch(6, 1, false);
            bjccovmvo8se13.instrumentRegion(6, 4);
            if (b.bid === best.bid && b.agent_id < best.agent_id) {
                bjccovmvo8se13.instrumentBranch(6, 2, true);
                bjccovmvo8se13.instrumentRegion(6, 5);
                best = b; // 平局：字典序小的赢，保证确定性
            }
            else {
                bjccovmvo8se13.instrumentBranch(6, 2, false);
            }
        }
    }
    bjccovmvo8se13.instrumentRegion(6, 6);
    return best;
}
