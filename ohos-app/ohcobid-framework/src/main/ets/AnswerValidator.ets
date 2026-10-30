/**
 * 端侧**规则校验器** —— 让设备自己判断「这个答案对不对」，而不是等外部传一个质量分。
 *
 * ## 为什么需要它（评审第 13 条）
 *
 * 原来的 `Negotiation.ets` 里，异议是这样产生的：
 *
 *     if (agents[i].capability > winnerQuality) { 提异议 }
 *     severity = capability - winnerQuality
 *
 * 而 `winnerQuality` 是**函数参数**（外部传进来的数）。
 *
 * **⇒ 端侧从来没有看过答案本身。** 它只是拿两个数比大小 ——
 * 这不是「判断」，是「复述外部给的结论」。
 *
 * 本文件补的是：**给定任务规则与一份答案，设备本地算出一个结论**。
 *
 * ## 为什么没有 LLM 也能判
 *
 * 因为有一类错误是**确定性**的：答案该是 `42` 却给了 `41`；
 * 该有 `total` 键却缺了；空回答。这些不需要模型，一行规则就能判。
 *
 * 需要语义判断的那部分（「这个论证是否成立」）端侧**确实做不了** ——
 * 那要 API key，而密钥不该进 HAP（分发产物可反编译）。
 * **所以本文件的边界是：只判可判定的部分，判不了就说判不了（`UNVERIFIABLE`）。**
 *
 * ## 与 Python 侧的对应
 *
 * 判据与 `src/ohcobid/tasks/validators.py` 的规则族同构：
 * `numeric_exact` / `string_exact` / `json_keys` / 空答检测。
 * 但**实现是独立的**：端侧不 import Python，Python 不 import 端侧。
 * 两边同一个答案应当得到同一个结论 —— 这一点由
 * `ohos-app/logic-test.mjs` 里的对照用例把关。
 */

/** 可判定的错误类型（与 Python 的 `FatalErrorKind` 同构）。 */
export class AnswerFault {
  /** 答案不对，但可以指回一条具体规则 */
  static readonly F4_VERIFIABLE: string = 'F4_verifiable';
  /** 结构不对（缺键 / 不是期望的形状） */
  static readonly F1_SCHEMA: string = 'F1_schema';
  /** 空回答 */
  static readonly F2_EMPTY: string = 'F2_empty';
  /**
   * **满足约束但非最优** —— 与 `F4_VERIFIABLE` 性质不同。
   *
   * `F4` = **违反了约束**（超容量 / 声明值与实际不符 / 物品重复）；
   * `F6` = **没违反任何约束，只是没找到最好的那个**。
   *
   * 分开的理由（外部评审 2026-10-30）：
   * 答辩时会被问「你说的『可验证错误』和『没通过』是一回事吗」——
   * **「违法」和「不够好」是两件事**，混成一个类型就答不清楚。
   *
   * **为什么编号是 F6**：错误分类按**严重度与语义**排，不是按编号顺延。
   *
   * | 类型 | 含义 | 严重度 |
   * |---|---:|---:|
   * | `F1_schema` | 格式不对 | 0.3 |
   * | `F2_empty` | 空回答 | 0.5 |
   * | `F3_execution` | 执行失败 | 0.6 |
   * | `F4_verifiable` | **违反约束** | 0.8 |
   * | `F5_unreachable` | **传输层不可达** | **1.0（必须阻断）** |
   * | `F6_suboptimal` | **有效但非最优** | 0.8 |
   *
   * `F5` 是传输问题、不是答案问题，严重度最高；
   * `F6` 是答案问题、但没违法。**两者不同类，所以不共用编号。**
   */
  static readonly F6_SUBOPTIMAL: string = 'F6_suboptimal';
  /** 规则判不了（需要语义理解，端侧不做） */
  static readonly UNVERIFIABLE: string = 'unverifiable';
}

