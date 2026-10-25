import abilityConnectionManager from "@ohos:distributedsched.abilityConnectionManager";
import distributedDeviceManager from "@ohos:distributedDeviceManager";
import { logE, logI } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/Log";
import socket from "@ohos:net.socket";
import type { BusinessError } from "@ohos:base";
import util from "@ohos:util";
import { proposeBid, allocate, BidConfig, Bid } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/Bidding";
import { VdrObjection, ObjectionStatus } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/VdrStateMachine";
import { reportEvent, OhcobidEvents, OhcobidEventParams } from "@bundle:com.ohcobid.lite.terminal/entry@ohcobid_framework/ets/AppEvent";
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
let bjccovmvo8sdyp = new BjcCov({ version: "bjc v1.0.0", versionCode: 10000, path: "ohcobid-framework/src/main/ets/DSoftBusGateway.ets", hash: "fff7c93ba171fa1a189e4f5ba0bfaaf85145919e656f72a831f8c79acadcffc0", lineCnt: 844, count: 0, projectPath: "", projectPathHash: "abc3e1700e88ece1f74c43b47d284bd3f5ff2bc17747e00ac8eaa361c0768f54", functions: { 0: { name: "encodeFrame", count: 0, regions: { 0: { startLoc: { line: 111, col: 1 }, endLoc: { line: 120, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 114, col: 3 }, endLoc: { line: 120, col: 2 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 0 }, 1: { name: "feed", count: 0, regions: { 0: { startLoc: { line: 131, col: 3 }, endLoc: { line: 159, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 139, col: 5 }, endLoc: { line: 155, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 146, col: 37 }, endLoc: { line: 148, col: 8 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 149, col: 48 }, endLoc: { line: 151, col: 8 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 157, col: 5 }, endLoc: { line: 159, col: 4 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 152, col: 7 }, endLoc: { line: 155, col: 6 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 146, col: 11 }, endLoc: { line: 146, col: 35 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 149, col: 11 }, endLoc: { line: 149, col: 46 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 1 }, 2: { name: "anonymous_0", count: 0, regions: { 0: { startLoc: { line: 168, col: 28 }, endLoc: { line: 168, col: 38 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 2 }, 3: { name: "DeviceRoster.setOnDeviceChange", count: 0, regions: { 0: { startLoc: { line: 171, col: 3 }, endLoc: { line: 173, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 172, col: 5 }, endLoc: { line: 173, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 3 }, 4: { name: "anonymous_1", count: 0, regions: { 0: { startLoc: { line: 171, col: 25 }, endLoc: { line: 171, col: 35 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 4 }, 5: { name: "DeviceRoster.init", count: 0, regions: { 0: { startLoc: { line: 178, col: 3 }, endLoc: { line: 218, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 179, col: 5 }, endLoc: { line: 218, col: 4 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 186, col: 9 }, endLoc: { line: 193, col: 8 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 5 }, 6: { name: "anonymous_2", count: 0, regions: { 0: { startLoc: { line: 183, col: 7 }, endLoc: { line: 193, col: 8 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 6 }, 7: { name: "anonymous_3", count: 0, regions: { 0: { startLoc: { line: 200, col: 7 }, endLoc: { line: 216, col: 8 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 205, col: 37 }, endLoc: { line: 213, col: 10 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 215, col: 43 }, endLoc: { line: 215, col: 69 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 205, col: 13 }, endLoc: { line: 205, col: 35 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 215, col: 13 }, endLoc: { line: 215, col: 41 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 7 }, 8: { name: "DeviceRoster.startDiscovering", count: 0, regions: { 0: { startLoc: { line: 221, col: 3 }, endLoc: { line: 242, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 222, col: 32 }, endLoc: { line: 224, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 230, col: 5 }, endLoc: { line: 242, col: 4 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 222, col: 9 }, endLoc: { line: 222, col: 30 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 8 }, 9: { name: "DeviceRoster.stopDiscovering", count: 0, regions: { 0: { startLoc: { line: 244, col: 3 }, endLoc: { line: 246, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 245, col: 5 }, endLoc: { line: 246, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 9 }, 10: { name: "DeviceRoster.bind", count: 0, regions: { 0: { startLoc: { line: 249, col: 3 }, endLoc: { line: 277, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 250, col: 5 }, endLoc: { line: 277, col: 4 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 259, col: 7 }, endLoc: { line: 276, col: 6 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 254, col: 9 }, endLoc: { line: 255, col: 8 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 274, col: 9 }, endLoc: { line: 275, col: 8 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 262, col: 11 }, endLoc: { line: 263, col: 10 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 10 }, 11: { name: "anonymous_4", count: 0, regions: { 0: { startLoc: { line: 250, col: 30 }, endLoc: { line: 276, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 252, col: 29 }, endLoc: { line: 255, col: 8 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 252, col: 11 }, endLoc: { line: 252, col: 27 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 11 }, 12: { name: "anonymous_5", count: 0, regions: { 0: { startLoc: { line: 250, col: 40 }, endLoc: { line: 250, col: 50 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 12 }, 13: { name: "anonymous_6", count: 0, regions: { 0: { startLoc: { line: 250, col: 60 }, endLoc: { line: 250, col: 78 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 13 }, 14: { name: "anonymous_7", count: 0, regions: { 0: { startLoc: { line: 259, col: 53 }, endLoc: { line: 275, col: 8 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 260, col: 18 }, endLoc: { line: 263, col: 10 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 265, col: 37 }, endLoc: { line: 273, col: 10 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 260, col: 13 }, endLoc: { line: 260, col: 16 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 265, col: 13 }, endLoc: { line: 265, col: 35 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 14 }, 15: { name: "DeviceRoster.snapshot", count: 0, regions: { 0: { startLoc: { line: 279, col: 3 }, endLoc: { line: 281, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 280, col: 5 }, endLoc: { line: 281, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 15 }, 16: { name: "DeviceRoster.isTrusted", count: 0, regions: { 0: { startLoc: { line: 283, col: 3 }, endLoc: { line: 286, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 284, col: 5 }, endLoc: { line: 286, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 16 }, 17: { name: "DeviceRoster.release", count: 0, regions: { 0: { startLoc: { line: 288, col: 3 }, endLoc: { line: 291, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 289, col: 5 }, endLoc: { line: 291, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 17 }, 18: { name: "anonymous_8", count: 0, regions: { 0: { startLoc: { line: 304, col: 22 }, endLoc: { line: 304, col: 73 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 18 }, 19: { name: "SessionHub.constructor", count: 0, regions: { 0: { startLoc: { line: 306, col: 3 }, endLoc: { line: 308, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 307, col: 5 }, endLoc: { line: 308, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 19 }, 20: { name: "anonymous_9", count: 0, regions: { 0: { startLoc: { line: 306, col: 26 }, endLoc: { line: 306, col: 77 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 20 }, 21: { name: "SessionHub.open", count: 0, regions: { 0: { startLoc: { line: 311, col: 3 }, endLoc: { line: 357, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 313, col: 33 }, endLoc: { line: 315, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 317, col: 5 }, endLoc: { line: 357, col: 4 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 313, col: 9 }, endLoc: { line: 313, col: 31 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 21 }, 22: { name: "anonymous_10", count: 0, regions: { 0: { startLoc: { line: 344, col: 7 }, endLoc: { line: 349, col: 8 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 346, col: 36 }, endLoc: { line: 348, col: 10 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 346, col: 13 }, endLoc: { line: 346, col: 34 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 22 }, 23: { name: "anonymous_11", count: 0, regions: { 0: { startLoc: { line: 350, col: 58 }, endLoc: { line: 352, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 351, col: 7 }, endLoc: { line: 352, col: 6 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 23 }, 24: { name: "SessionHub.send", count: 0, regions: { 0: { startLoc: { line: 365, col: 3 }, endLoc: { line: 378, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 367, col: 34 }, endLoc: { line: 369, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 370, col: 9 }, endLoc: { line: 373, col: 6 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 373, col: 7 }, endLoc: { line: 377, col: 6 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 367, col: 9 }, endLoc: { line: 367, col: 32 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 24 }, 25: { name: "SessionHub.hasSession", count: 0, regions: { 0: { startLoc: { line: 380, col: 3 }, endLoc: { line: 382, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 381, col: 5 }, endLoc: { line: 382, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 25 }, 26: { name: "SessionHub.closeAll", count: 0, regions: { 0: { startLoc: { line: 384, col: 3 }, endLoc: { line: 395, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 387, col: 5 }, endLoc: { line: 395, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 26 }, 27: { name: "anonymous_12", count: 0, regions: { 0: { startLoc: { line: 387, col: 27 }, endLoc: { line: 393, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 388, col: 11 }, endLoc: { line: 390, col: 8 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 390, col: 9 }, endLoc: { line: 392, col: 8 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 27 }, 28: { name: "BridgeServer.constructor", count: 0, regions: { 0: { startLoc: { line: 417, col: 3 }, endLoc: { line: 422, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 418, col: 5 }, endLoc: { line: 422, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 28 }, 29: { name: "anonymous_13", count: 0, regions: { 0: { startLoc: { line: 419, col: 31 }, endLoc: { line: 421, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 420, col: 7 }, endLoc: { line: 421, col: 6 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 29 }, 30: { name: "start", count: 0, regions: { 0: { startLoc: { line: 424, col: 3 }, endLoc: { line: 476, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 429, col: 9 }, endLoc: { line: 431, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 431, col: 7 }, endLoc: { line: 433, col: 6 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 434, col: 9 }, endLoc: { line: 436, col: 6 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 436, col: 7 }, endLoc: { line: 438, col: 6 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 440, col: 5 }, endLoc: { line: 476, col: 4 }, count: 0, ignored: 0 }, 6: { startLoc: { line: 449, col: 7 }, endLoc: { line: 475, col: 6 }, count: 0, ignored: 0 }, 7: { startLoc: { line: 462, col: 11 }, endLoc: { line: 464, col: 10 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 30 }, 31: { name: "anonymous_14", count: 0, regions: { 0: { startLoc: { line: 444, col: 26 }, endLoc: { line: 475, col: 6 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 31 }, 32: { name: "anonymous_15", count: 0, regions: { 0: { startLoc: { line: 451, col: 28 }, endLoc: { line: 470, col: 8 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 453, col: 35 }, endLoc: { line: 455, col: 10 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 457, col: 13 }, endLoc: { line: 459, col: 10 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 459, col: 11 }, endLoc: { line: 464, col: 10 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 465, col: 9 }, endLoc: { line: 469, col: 10 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 453, col: 13 }, endLoc: { line: 453, col: 33 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 32 }, 33: { name: "anonymous_16", count: 0, regions: { 0: { startLoc: { line: 466, col: 49 }, endLoc: { line: 468, col: 12 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 467, col: 13 }, endLoc: { line: 468, col: 12 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 33 }, 34: { name: "anonymous_17", count: 0, regions: { 0: { startLoc: { line: 472, col: 26 }, endLoc: { line: 474, col: 8 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 473, col: 9 }, endLoc: { line: 474, col: 8 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 34 }, 35: { name: "handleFrame", count: 0, regions: { 0: { startLoc: { line: 479, col: 3 }, endLoc: { line: 716, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 485, col: 27 }, endLoc: { line: 511, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 513, col: 30 }, endLoc: { line: 516, col: 6 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 517, col: 29 }, endLoc: { line: 543, col: 6 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 545, col: 31 }, endLoc: { line: 567, col: 6 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 552, col: 11 }, endLoc: { line: 560, col: 8 }, count: 0, ignored: 0 }, 6: { startLoc: { line: 560, col: 9 }, endLoc: { line: 565, col: 8 }, count: 0, ignored: 0 }, 7: { startLoc: { line: 570, col: 36 }, endLoc: { line: 695, col: 6 }, count: 0, ignored: 0 }, 8: { startLoc: { line: 597, col: 7 }, endLoc: { line: 617, col: 8 }, count: 0, ignored: 0 }, 9: { startLoc: { line: 598, col: 13 }, endLoc: { line: 608, col: 10 }, count: 0, ignored: 0 }, 10: { startLoc: { line: 608, col: 11 }, endLoc: { line: 610, col: 10 }, count: 0, ignored: 0 }, 11: { startLoc: { line: 601, col: 28 }, endLoc: { line: 606, col: 12 }, count: 0, ignored: 0 }, 12: { startLoc: { line: 612, col: 26 }, endLoc: { line: 616, col: 10 }, count: 0, ignored: 0 }, 13: { startLoc: { line: 618, col: 29 }, endLoc: { line: 620, col: 8 }, count: 0, ignored: 0 }, 14: { startLoc: { line: 640, col: 20 }, endLoc: { line: 640, col: 32 }, count: 0, ignored: 0 }, 15: { startLoc: { line: 641, col: 20 }, endLoc: { line: 641, col: 32 }, count: 0, ignored: 0 }, 16: { startLoc: { line: 652, col: 29 }, endLoc: { line: 654, col: 8 }, count: 0, ignored: 0 }, 17: { startLoc: { line: 654, col: 14 }, endLoc: { line: 656, col: 8 }, count: 0, ignored: 0 }, 18: { startLoc: { line: 672, col: 40 }, endLoc: { line: 675, col: 8 }, count: 0, ignored: 0 }, 19: { startLoc: { line: 675, col: 14 }, endLoc: { line: 681, col: 8 }, count: 0, ignored: 0 }, 20: { startLoc: { line: 678, col: 43 }, endLoc: { line: 680, col: 10 }, count: 0, ignored: 0 }, 21: { startLoc: { line: 698, col: 26 }, endLoc: { line: 700, col: 6 }, count: 0, ignored: 0 }, 22: { startLoc: { line: 710, col: 74 }, endLoc: { line: 712, col: 6 }, count: 0, ignored: 0 }, 23: { startLoc: { line: 713, col: 5 }, endLoc: { line: 716, col: 4 }, count: 0, ignored: 0 }, 24: { startLoc: { line: 566, col: 7 }, endLoc: { line: 567, col: 6 }, count: 0, ignored: 0 }, 25: { startLoc: { line: 683, col: 7 }, endLoc: { line: 695, col: 6 }, count: 0, ignored: 0 }, 26: { startLoc: { line: 607, col: 11 }, endLoc: { line: 608, col: 10 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 485, col: 9 }, endLoc: { line: 485, col: 25 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 513, col: 9 }, endLoc: { line: 513, col: 28 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 2: { startLoc: { line: 517, col: 9 }, endLoc: { line: 517, col: 27 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 3: { startLoc: { line: 545, col: 9 }, endLoc: { line: 545, col: 29 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 4: { startLoc: { line: 570, col: 9 }, endLoc: { line: 570, col: 34 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 5: { startLoc: { line: 601, col: 15 }, endLoc: { line: 601, col: 26 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 6: { startLoc: { line: 612, col: 13 }, endLoc: { line: 612, col: 24 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 7: { startLoc: { line: 618, col: 11 }, endLoc: { line: 618, col: 27 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 8: { startLoc: { line: 629, col: 27 }, endLoc: { line: 629, col: 59 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 9: { startLoc: { line: 630, col: 26 }, endLoc: { line: 630, col: 77 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 10: { startLoc: { line: 640, col: 11 }, endLoc: { line: 640, col: 18 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 11: { startLoc: { line: 641, col: 11 }, endLoc: { line: 641, col: 18 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 12: { startLoc: { line: 652, col: 11 }, endLoc: { line: 652, col: 27 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 13: { startLoc: { line: 655, col: 20 }, endLoc: { line: 655, col: 54 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 14: { startLoc: { line: 659, col: 57 }, endLoc: { line: 659, col: 87 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 15: { startLoc: { line: 672, col: 11 }, endLoc: { line: 672, col: 38 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 16: { startLoc: { line: 678, col: 13 }, endLoc: { line: 678, col: 41 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 17: { startLoc: { line: 698, col: 9 }, endLoc: { line: 698, col: 24 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 18: { startLoc: { line: 710, col: 9 }, endLoc: { line: 710, col: 72 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 19: { startLoc: { line: 713, col: 64 }, endLoc: { line: 713, col: 85 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 35 }, 36: { name: "anonymous_18", count: 0, regions: { 0: { startLoc: { line: 613, col: 35 }, endLoc: { line: 615, col: 12 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 614, col: 13 }, endLoc: { line: 615, col: 12 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 36 }, 37: { name: "anonymous_19", count: 0, regions: { 0: { startLoc: { line: 613, col: 45 }, endLoc: { line: 613, col: 55 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 37 }, 38: { name: "anonymous_20", count: 0, regions: { 0: { startLoc: { line: 614, col: 24 }, endLoc: { line: 614, col: 50 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 614, col: 38 }, endLoc: { line: 614, col: 50 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 38 }, 39: { name: "onInboundFromDevice", count: 0, regions: { 0: { startLoc: { line: 719, col: 3 }, endLoc: { line: 748, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 722, col: 31 }, endLoc: { line: 724, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 727, col: 9 }, endLoc: { line: 729, col: 6 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 729, col: 7 }, endLoc: { line: 732, col: 6 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 734, col: 5 }, endLoc: { line: 747, col: 6 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 735, col: 42 }, endLoc: { line: 737, col: 8 }, count: 0, ignored: 0 }, 6: { startLoc: { line: 741, col: 33 }, endLoc: { line: 746, col: 8 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 722, col: 9 }, endLoc: { line: 722, col: 29 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 735, col: 11 }, endLoc: { line: 735, col: 40 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 2: { startLoc: { line: 741, col: 11 }, endLoc: { line: 741, col: 31 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 39 }, 40: { name: "BridgeServer.forgetClient", count: 0, regions: { 0: { startLoc: { line: 750, col: 3 }, endLoc: { line: 759, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 752, col: 5 }, endLoc: { line: 759, col: 4 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 755, col: 9 }, endLoc: { line: 756, col: 8 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 40 }, 41: { name: "anonymous_21", count: 0, regions: { 0: { startLoc: { line: 752, col: 26 }, endLoc: { line: 757, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 753, col: 47 }, endLoc: { line: 756, col: 8 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 753, col: 11 }, endLoc: { line: 753, col: 45 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 41 }, 42: { name: "probePeerAsync", count: 0, regions: { 0: { startLoc: { line: 767, col: 3 }, endLoc: { line: 804, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 770, col: 5 }, endLoc: { line: 804, col: 4 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 803, col: 12 }, endLoc: { line: 803, col: 39 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 42 }, 43: { name: "anonymous_22", count: 0, regions: { 0: { startLoc: { line: 773, col: 23 }, endLoc: { line: 784, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 774, col: 11 }, endLoc: { line: 781, col: 8 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 781, col: 9 }, endLoc: { line: 783, col: 8 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 776, col: 9 }, endLoc: { line: 780, col: 10 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 777, col: 50 }, endLoc: { line: 779, col: 12 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 777, col: 15 }, endLoc: { line: 777, col: 48 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 43 }, 44: { name: "anonymous_23", count: 0, regions: { 0: { startLoc: { line: 795, col: 29 }, endLoc: { line: 797, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 796, col: 7 }, endLoc: { line: 797, col: 6 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 44 }, 45: { name: "anonymous_24", count: 0, regions: { 0: { startLoc: { line: 795, col: 39 }, endLoc: { line: 795, col: 49 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 45 }, 46: { name: "anonymous_25", count: 0, regions: { 0: { startLoc: { line: 796, col: 18 }, endLoc: { line: 796, col: 44 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 796, col: 32 }, endLoc: { line: 796, col: 44 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 46 }, 47: { name: "BridgeServer.reply", count: 0, regions: { 0: { startLoc: { line: 807, col: 3 }, endLoc: { line: 811, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 808, col: 5 }, endLoc: { line: 811, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 47 }, 48: { name: "anonymous_26", count: 0, regions: { 0: { startLoc: { line: 808, col: 55 }, endLoc: { line: 810, col: 6 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 809, col: 7 }, endLoc: { line: 810, col: 6 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 48 }, 49: { name: "BridgeServer.devicesSummary", count: 0, regions: { 0: { startLoc: { line: 818, col: 3 }, endLoc: { line: 830, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 820, col: 28 }, endLoc: { line: 822, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 824, col: 5 }, endLoc: { line: 828, col: 6 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 829, col: 5 }, endLoc: { line: 830, col: 4 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 820, col: 9 }, endLoc: { line: 820, col: 26 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 827, col: 12 }, endLoc: { line: 827, col: 33 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 49 }, 50: { name: "BridgeServer.setOnDeviceChange", count: 0, regions: { 0: { startLoc: { line: 833, col: 3 }, endLoc: { line: 835, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 834, col: 5 }, endLoc: { line: 835, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 50 }, 51: { name: "anonymous_27", count: 0, regions: { 0: { startLoc: { line: 833, col: 25 }, endLoc: { line: 833, col: 35 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 51 }, 52: { name: "BridgeServer.stop", count: 0, regions: { 0: { startLoc: { line: 837, col: 3 }, endLoc: { line: 840, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 838, col: 5 }, endLoc: { line: 840, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 52 } }, exeLine: { 0: 32, 1: 33, 2: 34, 3: 35, 4: 36, 5: 37, 6: 38, 7: 40, 8: 43, 9: 44, 10: 45, 11: 57, 12: 58, 13: 59, 14: 60, 15: 61, 16: 62, 17: 65, 18: 66, 19: 67, 20: 69, 21: 70, 22: 71, 23: 74, 24: 75, 25: 76, 26: 77, 27: 78, 28: 79, 29: 80, 30: 82, 31: 83, 32: 84, 33: 85, 34: 86, 35: 88, 36: 90, 37: 93, 38: 95, 39: 97, 40: 99, 41: 111, 42: 114, 43: 115, 44: 116, 45: 117, 46: 118, 47: 119, 48: 128, 49: 129, 50: 131, 51: 133, 52: 134, 53: 135, 54: 137, 55: 138, 56: 139, 57: 140, 58: 141, 59: 142, 60: 143, 61: 145, 62: 146, 63: 147, 64: 149, 65: 150, 66: 152, 67: 153, 68: 154, 69: 157, 70: 158, 71: 166, 72: 168, 73: 171, 74: 172, 75: 175, 76: 176, 77: 178, 78: 179, 79: 181, 80: 182, 81: 183, 82: 184, 83: 186, 84: 187, 85: 188, 86: 189, 87: 190, 88: 191, 89: 196, 90: 197, 91: 200, 92: 204, 93: 205, 94: 206, 95: 207, 96: 208, 97: 209, 98: 210, 99: 211, 100: 215, 101: 221, 102: 222, 103: 223, 104: 230, 105: 231, 106: 236, 107: 237, 108: 238, 109: 239, 110: 240, 111: 241, 112: 244, 113: 245, 114: 249, 115: 250, 116: 251, 117: 252, 118: 253, 119: 254, 120: 259, 121: 260, 122: 261, 123: 262, 124: 264, 125: 265, 126: 266, 127: 267, 128: 268, 129: 269, 130: 270, 131: 271, 132: 274, 133: 279, 134: 280, 135: 283, 136: 284, 137: 285, 138: 288, 139: 289, 140: 290, 141: 301, 142: 302, 143: 304, 144: 306, 145: 307, 146: 311, 147: 312, 148: 313, 149: 314, 150: 317, 151: 318, 152: 319, 153: 320, 154: 321, 155: 327, 156: 329, 157: 330, 158: 331, 159: 332, 160: 333, 161: 343, 162: 344, 163: 345, 164: 346, 165: 347, 166: 350, 167: 351, 168: 354, 169: 355, 170: 356, 171: 365, 172: 366, 173: 367, 174: 368, 175: 370, 176: 371, 177: 372, 178: 373, 179: 374, 180: 375, 181: 376, 182: 380, 183: 381, 184: 384, 185: 387, 186: 388, 187: 389, 188: 390, 189: 391, 190: 394, 191: 407, 192: 408, 193: 410, 194: 411, 195: 413, 196: 414, 197: 415, 198: 417, 199: 418, 200: 419, 201: 420, 202: 424, 203: 429, 204: 430, 205: 431, 206: 432, 207: 434, 208: 435, 209: 436, 210: 437, 211: 440, 212: 442, 213: 444, 214: 448, 215: 449, 216: 451, 217: 452, 218: 453, 219: 454, 220: 456, 221: 457, 222: 458, 223: 459, 224: 461, 225: 462, 226: 463, 227: 465, 228: 466, 229: 467, 230: 472, 231: 473, 232: 479, 233: 480, 234: 481, 235: 482, 236: 483, 237: 485, 238: 486, 239: 487, 240: 509, 241: 510, 242: 513, 243: 514, 244: 515, 245: 517, 246: 521, 247: 522, 248: 523, 249: 524, 250: 525, 251: 526, 252: 527, 253: 528, 254: 529, 255: 530, 256: 531, 257: 532, 258: 533, 259: 534, 260: 535, 261: 536, 262: 537, 263: 538, 264: 539, 265: 541, 266: 542, 267: 545, 268: 547, 269: 548, 270: 549, 271: 550, 272: 551, 273: 552, 274: 553, 275: 554, 276: 555, 277: 556, 278: 557, 279: 559, 280: 560, 281: 561, 282: 562, 283: 563, 284: 564, 285: 566, 286: 570, 287: 571, 288: 578, 289: 579, 290: 580, 291: 581, 292: 582, 293: 583, 294: 586, 295: 587, 296: 588, 297: 589, 298: 590, 299: 591, 300: 595, 301: 596, 302: 597, 303: 598, 304: 599, 305: 600, 306: 601, 307: 602, 308: 603, 309: 604, 310: 605, 311: 607, 312: 608, 313: 609, 314: 611, 315: 612, 316: 613, 317: 614, 318: 618, 319: 619, 320: 623, 321: 624, 322: 625, 323: 626, 324: 627, 325: 628, 326: 629, 327: 630, 328: 633, 329: 634, 330: 635, 331: 636, 332: 637, 333: 638, 334: 639, 335: 640, 336: 641, 337: 642, 338: 643, 339: 644, 340: 647, 341: 651, 342: 652, 343: 653, 344: 654, 345: 655, 346: 657, 347: 658, 348: 659, 349: 660, 350: 667, 351: 668, 352: 669, 353: 670, 354: 671, 355: 672, 356: 674, 357: 675, 358: 677, 359: 678, 360: 679, 361: 683, 362: 684, 363: 685, 364: 686, 365: 687, 366: 688, 367: 689, 368: 690, 369: 691, 370: 693, 371: 694, 372: 698, 373: 699, 374: 702, 375: 703, 376: 704, 377: 705, 378: 709, 379: 710, 380: 711, 381: 713, 382: 714, 383: 715, 384: 719, 385: 720, 386: 721, 387: 722, 388: 723, 389: 726, 390: 727, 391: 728, 392: 729, 393: 730, 394: 731, 395: 734, 396: 735, 397: 736, 398: 738, 399: 739, 400: 740, 401: 741, 402: 742, 403: 743, 404: 744, 405: 745, 406: 750, 407: 752, 408: 753, 409: 754, 410: 755, 411: 758, 412: 767, 413: 768, 414: 769, 415: 770, 416: 771, 417: 772, 418: 773, 419: 774, 420: 775, 421: 776, 422: 777, 423: 778, 424: 781, 425: 782, 426: 785, 427: 786, 428: 787, 429: 788, 430: 789, 431: 790, 432: 791, 433: 792, 434: 794, 435: 795, 436: 796, 437: 798, 438: 803, 439: 807, 440: 808, 441: 809, 442: 818, 443: 819, 444: 820, 445: 821, 446: 823, 447: 824, 448: 825, 449: 826, 450: 827, 451: 829, 452: 833, 453: 834, 454: 837, 455: 838, 456: 839, 457: 843 } });
/** 设备状态变化事件的载荷（ArkTS 不允许内联对象类型，必须显式声明）。 */
interface IDeviceStateEvent {
    action: number;
    device: distributedDeviceManager.DeviceBasicInfo;
}
/**
 * 桥接回包的统一类型。
 *
 * **为什么要有**：ArkTS 的 `arkts-no-untyped-obj-literals` 要求传给函数的对象字面量
 * 必须对应**显式声明的 interface**，`Record<string, ESObject>` 这种工具类型不算。
 * 原写法 `reply(client, { kind: 'devices', ... })` 在 hvigor 编译时直接报错
 * （该文件此前从未被类型检查过）。
 */
/** 一条协商消息的载荷。 */
export interface MessageBody {
    message_id?: string;
    sender?: string;
    receiver?: string;
    kind?: string;
    payload?: string;
}
interface DeviceSnapshot {
    device_id: string;
    device_name: string;
    /** 真 API 里 DeviceBasicInfo.deviceType 是 string（见 .d.ts:62） */
    device_type: string;
    network_id: string;
    trusted: boolean;
}
export interface ReplyFrame {
    kind: string;
    message_id?: string;
    ok?: boolean;
    from?: string;
    devices?: DeviceSnapshot[];
    message?: MessageBody;
    // 协商消息里会用到的业务字段（端侧演示页会传它们）
    vdr?: string;
    task?: string;
    claim?: string;
    evidence?: string;
    session_port?: number;
    /** deliver 帧专用：任务种子 */
    seed?: number;
    /** deliver 帧专用：本机用哪个 agent 身份计算 */
    agent?: string;
}
const BRIDGE_PORT: number = 9527;
// 与 AppScope/app.json5 的真实 bundleName 保持一致——包名不匹配会让跨设备拉起直接失败
const BUNDLE_NAME: string = 'com.ohcobid.lite.terminal';
/** 必须与 Python 侧 `MAX_FRAME_BYTES` 一致 */
const MAX_FRAME_BYTES: number = 1 << 20;
/** 会话名，用于 createAbilityConnectionSession */
const SESSION_NAME: string = 'ohcobid-coord';
// ============================================================ A. 分帧
// 本段是纯算法，与 DSoftBus 无关，因此**可以在没有设备的情况下被验证**。
// `tests/test_dsoftbus_framing.py` 用等价的 Python 实现交叉验证同一套规格。
/**
 * 编码为 `[4 字节大端长度][UTF-8 JSON]`。
 *
 * 字节序写错的话，对端会把长度读成一个天文数字然后卡死——
 * 这是跨语言协议里最常见也最难查的一类错。
 */
function encodeFrame(payload: ReplyFrame): ArrayBuffer {
    bjccovmvo8sdyp.instrumentFunction(0);
    bjccovmvo8sdyp.instrumentRegion(0, 1);
    // 【已修正】原写法 `new util.TextEncoder().encodeInto(str)` 参数是错的：
    //   ArkTS 的 encodeInto 需要 (input, dest) 两个参数；单参数编码应当用 encode()。
    const body: Uint8Array = new util.TextEncoder().encode(JSON.stringify(payload));
    const frame: ArrayBuffer = new ArrayBuffer(4 + body.length);
    const view: DataView = new DataView(frame);
    view.setUint32(0, body.length, false); // false = 大端
    new Uint8Array(frame, 4).set(body);
    return frame;
}
/**
 * 从字节流里切出完整帧，未完成的部分留在 `carry` 里等下次。
 *
 * TCP 不保证"一次发送 = 一次接收"，也不保证"一帧只到达一次"。
 * 少了这个残留缓冲，长消息必然被截断，而故障表现是**偶发解析失败**，极难定位。
 */
class FrameReader {
    private carry: Uint8Array = new Uint8Array(0);
    feed(chunk: Uint8Array): Array<Record<string, any>> {
        bjccovmvo8sdyp.instrumentFunction(1);
        // 把上次残留与新数据拼起来
        const merged: Uint8Array = new Uint8Array(this.carry.length + chunk.length);
        merged.set(this.carry);
        merged.set(chunk, this.carry.length);
        const frames: Array<Record<string, any>> = [];
        let offset: number = 0;
        while (merged.length - offset >= 4) {
            bjccovmvo8sdyp.instrumentRegion(1, 1);
            const view: DataView = new DataView(merged.buffer, merged.byteOffset + offset, merged.length - offset);
            const length: number = view.getUint32(0, false);
            if (length > MAX_FRAME_BYTES) {
                bjccovmvo8sdyp.instrumentBranch(1, 0, true);
                bjccovmvo8sdyp.instrumentRegion(1, 2);
                throw new Error(`帧长度非法: ${length}`);
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(1, 0, false);
            }
            if (merged.length - offset - 4 < length) {
                bjccovmvo8sdyp.instrumentBranch(1, 1, true);
                bjccovmvo8sdyp.instrumentRegion(1, 3);
                break; // 半包：等后续数据
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(1, 1, false);
            }
            bjccovmvo8sdyp.instrumentRegion(1, 5);
            const body: Uint8Array = merged.subarray(offset + 4, offset + 4 + length);
            frames.push(JSON.parse(new util.TextDecoder().decode(body)) as Record<string, any>);
            offset += 4 + length;
        }
        bjccovmvo8sdyp.instrumentRegion(1, 4);
        // 只保留未消费的部分。注意必须 copy：subarray 是视图，原 buffer 仍被引用。
        this.carry = merged.slice(offset);
        return frames;
    }
}
// ============================================================ B. 设备发现与信任
/** 对应 Python 侧 `DeviceInfo`。`trusted` 是「看得见」与「能通信」的分界。 */
class DeviceRoster {
    /** 设备列表变化时的回调（C-13 实时刷新）。 */
    private deviceChangeCb: (() => void) | null = null;
    /** 注册设备变化回调。 */
    setOnDeviceChange(cb: () => void): void {
        bjccovmvo8sdyp.instrumentFunction(3);
        bjccovmvo8sdyp.instrumentRegion(3, 1);
        this.deviceChangeCb = cb;
    }
    private manager: distributedDeviceManager.DeviceManager | null = null;
    private visible: Map<string, DeviceSnapshot> = new Map();
    init(): void {
        bjccovmvo8sdyp.instrumentFunction(5);
        bjccovmvo8sdyp.instrumentRegion(5, 1);
        this.manager = distributedDeviceManager.createDeviceManager(BUNDLE_NAME);
        this.manager.on('discoverSuccess', (data: Record<string, distributedDeviceManager.DeviceBasicInfo>): void => {
            bjccovmvo8sdyp.instrumentFunction(6);
            const info: distributedDeviceManager.DeviceBasicInfo = data.device;
            bjccovmvo8sdyp.instrumentRegion(5, 2);
            // 被发现 ≠ 已信任：先按不可信记账，等 bindTarget 成功后再置 true
            this.visible.set(info.deviceId, {
                device_id: info.deviceId,
                device_name: info.deviceName,
                device_type: info.deviceType,
                network_id: info.networkId ?? '',
                trusted: false,
            });
        });
        this.manager.on('deviceStateChange', 
        // 真签名是 Callback<{ action: DeviceStateChange; device: DeviceBasicInfo }>，
        // 回调**只接受一个参数**（对象），不能拆成两个形参。
        (data: IDeviceStateEvent): void => {
            bjccovmvo8sdyp.instrumentFunction(7);
            // ✅ 已核对（2026-10-26）：`@ohos.distributedDeviceManager.d.ts:77` 的
            // `enum DeviceStateChange { UNKNOWN = 0, AVAILABLE = 1, UNAVAILABLE = 2 }`。
            // 所以 `data.action === 1` 就是 AVAILABLE（DDS 已同步、可用于分布式服务）。
            const existing: DeviceSnapshot | undefined = this.visible.get(data.device.deviceId);
            if (existing !== undefined) {
                bjccovmvo8sdyp.instrumentBranch(7, 0, true);
                bjccovmvo8sdyp.instrumentRegion(7, 1);
                this.visible.set(data.device.deviceId, {
                    device_id: existing.device_id,
                    device_name: existing.device_name,
                    device_type: existing.device_type,
                    network_id: existing.network_id,
                    trusted: data.action === 1,
                });
            }
            // C-13：设备上下线时通知 UI
            else {
                bjccovmvo8sdyp.instrumentBranch(7, 0, false);
            }
            // C-13：设备上下线时通知 UI
            if (this.deviceChangeCb !== null) {
                bjccovmvo8sdyp.instrumentBranch(7, 1, true);
                bjccovmvo8sdyp.instrumentRegion(7, 2);
                this.deviceChangeCb();
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(7, 1, false);
            }
        });
    }
    /** 启动发现。单次持续 2 分钟、上限 99 台，所以返回的是**快照**而非实时视图。 */
    startDiscovering(): void {
        bjccovmvo8sdyp.instrumentFunction(8);
        if (this.manager === null) {
            bjccovmvo8sdyp.instrumentBranch(8, 0, true);
            bjccovmvo8sdyp.instrumentRegion(8, 1);
            return;
        }
        // ⚠️ 已核对，但**声明文件里没有字段名**（2026-10-26）：
        //   `startDiscovering(discoverParam: { [key: string]: Object }, filterOptions?: {...})`
        //   是**索引签名**，SDK 没列出具体键。`discoverTargetType` 来自官方文档而非声明文件，
        //   所以它**无法在编译期验证**——只能靠运行时的日志确认发现是否真的生效。
        //   这正是「本机 `devices=` 恒为空」无法只靠读代码判断的原因。
        else {
            bjccovmvo8sdyp.instrumentBranch(8, 0, false);
        }
        bjccovmvo8sdyp.instrumentRegion(8, 2);
        // ⚠️ 已核对，但**声明文件里没有字段名**（2026-10-26）：
        //   `startDiscovering(discoverParam: { [key: string]: Object }, filterOptions?: {...})`
        //   是**索引签名**，SDK 没列出具体键。`discoverTargetType` 来自官方文档而非声明文件，
        //   所以它**无法在编译期验证**——只能靠运行时的日志确认发现是否真的生效。
        //   这正是「本机 `devices=` 恒为空」无法只靠读代码判断的原因。
        this.manager.startDiscovering({ discoverTargetType: 1 });
        logI('gateway', 'startDiscovering issued (discoverTargetType=1)');
        // D-22/D-24：向 hiAppEvent 上报一条「App 已启动」事件。
        // 放在这里是因为它是网关初始化的真实节点 —— 单机也能触发，
        // 所以 hiAppEvent 的写入路径可以在一台设备上验证（不需要对端）。
        // reportEvent 内部 catch，上报失败不影响网关启动。
        const startParams = new OhcobidEventParams();
        startParams.message_id = 'start-' + Date.now().toString();
        startParams.device_id = '';
        startParams.reason = 'gateway-started';
        startParams.elapsed_ms = 0;
        reportEvent(OhcobidEvents.APP_START, startParams);
    }
    stopDiscovering(): void {
        bjccovmvo8sdyp.instrumentFunction(9);
        bjccovmvo8sdyp.instrumentRegion(9, 1);
        this.manager?.stopDiscovering();
    }
    /** 信任绑定。**必须成功才可能真正发消息**；会弹系统 UI 让用户确认 PIN。 */
    bind(deviceId: string): Promise<void> {
        bjccovmvo8sdyp.instrumentFunction(10);
        bjccovmvo8sdyp.instrumentRegion(10, 1);
        return new Promise<void>((resolve: () => void, reject: (e: Error) => void): void => {
            bjccovmvo8sdyp.instrumentFunction(11);
            const manager: distributedDeviceManager.DeviceManager | null = this.manager;
            if (manager === null) {
                bjccovmvo8sdyp.instrumentBranch(11, 0, true);
                bjccovmvo8sdyp.instrumentRegion(11, 1);
                reject(new Error('设备管理器未初始化'));
                bjccovmvo8sdyp.instrumentRegion(10, 3);
                return;
            }
            // ⚠️ 已核对，但**声明文件里没有字段名**（2026-10-26）：
            //   `bindTarget(deviceId: string, bindParam: { [key: string]: Object }, callback)`
            //   同样索引签名。`bindType: 1` 来自官方文档，编译期无法验证。
            else {
                bjccovmvo8sdyp.instrumentBranch(11, 0, false);
            }
            bjccovmvo8sdyp.instrumentRegion(10, 2);
            // ⚠️ 已核对，但**声明文件里没有字段名**（2026-10-26）：
            //   `bindTarget(deviceId: string, bindParam: { [key: string]: Object }, callback)`
            //   同样索引签名。`bindType: 1` 来自官方文档，编译期无法验证。
            manager.bindTarget(deviceId, { bindType: 1 }, (err: BusinessError): void => {
                bjccovmvo8sdyp.instrumentFunction(14);
                if (err) {
                    bjccovmvo8sdyp.instrumentBranch(14, 0, true);
                    bjccovmvo8sdyp.instrumentRegion(14, 1);
                    reject(new Error(`bindTarget 失败: ${err.code} ${err.message}`));
                    bjccovmvo8sdyp.instrumentRegion(10, 5);
                    return;
                }
                else {
                    bjccovmvo8sdyp.instrumentBranch(14, 0, false);
                }
                const existing: DeviceSnapshot | undefined = this.visible.get(deviceId);
                if (existing !== undefined) {
                    bjccovmvo8sdyp.instrumentBranch(14, 1, true);
                    bjccovmvo8sdyp.instrumentRegion(14, 2);
                    this.visible.set(deviceId, {
                        device_id: existing.device_id,
                        device_name: existing.device_name,
                        device_type: existing.device_type,
                        network_id: existing.network_id,
                        trusted: true,
                    });
                }
                else {
                    bjccovmvo8sdyp.instrumentBranch(14, 1, false);
                }
                bjccovmvo8sdyp.instrumentRegion(10, 4);
                resolve();
            });
        });
    }
    snapshot(): Array<DeviceSnapshot> {
        bjccovmvo8sdyp.instrumentFunction(15);
        bjccovmvo8sdyp.instrumentRegion(15, 1);
        return Array.from(this.visible.values());
    }
    isTrusted(deviceId: string): boolean {
        bjccovmvo8sdyp.instrumentFunction(16);
        bjccovmvo8sdyp.instrumentRegion(16, 1);
        const item: DeviceSnapshot | undefined = this.visible.get(deviceId);
        return item !== undefined && item.trusted;
    }
    release(): void {
        bjccovmvo8sdyp.instrumentFunction(17);
        bjccovmvo8sdyp.instrumentRegion(17, 1);
        this.manager?.off('discoverSuccess');
        this.manager?.off('deviceStateChange');
    }
}
// ============================================================ C. DSoftBus 数据通道
/**
 * 跨设备数据通道：为每个已信任的对端维护一条 `abilityConnectionManager` 会话。
 *
 * 这是把"进程内转发"换成"真的过软总线"的地方，也是骨架版本缺失的那一段。
 */
class SessionHub {
    private sessions: Map<string, number> = new Map();
    /** deviceId -> 该设备的 agent 节点名（由 Python 侧 hello 时登记） */
    private onPayload: (fromDeviceId: string, payload: Uint8Array) => void;
    constructor(onPayload: (fromDeviceId: string, payload: Uint8Array) => void) {
        bjccovmvo8sdyp.instrumentFunction(19);
        bjccovmvo8sdyp.instrumentRegion(19, 1);
        this.onPayload = onPayload;
    }
    /** 建立到某设备的会话。对端必须已 bind 成功。 */
    async open(deviceId: string, context: Context): Promise<number> {
        bjccovmvo8sdyp.instrumentFunction(21);
        const existing: number | undefined = this.sessions.get(deviceId);
        if (existing !== undefined) {
            bjccovmvo8sdyp.instrumentBranch(21, 0, true);
            bjccovmvo8sdyp.instrumentRegion(21, 1);
            return existing;
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(21, 0, false);
        }
        bjccovmvo8sdyp.instrumentRegion(21, 2);
        const peer: abilityConnectionManager.PeerInfo = {
            deviceId: deviceId,
            bundleName: BUNDLE_NAME,
            moduleName: 'entry',
            abilityName: 'EntryAbility',
        };
        // ✅ 已核对（2026-10-26）：`@ohos.distributedsched.abilityConnectionManager.d.ts`
        //   的 `interface ConnectOptions` 有三个字段：
        //   `needSendData: boolean` / `startOptions: StartOptionParams` / `parameters: Record<string,string>`。
        //   代码只传 `needSendData: true`，合法。
        const options: abilityConnectionManager.ConnectOptions = { needSendData: true };
        const sessionId: number = abilityConnectionManager.createAbilityConnectionSession(SESSION_NAME, context, peer, options);
        // 收到对端数据 → 交给桥接层转给本机 Python
        // 真签名（@ohos.distributedsched.abilityConnectionManager.d.ts:417 附近）：
        //   on(type: 'receiveData', sessionId: number, callback: Callback<EventCallbackInfo>): void;
        // 回调参数是 EventCallbackInfo，不是裸的 ArrayBuffer。
        // 真签名（.d.ts:446）：on(type: 'receiveData', sessionId: number, callback: Callback<EventCallbackInfo>)
        // **关键**：EventCallbackInfo.data 是可选字段（.d.ts:263 `data?: ArrayBuffer`），
        // 所以不能直接 new Uint8Array(info.data) —— 必须先判空。
        abilityConnectionManager.on('receiveData', sessionId, (info: abilityConnectionManager.EventCallbackInfo): void => {
            bjccovmvo8sdyp.instrumentFunction(22);
            const payload: ArrayBuffer | undefined = info.data;
            if (payload !== undefined) {
                bjccovmvo8sdyp.instrumentBranch(22, 0, true);
                bjccovmvo8sdyp.instrumentRegion(22, 1);
                this.onPayload(deviceId, new Uint8Array(payload));
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(22, 0, false);
            }
        });
        abilityConnectionManager.on('disconnect', sessionId, (): void => {
            bjccovmvo8sdyp.instrumentFunction(23);
            bjccovmvo8sdyp.instrumentRegion(23, 1);
            this.sessions.delete(deviceId);
        });
        await abilityConnectionManager.connect(sessionId);
        this.sessions.set(deviceId, sessionId);
        return sessionId;
    }
    /**
     * 把一帧发到对端设备。返回 ``false`` 表示**确定失败**（无会话 / 已断开）。
     *
     * 这个返回值不能省：Python 侧靠它统计 `broadcast_drops`。
     * 永远回 ``true`` 会让链路劣化在实验指标里**完全不可见**。
     */
    async send(deviceId: string, frame: ArrayBuffer): Promise<boolean> {
        bjccovmvo8sdyp.instrumentFunction(24);
        const sessionId: number | undefined = this.sessions.get(deviceId);
        if (sessionId === undefined) {
            bjccovmvo8sdyp.instrumentBranch(24, 0, true);
            bjccovmvo8sdyp.instrumentRegion(24, 1);
            return false;
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(24, 0, false);
        }
        try {
            bjccovmvo8sdyp.instrumentRegion(24, 2);
            await abilityConnectionManager.sendData(sessionId, frame);
            return true;
        }
        catch (err) {
            bjccovmvo8sdyp.instrumentRegion(24, 3);
            const e: BusinessError = err as BusinessError;
            logE('gateway', `sendData 失败 device=${deviceId} code=${e.code}`);
            return false;
        }
    }
    hasSession(deviceId: string): boolean {
        bjccovmvo8sdyp.instrumentFunction(25);
        bjccovmvo8sdyp.instrumentRegion(25, 1);
        return this.sessions.has(deviceId);
    }
    closeAll(): void {
        bjccovmvo8sdyp.instrumentFunction(26);
        bjccovmvo8sdyp.instrumentRegion(26, 1);
        // ArkTS 的 arkts-no-destruct-decls 不允许 `for (const [k, v] of map)`。
        // Map.forEach 的回调参数顺序是 (value, key)。
        this.sessions.forEach((sessionId: number, deviceId: string): void => {
            bjccovmvo8sdyp.instrumentFunction(27);
            try {
                bjccovmvo8sdyp.instrumentRegion(27, 1);
                abilityConnectionManager.disconnect(sessionId);
            }
            catch (err) {
                bjccovmvo8sdyp.instrumentRegion(27, 2);
                logE('gateway', `disconnect 失败 device=${deviceId}`);
            }
        });
        this.sessions.clear();
    }
}
// ============================================================ D. 桥接服务端
/**
 * 面向本机 Python 进程的 TCP 网关。
 *
 * 两个方向：
 *   - **入**：Python 发来的 `send` → 查路由 → 经 `SessionHub` 发到目标设备；
 *   - **出**：`SessionHub` 收到对端数据 → 解帧 → 投给登记过的本机 Python 连接。
 */
class BridgeServer {
    private roster: DeviceRoster = new DeviceRoster();
    /** agent 节点名 -> 本机 TCP 连接（Python 侧 hello 时登记） */
    private clients: Map<string, socket.TCPSocketConnection> = new Map();
    private readers: Map<string, FrameReader> = new Map();
    /** 设备 id -> 运行在它上面的 agent 节点名（用于把 agent 路由到设备） */
    private agentDevice: Map<string, string> = new Map();
    private hub: SessionHub;
    private context: Context;
    constructor(context: Context) {
        bjccovmvo8sdyp.instrumentFunction(28);
        bjccovmvo8sdyp.instrumentRegion(28, 1);
        this.context = context;
        this.hub = new SessionHub((fromDeviceId: string, payload: Uint8Array): void => {
            bjccovmvo8sdyp.instrumentFunction(29);
            bjccovmvo8sdyp.instrumentRegion(29, 1);
            this.onInboundFromDevice(fromDeviceId, payload);
        });
    }
    async start(): Promise<void> {
        bjccovmvo8sdyp.instrumentFunction(30);
        // 【健壮性】设备发现失败**不应该**让整个桥起不来。
        // 2026-10-25 踩过：DHDM 的 startDiscovering 在 App 被强制停止后可能残留会话，
        // 再调会抛 "Failed to execute the function."，把 TCP 桥的启动一起带崩。
        // 桥（TCP）与发现（DHDM）是两条独立的通道，必须解耦。
        try {
            bjccovmvo8sdyp.instrumentRegion(30, 1);
            this.roster.init();
        }
        catch (e) {
            bjccovmvo8sdyp.instrumentRegion(30, 2);
            logE('gateway', 'roster.init failed (继续启动桥): ' + (e as Error).message);
        }
        try {
            bjccovmvo8sdyp.instrumentRegion(30, 3);
            this.roster.startDiscovering();
        }
        catch (e) {
            bjccovmvo8sdyp.instrumentRegion(30, 4);
            logE('gateway', 'startDiscovering failed (继续启动桥): ' + (e as Error).message);
        }
        bjccovmvo8sdyp.instrumentRegion(30, 5);
        const server: socket.TCPSocketServer = socket.constructTCPSocketServerInstance();
        // 只监听回环：Python 侧就在本机，不对外暴露这个控制面
        await server.listen({ address: '127.0.0.1', port: BRIDGE_PORT, family: 1 });
        server.on('connect', (client: socket.TCPSocketConnection): void => {
            bjccovmvo8sdyp.instrumentFunction(31);
            // ✅ 已核对（2026-10-26）：`@ohos.net.socket.d.ts` 的 `interface TCPSocketConnection`
            //   有 `clientId: number`；`SocketMessageInfo` 有 `message: ArrayBuffer` 与 `remoteInfo`。
            //   本 map 的键是 string，所以下面用 `String(...)` 转换。
            const clientId: string = String(client.clientId);
            bjccovmvo8sdyp.instrumentRegion(30, 6);
            this.readers.set(clientId, new FrameReader());
            client.on('message', (value: socket.SocketMessageInfo): void => {
                bjccovmvo8sdyp.instrumentFunction(32);
                const reader: FrameReader | undefined = this.readers.get(clientId);
                if (reader === undefined) {
                    bjccovmvo8sdyp.instrumentBranch(32, 0, true);
                    bjccovmvo8sdyp.instrumentRegion(32, 1);
                    return;
                }
                else {
                    bjccovmvo8sdyp.instrumentBranch(32, 0, false);
                }
                let frames: Array<Record<string, any>> = [];
                try {
                    bjccovmvo8sdyp.instrumentRegion(32, 2);
                    frames = reader.feed(new Uint8Array(value.message));
                }
                catch (err) {
                    bjccovmvo8sdyp.instrumentRegion(32, 3);
                    // 分帧失败说明流已错位，继续读只会雪上加霜
                    logE('gateway', `分帧失败，断开该连接: ${(err as Error).message}`);
                    bjccovmvo8sdyp.instrumentRegion(30, 7);
                    client.close();
                    return;
                }
                for (const frame of frames) {
                    bjccovmvo8sdyp.instrumentRegion(32, 4);
                    this.handleFrame(client, frame).catch((err: Error): void => {
                        bjccovmvo8sdyp.instrumentFunction(33);
                        bjccovmvo8sdyp.instrumentRegion(33, 1);
                        logE('gateway', `处理帧失败: ${err.message}`);
                    });
                }
            });
            client.on('close', (): void => {
                bjccovmvo8sdyp.instrumentFunction(34);
                bjccovmvo8sdyp.instrumentRegion(34, 1);
                this.forgetClient(clientId);
            });
        });
    }
    /** 处理来自本机 Python 的一帧。 */
    private async handleFrame(client: socket.TCPSocketConnection, frame: Record<string, any>): Promise<void> {
        bjccovmvo8sdyp.instrumentFunction(35);
        const kind: string = String(frame.kind ?? '');
        if (kind === 'hello') {
            bjccovmvo8sdyp.instrumentBranch(35, 0, true);
            bjccovmvo8sdyp.instrumentRegion(35, 1);
            const nodeId: string = String(frame.node_id ?? '');
            this.clients.set(nodeId, client);
            // ✅ 已核对并改正（2026-10-26）。
            //
            // **这里原来问错了问题。** 注释写的是「本机 deviceId 的取法（selfDeviceId）」，
            // 但 `agentDevice` 的用途在 `:687` 是 `targetDevice` ——
            // **它要的是「对端的 device id」，不是本机的**。
            //
            // 而 `hello` 帧（Python 侧 `dsoftbus.py:240`）只有
            //   {"kind": "hello", "node_id": "agent_A"}
            // **没有 device id 字段**，所以这个 Map 根本无从填起真实值。
            //
            // 于是存 `''`（空串）。后果是 `:692` 的
            //   `hub.hasSession('')` → false → `ok = false`
            // —— 也就是**这条 DSoftBus 路径永远走不到成功分支**。
            //
            // **这不是 bug，是如实失败。** 真正走通的跨设备路径是 TCP 桥
            // （`results/device-initiated-p2p.json`，diff_count = 0），
            // 它不经过 `hub`，也不依赖这个 Map。
            // **空串比假值好**：假值会让 `hasSession` 静默返回 true，从而伪造出「发成功了」。
            //
            // 另外：原来那段 `try { set(''); } catch { set(''); }` 的 catch **不可达**
            // （`set` 不会抛），已删除。
            this.agentDevice.set(nodeId, '');
            return;
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(35, 0, false);
        }
        if (kind === 'discover') {
            bjccovmvo8sdyp.instrumentBranch(35, 1, true);
            bjccovmvo8sdyp.instrumentRegion(35, 2);
            this.reply(client, { kind: 'devices', devices: this.roster.snapshot() });
            return;
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(35, 1, false);
        }
        if (kind === 'deliver') {
            bjccovmvo8sdyp.instrumentBranch(35, 2, true);
            bjccovmvo8sdyp.instrumentRegion(35, 3);
            // 【跨节点 Agent 投递】真实设备收到「来自对端节点」的任务，
            // 用自己的本地 Agent 算一次 Bid 再回给对端。
            // 用的是 A-2 的 proposeBid + A-4 的 Mt19937，数值与 Python 端逐位一致。
            const dTask: string = String(frame.task ?? 'math_001');
            const dSeed: number = Number(frame.seed ?? 0);
            const dFrom: string = String(frame.from ?? 'unknown');
            const dAgent: string = String(frame.agent ?? 'agent_A');
            const dCfg = new BidConfig();
            dCfg.agentId = dAgent;
            dCfg.deviceId = dFrom;
            dCfg.capability = 0.95;
            dCfg.baseCost = 100;
            const dBid: Bid = proposeBid(dTask, dSeed, dCfg);
            logI('bridge', 'cross-node deliver from=' + dFrom + ' task=' + dTask
                + ' seed=' + dSeed.toString() + ' agent=' + dAgent
                + ' localBid=' + dBid.bid.toString() + ' conf=' + dBid.confidence.toString());
            const dReply: ReplyFrame = {
                kind: 'delivered_ok',
                from: dAgent,
                task: dTask,
                claim: dBid.bid.toString(),
                evidence: dBid.confidence.toString()
            };
            this.reply(client, dReply);
            return;
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(35, 2, false);
        }
        if (kind === 'ping_peer') {
            bjccovmvo8sdyp.instrumentBranch(35, 3, true);
            bjccovmvo8sdyp.instrumentRegion(35, 4);
            // 【设备发起的 A→B 连接】让本机主动连对端的桥，发 deliver，拿回对端算的 bid。
            const pHost: string = String(frame.claim ?? '10.0.2.2');
            const pPort: number = Number(frame.session_port ?? 0);
            const pTask: string = String(frame.task ?? 'route-decision');
            const pSeed: number = Number(frame.seed ?? 0);
            const pAgent: string = String(frame.agent ?? 'agent_B');
            try {
                bjccovmvo8sdyp.instrumentRegion(35, 5);
                const peerBid: string = await this.probePeerAsync(pHost, pPort, pTask, pSeed, pAgent);
                logI('bridge', 'ping-peer OK dest=' + pHost + ':' + pPort.toString()
                    + ' seed=' + pSeed.toString() + ' peerBid=' + peerBid);
                const okReply: ReplyFrame = {
                    kind: 'ping_peer_ok', ok: peerBid.length > 0, from: pAgent, claim: peerBid, task: pTask
                };
                this.reply(client, okReply);
            }
            catch (e) {
                bjccovmvo8sdyp.instrumentRegion(35, 6);
                logI('bridge', 'ping-peer FAIL dest=' + pHost + ':' + pPort.toString()
                    + ' err=' + (e as Error).message);
                const failReply: ReplyFrame = { kind: 'ping_peer_ok', ok: false, from: pAgent, task: pTask };
                this.reply(client, failReply);
            }
            bjccovmvo8sdyp.instrumentRegion(35, 24);
            return;
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(35, 3, false);
        }
        if (kind === 'negotiate_peer') {
            bjccovmvo8sdyp.instrumentBranch(35, 4, true);
            bjccovmvo8sdyp.instrumentRegion(35, 7);
            const tNeg: number = Date.now(); // D-24：用于 elapsed_ms
            // 【跨设备 VDR 闭环】本机作为节点 A：
            //   1. 本地算自己的 Bid（A-2 + A-4）
            //   2. 主动连对端 B，拿回 B 算的 Bid（设备发起的 P2P）
            //   3. allocate 选赢家（A-2）
            //   4. 输家按 VDR 状态机提异议（A-1）
            //   5. 判定 lock / lock_disputed
            const nHost: string = String(frame.claim ?? '10.0.2.2');
            const nPort: number = Number(frame.session_port ?? 0);
            const nTask: string = String(frame.task ?? 'route-decision');
            const nSeed: number = Number(frame.seed ?? 0);
            const myAgent: string = String(frame.agent ?? 'agent_A');
            const peerAgent: string = String(frame.vdr ?? 'agent_B');
            // 1. 本地 Bid
            const myCfg = new BidConfig();
            myCfg.agentId = myAgent;
            myCfg.deviceId = 'self';
            myCfg.capability = 0.95;
            myCfg.baseCost = 100;
            const myBid: Bid = proposeBid(nTask, nSeed, myCfg);
            // 2. 对端 Bid（设备发起的连接）
            // 【重连】对端不可达时重试 3 次（间隔 800ms），全部失败才判 unverifiable。
            let peerBidValue: number = -1;
            let lastErr: string = '';
            for (let attempt = 1; attempt <= 3; attempt++) {
                bjccovmvo8sdyp.instrumentRegion(35, 8);
                try {
                    bjccovmvo8sdyp.instrumentRegion(35, 9);
                    const s: string = await this.probePeerAsync(nHost, nPort, nTask, nSeed, peerAgent);
                    const parsed: number = Number(s);
                    if (parsed >= 0) {
                        bjccovmvo8sdyp.instrumentBranch(35, 5, true);
                        bjccovmvo8sdyp.instrumentRegion(35, 11);
                        peerBidValue = parsed;
                        logI('bridge', 'negotiate probe OK attempt=' + attempt.toString()
                            + ' peer=' + peerAgent + ' peerBid=' + s);
                        break;
                    }
                    else {
                        bjccovmvo8sdyp.instrumentBranch(35, 5, false);
                    }
                    bjccovmvo8sdyp.instrumentRegion(35, 26);
                    lastErr = 'empty-or-sentinel(' + s + ')';
                }
                catch (e) {
                    bjccovmvo8sdyp.instrumentRegion(35, 10);
                    lastErr = (e as Error).message;
                }
                logI('bridge', 'negotiate probe retry attempt=' + attempt.toString() + ' err=' + lastErr);
                if (attempt < 3) {
                    bjccovmvo8sdyp.instrumentBranch(35, 6, true);
                    bjccovmvo8sdyp.instrumentRegion(35, 12);
                    await new Promise<void>((resolve: () => void): void => {
                        bjccovmvo8sdyp.instrumentFunction(36);
                        bjccovmvo8sdyp.instrumentRegion(36, 1);
                        setTimeout((): void => { bjccovmvo8sdyp.instrumentFunction(38); bjccovmvo8sdyp.instrumentRegion(38, 1); resolve(); }, 800);
                    });
                }
                else {
                    bjccovmvo8sdyp.instrumentBranch(35, 6, false);
                }
            }
            if (peerBidValue < 0) {
                bjccovmvo8sdyp.instrumentBranch(35, 7, true);
                bjccovmvo8sdyp.instrumentRegion(35, 13);
                logI('bridge', 'negotiate probe GAVE UP after 3 attempts, lastErr=' + lastErr);
            }
            // 3. allocate
            else {
                bjccovmvo8sdyp.instrumentBranch(35, 7, false);
            }
            // 3. allocate
            const pBid = new Bid();
            pBid.agent_id = peerAgent;
            pBid.bid = peerBidValue;
            pBid.confidence = 0.0;
            pBid.estimated_cost = 100;
            const wPick: Bid | null = allocate([myBid, pBid]);
            const winner: Bid = (wPick === null) ? (bjccovmvo8sdyp.instrumentBranch(35, 8, true), myBid) : (bjccovmvo8sdyp.instrumentBranch(35, 8, false), wPick);
            const loser: Bid = (winner.agent_id === myBid.agent_id) ? (bjccovmvo8sdyp.instrumentBranch(35, 9, true), pBid) : (bjccovmvo8sdyp.instrumentBranch(35, 9, false), myBid);
            // 4. VDR 异议（假设赢家答案质量 0.2 —— 这是外部给的，端侧不算答案质量）
            const WINNER_QUALITY: number = 0.2;
            const obj = new VdrObjection();
            obj.objectionId = 'obj-x-' + nSeed.toString();
            obj.taskId = nTask;
            obj.sourceAgent = loser.agent_id;
            obj.targetAgent = winner.agent_id;
            let sev: number = loser.bid - WINNER_QUALITY;
            if (sev < 0) {
                bjccovmvo8sdyp.instrumentBranch(35, 10, true);
                bjccovmvo8sdyp.instrumentRegion(35, 14);
                sev = 0;
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(35, 10, false);
            }
            if (sev > 1) {
                bjccovmvo8sdyp.instrumentBranch(35, 11, true);
                bjccovmvo8sdyp.instrumentRegion(35, 15);
                sev = 1;
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(35, 11, false);
            }
            obj.severity = sev;
            obj.transition(ObjectionStatus.VERIFYING);
            obj.transition(ObjectionStatus.VALIDATED);
            // 5. 判定
            const blocked: boolean = obj.blocksLock();
            // 【关键】对端不可达时**不能**判 lock。
            // 「没收到反对」有两种原因：①对端真的没意见 ②对端根本联系不上。
            // 这两者在业务上完全不同，必须分开。②记为 unverifiable。
            let decision: string = '';
            if (peerBidValue < 0) {
                bjccovmvo8sdyp.instrumentBranch(35, 12, true);
                bjccovmvo8sdyp.instrumentRegion(35, 16);
                decision = 'unverifiable';
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(35, 12, false);
                bjccovmvo8sdyp.instrumentRegion(35, 17);
                decision = blocked ? (bjccovmvo8sdyp.instrumentBranch(35, 13, true), 'lock_disputed') : (bjccovmvo8sdyp.instrumentBranch(35, 13, false), 'lock');
            }
            logI('bridge', 'negotiate result winner=' + winner.agent_id
                + ' myBid=' + myBid.bid.toString() + ' peerBid=' + pBid.bid.toString()
                + ' severity=' + sev.toString() + ' weight=' + (blocked ? (bjccovmvo8sdyp.instrumentBranch(35, 14, true), sev.toString()) : (bjccovmvo8sdyp.instrumentBranch(35, 14, false), '0'))
                + ' decision=' + decision);
            // D-24：把决策上报为应用事件。只报两种「有业务含义」的：
            //   unverifiable  —— 对端不可达，我们不知道它有没有异议
            //   lock_disputed —— 有阻断级异议
            // lock 是正常路径，不必每次都报（避免噪声）。
            // reportEvent 内部 catch，失败不影响协商主流程。
            const evParams = new OhcobidEventParams();
            evParams.message_id = 'neg-' + nSeed.toString();
            evParams.device_id = peerAgent;
            evParams.reason = decision;
            evParams.elapsed_ms = Date.now() - tNeg;
            if (decision === 'unverifiable') {
                bjccovmvo8sdyp.instrumentBranch(35, 15, true);
                bjccovmvo8sdyp.instrumentRegion(35, 18);
                // 对端探测重试耗尽 —— 业务上是「断连」，不是「超时」
                reportEvent(OhcobidEvents.DISCONNECT, evParams);
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(35, 15, false);
                bjccovmvo8sdyp.instrumentRegion(35, 19);
                // 异议一定会被创建（成交或阻断都有），这里报 OBJECTION
                reportEvent(OhcobidEvents.OBJECTION, evParams);
                if (decision === 'lock_disputed') {
                    bjccovmvo8sdyp.instrumentBranch(35, 16, true);
                    bjccovmvo8sdyp.instrumentRegion(35, 20);
                    reportEvent(OhcobidEvents.LOCK_DISPUTED, evParams);
                }
                else {
                    bjccovmvo8sdyp.instrumentBranch(35, 16, false);
                }
            }
            bjccovmvo8sdyp.instrumentRegion(35, 25);
            const nReply: ReplyFrame = {
                kind: 'negotiate_ok',
                ok: peerBidValue >= 0,
                from: winner.agent_id,
                claim: winner.bid.toString(),
                evidence: decision,
                task: nTask,
                seed: nSeed,
                vdr: sev.toString()
            };
            this.reply(client, nReply);
            return;
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(35, 4, false);
        }
        if (kind !== 'send') {
            bjccovmvo8sdyp.instrumentBranch(35, 17, true);
            bjccovmvo8sdyp.instrumentRegion(35, 21);
            return;
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(35, 17, false);
        }
        const message: MessageBody = frame.message as MessageBody;
        const messageId: string = String(message.message_id ?? '');
        const targetAgent: string = String(frame.to ?? '');
        const targetDevice: string | undefined = this.agentDevice.get(targetAgent);
        // 目标设备未知、或与对端还没建立起会话 → 如实回 false。
        // 广播不重传，这里是"丢包可见性"的唯一来源。
        let ok: boolean = false;
        if (targetDevice !== undefined && this.hub.hasSession(targetDevice)) {
            bjccovmvo8sdyp.instrumentBranch(35, 18, true);
            bjccovmvo8sdyp.instrumentRegion(35, 22);
            ok = await this.hub.send(targetDevice, encodeFrame({ kind: 'recv', message: message as MessageBody }));
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(35, 18, false);
        }
        bjccovmvo8sdyp.instrumentRegion(35, 23);
        logI('gateway', 'send message_id=' + messageId + ' ok=' + (ok ? (bjccovmvo8sdyp.instrumentBranch(35, 19, true), 'true') : (bjccovmvo8sdyp.instrumentBranch(35, 19, false), 'false'))
            + ' target=' + String(frame.to ?? '?'));
        this.reply(client, { kind: 'send_ok', message_id: messageId, ok: ok });
    }
    /** 处理来自对端设备（经 DSoftBus）的数据：解帧后投给本机对应 Python 连接。 */
    private onInboundFromDevice(fromDeviceId: string, payload: Uint8Array): void {
        bjccovmvo8sdyp.instrumentFunction(39);
        const reader: FrameReader | undefined = this.readers.get(`dev:${fromDeviceId}`);
        const activeReader: FrameReader = reader ?? new FrameReader();
        if (reader === undefined) {
            bjccovmvo8sdyp.instrumentBranch(39, 0, true);
            bjccovmvo8sdyp.instrumentRegion(39, 1);
            this.readers.set(`dev:${fromDeviceId}`, activeReader);
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(39, 0, false);
        }
        let frames: Array<Record<string, any>> = [];
        try {
            bjccovmvo8sdyp.instrumentRegion(39, 2);
            frames = activeReader.feed(payload);
        }
        catch (err) {
            bjccovmvo8sdyp.instrumentRegion(39, 3);
            logE('gateway', `设备 ${fromDeviceId} 数据分帧失败: ${(err as Error).message}`);
            return;
        }
        for (const frame of frames) {
            bjccovmvo8sdyp.instrumentRegion(39, 4);
            if (String(frame.kind) !== 'recv') {
                bjccovmvo8sdyp.instrumentBranch(39, 1, true);
                bjccovmvo8sdyp.instrumentRegion(39, 5);
                continue;
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(39, 1, false);
            }
            const message: MessageBody = frame.message as MessageBody;
            const receiver: string = String(message.receiver ?? '');
            const client: socket.TCPSocketConnection | undefined = this.clients.get(receiver);
            if (client !== undefined) {
                bjccovmvo8sdyp.instrumentBranch(39, 2, true);
                bjccovmvo8sdyp.instrumentRegion(39, 6);
                logI('gateway', 'recv message_id=' + String(message.message_id ?? '?')
                    + ' from=' + String(message.sender ?? '?')
                    + ' to=' + String(message.receiver ?? '?'));
                this.reply(client, { kind: 'recv', from: String(message.sender ?? ''), message: message as MessageBody });
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(39, 2, false);
            }
        }
    }
    private forgetClient(clientId: string): void {
        bjccovmvo8sdyp.instrumentFunction(40);
        bjccovmvo8sdyp.instrumentRegion(40, 1);
        // 同上：arkts-no-destruct-decls
        this.clients.forEach((conn: socket.TCPSocketConnection, nodeId: string): void => {
            bjccovmvo8sdyp.instrumentFunction(41);
            if (String(conn.clientId) === clientId) {
                bjccovmvo8sdyp.instrumentBranch(41, 0, true);
                bjccovmvo8sdyp.instrumentRegion(41, 1);
                this.clients.delete(nodeId);
                bjccovmvo8sdyp.instrumentRegion(40, 2);
                this.agentDevice.delete(nodeId);
            }
            else {
                bjccovmvo8sdyp.instrumentBranch(41, 0, false);
            }
        });
        this.readers.delete(clientId);
    }
    /**
     * 主动连对端桥并发一个 deliver 帧，返回对端算出的 bid。
     *
     * **这是真正由设备发起的 A→B 连接**：不是主机来连设备，而是设备自己连出去。
     * 目标通常是 `10.0.2.2:<host_port>`（QEMU 的宿主别名 + hdc fport 映射）。
     */
    private async probePeerAsync(host: string, port: number, task: string, seed: number, agent: string): Promise<string> {
        bjccovmvo8sdyp.instrumentFunction(42);
        bjccovmvo8sdyp.instrumentRegion(42, 1);
        const tcp: socket.TCPSocket = socket.constructTCPSocketInstance();
        let got: string = '';
        const reader = new FrameReader();
        tcp.on('message', (v: socket.SocketMessageInfo): void => {
            bjccovmvo8sdyp.instrumentFunction(43);
            try {
                bjccovmvo8sdyp.instrumentRegion(43, 1);
                const frames: Array<Record<string, any>> = reader.feed(new Uint8Array(v.message));
                for (const f of frames) {
                    bjccovmvo8sdyp.instrumentRegion(43, 3);
                    if (String(f.kind) === 'delivered_ok') {
                        bjccovmvo8sdyp.instrumentBranch(43, 0, true);
                        bjccovmvo8sdyp.instrumentRegion(43, 4);
                        got = String(f.claim ?? '');
                    }
                    else {
                        bjccovmvo8sdyp.instrumentBranch(43, 0, false);
                    }
                }
            }
            catch (e) {
                bjccovmvo8sdyp.instrumentRegion(43, 2);
                logE('bridge', 'parsing peer reply failed: ' + (e as Error).message);
            }
        });
        await tcp.bind({ address: '0.0.0.0', port: 0, family: 1 });
        await tcp.connect({ address: { address: host, port: port, family: 1 }, timeout: 3000 });
        const out: ReplyFrame = {
            kind: 'deliver',
            from: 'probe',
            task: task,
            seed: seed,
            agent: agent
        };
        await tcp.send({ data: encodeFrame(out) });
        await new Promise<void>((resolve: () => void): void => {
            bjccovmvo8sdyp.instrumentFunction(44);
            bjccovmvo8sdyp.instrumentRegion(44, 1);
            setTimeout((): void => { bjccovmvo8sdyp.instrumentFunction(46); bjccovmvo8sdyp.instrumentRegion(46, 1); resolve(); }, 2500);
        });
        tcp.close();
        // 【关键】收不到帧必须返回哨兵 `-1`，不能返回空字符串。
        // 2026-10-25 踩过：空串经 Number('') 会变成 0，看起来像一个合法的 bid=0，
        // 于是「对端不可达」被误判成「对端出价 0」→ 本机赢 → 无异议 → 判 lock。
        // 这是网络故障下的**假共识**，必须立刻堵死。
        return got.length > 0 ? (bjccovmvo8sdyp.instrumentBranch(42, 0, true), got) : (bjccovmvo8sdyp.instrumentBranch(42, 0, false), '-1');
    }
    private reply(client: socket.TCPSocketConnection, payload: ReplyFrame): void {
        bjccovmvo8sdyp.instrumentFunction(47);
        bjccovmvo8sdyp.instrumentRegion(47, 1);
        client.send({ data: encodeFrame(payload) }).catch((err: Error): void => {
            bjccovmvo8sdyp.instrumentFunction(48);
            bjccovmvo8sdyp.instrumentRegion(48, 1);
            logE('gateway', `回包失败: ${err.message}`);
        });
    }
    /**
     * 返回当前发现到的设备列表（供 UI 展示）。GLM C-13。
     *
     * 单机环境（无对端）返回空数组 —— **这是正确结果，不是失败**。
     */
    devicesSummary(): string {
        bjccovmvo8sdyp.instrumentFunction(49);
        const list: Array<DeviceSnapshot> = this.roster.snapshot();
        if (list.length === 0) {
            bjccovmvo8sdyp.instrumentBranch(49, 0, true);
            bjccovmvo8sdyp.instrumentRegion(49, 1);
            return '（当前未发现其他设备）';
        }
        else {
            bjccovmvo8sdyp.instrumentBranch(49, 0, false);
        }
        let out: string = '';
        for (let i = 0; i < list.length; i++) {
            bjccovmvo8sdyp.instrumentRegion(49, 2);
            const d: DeviceSnapshot = list[i];
            out += d.device_name + '[' + d.device_id.substring(0, 8) + ']'
                + (d.trusted ? (bjccovmvo8sdyp.instrumentBranch(49, 1, true), ' ✓') : (bjccovmvo8sdyp.instrumentBranch(49, 1, false), '')) + '  ';
        }
        bjccovmvo8sdyp.instrumentRegion(49, 3);
        return out;
    }
    /** 转发设备变化回调给 roster（C-13）。 */
    setOnDeviceChange(cb: () => void): void {
        bjccovmvo8sdyp.instrumentFunction(50);
        bjccovmvo8sdyp.instrumentRegion(50, 1);
        this.roster.setOnDeviceChange(cb);
    }
    async stop(): Promise<void> {
        bjccovmvo8sdyp.instrumentFunction(52);
        bjccovmvo8sdyp.instrumentRegion(52, 1);
        this.hub.closeAll();
        this.roster.release();
    }
}
export { BridgeServer, DeviceRoster, FrameReader, SessionHub, encodeFrame };
