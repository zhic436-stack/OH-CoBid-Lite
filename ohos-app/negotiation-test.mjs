/**
 * 端侧协商逻辑的**可执行测试** —— 在 Node 里跑真的 `.ets` 源码。
 *
 * ## 为什么需要它
 *
 * `AnswerValidator.ets` / `Negotiation.ets` 是端侧**唯一做判断**的代码。
 * 但它们跑在鸿蒙上，而本机没有模拟器在跑（`hdc list targets` 是空的）。
 * 那就只剩「能编译」这一层保证 —— **编译通过不等于判得对**。
 *
 * 这四个文件是**纯 TypeScript**（无装饰器、无 enum、无平台 import），
 * 所以可以用 Node 24 的原生类型剥离直接执行：
 *
 *     node --experimental-strip-types ohos-app/negotiation-test.mjs
 *
 * ## 测什么
 *
 * 1. 规则判定本身（数值 / 文本 / JSON 键 / 空答 / 不认识的规则）
 * 2. **协商链路**：赢家答案被判否 → 未胜者有权提异议 → 附证据证书 → 阻断锁
 * 3. **反向**：赢家答案通过 ⇒ 不提异议 ⇒ 可锁（防「修过头」）
 * 4. **资格**：自己答案也不对的 Agent **不该**有资格提异议
 * 5. **判不了就不猜**：规则不认识 ⇒ `judged=false`，不提异议
 * 6. 答案标签能把结论绑到答案上（换答案 ⇒ 换标签）
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const HERE = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'));
const SRC = path.join(HERE, 'ohcobid-framework', 'src', 'main', 'ets');
const NEEDED = [
  'Mt19937.ets', 'Bidding.ets', 'VdrStateMachine.ets', 'AnswerValidator.ets', 'Negotiation.ets',
  'DemoVectors.ets', 'Strategy.ets', 'Log.ets',
];

// **平台桩**：`Mt19937.ets` 用 `@kit.CryptoArchitectureKit` 的 SHA-512 与 `@ohos.util` 的
// TextEncoder —— 这两个在 Node 里没有。这里用 Node 的 crypto 提供**同一个算法**，
// 于是被执行的仍然是**真文件**，只是密码学后端换成了等价的实现。
//
// ⚠️ 本测试**不**用来验 MT19937 与 CPython 的一致性 —— 那由设备上的黄金向量负责
// （`docs/A4-BID-VECTORS-REFERENCE.md`，9 条向量 diff=0）。这里只要竞价能跑起来。
// ---- 平台桩：Mt19937.ets 用 @kit.CryptoArchitectureKit 的 SHA-512 与 @ohos.util ----
// 这两个在 Node 里没有。这里用 Node 的 crypto 提供同一个算法，
// 所以被执行的仍然是真文件，只是密码学后端换成了等价实现。
// 本测试不验 MT19937 与 CPython 的一致性 —— 那由设备上的黄金向量负责。
const STUB_LINES = [
  "import { createHash } from 'node:crypto';",
  'export const cryptoFramework = {',
  '  createMd() {',
  '    const chunks = [];',
  '    return {',
  '      updateSync(blob) { chunks.push(blob.data); },',
  '      digestSync() {',
  "        const h = createHash('sha512');",
  '        for (const c of chunks) { h.update(c); }',
  '        return { data: new Uint8Array(h.digest()) };',
  '      },',
  '    };',
  '  },',
  '};',
  // **一个对象同时当 util 与 hilog 用**（`Log.ets` 是 `import hilog from '@ohos.hilog'`，
  // `Mt19937` 是 `import util from '@ohos.util'` —— 两者都吃 default import）。
  'const _plat = {',
  '  TextEncoder: class {',
  "    encode(s) { return new Uint8Array(Buffer.from(s, 'utf8')); }",
  '  },',
  '  // hilog 桩：只是不让 import 失败 —— 日志内容在 Node 里不验（设备上用 hilog 原文验）',
  '  info: (..._a) => {},',
  '  warn: (..._a) => {},',
  '  error: (..._a) => {},',
  '  debug: (..._a) => {},',
  '};',
  'const util = _plat;',
  'const hilog = _plat;',
  'export { util, hilog };',
  'export default _plat;',
];
const PLATFORM_STUB = STUB_LINES.join('\n') + '\n';

// ---- 把 .ets 复制成 .ts（改扩展名引用），供 Node 原生类型剥离执行 ----
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ohcobid-neg-'));
// **用完删掉临时目录。** 2026-10-28 发现积了 229 个 `ohcobid-*` 目录 —— 
// 每个 harness 都 `mkdtempSync` 却从不清理。
process.on('exit', () => { try { fs.rmSync(tmp, { recursive: true, force: true }); } catch { /* 忽略 */ } });
fs.writeFileSync(path.join(tmp, '_platform.ts'), PLATFORM_STUB);
for (const f of NEEDED) {
  let src = fs.readFileSync(path.join(SRC, f), 'utf8');
  // 平台 import 指向桩
  src = src.replace(/from '@kit\.CryptoArchitectureKit'/g, "from './_platform.ts'");
  src = src.replace(/from '@ohos\.util'/g, "from './_platform.ts'");
  // **`Log.ets` 依赖 `@ohos.hilog`** —— Node 里没有，改走平台桩。
  // 这一步是 2026-10-30 加 `negotiate()` 决策日志后必须的：
  // 不加就会 `ERR_MODULE_NOT_FOUND ... Log.ts`，而那个报错看起来像「端侧逻辑崩了」。
  src = src.replace(/from '@ohos\.hilog'/g, "from './_platform.ts'");
  // 相对 import 补 .ts 扩展名
  src = src.replace(/from '(\.[^']+)'/g, (_m, p) => (p.endsWith('.ts') ? _m : `from '${p}.ts'`));
  fs.writeFileSync(path.join(tmp, f.replace(/\.ets$/, '.ts')), src);
}

