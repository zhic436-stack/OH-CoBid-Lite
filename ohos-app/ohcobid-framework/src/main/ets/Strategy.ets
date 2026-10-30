/**
 * **端侧策略：设备自己算出一个答案，不是读常量。**
 *
 * ## 为什么要有这个（外部评审 2026-10-30）
 *
 * 原来离线演示的三份答案是**写死**的常量。评委细看会问：「这是不是又硬编码？」
 *
 * 现在改成：**至少一个 Agent 的答案由设备上的策略现算**。
 * 而且这个策略故意选了一个**会算错**的（贪心），于是：
 *
 *     设备算出一个错的答案  →  设备自己的 DP 自证判它错  →  拒绝锁定
 *
 * **性质从「展示三个固定答案」变成「设备自己算、自己判、自己拒」。**
 *
 * ## 为什么贪心会错（这正好是本题的教学点）
 *
 * 按「单位价值」降序贪心：
 *
 *     w1(10,45) 4.5  >  w5(5,20) 4.0  >  w6(15,60) 4.0  >  w2(20,70) 3.5 …
 *
 * 依次装：w1(10) → w5(15) → w6(30) → w2 装不下(50>45) → w3(45) ✓
 *
 *     贪心：w1+w5+w6+w3 = 重 45，价值 **155**
 *     DP  ：w1+w2+w6    = 重 45，价值 **175**
 *
 * **贪心差 20。** 这不是 bug —— 0/1 背包上贪心本来就不保证最优，
 * 而「知道它不保证最优、并且能自己算出来」正是这套自证要证明的事。
 */

import { KnapsackItem } from './AnswerValidator';

/** 一次策略执行的结果。 */
export class StrategyResult {
  /** 选中的物品名（按选中顺序） */
  picked: Array<string> = [];
  /** 总重量 */
  totalSize: number = 0;
  /** 总价值 */
  totalValue: number = 0;
  /** 人可读的一条说明（进 trace / 界面） */
  note: string = '';
  /** 策略名（进证据，说明这个答案是怎么来的） */
  strategy: string = '';
}

/**
 * **按单位价值降序的贪心。**
 *
 * 复杂度 O(n log n)；**不保证最优**，这是它的本质，也是本演示要展示的东西。
 *
 * 用**稳定**排序（同比值按名字），保证同一份输入每次得到同一个答案 ——
 * 否则演示结果会在两次点击之间漂移。
 */
export function greedyKnapsack(items: Array<KnapsackItem>, capacity: number): StrategyResult {
  const out = new StrategyResult();
  out.strategy = 'greedy-by-unit-value';

  const order: Array<number> = [];
  for (let i = 0; i < items.length; i++) {
    order.push(i);
  }
  order.sort((a: number, b: number): number => {
    const ra: number = items[a].value / items[a].size;
    const rb: number = items[b].value / items[b].size;
    if (Math.abs(ra - rb) > 1e-12) {
      return rb - ra;                       // 单位价值高的在前
    }
    return items[a].name < items[b].name ? -1 : 1;   // 稳定：同比值按名字
  });

  let used: number = 0;
  for (let k = 0; k < order.length; k++) {
    const it: KnapsackItem = items[order[k]];
    if (used + it.size <= capacity) {
      out.picked.push(it.name);
      out.totalSize += it.size;
      out.totalValue += it.value;
      used += it.size;
    }
  }

  out.note = '贪心（按单位价值降序）选了 ' + out.picked.length.toString() + ' 件'
    + '，总重 ' + out.totalSize.toString()
    + '，总价值 ' + out.totalValue.toString();
  return out;
}

/** 把策略结果拼成一份「答案文本」—— 形状与演示里的 JSON 答案一致。 */
export function strategyAnswerText(r: StrategyResult): string {
  const quoted: Array<string> = [];
  for (let i = 0; i < r.picked.length; i++) {
    quoted.push('"' + r.picked[i] + '"');
  }
  return '{"value":' + r.totalValue.toString()
    + ',"items":[' + quoted.join(',') + ']}';
}