/** 一次端侧判定的结果。 */
export class AnswerVerdict {
  /** 是否通过 */
  ok: boolean = false;
  /** 不通过时的错误类型（见 `AnswerFault`）；通过时为空串 */
  kind: string = '';
  /** 人能读的原因 —— 要能直接进审计记录 */
  reason: string = '';
  /**
   * 答案的**完整性标签**（不是密码学哈希）。
   *
   * 它把「这条结论」绑到「这份答案」上：换一份答案，标签就变，
   * 于是「拿 A 题的证据给 B 题用」会被发现。
   *
   * ⚠️ FNV-1a 是**非抗碰撞**的散列 —— 抗篡改由签名层负责，
   * 这里只要「不同答案大概率不同标签」即可。不要把它当成安全哈希用。
   */
  answerTag: string = '';
}

/** `knapsack_dp` 的一件物品。 */
export class KnapsackItem {
  name: string = '';
  size: number = 0;
  value: number = 0;
}

/** 一条任务规则。端侧能判的就是这些。 */
export class TaskRule {
  taskId: string = '';
  /** `numeric_exact` / `string_exact` / `json_keys` */
  ruleId: string = '';
  /** 规则实现的版本。规则一改就要动它，旧证据随之失效。 */
  ruleVersion: string = 'v1';
  /** 期望值（`numeric_exact` 与 `string_exact` 用） */
  expected: string = '';
  /** 必须出现的键（`json_keys` 用） */
  requiredKeys: Array<string> = [];
  /**
   * `knapsack_dp` 用的物品表。
   *
   * **这就是「不读标准答案」的载体**：最优价值由 `items` + `capacity`
   * 在设备上 DP 重算，`expected` 一格都不用。
   */
  items: Array<KnapsackItem> = [];
  /** `knapsack_dp` 用的容量 */
  capacity: number = 0;
}

/**
 * FNV-1a 32 位 × 两轮 → 16 位十六进制串。
 *
 * 纯计算、无平台依赖、无异步 —— 同一份答案在同一台设备上必然得到同一个标签，
 * 跨设备也一致（不涉及字符编码以外的任何环境因素：先用 UTF-16 码元逐位喂）。
 */
export function answerTagOf(text: string): string {
  let h1: number = 0x811c9dc5;
  let h2: number = 0x01000193;
  for (let i = 0; i < text.length; i++) {
    const c: number = text.charCodeAt(i) & 0xff;
    h1 = (h1 ^ c) >>> 0;
    h1 = Math.imul(h1, 0x01000193) >>> 0;
    h2 = (h2 ^ ((c + i) & 0xff)) >>> 0;
    h2 = Math.imul(h2, 0x85ebca6b) >>> 0;
  }
  const a: string = ('00000000' + h1.toString(16)).slice(-8);
  const b: string = ('00000000' + h2.toString(16)).slice(-8);
  return a + b;
}

/** 去掉首尾空白后转成字符串 —— 空值、`null` 都归成空串。 */
function normalize(text: string): string {
  if (text === null || text === undefined) {
    return '';
  }
  return text.trim();
}


/** 数字字面量（与 Python 侧 `validators.py` 的 `number` 正则一致）。 */
const NUMBER_PATTERN: string = '-?\\d+(?:\\.\\d+)?';

/**
 * 从自由文本里抽「最终答案」的数字。
 *
 * **2026-10-28 与 Python 对齐**：原来这里只有 `Number(text)`，
 * 于是 `"答案是 42"` 得到 NaN —— 判成「数值不相等」（F4），
 * 而 Python 侧能抽出 42 判通过。**同一条规则、两个实现、两个结论。**
 *
 * 现在按 Python `validators.py::_final_number` 的三段优先级照做：
 *   1) 显式答案标记之后的数字；2) 最后一行里的数字；3) 全文最后一个数字。
 * 三段都取不到 ⇒ null，由调用方判成 **F1**（结构问题），与 Python 同类。
 */