const AV = await import(pathToFileURL(path.join(tmp, 'AnswerValidator.ts')).href);
const NG = await import(pathToFileURL(path.join(tmp, 'Negotiation.ts')).href);
// **演示向量 —— 与 App 演示页同一份**（`Index.ets` 也调 `demoRule()`）
const DV = await import(pathToFileURL(path.join(tmp, 'DemoVectors.ts')).href);
// **端侧策略 —— 设备现算答案**（贪心，故意不保证最优）
const ST = await import(pathToFileURL(path.join(tmp, 'Strategy.ts')).href);

// ---------------------------------------------------------------- 迷你断言
let passed = 0;
const failures = [];
function ok(cond, label) {
  if (cond) {
    passed++;
  } else {
    failures.push(label);
  }
}
function eq(actual, want, label) {
  ok(actual === want, `${label}（期望 ${JSON.stringify(want)}，实际 ${JSON.stringify(actual)}）`);
}

function rule(ruleId, expected) {
  const r = new AV.TaskRule();
  r.taskId = 'math_001';
  r.ruleId = ruleId;
  r.ruleVersion = 'v1';
  r.expected = expected === undefined ? '' : expected;
  return r;
}

function answer(agentId, text) {
  const a = new NG.AgentAnswer();
  a.agentId = agentId;
  a.text = text;
  return a;
}

// ================================================================ 1. 规则判定
{
  const r = rule('numeric_exact', '42');
  eq(AV.verifyAnswer(r, '42').ok, true, '数值：相等应通过');
  eq(AV.verifyAnswer(r, ' 42 ').ok, true, '数值：首尾空白不该影响');
  eq(AV.verifyAnswer(r, '42.0').ok, true, '数值：42.0 等价于 42');
  const bad = AV.verifyAnswer(r, '41');
  eq(bad.ok, false, '数值：不相等应判否');
  eq(bad.kind, AV.AnswerFault.F4_VERIFIABLE, '数值：错误类型应为 F4');
  ok(bad.reason.indexOf('41') >= 0, '数值：原因里要点出实际值');
}
{
  const r = rule('string_exact', 'Beijing');
  eq(AV.verifyAnswer(r, 'Beijing').ok, true, '文本：相等应通过');
  eq(AV.verifyAnswer(r, 'beijing').ok, false, '文本：大小写敏感');
}
{
  const r = rule('json_keys');
  r.requiredKeys = ['total', 'unit'];
  eq(AV.verifyAnswer(r, '{"total":1,"unit":"kg"}').ok, true, 'JSON：键齐全应通过');
  const miss = AV.verifyAnswer(r, '{"total":1}');
  eq(miss.ok, false, 'JSON：缺键应判否');
  eq(miss.kind, AV.AnswerFault.F1_SCHEMA, 'JSON：错误类型应为 F1');
  ok(miss.reason.indexOf('unit') >= 0, 'JSON：原因里要点出缺哪个键');
  eq(AV.verifyAnswer(r, 'not json').kind, AV.AnswerFault.F1_SCHEMA, 'JSON：非法 JSON 应为 F1');
}
{
  const r = rule('numeric_exact', '42');
  eq(AV.verifyAnswer(r, '').kind, AV.AnswerFault.F2_EMPTY, '空答应为 F2');
  eq(AV.verifyAnswer(r, '   ').kind, AV.AnswerFault.F2_EMPTY, '纯空白也算空答');
}
{
  const r = rule('semantic_judgement', '');
  const v = AV.verifyAnswer(r, 'any text');
  eq(v.ok, false, '不认识的规则不该判通过');
  eq(v.kind, AV.AnswerFault.UNVERIFIABLE, '不认识的规则应明确说判不了');
  eq(AV.canJudge(r), false, 'canJudge 对不认识的规则应为 false');
}

