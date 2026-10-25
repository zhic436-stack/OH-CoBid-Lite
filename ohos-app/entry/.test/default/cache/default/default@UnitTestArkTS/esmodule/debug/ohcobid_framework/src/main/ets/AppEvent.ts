import hiAppEvent from "@ohos:hiviewdfx.hiAppEvent";
import { logE, logI } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/Log";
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
let bjccovmvo8se21 = new BjcCov({ version: "bjc v1.0.0", versionCode: 10000, path: "ohcobid-framework/src/main/ets/AppEvent.ets", hash: "6e1bce9f1a258f812593bfba69b9e25739e59a3d356236772a9a618df930e904", lineCnt: 90, count: 0, projectPath: "", projectPathHash: "abc3e1700e88ece1f74c43b47d284bd3f5ff2bc17747e00ac8eaa361c0768f54", functions: { 0: { name: "reportEvent", count: 0, regions: { 0: { startLoc: { line: 78, col: 1 }, endLoc: { line: 89, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 79, col: 3 }, endLoc: { line: 89, col: 2 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 0 }, 1: { name: "anonymous_0", count: 0, regions: { 0: { startLoc: { line: 83, col: 11 }, endLoc: { line: 85, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 84, col: 7 }, endLoc: { line: 85, col: 6 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 1 }, 2: { name: "anonymous_1", count: 0, regions: { 0: { startLoc: { line: 86, col: 12 }, endLoc: { line: 88, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 87, col: 7 }, endLoc: { line: 88, col: 6 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 2 } }, exeLine: { 0: 28, 1: 29, 2: 32, 3: 41, 4: 43, 5: 45, 6: 47, 7: 49, 8: 53, 9: 54, 10: 55, 11: 56, 12: 57, 13: 66, 14: 67, 15: 68, 16: 69, 17: 70, 18: 78, 19: 79, 20: 80, 21: 81, 22: 82, 23: 83, 24: 84, 25: 86, 26: 87 } });
/** 应用自定义事件域。必须字母开头、字母数字下划线、不以下划线结尾。 */
export const APP_EVENT_DOMAIN: string = 'OHCOBID';
/**
 * 三类业务事件名。事件名最长 48 字符，字母/数字/下划线/美元符。
 *
 * **只保留真的会被上报的三个。** 一开始写了四个（多一个 `TIMEOUT`），
 * 但实际调用点只有三处 —— 多出来的那个就是死代码，删掉。
 * 「对端联系不上」在业务上属于 **DISCONNECT**，不另设 TIMEOUT。
 */
export class OhcobidEvents {
    /** 网关启动、发现已发出（App 起来时的第一件事） */
    static readonly APP_START: string = 'OHCOBID_APP_START';
    /** 对端不可达（探测重试耗尽） */
    static readonly DISCONNECT: string = 'OHCOBID_DISCONNECT';
    /** 产生了一条 VALIDATED 的异议 */
    static readonly OBJECTION: string = 'OHCOBID_OBJECTION';
    /** 判定为 lock_disputed（有阻断级异议） */
    static readonly LOCK_DISPUTED: string = 'OHCOBID_LOCK_DISPUTED';
}
/** 事件参数载体。参数名最长 32 字符，值可为 string/number/boolean/数组。 */
export class OhcobidEventParams {
    message_id: string = '';
    device_id: string = '';
    reason: string = '';
    elapsed_ms: number = 0;
}
/**
 * `AppEventInfo` 的载体。
 *
 * **`params` 声明成 `object`** —— 与 SDK 接口逐字一致。
 * 声明成 `OhcobidEventParams` 会导致类型不匹配（第四次失败的可能原因）。
 */
export class OhcobidEventInfo {
    domain: string = APP_EVENT_DOMAIN;
    name: string = '';
    eventType: hiAppEvent.EventType = hiAppEvent.EventType.BEHAVIOR;
    params: object = new OhcobidEventParams();
}
/**
 * 上报一条业务事件。
 *
 * **失败不抛异常**：事件上报是旁路，不能因为它失败而影响主流程。
 */
export function reportEvent(name: string, params: OhcobidEventParams): void {
    bjccovmvo8se21.instrumentFunction(0);
    bjccovmvo8se21.instrumentRegion(0, 1);
    const info = new OhcobidEventInfo();
    info.name = name;
    info.params = params;
    hiAppEvent.write(info as hiAppEvent.AppEventInfo)
        .then((): void => {
        bjccovmvo8se21.instrumentFunction(1);
        bjccovmvo8se21.instrumentRegion(1, 1);
        logI('appevent', 'reported ' + name);
    })
        .catch((e: Error): void => {
        bjccovmvo8se21.instrumentFunction(2);
        bjccovmvo8se21.instrumentRegion(2, 1);
        logE('appevent', 'report ' + name + ' failed: ' + e.message);
    });
}
