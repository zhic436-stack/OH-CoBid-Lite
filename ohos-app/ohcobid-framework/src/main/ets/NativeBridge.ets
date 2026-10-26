/*
 * 原生层绑定：ArkTS → NAPI → C
 *
 * ArkTS 侧的写法是**直接 import 那个 .so**（`libohcobid_native.so`），
 * 不需要 `napi.loadLibrary` —— 后者的 `@ohos.arkui.napi` 在 API 26 上不存在，
 * 编译会直接报 `Cannot find module`。
 *
 * 名字必须是 `lib<模块名>.so`：CMakeLists 里 add_library 的目标名 +
 * napi_init.cpp 里 nm_modname 都要对上，否则运行时加载不到。
 *
 * 分工：**JSON 序列化在 ArkTS 侧，C 只做分帧**。所以下面 codecSelfTest()
 * 能拿两边对同一串 body 编出来的字节直接比 —— 比的都是同一件事。
 */
import nativeLib from 'libohcobid_native.so';
import util from '@ohos.util';

import { logI, logE } from './Log';

interface CodecBenchResult {
  encodeNs: number;
  decodeNs: number;
  rounds: number;
  frames: number;
  bodySize: number;
}

interface OhcobidNative {
  hello(): string;
  add(a: number, b: number): number;
  encodeFrame(body: string): ArrayBuffer;
  decodeFrames(buf: ArrayBuffer): string[];
  codecBench(rounds: number, bodySize: number): CodecBenchResult;
}

const lib: OhcobidNative = nativeLib as OhcobidNative;

/** 原生层可用吗。模块加载失败会在 import 期就抛出，所以能跑到这里就说明可用。 */
export function nativeAvailable(): boolean {
  return lib !== undefined && lib !== null;
}

/** 一句话自检，返回原生层给的字符串。 */
export function nativeHello(): string {
  try {
    const s: string = lib.hello();
    logI('native', 'hello -> ' + s);
    return s;
  } catch (e) {
    logE('native', 'hello threw: ' + (e as Error).message);
    return 'hello-threw: ' + (e as Error).message;
  }
}

/** 数值往返自检。 */
export function nativeAdd(a: number, b: number): number {
  try {
    return lib.add(a, b);
  } catch (e) {
    logE('native', 'add threw: ' + (e as Error).message);
    return -999999;
  }
}

/**
 * ArkTS 侧的参考实现 —— 与 DSoftBusGateway.encodeFrame 同一规格。
 * 抽在这里只为让下面的比对有个「不依赖 C」的基准。
 */
function arktsEncodeFrame(body: string): ArrayBuffer {
  const bytes: Uint8Array = new util.TextEncoder().encode(body);
  const frame: ArrayBuffer = new ArrayBuffer(4 + bytes.length);
  const view: DataView = new DataView(frame);
  view.setUint32(0, bytes.length, false);
  new Uint8Array(frame, 4).set(bytes);
  return frame;
}

/**
 * 逐字节对照：同一串 body，C 编出来的帧与 ArkTS 编出来的帧必须完全相同。
 *
 * 返回形如 `identical:300:304`（前缀 + body 字节数 + 帧字节数）或 `diff@12:c=0x61a=0x62`。
 * 这个函数是 P2 的验收依据 —— 不是「看起来一样」，是逐字节比。
 */
export function codecSelfTest(body: string): string {
  try {
    const fromC: ArrayBuffer = lib.encodeFrame(body);
    const fromArk: ArrayBuffer = arktsEncodeFrame(body);
    const c: Uint8Array = new Uint8Array(fromC);
    const a: Uint8Array = new Uint8Array(fromArk);

    if (c.length !== a.length) {
      return `len-diff:c=${c.length},arkts=${a.length}`;
    }
    for (let i = 0; i < c.length; i++) {
      if (c[i] !== a[i]) {
        return `diff@${i}:c=${c[i]},arkts=${a[i]}`;
      }
    }

    // 再验一次解码：C 解出来的字符串必须原样等于输入
    const back: string[] = lib.decodeFrames(fromC);
    if (back.length !== 1 || back[0] !== body) {
      return `decode-diff:n=${back.length}`;
    }

    return `identical:${new util.TextEncoder().encode(body).length}:${c.length}`;
  } catch (e) {
    logE('native', 'codecSelfTest threw: ' + (e as Error).message);
    return 'threw: ' + (e as Error).message;
  }
}

