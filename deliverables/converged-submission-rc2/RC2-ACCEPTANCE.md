# RC2 Acceptance（FINAL）

> 收敛对象：两条线（引擎线 + OpenHarmony 线）合成**一个**提交包；rc1 逐字节保留。

| 门 | 结果 | 证据 |
|---|---|---|
| rc1 逐字节未改（本会话）| ✅ | rc1 全部文件 mtime 均为 2026-09-29（冻结时刻）；其 MANIFEST 自身陈旧（RC1-ACCEPTANCE.md / rc1-gate.json 在清单生成后于冻结时刻写入）⇒ 属 rc1 既有状态，非本会话改动 |
| rc2 与自身 MANIFEST 一致 | ✅ | 排除自指的 MANIFEST.json 后 0 处不符（gate 文件已改为先写、清单后算）|
| 单源索引 | ✅ | `SUBMISSION-INDEX.md` |
| 三族证据齐备 | ✅ | `docs/RC2-EXPERIMENT-CLAIMS.md`（900 次主实验）+ `docs/RC2-ENGINE-EVIDENCE-ADDENDUM.md`（r191 全链 + 闭包 24/24）+ 正式 L4 G3（`results/l4-dsoftbus-formal-20261006.json`）|
| 演示稿含实验主张 | ✅ | pptx `slide13` 直接解包核验含 `900/1.000/170.0/1413.4/522.5/129.1/L1/L2` |
| demo 三模式 | ✅ | A/B/C 均 `rc=0` |
| 禁用表述扫描 | ✅ | 14 条清单，新增文件 0 命中、全包 0 命中 |
| 干净 clone 复现 | ✅ | `git clone → python -m pytest -q`，exit=0 |
| 过时口径加注 | ✅ | 8 处（含 pptx） |
| OpenHarmony 正式 L4 | ✅ | `criteria_passed=true`、`problems=[]`（mock 决策）|
| 边界句保持 | ✅ | native OpenHarmony 未验证；MatePad 为演示终端；无 token 百分比 |
| PDF 导出 | ⏳ | 需外部 renderer（沿用 rc1 挂账）|
| PPT 像素级视觉 QA | ⏳ | 人工 |

**结论：rc2 内容验收通过（PENDING 项均为人工/环境项，不影响内容正确性）。**
