import cryptoFramework from "@ohos:security.cryptoFramework";
import util from "@ohos:util";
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
let bjccovmvo8se1i = new BjcCov({ version: "bjc v1.0.0", versionCode: 10000, path: "ohcobid-framework/src/main/ets/Mt19937.ets", hash: "7ef552fd03bd3a6753105ef9f2962c572e1e1cd98900b18adee3fe91a8f032e9", lineCnt: 139, count: 0, projectPath: "", projectPathHash: "abc3e1700e88ece1f74c43b47d284bd3f5ff2bc17747e00ac8eaa361c0768f54", functions: { 0: { name: "sha512Bytes", count: 0, regions: { 0: { startLoc: { line: 22, col: 1 }, endLoc: { line: 32, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 30, col: 3 }, endLoc: { line: 30, col: 77 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 31, col: 3 }, endLoc: { line: 32, col: 2 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 0 }, 1: { name: "utf8Bytes", count: 0, regions: { 0: { startLoc: { line: 35, col: 1 }, endLoc: { line: 52, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 37, col: 3 }, endLoc: { line: 50, col: 4 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 39, col: 19 }, endLoc: { line: 39, col: 35 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 40, col: 10 }, endLoc: { line: 49, col: 6 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 40, col: 25 }, endLoc: { line: 40, col: 74 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 41, col: 10 }, endLoc: { line: 49, col: 6 }, count: 0, ignored: 0 }, 6: { startLoc: { line: 41, col: 41 }, endLoc: { line: 43, col: 6 }, count: 0, ignored: 0 }, 7: { startLoc: { line: 43, col: 12 }, endLoc: { line: 49, col: 6 }, count: 0, ignored: 0 }, 8: { startLoc: { line: 51, col: 3 }, endLoc: { line: 52, col: 2 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 39, col: 9 }, endLoc: { line: 39, col: 17 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 40, col: 14 }, endLoc: { line: 40, col: 23 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 2: { startLoc: { line: 41, col: 14 }, endLoc: { line: 41, col: 39 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 1 }, 2: { name: "seedWords", count: 0, regions: { 0: { startLoc: { line: 55, col: 1 }, endLoc: { line: 67, col: 2 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 60, col: 3 }, endLoc: { line: 65, col: 4 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 63, col: 5 }, endLoc: { line: 63, col: 74 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 66, col: 3 }, endLoc: { line: 67, col: 2 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 64, col: 5 }, endLoc: { line: 65, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 2 }, 3: { name: "Mt19937.constructor", count: 0, regions: { 0: { startLoc: { line: 74, col: 3 }, endLoc: { line: 77, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 75, col: 5 }, endLoc: { line: 77, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 3 }, 4: { name: "Mt19937.initGenrand", count: 0, regions: { 0: { startLoc: { line: 79, col: 3 }, endLoc: { line: 86, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 81, col: 5 }, endLoc: { line: 84, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 85, col: 5 }, endLoc: { line: 86, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 4 }, 5: { name: "Mt19937.initByArray", count: 0, regions: { 0: { startLoc: { line: 88, col: 3 }, endLoc: { line: 109, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 92, col: 5 }, endLoc: { line: 99, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 97, col: 19 }, endLoc: { line: 97, col: 58 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 98, col: 28 }, endLoc: { line: 98, col: 38 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 100, col: 5 }, endLoc: { line: 106, col: 6 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 105, col: 19 }, endLoc: { line: 105, col: 58 }, count: 0, ignored: 0 }, 6: { startLoc: { line: 107, col: 5 }, endLoc: { line: 109, col: 4 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 97, col: 11 }, endLoc: { line: 97, col: 17 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 98, col: 11 }, endLoc: { line: 98, col: 26 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 2: { startLoc: { line: 105, col: 11 }, endLoc: { line: 105, col: 17 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 5 }, 6: { name: "Mt19937.genrandInt32", count: 0, regions: { 0: { startLoc: { line: 111, col: 3 }, endLoc: { line: 127, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 112, col: 26 }, endLoc: { line: 119, col: 6 }, count: 0, ignored: 0 }, 2: { startLoc: { line: 113, col: 7 }, endLoc: { line: 117, col: 8 }, count: 0, ignored: 0 }, 3: { startLoc: { line: 116, col: 28 }, endLoc: { line: 116, col: 75 }, count: 0, ignored: 0 }, 4: { startLoc: { line: 120, col: 5 }, endLoc: { line: 127, col: 4 }, count: 0, ignored: 0 }, 5: { startLoc: { line: 118, col: 7 }, endLoc: { line: 119, col: 6 }, count: 0, ignored: 0 } }, branches: { 0: { startLoc: { line: 112, col: 9 }, endLoc: { line: 112, col: 24 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 }, 1: { startLoc: { line: 116, col: 13 }, endLoc: { line: 116, col: 26 }, trueCount: 0, falseCount: 0, group: {}, ignored: 0 } }, ignored: 0, index: 6 }, 7: { name: "Mt19937.random", count: 0, regions: { 0: { startLoc: { line: 129, col: 3 }, endLoc: { line: 133, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 130, col: 5 }, endLoc: { line: 133, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 7 }, 8: { name: "Mt19937.uniform", count: 0, regions: { 0: { startLoc: { line: 135, col: 3 }, endLoc: { line: 137, col: 4 }, count: 0, ignored: 0 }, 1: { startLoc: { line: 136, col: 5 }, endLoc: { line: 137, col: 4 }, count: 0, ignored: 0 } }, branches: {}, ignored: 0, index: 8 } }, exeLine: { 0: 12, 1: 13, 2: 15, 3: 16, 4: 17, 5: 18, 6: 19, 7: 22, 8: 23, 9: 24, 10: 25, 11: 26, 12: 27, 13: 28, 14: 29, 15: 30, 16: 31, 17: 35, 18: 36, 19: 37, 20: 38, 21: 39, 22: 40, 23: 41, 24: 42, 25: 43, 26: 44, 27: 45, 28: 46, 29: 47, 30: 48, 31: 51, 32: 55, 33: 56, 34: 57, 35: 58, 36: 59, 37: 60, 38: 61, 39: 62, 40: 63, 41: 64, 42: 66, 43: 70, 44: 71, 45: 72, 46: 74, 47: 75, 48: 76, 49: 79, 50: 80, 51: 81, 52: 82, 53: 83, 54: 85, 55: 88, 56: 89, 57: 90, 58: 91, 59: 92, 60: 93, 61: 94, 62: 95, 63: 96, 64: 97, 65: 98, 66: 100, 67: 101, 68: 102, 69: 103, 70: 104, 71: 105, 72: 107, 73: 108, 74: 111, 75: 112, 76: 113, 77: 114, 78: 115, 79: 116, 80: 118, 81: 120, 82: 121, 83: 122, 84: 123, 85: 124, 86: 125, 87: 126, 88: 129, 89: 130, 90: 131, 91: 132, 92: 135, 93: 136 } });
const N: number = 624;
const M: number = 397;
const MATRIX_A: number = 0x9908b0df;
const UPPER_MASK: number = 0x80000000;
const LOWER_MASK: number = 0x7fffffff;
/** SHA-512（64 字节）—— 官方 API，不手写。 */
function sha512Bytes(input: string): Array<number> {
    bjccovmvo8se1i.instrumentFunction(0);
    const md: cryptoFramework.Md = cryptoFramework.createMd('SHA512');
    const encoder: util.TextEncoder = new util.TextEncoder();
    const data: Uint8Array = encoder.encode(input);
    const blob: cryptoFramework.DataBlob = { data: data };
    md.updateSync(blob);
    const digest: cryptoFramework.DataBlob = md.digestSync();
    const out: Array<number> = [];
    for (let i = 0; i < digest.data.length; i++) {
        bjccovmvo8se1i.instrumentRegion(0, 1);
        out.push(digest.data[i]);
    }
    bjccovmvo8se1i.instrumentRegion(0, 2);
    return out;
}
/** UTF-8 编码（与 Python 的 str.encode() 同义）。 */
function utf8Bytes(input: string): Array<number> {
    bjccovmvo8se1i.instrumentFunction(1);
    const out: Array<number> = [];
    for (let i = 0; i < input.length; i++) {
        bjccovmvo8se1i.instrumentRegion(1, 1);
        const c: number = input.charCodeAt(i);
        if (c < 0x80) {
            bjccovmvo8se1i.instrumentBranch(1, 0, true);
            bjccovmvo8se1i.instrumentRegion(1, 2);
            out.push(c);
        }
        else {
            bjccovmvo8se1i.instrumentBranch(1, 0, false);
            bjccovmvo8se1i.instrumentRegion(1, 3);
            if (c < 0x800) {
                bjccovmvo8se1i.instrumentBranch(1, 1, true);
                bjccovmvo8se1i.instrumentRegion(1, 4);
                out.push(0xc0 | (c >> 6), 0x80 | (c & 0x3f));
            }
            else {
                bjccovmvo8se1i.instrumentBranch(1, 1, false);
                bjccovmvo8se1i.instrumentRegion(1, 5);
                if (c < 0xd800 || c >= 0xe000) {
                    bjccovmvo8se1i.instrumentBranch(1, 2, true);
                    bjccovmvo8se1i.instrumentRegion(1, 6);
                    out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 0x3f), 0x80 | (c & 0x3f));
                }
                else {
                    bjccovmvo8se1i.instrumentBranch(1, 2, false);
                    bjccovmvo8se1i.instrumentRegion(1, 7);
                    i++;
                    const c2: number = input.charCodeAt(i);
                    const cp: number = 0x10000 + ((c - 0xd800) << 10) + (c2 - 0xdc00);
                    out.push(0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3f), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
                }
            }
        }
    }
    bjccovmvo8se1i.instrumentRegion(1, 8);
    return out;
}
/** 把「字符串 + 它的 SHA-512 摘要」按 32 位低字在前拆成 key。 */
function seedWords(seedText: string): Array<number> {
    bjccovmvo8se1i.instrumentFunction(2);
    const body: Array<number> = utf8Bytes(seedText);
    const digest: Array<number> = sha512Bytes(seedText);
    const all: Array<number> = body.concat(digest);
    const words: Array<number> = [];
    for (let end = all.length; end > 0; end -= 4) {
        bjccovmvo8se1i.instrumentRegion(2, 1);
        const start: number = Math.max(0, end - 4);
        let w: number = 0;
        for (let i = start; i < end; i++) {
            bjccovmvo8se1i.instrumentRegion(2, 2);
            w = ((w * 256) + all[i]) >>> 0;
        }
        bjccovmvo8se1i.instrumentRegion(2, 4);
        words.push(w);
    }
    bjccovmvo8se1i.instrumentRegion(2, 3);
    return words;
}
/** MT19937（与 CPython 的 _randommodule.c 同义）。 */
export class Mt19937 {
    private mt: Array<number> = new Array<number>(N);
    private index: number = N;
    constructor(seedText: string) {
        bjccovmvo8se1i.instrumentFunction(3);
        bjccovmvo8se1i.instrumentRegion(3, 1);
        this.initGenrand(19650218);
        this.initByArray(seedWords(seedText));
    }
    private initGenrand(seed: number): void {
        bjccovmvo8se1i.instrumentFunction(4);
        this.mt[0] = seed >>> 0;
        for (let i = 1; i < N; i++) {
            bjccovmvo8se1i.instrumentRegion(4, 1);
            const prev: number = this.mt[i - 1];
            this.mt[i] = (Math.imul(1812433253, (prev ^ (prev >>> 30))) + i) >>> 0;
        }
        bjccovmvo8se1i.instrumentRegion(4, 2);
        this.index = N;
    }
    private initByArray(key: Array<number>): void {
        bjccovmvo8se1i.instrumentFunction(5);
        let i: number = 1;
        let j: number = 0;
        const k: number = Math.max(N, key.length);
        for (let c = 0; c < k; c++) {
            bjccovmvo8se1i.instrumentRegion(5, 1);
            const prev: number = this.mt[i - 1];
            this.mt[i] = ((this.mt[i] ^ Math.imul(prev ^ (prev >>> 30), 1664525))
                + key[j] + j) >>> 0;
            i++;
            j++;
            if (i >= N) {
                bjccovmvo8se1i.instrumentBranch(5, 0, true);
                bjccovmvo8se1i.instrumentRegion(5, 2);
                this.mt[0] = this.mt[N - 1];
                i = 1;
            }
            else {
                bjccovmvo8se1i.instrumentBranch(5, 0, false);
            }
            if (j >= key.length) {
                bjccovmvo8se1i.instrumentBranch(5, 1, true);
                bjccovmvo8se1i.instrumentRegion(5, 3);
                j = 0;
            }
            else {
                bjccovmvo8se1i.instrumentBranch(5, 1, false);
            }
        }
        for (let c = 0; c < N - 1; c++) {
            bjccovmvo8se1i.instrumentRegion(5, 4);
            const prev: number = this.mt[i - 1];
            this.mt[i] = ((this.mt[i] ^ Math.imul(prev ^ (prev >>> 30), 1566083941))
                - i) >>> 0;
            i++;
            if (i >= N) {
                bjccovmvo8se1i.instrumentBranch(5, 2, true);
                bjccovmvo8se1i.instrumentRegion(5, 5);
                this.mt[0] = this.mt[N - 1];
                i = 1;
            }
            else {
                bjccovmvo8se1i.instrumentBranch(5, 2, false);
            }
        }
        bjccovmvo8se1i.instrumentRegion(5, 6);
        this.mt[0] = 0x80000000;
        this.index = N;
    }
    genrandInt32(): number {
        bjccovmvo8se1i.instrumentFunction(6);
        if (this.index >= N) {
            bjccovmvo8se1i.instrumentBranch(6, 0, true);
            bjccovmvo8se1i.instrumentRegion(6, 1);
            for (let i = 0; i < N; i++) {
                bjccovmvo8se1i.instrumentRegion(6, 2);
                const y: number = (this.mt[i] & UPPER_MASK) | (this.mt[(i + 1) % N] & LOWER_MASK);
                this.mt[i] = this.mt[(i + M) % N] ^ (y >>> 1);
                if ((y & 1) === 1) {
                    bjccovmvo8se1i.instrumentBranch(6, 1, true);
                    bjccovmvo8se1i.instrumentRegion(6, 3);
                    this.mt[i] = (this.mt[i] ^ MATRIX_A) >>> 0;
                }
                else {
                    bjccovmvo8se1i.instrumentBranch(6, 1, false);
                }
            }
            bjccovmvo8se1i.instrumentRegion(6, 5);
            this.index = 0;
        }
        else {
            bjccovmvo8se1i.instrumentBranch(6, 0, false);
        }
        bjccovmvo8se1i.instrumentRegion(6, 4);
        let y: number = this.mt[this.index];
        this.index++;
        y = (y ^ (y >>> 11)) >>> 0;
        y = (y ^ ((y << 7) & 0x9d2c5680)) >>> 0;
        y = (y ^ ((y << 15) & 0xefc60000)) >>> 0;
        y = (y ^ (y >>> 18)) >>> 0;
        return y;
    }
    random(): number {
        bjccovmvo8se1i.instrumentFunction(7);
        bjccovmvo8se1i.instrumentRegion(7, 1);
        const a: number = this.genrandInt32() >>> 5;
        const b: number = this.genrandInt32() >>> 6;
        return (a * 67108864.0 + b) / 9007199254740992.0;
    }
    uniform(lo: number, hi: number): number {
        bjccovmvo8se1i.instrumentFunction(8);
        bjccovmvo8se1i.instrumentRegion(8, 1);
        return lo + (hi - lo) * this.random();
    }
}
