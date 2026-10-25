import hilog from "@ohos:hilog";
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
let bjccovmvo8se1d = new BjcCov({ version: "bjc v1.0.0", versionCode: 10000, path: "ohcobid-framework/src/main/ets/Log.ets", hash: "1cfce8ec568900a86375237469dc6cc573d41f5f5a12d85009bbab867ec4587b", lineCnt: 32, count: 0, projectPath: "", projectPathHash: "abc3e1700e88ece1f74c43b47d284bd3f5ff2bc17747e00ac8eaa361c0768f54", functions: { 0: { name: "logE", count: 0, regions: { 0: { startLoc: { line: 20, col: 1 }, endLoc: { line: 22, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 21, col: 3 }, endLoc: { line: 22, col: 2 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 0 }, 1: { name: "logI", count: 0, regions: { 0: { startLoc: { line: 25, col: 1 }, endLoc: { line: 27, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 26, col: 3 }, endLoc: { line: 27, col: 2 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 1 }, 2: { name: "logW", count: 0, regions: { 0: { startLoc: { line: 30, col: 1 }, endLoc: { line: 32, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 31, col: 3 }, endLoc: { line: 32, col: 2 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 2 } }, exeLine: { 0: 14, 1: 17, 2: 20, 3: 21, 4: 25, 5: 26, 6: 30, 7: 31 } });
/** 业务域，按 `hilog -x | grep C0B1` 可过滤 */
export const LOG_DOMAIN: number = 0xC0B1;
/** 错误日志 */
export function logE(tag: string, msg: string): void {
    bjccovmvo8se1d.instrumentFunction(0);
    bjccovmvo8se1d.instrumentRegion(0, 1);
    hilog.error(LOG_DOMAIN, tag, '%{public}s', msg);
}
/** 信息日志 */
export function logI(tag: string, msg: string): void {
    bjccovmvo8se1d.instrumentFunction(1);
    bjccovmvo8se1d.instrumentRegion(1, 1);
    hilog.info(LOG_DOMAIN, tag, '%{public}s', msg);
}
/** 警告日志 */
export function logW(tag: string, msg: string): void {
    bjccovmvo8se1d.instrumentFunction(2);
    bjccovmvo8se1d.instrumentRegion(2, 1);
    hilog.warn(LOG_DOMAIN, tag, '%{public}s', msg);
}