// ================================================================ 2. 端侧判定：坏答案
{
  const agents = NG.defaultAgents(0);
  const r = rule('numeric_exact', '42');
  // 竞价会让能力最高的 agent_A 胜出，而它给的是错答案。
  const answers = [answer('agent_A', '41'), answer('agent_B', '42'), answer('agent_C', '42')];
  const outc = NG.negotiate('math_001', 0, agents, answers, r);

  eq(outc.winner, 'agent_A', '竞价赢家应是能力最高的 agent_A');
  eq(outc.judged, true, '规则可判 ⇒ judged 应为 true');
  eq(outc.verdicts.length, 3, '三个 Agent 都要有判定');
  eq(outc.verdicts[0].ok, false, '赢家答案应被端侧判否');
  ok(outc.objectionCount >= 1, '胜者答案不通过 ⇒ 应有异议');
  eq(outc.evidence.length, outc.objectionCount, '每条异议都要附一条证书');
  eq(outc.decision, 'lock_disputed', '有阻断级异议 ⇒ 不许锁');

  const cert = outc.evidence[0];
  eq(cert.ruleId, 'numeric_exact', '证书要写清规则身份');
  eq(cert.ruleVersion, 'v1', '证书要写清规则版本');
  eq(cert.verdict, AV.AnswerFault.F4_VERIFIABLE, '证书要写清结论');
  eq(cert.answerTag, outc.verdicts[0].answerTag, '证书的答案标签要指向被否的那份答案');
  ok(cert.producer !== 'agent_A', '提异议的不该是赢家自己');
}

// ================================================================ 3. 反向：好答案
{
  const agents = NG.defaultAgents(0);
  const r = rule('numeric_exact', '42');
  const answers = [answer('agent_A', '42'), answer('agent_B', '42'), answer('agent_C', '42')];
  const outc = NG.negotiate('math_001', 0, agents, answers, r);
  eq(outc.verdicts[0].ok, true, '答案对 ⇒ 应判通过');
  eq(outc.objectionCount, 0, '答案对 ⇒ 不该有异议');
  eq(outc.decision, 'lock', '没有阻断级异议 ⇒ 可以锁');
}

// ================================================================ 4. 资格：自己也不对
{
  const agents = NG.defaultAgents(0);
  const r = rule('numeric_exact', '42');
  // 赢家错、其他人也全错 ⇒ 谁都没资格提异议（自己也没给出对的答案）
  const answers = [answer('agent_A', '41'), answer('agent_B', '41'), answer('agent_C', '41')];
  const outc = NG.negotiate('math_001', 0, agents, answers, r);
  eq(outc.verdicts[0].ok, false, '赢家答案确实不对');
  eq(outc.objectionCount, 0, '**自己答案也不对 ⇒ 不该有资格提异议**');
  eq(outc.decision, 'lock', '没有人有资格提异议 ⇒ 走到 lock（这是代价，不是漏洞）');
}

// ================================================================ 5. 判不了就不猜
{
  const agents = NG.defaultAgents(0);
  const r = rule('semantic_judgement', '');
  const answers = [answer('agent_A', '任意文本'), answer('agent_B', '另一个'), answer('agent_C', '再来')];
  const outc = NG.negotiate('math_001', 0, agents, answers, r);
  eq(outc.judged, false, '规则不认识 ⇒ judged 应为 false');
  ok(outc.judgeNote.length > 0, '判不了必须留下说明，不能静默');
  eq(outc.objectionCount, 0, '判不了 ⇒ 不提异议（无法指回规则就不算数）');
}

