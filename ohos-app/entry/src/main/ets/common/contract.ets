/**
 * OH-CoBid-Lite · 纯逻辑契约层（与 UI 无关，可被 Node 直接执行验证）
 * 口径：协商与实验运行在主机侧；本文件只做地址拼接与响应解析。
 */
export function base(host: string, port: string): string {
  return 'http://' + host.trim() + ':' + port.trim();
}

export function runOncePath(): string {
  return '/api/run-once?confirm=yes';
}

export interface Overview {
  transport?: string;
  agents?: string[];
  consensus?: Record<string, Object>;
  terminal?: Record<string, Object>;
}

export function parseOverview(text: string): Overview {
  return JSON.parse(text) as Overview;
}

export function overviewLines(o: Overview): string[] {
  const agents = o.agents ?? [];
  const consensus = o.consensus ?? {};
  const keys = Object.keys(consensus);
  return [
    'transport: ' + (o.transport ?? '-'),
    'agents: ' + agents.length + (agents.length > 0 ? '  [' + agents.join(', ') + ']' : ''),
    keys.length > 0
      ? keys.map((k: string) => k + '=' + JSON.stringify(consensus[k]).replace(/"/g, '')).join('  ·  ')
      : 'consensus: -'
  ];
}

/** 方法对比：返回 [方法名, 调用次数, 平均 tokens] 三列 */
export function barRows(costText: string): string[][] {
  const cost = JSON.parse(costText) as Record<string, Object>;
  const methods = (cost.methods ?? cost) as Record<string, Object>;
  const rows: string[][] = [];
  Object.keys(methods).forEach((k: string) => {
    const m = methods[k] as Record<string, Object>;
    const calls = Number(m.mean_llm_calls ?? m.calls ?? 0);
    const toks = Number(m.mean_total_tokens ?? m.mean_tokens ?? m.tokens ?? 0);
    rows.push([k, calls.toFixed(2), toks.toFixed(1)]);
  });
  return rows;
}

export function taskLine(tasksText: string): string {
  const tasks = JSON.parse(tasksText) as Object[];
  return '随包任务清单：' + tasks.length + ' 个任务（离线快照，非实时）';
}