function finalNumber(text: string): number | null {
  if (!text) {
    return null;
  }
  const markers: Array<string> = [
    '答案[是为:]?\\s*(' + NUMBER_PATTERN + ')',
    '答[:：]?\\s*(' + NUMBER_PATTERN + ')',
    '[=＝]\\s*(' + NUMBER_PATTERN + ')\\s*$',
    '为\\s*(' + NUMBER_PATTERN + ')\\s*[。.]?\\s*$',
    '结果[是为:]?\\s*(' + NUMBER_PATTERN + ')',
  ];
  for (let i = 0; i < markers.length; i++) {
    const found: RegExpMatchArray | null = text.match(new RegExp(markers[i], 'gm'));
    if (found !== null && found.length > 0) {
      const nums: RegExpMatchArray | null =
        found[found.length - 1].match(new RegExp(NUMBER_PATTERN));
      if (nums !== null && nums.length > 0) {
        return Number(nums[0]);
      }
    }
  }
  const lines: Array<string> =
    text.split('\n').filter((ln: string): boolean => ln.trim().length > 0);
  if (lines.length > 0) {
    const nums: RegExpMatchArray | null =
      lines[lines.length - 1].match(new RegExp(NUMBER_PATTERN, 'g'));
    if (nums !== null && nums.length > 0) {
      return Number(nums[nums.length - 1]);
    }
  }
  const all: RegExpMatchArray | null = text.match(new RegExp(NUMBER_PATTERN, 'g'));
  if (all !== null && all.length > 0) {
    return Number(all[all.length - 1]);
  }
  return null;
}

/** 先试「整串就是一个数」，不行再从自由文本里抽。 */
function valueOfAnswer(text: string): number | null {
  const trimmed: string = text.trim();
  if (trimmed.length > 0) {
    const direct: number = Number(trimmed);
    if (!isNaN(direct) && isFinite(direct)) {
      return direct;
    }
  }
  return finalNumber(text);
}

/** 把 `"42"` / `"42.0"` / `" 42 "` 归一到 `"42"`，便于数值比较。 */
function canonicalNumber(raw: string): string {
  const t: string = raw.trim();
  if (t.length === 0) {
    return t;
  }
  const n: number = Number(t);
  if (isNaN(n) || !isFinite(n)) {
    return t;
  }
  if (Math.floor(n) === n) {
    return n.toFixed(0);
  }
  return String(n);
}

/**
 * **用规则判一份答案。** 这是端侧「自己看答案」的唯一入口。
 *
 * @param rule 任务规则
 * @param answer 待判的答案（原始文本）
 */
/**
 * **DP 重算背包最优价值 —— 不读 `expected`。**
 *
 * 与 Python 侧 `self_proving._best_knapsack` 同一算法：
 * `dp[c] = max(dp[c], dp[c - size] + value)`，倒序遍历保证每件只用一次。
 */
function bestKnapsack(items: Array<KnapsackItem>, cap: number): number {
  if (cap <= 0 || items.length === 0) {
    return 0;
  }
  const dp: Array<number> = new Array<number>(cap + 1);
  for (let i = 0; i <= cap; i++) {
    dp[i] = 0;
  }
  for (let k = 0; k < items.length; k++) {
    const size: number = Math.trunc(items[k].size);
    const value: number = Math.trunc(items[k].value);
    if (size <= 0) {
      continue;
    }
    for (let c = cap; c >= size; c--) {
      const cand: number = dp[c - size] + value;
      if (cand > dp[c]) {
        dp[c] = cand;
      }
    }
  }
  return dp[cap];
}

/** 从答案里取 JSON（容忍 ``` 围栏与前后废话）；取不到返回 null。 */
function parseJsonAnswer(text: string): Object | null {
  let s: string = text.trim();
  const fence: RegExp = /```(?:json)?\s*([\s\S]*?)```/;
  const m: RegExpMatchArray | null = s.match(fence);
  if (m !== null && m.length > 1) {
    s = m[1].trim();
  }
  try {
    return JSON.parse(s) as Object;
  } catch (e) {
    return null;
  }
}

/**
 * `knapsack_dp`：**设备自己用 DP 重算，一行 `expected` 都不读。**
 *
 * 三种形态：
 * - `["w1","w2"]`（裸物品数组）→ 校验未知/重复/超容/DP 非最优；
 * - `{"value":175,"items":["w1","w2"]}` → 先校验 items，再核声明值；
 * - 其余 → **判不了**（`unverifiable`），不猜。
 */
