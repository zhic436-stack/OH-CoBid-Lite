/**
 * 输出 **ArkTS 侧**的异议状态机迁移表（JSON）。
 *
 * 配套 `tests/test_vdr_transition_conformance.py` —— 那边把 Python / ArkTS / C
 * 三份实现各自导出的迁移表逐条比对。
 *
 * ## 为什么值得比
 *
 * 「同一份协议，多种独立实现」这个主张，最容易在这里悄悄失效：
 * 三份代码各自看着都对，但少写一条边（比如 `VALIDATED → ARCHIVED`，
 * 那条对应「修正失败直接归档」）不会有任何编译错误，
 * 只会在某次真实运行里表现为「这台设备锁不上而另一台能锁」。
 *
 * **迁移表只有 6×6 种可能，穷举比对着实比抽样跑用例更彻底。**
 *
 * 用法：
 *     node --experimental-strip-types ohos-app/vdr-transitions.mjs
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const HERE = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'));
const SRC = path.join(HERE, 'ohcobid-framework', 'src', 'main', 'ets');

// `VdrStateMachine.ets` 是纯 TS（无装饰器、无平台 import），可直接执行。
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ohcobid-vdr-'));
// **用完删掉临时目录。** 2026-10-28 发现积了 229 个 `ohcobid-*` 目录 —— 
// 每个 harness 都 `mkdtempSync` 却从不清理。
process.on('exit', () => { try { fs.rmSync(tmp, { recursive: true, force: true }); } catch { /* 忽略 */ } });
let src = fs.readFileSync(path.join(SRC, 'VdrStateMachine.ets'), 'utf8');
src = src.replace(/from '(\.[^']+)'/g, (_m, p) => `from '${p}.ts'`);
// 连带把它的相对依赖也复制过去（`unreachable` 那类）
for (const dep of src.matchAll(/from '\.\/([A-Za-z0-9_]+)\.ts'/g)) {
  const name = dep[1];
  const depPath = path.join(SRC, `${name}.ets`);
  if (fs.existsSync(depPath)) {
    let dsrc = fs.readFileSync(depPath, 'utf8');
    dsrc = dsrc.replace(/from '(\.[^']+)'/g, (_m, p) => `from '${p}.ts'`);
    fs.writeFileSync(path.join(tmp, `${name}.ts`), dsrc);
  }
}
fs.writeFileSync(path.join(tmp, 'VdrStateMachine.ts'), src);

const M = await import(pathToFileURL(path.join(tmp, 'VdrStateMachine.ts')).href);

const STATUSES = ['OPEN', 'VERIFYING', 'VALIDATED', 'REJECTED', 'RESOLVED', 'ARCHIVED', 'SUSPENDED'];
const table = {};
for (const s of STATUSES) {
  const targets = M.legalTargets ? M.legalTargets(s) : [];
  table[s] = [...targets].sort();
}
process.stdout.write(JSON.stringify(table));
