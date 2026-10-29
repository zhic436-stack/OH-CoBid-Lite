/**
 * **端侧消息完整性：HMAC-SHA256 + 时间窗 + nonce 去重。**
 *
 * ## 三句话的出处（外部评审 2026-10-30）
 *
 * 1. **只签确定性序列化**，别签整个对象 —— JSON 键序一变签名就废；
 * 2. **时间窗 + nonce 去重必须一起做** —— 单有 HMAC 挡不住重放，
 *    这是 Python 侧 `src/ohcobid/transport/signed.py` 已经写清楚的结论；
 * 3. **密钥先用本地固定值**，文档明写「演示用 toy key，生产需 hichain 分发」。
 *    **不要装作这是安全设计。**
 *
 * ## 规范串（规范序，不受 JSON 键序影响）
 *
 *     message_id | timestamp | sender | receiver | kind | payload
 *
 * - 用 `|` 分隔，**不是** JSON —— 键序问题从根上消失；
 * - `payload` 已经在发送前用**排序后的键**拼成 `k=v;k=v`，
 *   所以同一内容必然同一字节串（与 Python `encode(sort_keys=True)` 同语义）；
 * - 字段里若出现 `|` 或 `;`，先做转义（`\p` / `\s`），否则串结构会被拆坏。
 *
 * ## 这个模块**不**声称什么
 *
 * - **不是安全设计**：toy key 硬编码在代码里，任何拿到 HAP 的人都能提取；
 * - **不做密钥分发**：生产要走 hichain / 设备配对；
 * - **不防内部人**：拥有设备的人能改 key。
 *
 * 它证明的是**机制在设备上能跑**：算得出签名、验得出篡改、挡得住重放。
 * 这三件事在主机侧 Python 里已经有 312 行实现 + 测试；这里是端侧的第一份。
 */

import { cryptoFramework } from '@kit.CryptoArchitectureKit';
import { util } from '@kit.ArkTS';
import { logI, logW } from './Log';

/** 演示用的 toy key —— **明写在文档里：生产需 hichain 分发，这不是安全设计**。 */
export const DEMO_TOY_KEY: string = 'ohcobid-toy-key-2026-not-a-secret';

/** 时间窗：±300 秒。超出即拒（与 Python 侧同一量级）。 */
export const WINDOW_SECONDS: number = 300;

/** 一条待签消息的最小字段集。 */
export class SignedEnvelope {
  messageId: string = '';
  /** 发送时刻，**毫秒**（`Date.now()`） */
  timestamp: number = 0;
  sender: string = '';
  receiver: string = '';
  kind: string = '';
  /** 已规范化（键排序、`k=v;k=v`）的载荷串 */
  payload: string = '';
  /** 十六进制 HMAC-SHA256；空串 = 未签名 */
  signature: string = '';
}

/** 转义：先把分隔符换成转义序列，保证串结构不会被字段内容拆坏。 */
function esc(raw: string): string {
  return raw.replace(/\\/g, '\\\\').replace(/\|/g, '\\p').replace(/;/g, '\\s');
}

/**
 * **规范串** —— 唯一允许进 HMAC 的字节来源。
 *
 * 不含 `signature` 自身（否则签完再签，永远对不上）。
 */
export function canonicalOf(env: SignedEnvelope): string {
  return [
    esc(env.messageId),
    env.timestamp.toString(),
    esc(env.sender),
    esc(env.receiver),
    esc(env.kind),
    esc(env.payload),
  ].join('|');
}

/** 载荷规范化：键排序后拼 `k=v;k=v`（与 Python `sort_keys=True` 同语义）。 */
export function canonicalPayload(fields: Map<string, string>): string {
  const keys: Array<string> = [];
  fields.forEach((_v: string, k: string) => {
    keys.push(k);
  });
  keys.sort();
  const parts: Array<string> = [];
  for (let i = 0; i < keys.length; i++) {
    parts.push(esc(keys[i]) + '=' + esc(fields.get(keys[i]) as string));
  }
  return parts.join(';');
}

function toBytes(text: string): Uint8Array {
  const encoder = new util.TextEncoder();
  return encoder.encodeInto(text);
}

function toHex(bytes: Uint8Array): string {
  let out: string = '';
  for (let i = 0; i < bytes.length; i++) {
    const h: string = bytes[i].toString(16);
    out += h.length === 1 ? '0' + h : h;
  }
  return out;
}