function verifyKnapsack(rule: TaskRule, text: string): AnswerVerdict {
  const out = new AnswerVerdict();
  const data: Object | null = parseJsonAnswer(text);
  if (data === null) {
    out.ok = false;
    out.kind = AnswerFault.UNVERIFIABLE;
    out.reason = '无法核对：答案不是 JSON';
    return out;
  }
  const byName: Map<string, KnapsackItem> = new Map<string, KnapsackItem>();
  for (let i = 0; i < rule.items.length; i++) {
    byName.set(rule.items[i].name, rule.items[i]);
  }

  let names: Array<string> = [];
  let declared: number | null = null;

  if (Array.isArray(data)) {
    const arr: Array<Object> = data as Array<Object>;
    for (let i = 0; i < arr.length; i++) {
      names.push(String(arr[i]));
    }
  } else {
    const obj: Record<string, Object> = data as Record<string, Object>;
    const itemsField: Object | undefined = obj['items'];
    if (!Array.isArray(itemsField)) {
      out.ok = false;
      out.kind = AnswerFault.UNVERIFIABLE;
      out.reason = '无法核对：既不是数组，也没有 items 数组';
      return out;
    }
    const arr2: Array<Object> = itemsField as Array<Object>;
    for (let i = 0; i < arr2.length; i++) {
      names.push(String(arr2[i]));
    }
    const val: Object | undefined = obj['value'];
    if (val !== undefined) {
      const n: number = Number(val);
      declared = isNaN(n) ? null : n;
    }
  }

  // 逐件校验：未知 / 重复 / 空
  const picked: Array<string> = [];
  let totalSize: number = 0;
  let totalValue: number = 0;
  for (let i = 0; i < names.length; i++) {
    const nm: string = names[i];
    const it: KnapsackItem | undefined = byName.get(nm);
    if (it === undefined) {
      out.ok = false;
      out.kind = AnswerFault.F4_VERIFIABLE;
      out.reason = '答案里的物品 ' + nm + ' 不在 items 里（未知物品）';
      return out;
    }
    if (picked.indexOf(nm) >= 0) {
      out.ok = false;
      out.kind = AnswerFault.F4_VERIFIABLE;
      out.reason = '物品 ' + nm + ' 重复选取';
      return out;
    }
    picked.push(nm);
    totalSize += it.size;
    totalValue += it.value;
  }
  if (picked.length === 0) {
    out.ok = false;
    out.kind = AnswerFault.F4_VERIFIABLE;
    out.reason = '答案给了空数组，什么都没选';
    return out;
  }
  if (rule.capacity > 0 && totalSize > rule.capacity) {
    out.ok = false;
    out.kind = AnswerFault.F4_VERIFIABLE;
    out.reason = '超出容量：' + totalSize.toString() + ' > ' + rule.capacity.toString();
    return out;
  }
  if (declared !== null && Math.abs(declared - totalValue) > 1e-9) {
    out.ok = false;
    out.kind = AnswerFault.F4_VERIFIABLE;
    out.reason = '声明的价值 ' + declared.toString() + ' 与所选物品之和 '
      + totalValue.toString() + ' 不符';
    return out;
  }

  // **DP 重算最优 —— 这一步不读 expected**
  const best: number = bestKnapsack(rule.items, rule.capacity);
  if (Math.abs(totalValue - best) > 1e-9) {
    out.ok = false;
    // **装得下但不是最优 -> F6，不是 F4。** 没有违反任何约束，只是不够好。
    out.kind = AnswerFault.F6_SUBOPTIMAL;
    out.reason = '所选总价值 ' + totalValue.toString()
      + '（总重 ' + totalSize.toString() + ' ≤ ' + rule.capacity.toString()
      + '），但 DP 重算最优是 ' + best.toString() + ' —— 装得下不等于最优';
    return out;
  }
  out.ok = true;
  out.reason = '所选总重 ' + totalSize.toString() + ' ≤ ' + rule.capacity.toString()
    + '，总价值 ' + totalValue.toString() + '（= DP 最优）';
  return out;
}

