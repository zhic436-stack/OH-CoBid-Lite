/**
 * **演示用的固定向量 —— 只有这一份。**
 *
 * ## 为什么要有这个文件（2026-10-30）
 *
 * 之前 `Index.ets`（App 演示页）和 `negotiation-test.mjs`（Node 断言）
 * **各写了一套物品表**：
 *
 *     演示页：w1(12,45) w2(18,70) w4(24,90) …
 *     测试  ：w1(10,45) w2(20,70) w4(25,80) …
 *
 * 两套的 DP 最优**恰好都是 175**，所以测试通过、演示也「对」。
 *
 * **⇒ 那是巧合，不是验证。** 换一天改一个数，测试照样绿、演示照样错。
 *
 * 外部评审把这条指出来时用的说法很准：
 * **「我测的东西，和用户看到的东西，是不是同一份数据？」**
 *
 * ## 规矩
 *
 * **任何「演示页会显示」的输入，都必须从这里取。**
 * 测试断言也断言这一份。两边引用同一个常量，才叫「测的就是看到的」。
 */

import { KnapsackItem, TaskRule } from './AnswerValidator';

/** 演示任务 id（测试与 App 共用，避免又出现「两套 id」）。 */
export const DEMO_TASK_ID: string = 'offline-demo';

/** 演示背包的容量。 */
export const DEMO_CAPACITY: number = 45;

/** 演示背包的物品表 —— **七件，DP 最优 = 175（w1 + w2 + w6 = 10+20+15 = 45）**。 */
export const DEMO_ITEMS: Array<[string, number, number]> = [
  ['w1', 10, 45],
  ['w2', 20, 70],
  ['w3', 15, 30],
  ['w4', 25, 80],
  ['w5', 5, 20],
  ['w6', 15, 60],
  ['w7', 30, 90],
];

/** DP 最优值（写死在这里是为了让**测试和演示都引用同一个数**，不是两处各写 175）。 */
export const DEMO_OPTIMAL_VALUE: number = 175;

/**
 * 三份答案的来源。
 *
 * **`agent_C` 不再是常量** —— 它由 `Strategy.ets` 的贪心策略**在设备上现算**。
 * 这是外部评审 2026-10-30 的 P0：
 * 「至少一个 Agent 的答案由设备上的策略生成，然后被 DP 自证判错」。
 *
 * **`__GREEDY__` 是一个哨兵**：`Index.ets` 见到它就调 `greedyKnapsack`，
 * 把结果当答案。这样演示里有一个答案**真的来自计算**，不是抄来的。
 */
export const GREEDY_SENTINEL: string = '__GREEDY__';

/** 三份答案：A 常量（赢家，数值对选择错）、B 常量（对）、C **策略现算（会算错）**。 */
export const DEMO_ANSWERS: Array<[string, string]> = [
  ['agent_A', '{"value":175,"items":["w1","w2"]}'],            // 赢家：数值对、只选了 115
  ['agent_B', '{"value":175,"items":["w1","w2","w6"]}'],        // 对：175 = DP 最优
  ['agent_C', GREEDY_SENTINEL],                                 // **设备现算的贪心答案**
];

/**
 * 造一份演示用的 `TaskRule`。
 *
 * **`expected` 刻意留空** —— 这个规则靠 DP 从 `items` + `capacity` 重算，
 * 一行标准答案都不读。谁想加回 `expected`，先想清楚为什么。
 */
export function demoRule(): TaskRule {
  const rule = new TaskRule();
  rule.taskId = DEMO_TASK_ID;
  rule.ruleId = 'knapsack_dp';
  rule.ruleVersion = 'v1';
  rule.expected = '';                 // **故意留空**
  rule.capacity = DEMO_CAPACITY;
  rule.items = DEMO_ITEMS.map((t: [string, number, number]): KnapsackItem => {
    const it = new KnapsackItem();
    it.name = t[0];
    it.size = t[1];
    it.value = t[2];
    return it;
  });
  return rule;
}
