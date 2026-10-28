/**
 * 跨实现一致性：**ArkTS 侧**的判定结果，输出成机器可读 JSON。
 *
 * 配套 `tools/check_conformance.py`（Python 侧）比对。两边读同一份
 * `conformance-vectors.json`，各跑各的实现，再逐条对比。
 *
 * 为什么要这么做：项目主张「同一份协议，多种独立实现」。
 * **Bid / Allocation 已有 diff=0**，但判定规则（validator）从来没被跨实现比过 ——
 * 而 2026-10-28 一比就发现 `numeric_exact` 的语义已经分叉了（见下）。
 *
 * 用法：
 *     node --experimental-strip-types ohos-app/conformance-run.mjs
 *
 * 输出：JSON 数组，每项 `{id, rule, arkts: {verdict}}`。
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const HERE = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'));
const SRC = path.join(HERE, 'ohcobid-framework', 'src', 'main', 'ets');
const VECTORS = path.join(HERE, 'conformance-vectors.json');

const NEEDED = ['AnswerValidator.ets'];

// ---- 把 .ets 复制成 .ts，供 Node 原生类型剥离执行 ----
// `AnswerValidator.ets` 是纯 TS（无装饰器、无 enum、无平台 import），所以不需要桩。
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ohcobid-conf-'));
// **用完删掉临时目录。** 2026-10-28 发现积了 229 个 `ohcobid-*` 目录 —— 
// 每个 harness 都 `mkdtempSync` 却从不清理。
process.on('exit', () => { try { fs.rmSync(tmp, { recursive: true, force: true }); } catch { /* 忽略 */ } });
for (const f of NEEDED) {
  let src = fs.readFileSync(path.join(SRC, f), 'utf8');
  src = src.replace(/from '(\.[^']+)'/g, (_m, p) => `from '${p}.ts'`);
  fs.writeFileSync(path.join(tmp, f.replace(/\.ets$/, '.ts')), src);
}

const AV = await import(pathToFileURL(path.join(tmp, 'AnswerValidator.ts')).href);

const vectors = JSON.parse(fs.readFileSync(VECTORS, 'utf8'));

/** 与 Python 侧 `CheckOutcome` 对齐的归一化结论。 */
function verdictOf(v) {
  return v.ok ? 'ok' : (v.kind || 'unknown');
}

const out = [];
for (const c of vectors.cases) {
  const rule = new AV.TaskRule();
  rule.taskId = 'conformance';
  rule.ruleId = c.rule;
  rule.ruleVersion = 'v1';
  rule.expected = c.expected === undefined ? '' : String(c.expected);
  if (c.rule === 'json_keys') {
    rule.requiredKeys = ['total', 'unit'];
  }
  const v = AV.verifyAnswer(rule, c.answer);
  out.push({
    id: c.id,
    rule: c.rule,
    expect: c.expect,
    arkts: { verdict: verdictOf(v), reason: v.reason, ok: v.ok },
  });
}

process.stdout.write(JSON.stringify(out));
