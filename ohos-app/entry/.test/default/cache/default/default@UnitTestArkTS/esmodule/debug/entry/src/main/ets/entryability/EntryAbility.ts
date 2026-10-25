import UIAbility from "@ohos:app.ability.UIAbility";
import { logE, logI, BridgeServer } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/index";
import type window from "@ohos:window";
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
let bjccovmvo8sdya = new BjcCov({ version: "bjc v1.0.0", versionCode: 10000, path: "entry/src/main/ets/entryability/EntryAbility.ets", hash: "3b1e2aac630f3e0e13dd3d5987db8ffc7beabcd46009f807f82e23b23d1d8906", lineCnt: 49, count: 0, projectPath: "", projectPathHash: "abc3e1700e88ece1f74c43b47d284bd3f5ff2bc17747e00ac8eaa361c0768f54", functions: { 0: { name: "EntryAbility.onWindowStageCreate", count: 0, regions: { 0: { startLoc: { line: 25, col: 3 }, endLoc: { line: 42, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 26, col: 5 }, endLoc: { line: 42, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 0 }, 1: { name: "anonymous_0", count: 0, regions: { 0: { startLoc: { line: 26, col: 44 }, endLoc: { line: 30, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 27, col: 21 }, endLoc: { line: 29, col: 8 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 27, col: 11 }, endLoc: { line: 27, col: 19 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 1 }, 2: { name: "anonymous_1", count: 0, regions: { 0: { startLoc: { line: 36, col: 13 }, endLoc: { line: 38, col: 8 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 37, col: 9 }, endLoc: { line: 38, col: 8 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 2 }, 3: { name: "anonymous_2", count: 0, regions: { 0: { startLoc: { line: 39, col: 14 }, endLoc: { line: 41, col: 8 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 40, col: 9 }, endLoc: { line: 41, col: 8 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 3 }, 4: { name: "EntryAbility.onDestroy", count: 0, regions: { 0: { startLoc: { line: 44, col: 3 }, endLoc: { line: 47, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 45, col: 5 }, endLoc: { line: 47, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 4 } }, exeLine: { 0: 17, 1: 18, 2: 19, 3: 21, 4: 23, 5: 25, 6: 26, 7: 27, 8: 28, 9: 33, 10: 34, 11: 35, 12: 36, 13: 37, 14: 39, 15: 40, 16: 44, 17: 45, 18: 46 } });
export default class EntryAbility extends UIAbility {
    /** 网关实例。放在 Ability 上，跟着 Ability 的生命周期走。 */
    private bridge: BridgeServer | null = null;
    onWindowStageCreate(windowStage: window.WindowStage): void {
        bjccovmvo8sdya.instrumentFunction(0);
        bjccovmvo8sdya.instrumentRegion(0, 1);
        windowStage.loadContent('pages/Index', (err) => {
            bjccovmvo8sdya.instrumentFunction(1);
            if (err.code) {
                bjccovmvo8sdya.instrumentBranch(1, 0, true);
                bjccovmvo8sdya.instrumentRegion(1, 1);
                logE('ability', `loadContent failed: ${JSON.stringify(err)}`);
            }
            else {
                bjccovmvo8sdya.instrumentBranch(1, 0, false);
            }
        });
        // 网关自动启动（不阻塞 UI）
        const server = new BridgeServer(this.context);
        this.bridge = server;
        server.start()
            .then((): void => {
            bjccovmvo8sdya.instrumentFunction(2);
            bjccovmvo8sdya.instrumentRegion(2, 1);
            logI('ability', 'bridge auto-start OK');
        })
            .catch((e: Error): void => {
            bjccovmvo8sdya.instrumentFunction(3);
            bjccovmvo8sdya.instrumentRegion(3, 1);
            logE('ability', 'bridge auto-start failed: ' + e.message);
        });
    }
    onDestroy(): void {
        bjccovmvo8sdya.instrumentFunction(4);
        bjccovmvo8sdya.instrumentRegion(4, 1);
        logI('ability', 'EntryAbility onDestroy');
        this.bridge = null;
    }
}