// ================================================================ 6. 标签绑定
{
  ok(AV.answerTagOf('42') !== AV.answerTagOf('41'), '不同答案要得到不同标签');
  eq(AV.answerTagOf('42'), AV.answerTagOf('42'), '同一答案标签必须稳定');
  ok(AV.answerTagOf('').length === 16, '标签长度固定 16 位十六进制');
}

// ================================================================ 7. 离线现场演示（App 按钮的固定输入）
// 这一段钉住 App 里「在设备上跑一次完整协商」那个按钮：
// 点下去必须得到 lock_disputed，而不是 lock、也不是什么都不发生。
{
  const rule7 = (() => {
    const r = new AV.TaskRule();
    r.taskId = 'offline-demo';
    r.ruleId = 'numeric_exact';
    r.ruleVersion = 'v1';
    r.expected = '111';
    return r;
  })();
  const agents7 = NG.defaultAgents(7);
  const mk = (id, text) => {
    const a = new NG.AgentAnswer();
    a.agentId = id;
    a.text = text;
    return a;
  };
  // **要让赢家答错** —— `defaultAgents` 里 agent_A 能力 0.95 最高，它会赢。
  // 赢家错 + 未胜者答对，才构成「有人有资格提异议」。
  const answers7 = [
    mk(agents7[0].agentId, '110'),   // 赢家 agent_A 答错
    mk(agents7[1].agentId, '111'),
    mk(agents7[2].agentId, '111'),
  ];
  const out7 = NG.negotiate('offline-demo', 7, agents7, answers7, rule7);

  eq(out7.judged, true, '离线演示：端侧规则应可判');
  eq(out7.verdicts.length, 3, '离线演示：三条判定');
  const bad7 = out7.verdicts.filter((v) => v.ok === false);
  eq(bad7.length, 1, '离线演示：恰好一条判错');
  eq(bad7[0].kind, 'F4_verifiable', '离线演示：110 对 111 应判 F4_verifiable');
  ok(out7.objectionCount >= 1, '离线演示：至少一条异议');
  eq(out7.evidence.length, out7.objectionCount, '离线演示：异议与证书一一对应');
  eq(out7.blocked, true, '离线演示：阻断级异议应让 blocked=true');
  eq(out7.decision, 'lock_disputed', `离线演示：决策应为 lock_disputed，实际 ${out7.decision}`);
  console.log(`     离线演示：decision=${out7.decision} 异议=${out7.objectionCount} 证书=${out7.evidence.length}`);
}