/**
 * 原生分帧吞吐 —— 只测 C 侧纯分帧（不含 JSON）。
 * 拿它和 ArkTS 的 arktsEncodeFrame 循环比，就是「原生层快多少」。
 */
export function nativeCodecBench(rounds: number, bodySize: number): string {
  try {
    const r: CodecBenchResult = lib.codecBench(rounds, bodySize);
    const per_encode: number = r.encodeNs / r.rounds;
    const per_decode: number = r.decodeNs / r.rounds;
    return `n=${r.rounds} body=${r.bodySize}B enc=${per_encode.toFixed(0)}ns dec=${per_decode.toFixed(0)}ns`;
  } catch (e) {
    logE('native', 'codecBench threw: ' + (e as Error).message);
    return 'bench-threw: ' + (e as Error).message;
  }
}
/**
 * 同一件事的 ArkTS 实现，跑同样的轮数 —— 用它和 nativeCodecBench 相比得到倍数。
 *
 * 注意：这里测的是「ArkTS 里做同样的字节搬运」要多久，
 * 不是「ArkTS 能不能做」——两边都能做，问题是快慢。
 * 用 performance.now() 取毫秒，再换算成纳秒，精度不如 clock_gettime，
 * 所以轮数要够大（默认 2000 轮）才能把噪声压下去。
 */
export function arktsCodecBench(rounds: number, bodySize: number): string {
  const body: string = 'a'.repeat(bodySize);
  const t0: number = Date.now();
  let sink: number = 0;
  for (let r = 0; r < rounds; r++) {
    const buf: ArrayBuffer = arktsEncodeFrame(body);
    sink += new Uint8Array(buf).length;
  }
  const t1: number = Date.now();
  const perEncodeMs: number = (t1 - t0) / rounds;
  return `n=${rounds} body=${bodySize}B enc=${(perEncodeMs * 1e6).toFixed(0)}ns (sink=${sink})`;
}

/**
 * 两边对照：C 的纳秒数 ÷ ArkTS 的纳秒数 = 原生层快多少倍。
 *
 * 这是 P4 要的那个数字。返回一句话，直接显示在界面上。
 */
export function codecSpeedup(rounds: number, bodySize: number): string {
  try {
    const c = lib.codecBench(rounds, bodySize);
    const cNs: number = c.encodeNs / c.rounds;

    const body: string = 'a'.repeat(bodySize);
    // 预热：让 JIT 与首次分配先发生，别把它算进测量区间
    for (let w = 0; w < 200; w++) {
      new Uint8Array(arktsEncodeFrame(body));
    }

    /*
     * 计时器只能用毫秒的 —— ArkTS 没有纳秒时钟。
     *
     * `systemDateTime.TimeType` 只有 STARTUP / ACTIVE 两个值，都是毫秒；
     * 想用 `NANOSECOND` 编译会直接报 "Property 'NANOSECOND' does not exist"。
     *
     * 所以精度靠**轮数**堆出来：10 万轮 × 3.5µs ≈ 350ms，
     * 也就是 350 个毫秒刻度，相对误差约 0.3% —— 够用来说明倍数了。
     * 早先用 2000 轮只有 7 个刻度，那个 20.3x 是方向对、位数不可信的。
     */
    const t0: number = Date.now();
    /*
     * sink 必须被累加**并且最终被读**，否则编译器可能把整个循环体的分配消掉 ——
     * 那样测出来的就是"空循环有多快"。下面把它塞进返回值里。
     */
    let sink: number = 0;
    for (let r = 0; r < rounds; r++) {
      const buf: ArrayBuffer = arktsEncodeFrame(body);
      sink += new Uint8Array(buf).length;
    }
    const t1: number = Date.now();

    /*
     * 单位换算：Date.now() 给毫秒。
     *   (t1 - t0) / rounds  = 每轮毫秒
     *   × 1e6               = 每轮纳秒（要和 C 侧的 clock_gettime 纳秒对齐）
     * 漏掉 × 1e6 的话，10 万轮会显示成 0ns —— 这个 bug 我踩过一次。
     */
    const aNs: number = ((t1 - t0) / rounds) * 1e6;
    const ratio: number = aNs / cNs;
    return `C ${cNs.toFixed(0)}ns vs ArkTS ${aNs.toFixed(0)}ns = ${ratio.toFixed(1)}x (n=${rounds},chk=${sink > 0 ? 1 : 0})`;
  } catch (e) {
    logE('native', 'codecSpeedup threw: ' + (e as Error).message);
    return 'speedup-threw: ' + (e as Error).message;
  }
}

