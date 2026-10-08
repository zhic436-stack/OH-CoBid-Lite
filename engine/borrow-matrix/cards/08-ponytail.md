# 08 · Ponytail（研究卡片，原文归档）

- 官方地址：https://github.com/DietrichGebert/ponytail ｜作者 DietrichGebert
- License: MIT（LICENSE 正文 "MIT License / Copyright (c) 2026 DietrichGebert"；package.json "license": "MIT"）
- 星标 ★~144,871；pushed_at 2026-09-14 / updated_at 2026-09-23；open issues 299（来源 api.github.com/repos/DietrichGebert/ponytail，一次响应，其后限流未复核）

## 1 真正解决什么问题
给编码 Agent 一条"懒但不疏忽"的实现纪律：写代码前先爬 7 级阶梯，只在无更小替代时才动手；省行数绝不省校验/错误处理/安全/无障碍。

## 2 核心机制（全部在 skills/ponytail/SKILL.md）
- The ladder：需不需要存在 → 再用现有 → 标准库 → 平台原生 → 已装依赖 → 一行 → 最小实现
- When NOT to be lazy：信任边界校验等四类永不简化
- Rules 末条：刻意简化必须用 `# ponytail:` 标注天花板与升级路径
- "Lazy code without its check is unfinished"：非平凡逻辑留一个可运行检查（assert demo / __main__ / 单 test_*）
- benchmarks/agentic/run.py 的 --selftest：先用 good/bad 参考验证仪器再花 API（judge.py / complete.py 同规则）

## 3 证据位置（实际抓取过的 URL）
- https://github.com/DietrichGebert/ponytail
- https://raw.githubusercontent.com/DietrichGebert/ponytail/main/skills/ponytail/SKILL.md ← 规则集全在此
- .../main/benchmarks/agentic/README.md
- .../main/benchmarks/results/2026-06-18-agentic.md（权威数字：LOC −54%、token −22%、成本 −20%、安全 100%）
- .../main/benchmarks/results/2026-06-17-agentic-safety.md（自标 SUPERSEDED：SessionStart 钩子污染了基线）
- .../main/LICENSE、.../main/package.json、https://api.github.com/repos/DietrichGebert/ponytail

## 4 我们已有
无。（最接近是 vdc_lite 的 Evidence Gate 与 LOCK_DISPUTED，精神同源，但不涉及"实现规模"）

## 5 我们还缺
执行阶段的极简实现约束；以及"不许省"的东西目前只是提示词期望，没有可机检判据。

## 6 值得借
- 7 级阶梯 → 补"没有执行阶段极简约束"缺口（Worker prompt 固定前置段）
- `ponytail:` 简化标注约定 → 补"执行层刻意简化不可审计"缺口：让刻意简化成为 Critic 可开异议的显式声明
- "不许简化"清单 → 补"底线靠提示词而非程序"缺口：逐条译成 Evidence Gate 机检项，直接护卫硬约束②
- --selftest 仪器自检（good/bad 参考先跑通再花 API）→ 补 A2 暴露的"验证器无检验力/天花板效应"缺口

## 7 不要照搬
- 把 LOC / 最短 diff 当硬判据：其自家 benchmark 显示纯"最少行"提示掉了 path-traversal 守卫（yagni-oneliner 95%）；若进 LOCK 判据会削弱硬约束②③
- Node 生命周期钩子式常驻激活：我们是纯 Python 无 Node，且其 06-17 基线污染正是钩子所致
- LLM judge（judge.py / complete.py）当运行时判据：额外调用 + 不可复现，违背"程序判合法性"（只宜作离线研究工具）

## 8 落到哪个模块
新增模块 exec_policy.py（阶梯 + 不可简化清单），由 vdc_run 在 Worker 阶段注入，机检部分挂 vdc_lite 的 Evidence Gate。

## 9 token 成本
低。本体 0 次额外 LLM 调用（纯 Markdown 规则），只让 Worker prompt 固定变长几行；仅复刻 judge.py/complete.py 才产生额外调用，可选。

## 10 是否削弱 VDC 差异化
否。它管"怎么建"，我们管"异议是否被解决"。唯一真实张力：极简提示会压低 Agent 主动产出可执行证据的意愿，导致 blocking 异议永远到不了 VERIFIED，故阶梯里必须显式写"证据与校验不许省"。

## 工程采用条件
- License：MIT（证据见上）
- 活跃维护：个人维护者 Dietrich Gebert；pushed_at 2026-09-14、open issues 299（单次 API 响应）
- 是否必须引入整个框架：否。本体是 Markdown 规则 + 可选 Node 钩子；package.json 无 dependencies，零运行时依赖
- 能否只借思想/协议/数据结构：是。MIT 允许直接摘取规则文本，也可只按阶梯自实现，不装任何代码
- 与 Python 架构耦合：低。纯文本提示词层，不换运行时/事件循环，无异步框架/pydantic/容器需求

## UNVERIFIED
星标数与最近 push 时间仅一次 REST 响应、后续限流未复核；releases 页/最新 tag 时间未核到；skills/ponytail-audit 与 -debt 内容两次抓取失败未读；"works with 20 agents" 具体清单未核。
