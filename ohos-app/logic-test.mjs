/**
 * 用 Node 真跑 App 的纯逻辑层（把 .ets 的类型标注剥掉后执行），对着随包真实快照断言。
 * 说明：这不验证 ArkUI 渲染，只验证"数据解析与地址拼接"这条逻辑链真的能跑。
 */
import fs from 'node:fs';
import path from 'node:path';
import url from 'node:url';

const here = path.dirname(url.fileURLToPath(import.meta.url));
const src = fs.readFileSync(path.join(here, 'entry/src/main/ets/common/contract.ets'), 'utf8');

// 极简 TS 剥离：只处理本文件用到的形式
let js = src
  .replace(/^export interface[\s\S]*?\n}\n/gm, '')      // 去掉 interface 声明
  .replace(/:\s*string\[\]\[\]/g, '')
  .replace(/:\s*Overview/g, '')
  .replace(/:\s*string\[\]/g, '')
  .replace(/:\s*string/g, '')
  .replace(/:\s*Object/g, '')
  .replace(/:\s*Object\[\]/g, '')
  .replace(/:\s*Record<string,\s*Object>/g, '')
  .replace(/:\s*number/g, '')
  .replace(/:\s*boolean/g, '')
  .replace(/as\s+Overview/g, '')
  .replace(/as\s+Record<string,\s*Object>/g, '')
  .replace(/as\s+Object\[\]/g, '')
  .replace(/\(k:\s*string\)/g, '(k)')
  .replace(/\(r:\s*string\[\]\)/g, '(r)')
  .replace(/\bexport\s+/g, '');

const mod = new Function(js + '\nreturn { base, runOncePath, parseOverview, overviewLines, barRows, taskLine };')();
const checks = [];
const chk = (name, ok, detail = '') => { checks.push([name, !!ok, String(detail)]); };

// 1) 地址拼接
chk('base() 拼接主机与端口', mod.base(' 192.168.43.236 ', ' 8001 ') === 'http://192.168.43.236:8001', mod.base(' 192.168.43.236 ', ' 8001 '));
// 2) run-once 路径
chk('run-once 路径含 confirm=yes', mod.runOncePath().includes('confirm=yes'), mod.runOncePath());

// 3) 对着真实快照断言
const raw = path.join(here, 'entry/src/main/resources/rawfile');
const ov = mod.parseOverview(fs.readFileSync(path.join(raw, 'overview-snapshot.json'), 'utf8'));
const lines = mod.overviewLines(ov);
chk('overview 快照 transport 有值', lines[0].startsWith('transport: '), lines[0]);
chk('overview 快照 agents 数量正确', /^agents: \d+/.test(lines[1]), lines[1]);
chk('overview 快照 consensus 可读', lines[2].length > 0, lines[2]);

const rows = mod.barRows(fs.readFileSync(path.join(raw, 'cost-snapshot.json'), 'utf8'));
chk('方法对比行非空', rows.length > 0, rows.length);
chk('每行三列', rows.every((r) => r.length === 3), JSON.stringify(rows[0] ?? []));
chk('tokens 列可转数字', rows.every((r) => !Number.isNaN(Number(r[2]))), JSON.stringify(rows.map((r) => r[2])));
chk('tokens 与调用次数都有正值（字段名对齐）',
  rows.some((r) => Number(r[2]) > 0) && rows.some((r) => Number(r[1]) > 0),
  JSON.stringify(rows.slice(0, 3)));

const tl = mod.taskLine(fs.readFileSync(path.join(raw, 'tasks-snapshot.json'), 'utf8'));
chk('任务清单行含任务数', /\d+ 个任务/.test(tl), tl);

let failed = 0;
for (const [name, ok, detail] of checks) {
  if (!ok) failed++;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}   ${detail}`);
}
console.log(`== ${checks.length} checks, ${failed} failed ==`);
process.exit(failed ? 1 : 0);