// ================================================================ 8. DP 自证（不读 expected，与 App 同一份表）
// 两轮评审都指向同一个东西：
//   第一轮：expected='111' —— 还是恒等式；
//   第二轮：**演示页和测试各写一套物品表，碰巧都算出 175 —— 那是巧合，不是验证。**
// ⇒ 现在两边都从 `DemoVectors.ets` 取，测试只断言**它**。
{
  const r = DV.demoRule();

  // ① 规则自检
  eq(r.expected, '', '演示规则必须不读标准答案（expected 应为空串）');
  eq(r.ruleId, 'knapsack_dp', '演示规则应是 knapsack_dp');
  eq(r.items.length, DV.DEMO_ITEMS.length, '物品数应与 DEMO_ITEMS 一致');
  eq(r.capacity, DV.DEMO_CAPACITY, '容量应与 DEMO_CAPACITY 一致');
  eq(AV.canJudge(r), true, 'DP 规则应可判');

  // ② **DP 最优必须等于 DEMO_OPTIMAL_VALUE** —— 把「碰巧 175」变成「必须是 175」
  const dp = new Array(DV.DEMO_CAPACITY + 1).fill(0);
  for (let i = 0; i < r.items.length; i++) {
    const it = r.items[i];
    for (let c = DV.DEMO_CAPACITY; c >= it.size; c--) {
      dp[c] = Math.max(dp[c], dp[c - it.size] + it.value);
    }
  }
  const best = dp[DV.DEMO_CAPACITY];
  eq(best, DV.DEMO_OPTIMAL_VALUE, `DP 最优应是 ${DV.DEMO_OPTIMAL_VALUE}，实际 ${best}`);

  // ③ 演示答案（来自 DV）三条
  const byAgent = new Map(DV.DEMO_ANSWERS);
  const aA = AV.verifyAnswer(r, byAgent.get('agent_A'));
  const aB = AV.verifyAnswer(r, byAgent.get('agent_B'));
  eq(aB.ok, true, `B（w1+w2+w6）应判对，实际 ${aB.reason}`);
  eq(aA.ok, false, 'A（数值 175、只选了 115）必须判错');
  eq(aA.kind, 'F4_verifiable', 'A 应判 F4_verifiable');
  ok(aA.reason.indexOf('115') >= 0, `A 的原因里应出现 115，实际 ${aA.reason}`);

  // **C 不再是常量** —— 它由端侧贪心策略现算（见下面第 ⑤ 组）。
  // 「重复选取」这条边界改用字面量测，不依赖 DEMO_ANSWERS。
  const aDup = AV.verifyAnswer(r, '{"value":175,"items":["w4","w4"]}');
  eq(aDup.ok, false, '重复选取必须判错');
  ok(aDup.reason.indexOf('重复') >= 0, `原因里应说「重复」，实际 ${aDup.reason}`);

  // ④ 另外三条边界（就地构造，不属于演示答案）
  const aD = AV.verifyAnswer(r, '{"value":300,"items":["w4","w3","w2"]}');
  eq(aD.ok, false, '超容量必须判错');
  ok(aD.reason.indexOf('容量') >= 0 || aD.reason.indexOf(String(r.capacity)) >= 0,
    `原因里应提到容量，实际 ${aD.reason}`);
  const aE = AV.verifyAnswer(r, '{"value":175,"items":["w1","w9"]}');
  eq(aE.ok, false, '未知物品必须判错');
  ok(aE.reason.indexOf('未知') >= 0, `原因里应说「未知」，实际 ${aE.reason}`);
  const aF = AV.verifyAnswer(r, '我觉得应该选 w1 和 w2 吧');
  eq(aF.ok, false, '自由文本不该判对');
  eq(aF.kind, 'unverifiable', '自由文本应落 unverifiable，不是判错');

  // ⑤ **端侧策略：设备算出来的答案必须是错的，且被 DP 抓出来**
  //
  // 外部评审 P0：「至少一个 Agent 的答案由设备上的策略生成，然后被 DP 自证判错」。
  const g = ST.greedyKnapsack(r.items, r.capacity);
  eq(g.strategy, 'greedy-by-unit-value', '策略名应固定');
  ok(g.totalValue < best, `贪心必须**不最优**（${g.totalValue} < ${best}），否则这条演示没意义`);
  ok(g.totalSize <= r.capacity, `贪心结果必须装得下（${g.totalSize} <= ${r.capacity}）`);

  const gText = ST.strategyAnswerText(g);
  const gVerdict = AV.verifyAnswer(r, gText);
  eq(gVerdict.ok, false, `设备现算的贪心答案必须被 DP 判错，实际 ${gVerdict.ok}`);
  // **F6_suboptimal，不是 F4。** 满足约束但非最优，与「违反约束」性质不同。
  eq(gVerdict.kind, 'F6_suboptimal', `贪心应判 F6_suboptimal（非最优），实际 ${gVerdict.kind}`);
  ok(gVerdict.reason.indexOf('DP 重算最优') >= 0 || gVerdict.reason.indexOf('不等于最优') >= 0,
    `原因里应提到 DP 最优，实际 ${gVerdict.reason}`);

  // 稳定性：同一份输入两次必须同一个答案（否则演示会漂移）
  const g2 = ST.greedyKnapsack(r.items, r.capacity);
  eq(g2.picked.join(','), g.picked.join(','), '贪心必须确定性（两次结果一致）');

  console.log(`     端侧策略：贪心 ${g.picked.join('+')} = ${g.totalValue}（DP 最优 ${best}）-> 判错`);

  console.log(`     DP 自证（共用 DemoVectors）：最优=${best}，A/C/D/E 判错，F unverifiable`);
}


// ---------------------------------------------------------------- 结果
const total = passed + failures.length;
if (failures.length === 0) {
  console.log(`  ✓ 端侧协商逻辑 ${passed}/${total} 条断言通过`);
  process.exit(0);
}
console.log(`  ✗ ${failures.length}/${total} 条失败：`);
for (const f of failures) {
  console.log('    · ' + f);
}
process.exit(1);
