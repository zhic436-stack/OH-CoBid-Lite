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
    || rule.ruleId === 'json_keys';
}
