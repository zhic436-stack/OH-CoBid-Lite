# -*- coding: utf-8 -*-
"""一条命令核验 README 首屏与主结果表里的每一个头条数字。

## 为什么需要它

2026-10-25~26 这两轮，我在 README 里发现**两个没有出处的数字**：

- `11 / 20` —— 全仓找不到支持 11 的数据（真实 10.3）
- `47% 的文件是证据归档` —— 按任何口径都算不出来（真实 87.7%）

**两个都在最显眼的位置，而且都比真实数字好看。**
`tools/preflight.py` 的 G1 只校验 `0.xxxx` 形式的数字，**分式与百分数它抓不到**。

这个脚本把「头条数字」逐条从原始文件重新算一遍，人不用记公式。

## 用法

```bash
python tools/verify_headline_numbers.py
```

输出一张 `声明 / 复算 / 结论` 表；有任何不一致，退出码为 1。
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def _signed_in_readme(readme_text: str) -> bool:
    """README 里有**签名包**的 sha256 也算可核对（2026-10-30 起主推它）。"""
    import hashlib as _h
    sp = ROOT / "deliverables" / "OH-CoBid-Lite-terminal-signed.hap"
    if not sp.is_file():
        return False
    d = _h.sha256(sp.read_bytes()).hexdigest()
    return d in readme_text or f"{d[:8]}\u2026{d[-6:]}" in readme_text


sys.path.insert(0, str(ROOT / "src"))

from ohcobid.evaluation.metrics import TaskMetrics, summarize  # noqa: E402

OK, BAD = "✓", "✗"
rows: list[tuple[str, str, str, str]] = []


def check(claim: str, recomputed: str, ok: bool, note: str = "") -> None:
    rows.append((claim, recomputed, OK if ok else BAD, note))


def load(rel: str):
    p = ROOT / rel
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


# ── 1. 900 次主实验：调用次数与 tokens（源 B = explore）──────────────
explore = load("results/real_5seeds_explore.json")
main = load("results/real_5seeds_main.json")
if explore:
    s = explore["summary"]
    check("G3 平均调用 1 次", f"{s['G3_ohcobid_full']['mean_llm_calls']:.2f}",
          abs(s["G3_ohcobid_full"]["mean_llm_calls"] - 1.0) < 1e-9)
    check("G2 平均调用 6 次", f"{s['G2_debate']['mean_llm_calls']:.2f}",
          abs(s["G2_debate"]["mean_llm_calls"] - 6.0) < 1e-9)
    t3 = s["G3_ohcobid_full"]["mean_total_tokens"]
    t2 = s["G2_debate"]["mean_total_tokens"]
    check("G3 tokens 170.0（源 B）", f"{t3:.1f}", abs(t3 - 170.0) < 0.05)
    check("Debate tokens 1413.4（源 B）", f"{t2:.1f}", abs(t2 - 1413.4) < 0.05)
    check("G3 约为 Debate 的 1/8", f"1/{t2/t3:.1f}", round(t2 / t3, 0) == 8)

# ── 1b. 「900 次运行 / 30 题 / 5 seed / 6 方法」这个说法本身 ──────────
#
# 2026-11-05 加：上面验的是 tokens 与调用数，**但没验「900 次」这个数**，
# 而它在公开文档里出现 **74 次** —— 是全仓最高频的数字声明。
# 现算一遍：runs 字段 + 三个维度的乘积，两者必须互相印证。
if explore:
    _runs = explore.get("runs")
    _tasks = explore.get("task_count")
    _seeds = len(explore.get("seeds") or [])
    _meths = len(explore.get("methods") or [])
    check("主实验 runs == 900", f"{_runs}", _runs == 900)
    check("主实验 30 题", f"{_tasks}", _tasks == 30)
    check("主实验 5 个 seed", f"{_seeds}", _seeds == 5)
    check("主实验 6 种方法", f"{_meths}", _meths == 6)
    check("30 x 5 x 6 == runs", f"{_tasks}x{_seeds}x{_meths}={(_tasks or 0)*(_seeds or 0)*(_meths or 0)}",
          (_tasks or 0) * (_seeds or 0) * (_meths or 0) == _runs)


# ── 1c. 两个高频的「条数」声明 ────────────────────────────────────
#
# 2026-11-05 加：这两个数在公开文档里各出现十几次，但没有任何检查核对过。
_sw = load("results/vdr-threshold-sweep.json")
if _sw:
    check("阈值敏感性 236 条异议", f"{_sw.get('pool_size')}", _sw.get("pool_size") == 236)

# 对抗样本：**跑一次工具**取数，不读历史归档（归档可能落后于代码）
try:
    import subprocess as _sp

    _r = _sp.run([sys.executable, str(ROOT / "tools" / "adversarial_suite.py"), "--json"],
                 cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
    _adv = json.loads(_r.stdout)
    _s = _adv.get("self", {})
    _defects = _s.get("total_defects")
    _correct = _s.get("total_correct")
    check("对抗样本 23 条受控缺陷", f"{_defects}", _defects == 23)
    check("对抗样本 9 条正确答案", f"{_correct}", _correct == 9)
    check("对抗样本合计 32 条", f"{(_defects or 0) + (_correct or 0)}",
          (_defects or 0) + (_correct or 0) == 32)
except Exception as _exc:  # noqa: BLE001 - 工具跑不起来就明说，不静默跳过
    check("对抗样本条数可核", f"跳过：{type(_exc).__name__}", False)

# ── 2. 900 次主实验：被标记的比例 ────────────────────────────────
if main:
    s = main["summary"]
    def marked(m: str) -> tuple[int, int]:
        v = s[m]
        n = v["runs"]
        wrong = round((1 - v["task_success_rate"]) * n)
        undet = round(v["undetected_error_rate"] * n)
        return wrong - undet, wrong      # 被标记 = 错误 - 未被检出
    mk, wr = marked("G3_ohcobid_full")
    # ---- 故障注入：18 条异议全部检出 ----
    #
    # 2026-10-28 发现：README 第 295 行与检查报告写的是「3 类 x 5 次 x 2 条 = 30 条」，
    # 而数据里 `aggregate_c1` 每类 `runs = 3`、`detected = 6`，三类合计 **18**。
    # 同一个 README 的首屏写的是 18 —— **文件自己和自己矛盾**。
    # 所以这个数必须从数据权重算一次。
    _fi = load("results/fault_injection_v1/verdict.json")
    if _fi:
        _detected = sum(v.get("detected", 0) for v in _fi.get("aggregate_c1", {}).values())
        _classes = len(_fi.get("aggregate_c1", {}))
        check("故障注入检出异议数（aggregate_c1 求和）", f"{_detected} 条",
              _detected == 18, f"{_classes} 类 / 合计 {_detected}")
        # 「全部检出」这句话本身也要成立：每类的 detected 必须等于它的总异议数
        _all = all(v.get("detected", 0) == v.get("runs", 0) * 2
                   for v in _fi.get("aggregate_c1", {}).values())
        check("故障注入「全部检出」成立（detected == runs x 2）", "成立" if _all else "不成立", _all)

    check("G3 错误答案被标记 10 / 10", f"{mk} / {wr}", (mk, wr) == (10, 10))
    mk0, wr0 = marked("G0_single")
    check("G0 错误答案被标记 0 / 10", f"{mk0} / {wr0}", (mk0, wr0) == (0, 10))
    mk2, wr2 = marked("G2_debate")
    check("G2 错误答案被标记 0 / 2", f"{mk2} / {wr2}", (mk2, wr2) == (0, 2))

# ── 3. 难题集：0 / 20 与约 10 / 20 ───────────────────────────────
g3_entered: list[int] = []
for seed in ("s1", "s2", "s3"):
    totals = {"runs": 0, "wrong": 0, "undet": 0}
    for seg in ("1_4", "5_8", "9_12", "13_16", "17_20"):
        j = load(f"results/h20-{seg}-{seed}/e2e.json")
        if not j:
            continue
        fresh = summarize([TaskMetrics.from_dict(r) for r in (j.get("metrics") or [])])
        v = fresh.get("G3_ohcobid_full")
        if not v:
            continue
        n = v["runs"]
        totals["runs"] += n
        totals["wrong"] += round((1 - v["task_success_rate"]) * n)
        totals["undet"] += round(v["undetected_error_rate"] * n)
    if totals["runs"]:
        g3_entered.append(totals["undet"])
if g3_entered:
    check("G3 错答进入执行 0 / 20（三 seed 各 20 题）",
          " / ".join(str(x) for x in g3_entered) + "（每个 seed 20 题）",
          all(x == 0 for x in g3_entered))

g2 = load("results/h20-g2-all/e2e.json")
if g2:
    s2 = (g2.get("summary") or {}).get("G2_debate", {})
    if s2:
        n = s2["runs"]
        wrong = round((1 - s2["task_success_rate"]) * n)
        per20 = wrong / n * 20
        check("Debate 错答进入执行 约 10 / 20",
              f"{per20:.1f} / 20（{n} 次里错 {wrong}）", abs(per20 - 10.3) < 0.2)

# ── 4. 文件构成：约 88% 是证据归档 ───────────────────────────────
import subprocess
try:
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                             text=True, encoding="utf-8").stdout.splitlines()
    if tracked:
        prefixes = ("engine/", "results/", "docs/evidence/", "adapters/ohos/evidence/")
        ev = sum(1 for f in tracked if f.startswith(prefixes))
        pct = 100 * ev / len(tracked)
        # README 写的是「八成以上」——区间式表述，不写死具体比例
        # （比例会随提交增长而变：2026-10-25 是 87.7%，10-26 加了一批证据后是 83.1%）。
        check("八成以上的跟踪文件是证据归档",
              f"{ev}/{len(tracked)} = {pct:.1f}%", pct >= 80.0)
except (OSError, FileNotFoundError) as _exc:
    # **不许静默跳过。** 这条查的是「八成以上的跟踪文件是证据归档」。
    # git 不在、或不是 git 工作树时它会整个不执行，而结论行只是少一条 ——
    # 看起来像「全过」。与第 11 轮的 python-docx、第 21 轮的 pytest 格式是同一类。
    check("八成以上的跟踪文件是证据归档", f"跑不了（{type(_exc).__name__}: {_exc}）", False)

# ── 5. 交付 HAP 的大小与哈希 ──────────────────────────────────────
hap = ROOT / "deliverables" / "OH-CoBid-Lite-terminal-unsigned.hap"
if not hap.is_file():
    # **不许静默跳过。** 下面整块（HAP 大小 / sha256 / 与 README 一致 /
    # 非历史文档不含旧 hash）都以这个文件为前提。文件不在时全不跑，
    # 而结论行只少四五条 —— 交付物里少了最关键的那个二进制，反而最安静。
    check("交付 HAP 存在", f"缺 {hap.relative_to(ROOT)}", False)
if hap.is_file():
    raw = hap.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    short = digest[:8] + "…" + digest[-4:]
    check("交付 HAP 的 sha256 与 README 一致",
          f"{len(raw):,} 字节 / {short}",
        # **2026-10-30**：README 的「下载与安装」现在指向**签名包**（装得上那个），
        # 未签名包降为「只用于复现构建」。两者任一在 README 里都算可核对。
        short in readme or digest in readme
        or _signed_in_readme(readme))

    # ── 全仓扫描：非历史文档里不许出现旧 hash ─────────────────────
    #: 这些位置是**历史快照**，出现旧 hash 是**正确的**（记录当时那次构建）。
    HISTORICAL = (
        "docs/evidence/",
        "deliverables/converged-submission-rc2/",
    )
    HISTORICAL_FILES = (
        "docs/process/EMULATOR-RUN-RECORD.md",
        "docs/device/DELIVERABLE-HAP-SYNCED.md",
    )
    KNOWN_OLD_HASHES = (
        "932ba8685a44c6a11155863f66d9501217c4aa0a65ce24996a535ed13424985f",
        "8098903bb731d3a7a84520be167081ca6de6b2f5f98ce67e444289cfd4789634",
        "27646cf8",
    )
    stale: list[str] = []
    for md in ROOT.rglob("*.md"):
        rel = md.relative_to(ROOT).as_posix()
        if rel.startswith(("engine/", "results/")):
            continue
        if any(rel.startswith(h) for h in HISTORICAL) or rel in HISTORICAL_FILES:
            continue
        try:
            text = md.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for old in KNOWN_OLD_HASHES:
            if old in text:
                stale.append(rel + ": " + old[:8])
                break
    check("非历史文档里不含旧 HAP hash",
          str(len(stale)) + " 处" if stale else "0 处",
          not stale,
          "；".join(stale[:3]))

# ── 6. 计分板总览数字与 API 表逐行自洽 ──────────────────────────
#: `docs/evidence/OHOS-SCOREBOARD.md` 顶部写了「N 处 L3 / M 处 L2 / K 处未实现」，
#: 这些数字会和下面的 API 表逐行脱节（2026-10-26 就发现写成 15/1/0，
#: 实际是 16/2/0 —— 因为 hiAppEvent 从 L2 升到 L3 时只改了大标题没改计数）。
#: 这里直接数表，不信任手写的汇总。
import re as _re

_score = ROOT / "docs" / "evidence" / "OHOS-SCOREBOARD.md"
if _score.is_file():
    _lines = _score.read_text(encoding="utf-8").split("\n")
    _l3 = _l2 = _none = 0
    # API 表的数据行：以 "| **子系统**" 开头且在「子系统 | API | 调用点 | 深度 | 证据」表头之下
    _in_api_table = False
    for _l in _lines:
        if _l.startswith("|") and "子系统" in _l and "API" in _l and "深度" in _l:
            _in_api_table = True
            continue
        if _in_api_table:
            if not _l.startswith("|"):
                _in_api_table = False
                continue
            if _l.startswith("|---"):
                continue
            if not _l.startswith("| **"):
                continue
            if "L3" in _l:
                _l3 += 1
            elif "L2" in _l:
                _l2 += 1
            elif "❌" in _l or "未实现" in _l:
                _none += 1
    # 顶部总览：找「N 处 L3」
    _head = "\n".join(_lines[:40])
    _m3 = _re.search(r"\*\*(\d+) 处 L3\*\*", _head)
    _m2 = _re.search(r"(\d+) 处 L2", _head)
    _declared3 = int(_m3.group(1)) if _m3 else -1
    _declared2 = int(_m2.group(1)) if _m2 else -1
    _actual_l3 = _l3
    check("计分板总览的 L3 数 == API 表实际行数",
          f"声明 {_declared3} / 实际 {_l3}", _declared3 == _l3)
    check("计分板总览的 L2 数 == API 表实际行数",
          f"声明 {_declared2} / 实际 {_l2}", _declared2 == _l2)

    # **全文**都要一致，不只看顶部。
    # 2026-10-26 又发现一处：`:145` 的「第 21 轮前定的目标」表里写着「14 处 L3」，
    # 而顶部和 API 表都是 16。只查顶部是不够的 —— 同一个文件里可以有好几处汇总。
    _stale_l3 = []
    for _i, _ln in enumerate(_lines, 1):
        if "API 表" in _ln or _ln.startswith("| 子系统"):
            continue
        for _mm in _re.finditer(r"(\d+)\s*处\s*L3", _ln):
            _v = int(_mm.group(1))
            if _v != _actual_l3:
                _stale_l3.append(f":{_i} 写 {_v}")
    # 子系统数与 API 行数也要核 —— README 首屏原写「5 个子系统 / 15 个 API」，
    # 实际是 9 与 18；计分板「子系统数」那行也停在 5。
    _real_subs = len({(m.group(1).strip()) for m in
                      (_re.match(r"\|\s*\*\*([^*]+)\*\*", l2) for l2 in _lines[29:48]) if m})
    _real_apis = sum(1 for l2 in _lines[29:48] if l2.startswith("| **"))
    _readme = (ROOT / "README.md").read_text(encoding="utf-8")
    _sub_claim = _re.search(r"\*\*(\d+) 个子系统家族", _readme)
    _api_claim = _re.search(r"\*\*(\d+) 个 API\*\*", _readme)
    _bad_sub = []
    if _sub_claim and int(_sub_claim.group(1)) != _real_subs:
        _bad_sub.append(f"README 写 {_sub_claim.group(1)}")
    if _api_claim and int(_api_claim.group(1)) != _real_apis:
        _bad_sub.append(f"README 写 {_api_claim.group(1)} 个 API")
    check("README 首屏的子系统/API 数与 API 表一致",
          "；".join(_bad_sub) if _bad_sub else f"{_real_subs} 子系统 / {_real_apis} API",
          not _bad_sub)

    check("计分板**全文**的「N 处 L3」都与 API 表一致",
          "；".join(_stale_l3) if _stale_l3 else f"共 {_actual_l3} 处，无冲突",
          not _stale_l3)
# ── 7. 其它汇总类声明与明细自洽 ────────────────────────────────
#: 2026-10-30 那一轮的教训：计分板顶部写 15/1/0 而 API 表是 16/2/0。
#: 汇总与明细都在同一个文件里，看起来自洽，只有真去数才发现不一致。
#: 下面把另外四处「共 N 项 / 共 N 个文件 / 共 N 条」也钉住。
_cne = ROOT / "docs" / "evidence" / "CROSS-NODE-EVIDENCE.md"
_qemu = ROOT / "adapters" / "ohos" / "evidence" / "qemu-runs" / "run-20260916-092052"
if _cne.is_file() and _qemu.is_dir():
    _m = _re.search(r"\*\*共 (\d+) 个文件，全部在仓库里。?\*\*", _cne.read_text(encoding="utf-8"))
    _declared = int(_m.group(1)) if _m else -1
    _actual = len([f for f in _qemu.iterdir() if f.is_file()])
    check("CROSS-NODE-EVIDENCE 的「共 N 个文件」== 目录实际文件数",
          f"声明 {_declared} / 实际 {_actual}", _declared == _actual)

_grm = ROOT / "docs" / "process" / "external-review-summary.md"
_cem = ROOT / "docs" / "evidence" / "CLAIM-EVIDENCE-MATRIX.md"
if _grm.is_file() and _cem.is_file():
    _g = _re.search(r"口径声明[^（]*（共 (\d+) 条）", _grm.read_text(encoding="utf-8"))
    _declared = int(_g.group(1)) if _g else -1
    _cem_txt = _cem.read_text(encoding="utf-8")
    _sec = _re.search(r"## 零、口径声明.*?(?=\n## )", _cem_txt, _re.S)
    _actual = len(_re.findall(r"^### \d+\.", _sec.group(0), _re.M)) if _sec else 0
    check("GLM 回应说口径声明「共 N 条」== 实际小节数",
          f"声明 {_declared} / 实际 {_actual}", _declared == _actual)

_oi = ROOT / "docs" / "OPEN-ITEMS.md"
_readme_txt = (ROOT / "README.md").read_text(encoding="utf-8")
if _oi.is_file():
    # 只要 README 里提到 OPEN-ITEMS 并在同一行给出「N 条」就算数 ——
    # 原来要求紧跟 `)` + `（`，于是换个标点（`：`）检查就失效了。
    # 检查不该依赖标点：它要核的是「声明的条数」与「表里的条数」是否一致。
    # **2026-10-31**：去掉「必须加粗」的要求。
    #
    # 这条检查的目的是核「README 声明的条数 == 表里实际条数」，
    # 与是否加粗无关。而 README 去 AI 味之后数字不再加粗，
    # 于是这条闸门强制了一种**与格式规范冲突**的写法。
    #
    # 改成两种写法都认（加粗 / 不加粗）。
    _r = _re.search(
        r"OPEN-ITEMS[^\n]{0,80}?(?:\*\*)?(\d+) 条(?:\*\*)?", _readme_txt
    )
    _declared = int(_r.group(1)) if _r else -1
    _oi_txt = _oi.read_text(encoding="utf-8")
    _blk = _re.search(r"## 未修(.*?)(?=\n## )", _oi_txt, _re.S)
    # 只数主编号（8a 是 8 的子项，不另计）
    _ids = _re.findall(r"^\| (\d+) \|", _blk.group(1), _re.M) if _blk else []
    _actual = len(set(_ids))
    check("README 说 OPEN-ITEMS「N 条」== 未修表的主编号数",
          f"声明 {_declared} / 实际 {_actual}", _declared == _actual)

_abl = [d for d in (ROOT / "results").glob("ablation-2x2-seed?-exp*") if d.is_dir()]
if _abl:
    _per = []
    for _d in _abl:
        _n = sum(len([f for f in _sub.iterdir() if f.is_file()]) for _sub in _d.iterdir() if _sub.is_dir())
        _per.append(_n)
    _total = sum(_per)
    check("README 说 ablation「6 目录 × 75 = 450」",
          f"{len(_abl)} 目录，合计 {_total} 个 per-task 文件",
          len(_abl) == 6 and all(p == 75 for p in _per) and _total == 450)
# ── 8. md 与 docx 两份「同一份设计文档」不许分叉 ─────────────────
#: 2026-10-26 发现：`deliverables/开发设计文档-赛道一.md` 一直是对的，
#: 而交出去的 `.docx` 停在 10-24 —— 里面还把 hard-10 的 0.6000/0.6000/0.6000
#: 配在「20 道题」上，并写着「460 行」「如实标注为未完成」。
#: 仓库改的是 md，交出去的是 docx，**两边没有同步机制**。
#: 这里只做最低成本的护栏：md 里有的关键数字，docx 里也必须有；
#: 已确认过时的表述，docx 里不许再出现。
_md = ROOT / "deliverables" / "开发设计文档-赛道一.md"
_docx = ROOT / "deliverables" / "开发设计文档-赛道一.docx"
if _md.is_file() and _docx.is_file():
    try:
        from docx import Document as _Doc
        # ⚠️ 必须把**表格**也算进去。
        # python-docx 的 `document.paragraphs` **不含表格单元格** ——
        # 2026-10-26 实证：把「延迟 P95 = 34,899 ms」写进 docx 的表格之后，
        # 这个检查报「docx 缺 34,899 ms」，而解压读 word/document.xml 明明有。
        # 那是检查自己的盲点，不是文档缺内容。
        _dd = _Doc(str(_docx))
        _parts = [p.text for p in _dd.paragraphs]
        for _t in _dd.tables:
            for _row in _t.rows:
                for _cell in _row.cells:
                    _parts.append(_cell.text)
        _doc_text = "\n".join(_parts)
        _md_text = _md.read_text(encoding="utf-8")
        # **对称断言**：两边都必须有这个确定的数字。
        #
        # 第一版写的是「md 里有、docx 就必须有」——那是**能被改动自己关掉的护栏**：
        # 把 md 里的 0.65 改成 0.77 之后，条件「md 里有 0.65」不成立，
        # 检查就自动通过了。实测遇到过（exit=0 而错没被抓到）。
        #
        # 现在把期望值写死在这里，**两边都查**，谁也不许单独改。
        # **对称断言**：两边都必须有下列内容。
        # 第一版写的是「md 里有、docx 就必须有」——那是能被改动自己关掉的护栏：
        # 把 md 里的字符串改掉之后条件不成立，检查自动通过（实测遇到过）。
        # 现在期望值写死在这里，**两边都查**，谁也不许单独改。
        # ⚠️ 「N 处运行级」这个数**从计分板现读**，不写死。
        # 写死过一次的教训：把 window 从 L2 改成 L3 之后，计分板与 md 都是 17，
        # 这里还写着 16，于是检查报「md 缺 16 处运行级」—— 它指责文档，
        # 而真正过期的是检查自己。**检查里不该出现它要检查的那个值。**
        _scoreboard = ROOT / "docs" / "evidence" / "OHOS-SCOREBOARD.md"
        _l3 = "N 处运行级"
        if _scoreboard.is_file():
            # 计分板的写法是「17 处 L3」；设计文档的写法是「17 处运行级」。
            # 只取数字，再拼成文档里的那个写法。
            _m3 = _re.search(r"(\d+) 处 L3", _scoreboard.read_text(encoding="utf-8"))
            if _m3:
                _l3 = _m3.group(1) + " 处运行级"

        _EXPECT = (
            "0.65 / 0.55 / 0.60",
            "跨设备传输走 TCP 桥而非 DSoftBus",          # L4 mock 那句已改
            "「错误进入执行」压到 0",                     # 不能再说「未被发现的错误压到 0」
            "ohos-app/ohcobid-framework/src/main/ets/DSoftBusGateway.ets",  # 真实路径
            "20 题多步推理难题集 hard-20",                 # 不再是 10 题
            "已在两台模拟器上跑通设备发起的 A→B 协商",      # 双机已验证
            # 2026-10-26 新增的两节，两边都必须在
            "OpenHarmony 原生 API 清单",                  # qwen #2：API 清单要进交付文档
            _l3,                                          # 从计分板现读
            "性能与成本量化",                             # qwen #7：性能量化要进交付文档
            "34,899 ms",                                  # G2 单独批次的 P95
        )
        _problems = []
        for s in _EXPECT:
            if s not in _md_text:
                _problems.append("md 缺 " + s[:24])
            if s not in _doc_text:
                _problems.append("docx 缺 " + s[:24])
        check("md 与 docx 两份设计文档都含同一组关键内容",
              "；".join(_problems) if _problems else "两边一致", not _problems)
        # 已确认过时的表述，**两份都不许有**
        _BAD = (
            "L4 决策为 mock",
            "把「未被发现的错误」压到 0",
            "（鸿蒙适配层与 QEMU 证据、DSoftBusGateway.ets）",
            "+ 10 题多步推理难题集）",
            "双机联调需两台互信设备，尚未完成",
            "难题集 3 seed 复现：results/hard-10-ANALYSIS-3SEED.md",
            "0.6000/0.6000/0.6000",
            "460 行",
            "如实标注为未完成",
        )
        _stale = []
        for s in _BAD:
            if s in _md_text:
                _stale.append("md: " + s[:22])
            if s in _doc_text:
                _stale.append("docx: " + s[:22])
        check("md 与 docx 两份设计文档都不含已确认过时的表述",
              "；".join(_stale) if _stale else "0 处", not _stale)
    except ImportError:
        # **不许静默跳过。**
        #
        # 2026-10-27 发现：用没装 python-docx 的解释器跑，上面那两条 md↔docx 检查
        # 整段不执行，结论行从「30 条」变成「28 条」，中间没有任何一行提示 ——
        # 看起来像「全过」。而这两条守的正是「交出去的 docx 与仓库里的 md 不许分叉」，
        # 恰恰是最不该在无声无息中消失的那两条。
        #
        # 现在缺依赖时打一行显式 FAIL：它会进结论行，也会让退出码非 0。
        check(
            "md 与 docx 一致性检查可执行",
            "缺 python-docx —— 上面两条 md↔docx 检查没跑成（换带 docx 的解释器，或 pip install python-docx）",
            False,
        )
# ── 9. 交付文档里提 undetected 就必须带恒等式警告 ────────────────
#: 2026-10-26 发现：`deliverables/项目文档.md`（主提交文档）里
#: 7.1 的表直接用 `undetected_err` 当卖点，**整篇没有一个字的恒等式警告** ——
#: 而 README 和设计文档都有。主文档反而漏了，这是最不该漏的地方。
#: 下面把这个要求钉死：任何 deliverable 里的 md，只要提到 undetected/未被发现，
#: 就必须同时出现恒等式/同函数的说明。
_WARN = ("恒等式", "同函数", "同一个 `run_validator`", "不构成检测能力", "不构成检测能力证据")
_deliv = ROOT / "deliverables"
if _deliv.is_dir():
    _bad = []
    for _f in sorted(_deliv.glob("*.md")):
        try:
            _txt = _f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        _mentions = ("undetected" in _txt) or ("未被发现" in _txt)
        _warns = any(w in _txt for w in _WARN)
        if _mentions and not _warns:
            _bad.append(_f.name)
    check("交付文档提 undetected 时必须带恒等式警告",
          ("；".join(_bad) if _bad else "0 处缺警告"), not _bad)
# ── 10. F1–F5 的严重度：协议文档必须与代码一致 ──────────────────
#: 2026-10-26 发现：`docs/PROTOCOL.md`（协议规格书）与 `deliverables/项目文档.md`
#: 都还停在 **F1–F4**，而代码里 F5（对端不可达）早就加了、严重度 1.0、无条件阻断。
#: F5 是「假共识」那次修复的核心，缺了它整段的推理就断了。
#: 这里把「五类的严重度」和代码钉在一起，谁改都要两边一起改。
_vdr = ROOT / "src" / "ohcobid" / "protocol" / "vdr.py"
_proto = ROOT / "docs" / "PROTOCOL.md"
if _vdr.is_file() and _proto.is_file():
    _vdr_txt = _vdr.read_text(encoding="utf-8")
    # 从 SEVERITY_BY_KIND 里取：F2_EMPTY: 1.0 这种
    _code_sev = dict(_re.findall(r"FatalErrorKind\.(F\d_\w+):\s*([0-9.]+)", _vdr_txt))
    _code_sev["F5"] = "1.0" if "F5_UNREACHABLE: 1.0" in _vdr_txt else "?"
    _proto_txt = _proto.read_text(encoding="utf-8")
    # 文档表格里的：| F1 | ... | 0.9 |
    _doc_sev = {}
    for _m in _re.finditer(r"^\|\s*\**?(F\d)\**?\s*\|[^|]*\|[^|]*\|\s*\**([0-9.]+)", _proto_txt, _re.M):
        _doc_sev[_m.group(1)] = _m.group(2)
    _map = {"F1": "F1_SCHEMA", "F2": "F2_EMPTY", "F3": "F3_EXECUTION", "F4": "F4_VERIFIABLE"}
    _problems = []
    if "F5" not in _proto_txt:
        _problems.append("PROTOCOL.md 里没有 F5")
    for _short, _code_name in _map.items():
        _c = _code_sev.get(_code_name)
        _d = _doc_sev.get(_short)
        if _c and _d and _c != _d:
            _problems.append(f"{_short}: 代码 {_c} / 文档 {_d}")
    if _code_sev.get("F5") == "1.0" and _doc_sev.get("F5") not in (None, "1.0"):
        _problems.append(f"F5: 代码 1.0 / 文档 {_doc_sev.get('F5')}")
    check("协议文档里 F1–F5 的严重度与 vdr.py 一致",
          "；".join(_problems) if _problems else "五类一致", not _problems)
# ── 11. 平台名称：模拟器是 OpenHarmony，不是 HarmonyOS ───────────
#: 2026-10-26 发现：全仓 18 处写成「HarmonyOS 7.0.0」，而模拟器自报
#: `const.ohos.fullname = OpenHarmony-7.0.0.105`。
#: 更矛盾的是那些句子自己还写着「不是 OpenHarmony 真机」——
#: 说明作者以为模拟器是 HarmonyOS、真机才是 OpenHarmony。
#: 实际上 OpenHarmony 是开源项目、HarmonyOS 是商业发行版；
#: 我们跑的是 OpenHarmony 模拟器。**这是「开源鸿蒙」赛道，名称必须准。**
#: 已归档的 deliverable 快照不改（那是当时的记录）。
_ARCHIVE_RE = _re.compile(r"deliverables/converged-submission-rc2/")
_bad = []
for _md in ROOT.rglob("*.md"):
    _rel = _md.relative_to(ROOT).as_posix()
    if _rel.startswith(("engine/", "results/", ".git/")) or _ARCHIVE_RE.match(_rel):
        continue
    try:
        _txt = _md.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        continue
    if _re.search(r"HarmonyOS\s*7(\.0\.0)?", _txt):
        _bad.append(_rel)
check("平台名称：非归档文档里不写 HarmonyOS 7",
      "；".join(_bad[:3]) if _bad else "0 处", not _bad)
# ── 12. 全仓（非归档）提 undetected 就必须有口径说明 ─────────────
#: 第 9 组只查了 deliverables/。但 2026-10-26 发现 `docs/engineering/ATOMGIT-REPO-SETTINGS.md`
#: （仓库的公开简介）里还写着「未被发现的错误率从 0.60 降到 0.00」，
#: 既没说分母，也没有恒等式警告。docs/ 里的申明同样对评委可见。
#: 白名单：只提到指标名、没有做出主张的文档（测试期望值、纯链接索引）。
_WHITELIST = {
    "adapters/ohos/verification-checklist.md",   # 上机清单里的指标期望值
}
_WARN2 = ("恒等式", "同函数", "同一个 `run_validator`", "不构成检测能力", "结构保证",
          "两个分母", "分母是全部运行", "分母=全部运行", "错误中未检出")
_bad2 = []
for _md in ROOT.rglob("*.md"):
    _rel = _md.relative_to(ROOT).as_posix()
    if _rel.startswith(("engine/", "results/", ".git/")) or _ARCHIVE_RE.match(_rel):
        continue
    if _rel in _WHITELIST:
        continue
    try:
        _txt = _md.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        continue
    if ("undetected" in _txt) or ("未被发现" in _txt):
        if not any(w in _txt for w in _WARN2):
            _bad2.append(_rel)
check("全仓提 undetected 时必须带口径说明",
      ("；".join(_bad2[:3]) if _bad2 else "0 处"), not _bad2)
# ── 13.（2026-11-03 移除）提交材料检查报告的数字核对 ──────────────
#: 这条检查原来核对 `deliverables/提交材料检查报告.md` 里声明的检查项数字。
#:
#: **移除原因**：那份报告是内部自查记录，公开仓库里不该有，已删除。
#: 检查对象不在了，这条检查就没有意义。
#:
#: **不采用「让它静默跳过」的做法**：它原来的写法是
#: `if _report.is_file() and _ver.is_file():` —— 文件不在就不跑、也不报。
#: 这正是本仓库 `docs/IMPLEMENTATION-DIFFICULTY.md` 记下的反模式：
#: 「检查会静默失效，而『没跑』和「通过」长得一样」。
#: 所以整条删掉，并把理由写在这里，而不是留一个永远为真的空检查。

# ── 16. 十六进制串长度必须是 64 位（sha256）────────────────────────
#
# **为什么加这条**：2026-10-27 发现两份交付文档里写着被拼坏的哈希 ——
#   deliverables/HAP-INSTALL.md:11    102 个字符
#   docs/evidence/OHOS-SCOREBOARD.md:116       109 个字符
# 两次都是我早前批量替换哈希的脚本留下的（替换了前缀，尾巴没删）。
# 因为它不是 64 位，所有 64 位正则都匹配不上，于是它一直躺着，
# 而原来那条「报告里的 sha256 == 文件实际值」只查 README，查不到这两处。
#
# 规则很窄：**只看长度 65..130 的纯十六进制串**。这个长度区间只有一种解释 ——
# 两个哈希粘在一起。真正的长哈希（比如 git blob 用 40，sha256 用 64）不会落进来。
# 所以它不像「推断性措辞」「占位」那样会误报 —— 这是规则能表达的那一类判断。
_SUSPECT = _re.compile(r"\b[0-9a-f]{65,130}\b")
_bad_hex = []
for _f in sorted((ROOT / "docs").rglob("*.md")) + [ROOT / "README.md"]:
    if not _f.is_file():
        continue
    _rels = _f.relative_to(ROOT).as_posix()
    if _rels.startswith(("engine/", "docs/evidence/qemu-runs/")):
        continue
    try:
        _txt = _f.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        continue
    for _i, _line in enumerate(_txt.split("\n"), 1):
        for _m in _SUSPECT.finditer(_line):
            _bad_hex.append(f"{_rels}:{_i} len={len(_m.group(0))}")
check("十六进制串长度都是 64（没有被拼坏的哈希）",
      ("; ".join(_bad_hex[:3]) if _bad_hex else "0 处"), not _bad_hex)
# ── 输出 ─────────────────────────────────────────────────────────
w = max(len(c) for c, _, _, _ in rows) if rows else 10
print("=" * (w + 44))
print(f"{'声明':<{w}}  {'复算':>20}  结论")
print("=" * (w + 44))
for claim, val, mark, note in rows:
    print(f"{claim:<{w}}  {val:>20}  {mark} {note}")
print("=" * (w + 44))
bad = [r for r in rows if r[2] == BAD]
if bad:
    print(f"[结论] ✗ {len(bad)} 条对不上 —— 改文档或改数据，不能放着")
    sys.exit(1)
print(f"[结论] ✓ {len(rows)} 条全部对得上（每条都从原始文件重算）")