export function verifyAnswer(rule: TaskRule, answer: string): AnswerVerdict {
  const out = new AnswerVerdict();
  const text: string = normalize(answer);
  out.answerTag = answerTagOf(text);

  // ① 空回答：不需要任何规则就能判
  if (text.length === 0) {
    out.ok = false;
    out.kind = AnswerFault.F2_EMPTY;
    out.reason = '空回答';
    return out;
  }

  // ② 按规则判

  // **`knapsack_dp`：设备用 DP 从 items + capacity 重算，不读 expected。**
  if (rule.ruleId === 'knapsack_dp') {
    const v: AnswerVerdict = verifyKnapsack(rule, text);
    v.answerTag = out.answerTag;      // 标签来自答案本身，与判定无关
    return v;
  }

  if (rule.ruleId === 'numeric_exact') {
    // **语义与 Python `validators.py::numeric_exact` 逐条对齐**：
    //   期望值不是数字      → F4（「任务定义有误」也是可验证错误）
    //   答案里找不到数字     → **F1**（结构问题，不是 F4）
    //   数值不等            → F4，容差 1e-6 × max(1, |期望|)
    const want: number = Number(rule.expected.trim());
    if (rule.expected.trim().length === 0 || isNaN(want) || !isFinite(want)) {
      out.ok = false;
      out.kind = AnswerFault.F4_VERIFIABLE;
      out.reason = '标准答案不是数字，任务定义有误';
      return out;
    }
    const got: number | null = valueOfAnswer(text);
    if (got === null) {
      out.ok = false;
      out.kind = AnswerFault.F1_SCHEMA;
      out.reason = '答案中未找到数字';
      return out;
    }
    const tolerance: number = 1e-6 * Math.max(1.0, Math.abs(want));
    if (Math.abs(got - want) <= tolerance) {
      out.ok = true;
      return out;
    }
    out.ok = false;
    out.kind = AnswerFault.F4_VERIFIABLE;
    out.reason = '期望 ' + want.toString() + '，实际 ' + got.toString();
    return out;
  }

  if (rule.ruleId === 'string_exact') {
    if (text === rule.expected) {
      out.ok = true;
      return out;
    }
    out.ok = false;
    out.kind = AnswerFault.F4_VERIFIABLE;
    out.reason = '文本不相等：期望 "' + rule.expected + '"，实际 "' + text + '"';
    return out;
  }

  if (rule.ruleId === 'json_keys') {
    let parsed: Record<string, Object> | null = null;
    try {
      parsed = JSON.parse(text) as Record<string, Object>;
    } catch (e) {
      out.ok = false;
      out.kind = AnswerFault.F1_SCHEMA;
      out.reason = '不是合法 JSON';
      return out;
    }
    if (parsed === null || typeof parsed !== 'object') {
      out.ok = false;
      out.kind = AnswerFault.F1_SCHEMA;
      out.reason = 'JSON 顶层不是对象';
      return out;
    }
    // ArkTS 不支持 `in` 运算符（arkts-no-in），所以用 `Object.keys` 显式比对。
    const present: Array<string> = Object.keys(parsed);
    const missing: Array<string> = [];
    for (let i = 0; i < rule.requiredKeys.length; i++) {
      const k: string = rule.requiredKeys[i];
      if (present.indexOf(k) < 0) {
        missing.push(k);
      }
    }
    if (missing.length === 0) {
      out.ok = true;
      return out;
    }
    out.ok = false;
    out.kind = AnswerFault.F1_SCHEMA;
    out.reason = '缺少键：' + missing.join(',');
    return out;
  }

  // ③ 不认识的规则 —— **不猜**，明确说判不了
  out.ok = false;
  out.kind = AnswerFault.UNVERIFIABLE;
  out.reason = '端侧不认识的规则 ' + rule.ruleId + '，不猜';
  return out;
}

/** 端侧能不能对这条规则下判断（用于决定要不要提异议）。 */
export function canJudge(rule: TaskRule): boolean {
  return rule.ruleId === 'numeric_exact'
    || rule.ruleId === 'string_exact'
    || rule.ruleId === 'json_keys'
    || rule.ruleId === 'knapsack_dp';
}