/** HMAC-SHA256 的十六进制串。`cryptoFramework.createMac('SHA256')` 在模拟器上可跑。 */
async function hmacHex(key: string, text: string): Promise<string> {
  const mac: cryptoFramework.Mac = cryptoFramework.createMac('SHA256');
  const symKey: cryptoFramework.SymKey =
    await cryptoFramework.createSymKeyGenerator('HMAC').convertKey({ data: toBytes(key) });
  await mac.init(symKey);
  await mac.update({ data: toBytes(text) });
  const out: cryptoFramework.DataBlob = await mac.doFinal();
  return toHex(out.data);
}

/** 给一条消息签名（就地写回 `signature`）。 */
export async function signMessage(env: SignedEnvelope, key: string = DEMO_TOY_KEY): Promise<string> {
  const sig: string = await hmacHex(key, canonicalOf(env));
  env.signature = sig;
  return sig;
}

/** nonce 台账：`message_id` 天然唯一，就是 nonce。 */
export class NonceLedger {
  private seen: Map<string, number> = new Map<string, number>();

  /** 收紧到时间窗内，防止台账无限增长。 */
  private prune(now: number): void {
    const dead: Array<string> = [];
    this.seen.forEach((ts: number, id: string) => {
      if (now - ts > WINDOW_SECONDS * 1000) {
        dead.push(id);
      }
    });
    for (let i = 0; i < dead.length; i++) {
      this.seen.delete(dead[i]);
    }
  }

  /** 第一次见 -> true 并记账；见过 -> false（重放）。 */
  admit(messageId: string, now: number): boolean {
    this.prune(now);
    if (this.seen.has(messageId)) {
      return false;
    }
    this.seen.set(messageId, now);
    return true;
  }

  get size(): number {
    return this.seen.size;
  }
}

/** 验签结果。 */
export class AuthVerdict {
  ok: boolean = false;
  /** `ok` / `bad_signature` / `stale` / `from_future` / `replayed` / `unsigned` */
  reason: string = '';
}

/**
 * 验一条消息：**签名 -> 时间窗 -> nonce**，三步都要过。
 *
 * 顺序有意为之：
 * 1. 先查 `signature` 是否为空（未签名的直接拒，不浪费算力）；
 * 2. 再验签名（**先确认这条消息没被改**，再谈它新不新）；
 * 3. 再查时间窗；
 * 4. 最后查 nonce。
 *
 * 反过来（先查 nonce）会有一个坏处：攻击者可以用**伪造的** message_id 把台账塞满。
 */
export async function verifyMessage(
  env: SignedEnvelope,
  ledger: NonceLedger,
  now: number = Date.now(),
  key: string = DEMO_TOY_KEY,
): Promise<AuthVerdict> {
  const out = new AuthVerdict();

  if (env.signature.length === 0) {
    out.reason = 'unsigned';
    logW('OCMAC', 'verify FAIL (reason=unsigned, id=' + env.messageId + ')');
    return out;
  }

  const expected: string = await hmacHex(key, canonicalOf(env));
  if (expected !== env.signature) {
    out.reason = 'bad_signature';
    logW('OCMAC', 'verify FAIL (reason=bad_signature, id=' + env.messageId + ')');
    return out;
  }

  const delta: number = now - env.timestamp;
  if (delta > WINDOW_SECONDS * 1000) {
    out.reason = 'stale';
    logW('OCMAC', 'verify FAIL (reason=stale, id=' + env.messageId
      + ', age=' + Math.floor(delta / 1000).toString() + 's)');
    return out;
  }
  if (delta < -WINDOW_SECONDS * 1000) {
    out.reason = 'from_future';
    logW('OCMAC', 'verify FAIL (reason=from_future, id=' + env.messageId + ')');
    return out;
  }

  if (!ledger.admit(env.messageId, now)) {
    out.reason = 'replayed';
    logW('OCMAC', 'verify FAIL (reason=replayed, id=' + env.messageId + ')');
    return out;
  }

  out.ok = true;
  out.reason = 'ok';
  logI('OCMAC', 'verify OK (id=' + env.messageId + ', sig=' + expected.substring(0, 16) + '…)');
  return out;
}
