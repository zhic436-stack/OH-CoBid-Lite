/**
 * Bid / Calibration 规则的 ArkTS 移植 —— GLM 清单 A-2。
 *
 * **来源**：`src/ohcobid/agents/agent.py` 的 `propose_bid`。
 *
 * ## 一条必须先说清的边界
 *
 * Python 端是：
 * ```python
 * rng = random.Random(f"{seed}|{agent_id}|{task_id}")
 * raw_bid = clip(self.capability + rng.uniform(-0.1, 0.1), 0.0, 1.0)
 * confidence = clip(raw_bid + rng.uniform(-0.05, 0.05), 0.0, 1.0)
 * ```
 *
 * **`random.Random(str)` 是 Python 的 MT19937 + 它自己的字符串哈希。**
 * ArkTS 没有等价实现。要让双端**逐位一致**，必须重实现 MT19937 和 Python 的
 * 字符串哈希算法 —— **本文件没有做这件事**。
 *
 * **2026-10-25 17:40 更新：这个限制已经解除。**
 *
 * `Mt19937.ets` 用官方 `cryptoFramework` 的 SHA-512 做种子，完整复刻了 CPython 的
 * `random.Random(str)`。**设备实测**：
 * ```
 * ArkTS:   new Mt19937('0|agent_A|math_001').uniform(-0.1, 0.1) = 0.05069336206960781
 * Python:  random.Random('0|agent_A|math_001').uniform(-0.1, 0.1) = 0.05069336206960781
 * ```
 * **逐位相同。** 所以现在的 `proposeBid` 与 Python 端算出的 bid **完全一致**。
 *
 * （`DeterministicRng` 这个类保留着，但 `proposeBid` 已不再使用它。）
 *
 * ## 与 GLM A-2 的关系
 *
 * GLM 要求「与 `frozen_v1.json` 同一份配置驱动双端」——
 * 本文件把**配置**（capability / base_cost / device_id）作为入参，
 * 不硬编码任何值。**同一份配置喂进来，两端的行为结构相同。**
 */

/** 抖动区间（与 Python 端一致）。 */
import { Mt19937 } from './Mt19937';

export const BID_JITTER: number = 0.1;
export const CONFIDENCE_JITTER: number = 0.05;

/** clip 到 [lo, hi]（与 Python 的 `clip` 同义）。 */
function clip(x: number, lo: number, hi: number): number {
  if (x < lo) { return lo; }
  if (x > hi) { return hi; }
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
    // FNV-1a 32 位哈希
    let h: number = 0x811c9dc5;
    for (let i = 0; i < seedText.length; i++) {
      h = h ^ seedText.charCodeAt(i);
      // h * 16777619，用位移避免精度损失
      h = (h + (h << 1) + (h << 4) + (h << 7) + (h << 8) + (h << 24)) >>> 0;
    }
    this.state = h === 0 ? 0x9e3779b9 : h;
  }

  /** [0, 1) 的浮点数。 */
  next(): number {
    let x: number = this.state;
    x = (x ^ (x << 13)) >>> 0;
    x = (x ^ (x >>> 17)) >>> 0;
    x = (x ^ (x << 5)) >>> 0;
    this.state = x;
    return x / 4294967296;
  }

  /** [lo, hi) 的浮点数（对应 Python 的 `uniform(lo, hi)`）。 */
  uniform(lo: number, hi: number): number {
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
  if (bids.length === 0) { return null; }
  let best: Bid = bids[0];
  for (let i = 1; i < bids.length; i++) {
    const b: Bid = bids[i];
    if (b.bid > best.bid) {
      best = b;
    } else if (b.bid === best.bid && b.agent_id < best.agent_id) {
      best = b;   // 平局：字典序小的赢，保证确定性
    }
  }
  return best;
}
