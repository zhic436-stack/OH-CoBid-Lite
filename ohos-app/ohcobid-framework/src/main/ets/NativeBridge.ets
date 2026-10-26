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
 * P1 只包 hello() 与 add()，证明三件事：库在设备上真被加载了、字符串往返没坏、
 * 数值往返没坏。P2 起把 encodeFrame / decodeFrames / benchmark 接到这里。
 */
import nativeLib from 'libohcobid_native.so';
import { logI, logE } from './Log';

interface OhcobidNative {
  hello(): string;
  add(a: number, b: number): number;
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
