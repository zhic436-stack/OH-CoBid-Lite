/**
 * CPython `random.Random` 的精确移植（MT19937 + SHA-512 种子）—— GLM A-4 的前置。
 *
 * 三段链路（与 CPython 一一对应）：
 * 1. 种子转换：a = str.encode() + sha512(str).digest()，再按大端转整数
 * 2. init_by_array：大整数按 32 位低字在前拆成 key
 * 3. genrand_res53：两次 32 位抽取拼成 53 位精度
 *
 * **SHA-512 用官方 API（cryptoFramework），不手写** ——
 * 2026-10-25 我手写过一版假的压缩函数，已删除。见 docs/A4-MT19937-FINDING.md。
 */
import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import util from '@ohos.util';

const N: number = 624;
const M: number = 397;
const MATRIX_A: number = 0x9908b0df;
const UPPER_MASK: number = 0x80000000;
const LOWER_MASK: number = 0x7fffffff;

/** SHA-512（64 字节）—— 官方 API，不手写。 */
function sha512Bytes(input: string): Array<number> {
  const md: cryptoFramework.Md = cryptoFramework.createMd('SHA512');
  const encoder: util.TextEncoder = new util.TextEncoder();
  const data: Uint8Array = encoder.encode(input);
  const blob: cryptoFramework.DataBlob = { data: data };
  md.updateSync(blob);
  const digest: cryptoFramework.DataBlob = md.digestSync();
  const out: Array<number> = [];
  for (let i = 0; i < digest.data.length; i++) { out.push(digest.data[i]); }
  return out;
}

/** UTF-8 编码（与 Python 的 str.encode() 同义）。 */
function utf8Bytes(input: string): Array<number> {
  const out: Array<number> = [];
  for (let i = 0; i < input.length; i++) {
    const c: number = input.charCodeAt(i);
    if (c < 0x80) { out.push(c); }
    else if (c < 0x800) { out.push(0xc0 | (c >> 6), 0x80 | (c & 0x3f)); }
    else if (c < 0xd800 || c >= 0xe000) {
      out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 0x3f), 0x80 | (c & 0x3f));
    } else {
      i++;
      const c2: number = input.charCodeAt(i);
      const cp: number = 0x10000 + ((c - 0xd800) << 10) + (c2 - 0xdc00);
      out.push(0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3f),
        0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
    }
  }
  return out;
}

/** 把「字符串 + 它的 SHA-512 摘要」按 32 位低字在前拆成 key。 */
function seedWords(seedText: string): Array<number> {
  const body: Array<number> = utf8Bytes(seedText);
  const digest: Array<number> = sha512Bytes(seedText);
  const all: Array<number> = body.concat(digest);
  const words: Array<number> = [];
  for (let end = all.length; end > 0; end -= 4) {
    const start: number = Math.max(0, end - 4);
    let w: number = 0;
    for (let i = start; i < end; i++) { w = ((w * 256) + all[i]) >>> 0; }
    words.push(w);
  }
  return words;
}

/** MT19937（与 CPython 的 _randommodule.c 同义）。 */
export class Mt19937 {
  private mt: Array<number> = new Array<number>(N);
  private index: number = N;

  constructor(seedText: string) {
    this.initGenrand(19650218);
    this.initByArray(seedWords(seedText));
  }

  private initGenrand(seed: number): void {
    this.mt[0] = seed >>> 0;
    for (let i = 1; i < N; i++) {
      const prev: number = this.mt[i - 1];
      this.mt[i] = (Math.imul(1812433253, (prev ^ (prev >>> 30))) + i) >>> 0;
    }
    this.index = N;
  }

  private initByArray(key: Array<number>): void {
    let i: number = 1;
    let j: number = 0;
    const k: number = Math.max(N, key.length);
    for (let c = 0; c < k; c++) {
      const prev: number = this.mt[i - 1];
      this.mt[i] = ((this.mt[i] ^ Math.imul(prev ^ (prev >>> 30), 1664525))
        + key[j] + j) >>> 0;
      i++; j++;
      if (i >= N) { this.mt[0] = this.mt[N - 1]; i = 1; }
      if (j >= key.length) { j = 0; }
    }
    for (let c = 0; c < N - 1; c++) {
      const prev: number = this.mt[i - 1];
      this.mt[i] = ((this.mt[i] ^ Math.imul(prev ^ (prev >>> 30), 1566083941))
        - i) >>> 0;
      i++;
      if (i >= N) { this.mt[0] = this.mt[N - 1]; i = 1; }
    }
    this.mt[0] = 0x80000000;
    this.index = N;
  }

  genrandInt32(): number {
    if (this.index >= N) {
      for (let i = 0; i < N; i++) {
        const y: number = (this.mt[i] & UPPER_MASK) | (this.mt[(i + 1) % N] & LOWER_MASK);
        this.mt[i] = this.mt[(i + M) % N] ^ (y >>> 1);
        if ((y & 1) === 1) { this.mt[i] = (this.mt[i] ^ MATRIX_A) >>> 0; }
      }
      this.index = 0;
    }
    let y: number = this.mt[this.index];
    this.index++;
    y = (y ^ (y >>> 11)) >>> 0;
    y = (y ^ ((y << 7) & 0x9d2c5680)) >>> 0;
    y = (y ^ ((y << 15) & 0xefc60000)) >>> 0;
    y = (y ^ (y >>> 18)) >>> 0;
    return y;
  }

  random(): number {
    const a: number = this.genrandInt32() >>> 5;
    const b: number = this.genrandInt32() >>> 6;
    return (a * 67108864.0 + b) / 9007199254740992.0;
  }

  uniform(lo: number, hi: number): number {
    return lo + (hi - lo) * this.random();
  }
}
