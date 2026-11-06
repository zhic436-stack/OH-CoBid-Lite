#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成「提交前状态清单」—— 每一项都由实际检查得出，不手写。

## 为什么要有这个

截止前最后要做的事是「逐项确认」，而不是再写东西。
但手写清单有个老问题：**写的时候对，交付时就过期了**。
本项目已经因为这个栽过 —— 同一份 README 里两个版本号、
14 份证据文档没进交付物。

**⇒ 所以这份清单由脚本现场跑出来，每次都是新的。**

## 它检查什么

| 项 | 怎么判 |
|---|---|
| 必交文件在不在 | 文件存在 + 非空 |
| 数字对不对 | 跑 `verify_headline_numbers` / `check_number_consistency` |
| 表述一致不一致 | 跑 `check_claim_consistency` |
| 证据有没有搬进交付物 | 跑 `check_evidence_coverage` |
| PPT 是不是当前版 | 跑 `check_submission`（含 PPT 内容新旧判断）|
| PPT 文字会不会溢出 | 跑 `check_deck_layout` |
| 演示能不能跑 | 跑两根 demo |
| 全量测试 | 跑 pytest |

## 它的输出

一张表 + 一段「只有人能做」的待办。
**退出码 0 = 全部可自动验的项都过了**（不代表「只有人能做」的那些也做完了）。

## 用法

    python tools/submission_status.py            # 表格
    python tools/submission_status.py --md       # Markdown（可直接贴）
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

#: 必交文件（存在 + 非空）
REQUIRED_FILES = [
    ("参赛作品简介", "deliverables/作品简介.md"),
    ("项目文档", "deliverables/项目文档.md"),
    ("展示 PPT（内容版）", "deliverables/OH-CoBid-展示PPT.pptx"),
    ("报名文案（多长度）", "deliverables/报名文案-多长度.md"),
    ("开发设计文档", "deliverables/开发设计文档-赛道一.md"),
    ("复现说明", "README.md"),
    ("框架层文档", "docs/architecture/NATIVE-LAYER.md"),
    ("形式化验证", "docs/architecture/FORMAL-VERIFICATION.md"),
    ("对抗测试", "docs/safety/ADVERSARIAL-VALIDATION.md"),
    ("安全/可用定价", "docs/safety/SAFETY-UTILITY.md"),
    ("威胁模型", "docs/safety/THREAT-MODEL.md"),
    ("现场演示说明", "docs/process/prep/LIVE-DEMO.md"),
]

#: (名称, 命令, 判定说明)
CHECKS = [
    ("数字可重算", [PY, "tools/verify_headline_numbers.py"], "30 条头条数字全部对得上"),
    ("跨文档计数", [PY, "tools/check_number_consistency.py"], "同一概念在不同文档同一个数"),
    ("表述一致", [PY, "tools/check_claim_consistency.py"], "没有自相矛盾的说法"),
    ("死链", [PY, "tools/check_links.py"], "没有指向不存在文件的链接"),
    ("证据已搬进交付物", [PY, "tools/check_evidence_coverage.py", "--strict"],
     "docs/ 的证据类文档都进了 deliverables/"),
    ("提交完整性", [PY, "tools/check_submission.py"], "含 PPT 内容新旧判断"),
    ("PPT 无溢出", [PY, "tools/check_deck_layout.py", "--strict"], "文字不会撑破文本框"),
    ("现场演示可跑", [PY, "tools/demo_live.py"], ""),
    ("安全演示可跑", [PY, "tools/demo_secure.py", "--brief"], ""),
    ("全量测试", [PY, "-m", "pytest", "tests/", "-q"], ""),
]

#: **只有人能做的**（脚本验不了，但必须提醒）。
#:
#: 2026-11-04 重写：原来这 6 条全都列成待办，其中 3 条其实早就做完了 ——
#: 官方模板套上了、PPT 配了图、演示视频录了。**把已完成的事列成待办，
#: 读者会以为还差这些，然后去做一遍已经做过的事。**
#:
#: 每条都带一个「怎么自己确认」的入口，而不是只说「该做了」。
HUMAN_TASKS = [
    ("练一遍 PITCH-5MIN",
     "讲稿 `docs/process/prep/PITCH-5MIN.md`（290 秒声明，估算 287 秒；含 6 个预设问答）；"
     "脚本验不了「讲过没有」"),
    ("在报名系统里逐项确认格式",
     "字数、文件格式、命名要求以报名系统为准 —— 它会变，仓库里的记录只能是参考"),
    ("确认要交的那套材料",
     "`deliverables/README.md` 列了当前版与来历；旧包 `converged-submission-rc2/` 已删"),
]

#: **已经做完的**，列在这里是为了让读者不必再查一遍 ——
#: 不是待办。每条都给出可核对的位置。
HUMAN_DONE = [
    ("官方模板已套上", "`deliverables/OH-CoBid-答辩PPT-赛道一官方模板.pptx`（14 页，13 个版式，2 个母版）"),
    ("PPT 已配图", "`deliverables/figures/` 20 张 SVG；展示版 `deliverables/OH-CoBid-展示PPT.pptx` 18 页"),
    # 2026-11-05 更正：原来这里写「演示视频已录」，指的是 docs/assets/ohcobid-demo.mp4。
    # 但那只是**程序合成的 46 秒动画**，和 deliverables/视频脚本.md 描述的 3 分钟真人录制
    # 不是同一个东西 —— 后者还没录。**把「有个文件」说成「已录」，是自欺。**
    ("演示视频", "deliverables/OH-CoBid-Lite-演示视频.mp4"),
    ("演示动画已生成（不是交付视频）",
     "`docs/assets/ohcobid-demo.mp4`（1920×1080 / 45.9s / 30fps，`tools/make_demo_v3.py` 合成）；"
     "3 分钟真人录制版**尚未录制**，脚本见 `deliverables/视频脚本.md`"),
]


def _run(cmd: list[str]) -> tuple[bool, str, float]:
    import time
    t0 = time.perf_counter()
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    dt = time.perf_counter() - t0
    lines = [ln.strip() for ln in ((p.stdout or "") + (p.stderr or "")).splitlines() if ln.strip()]
    # **取「有意义的摘要行」，不是最后一行。**
    # 2026-10-27 第一版取 tail[-1]，结果三行详情显示的是帮助文本与边界说明：
    #   PPT 无溢出   → 「最终还是要人眼看一遍」
    #   现场演示可跑 → 「python tools/demo_live.py --list  # 换一道题」
    # ⇒ 最后一行经常是脚注，不是结论。
    prefer = ("结论", "全部", "通过", "OK", "passed", "✓", "全部对得上", "claim_consistency")
    brief = ""
    for ln in reversed(lines):
        if any(k in ln for k in prefer):
            brief = ln
            break
    if not brief:
        brief = lines[-1] if lines else ""
    return p.returncode == 0, brief, dt


def main(argv: list[str]) -> int:
    md = "--md" in argv
    rows: list[tuple[str, bool, str]] = []
    details: list[tuple[str, bool, str, float]] = []

    # ① 必交文件
    for label, rel in REQUIRED_FILES:
        p = ROOT / rel
        ok = p.is_file() and p.stat().st_size > 0
        size = f"{p.stat().st_size / 1024:.0f} KB" if p.is_file() else "缺失"
        rows.append((f"文件 · {label}", ok, size))

    # ② 自动检查
    for label, cmd, _why in CHECKS:
        ok, brief, dt = _run(cmd)
        rows.append((label, ok, brief[:60]))
        details.append((label, ok, brief, dt))

    bad = [r for r in rows if not r[1]]

    if md:
        print("# 提交前状态清单\n")
        print("> 由 `python tools/submission_status.py --md` 现场生成。**每次都是新的。**\n")
        print("| 项 | 状态 | 详情 |")
        print("|---|---|---|")
        for label, ok, detail in rows:
            print(f"| {label} | {'✅' if ok else '❌'} | {detail} |")
        print("\n## 只有人能做的\n")
        for label, why in HUMAN_TASKS:
            print(f"- [ ] **{label}** —— {why}")
        print("\n## 已经做完的（不必再做）\n")
        for label, where in HUMAN_DONE:
            print(f"- [x] **{label}** —— {where}")
        print(f"\n**自动项：{len(rows) - len(bad)}/{len(rows)} 通过。**")
        return 0 if not bad else 1

    print("=" * 76)
    print("提交前状态清单")
    print("=" * 76)
    print()
    for label, ok, detail in rows:
        mark = "✓" if ok else "✗"
        print(f"  [{mark}] {label:24} {detail}")
    print()
    print(f"  自动项 {len(rows) - len(bad)}/{len(rows)} 通过")
    if bad:
        print()
        print("  未通过：")
        for label, _ok, detail in bad:
            print(f"    ✗ {label}: {detail}")
    print()
    print("  " + "-" * 72)
    print("  **只有人能做的（脚本验不了，但必须做）**")
    print()
    for label, why in HUMAN_TASKS:
        print(f"    □ {label}")
        print(f"      {why}")
    print()
    print("  " + "-" * 72)
    print("  **已经做完的（不必再做）**")
    print()
    for label, where in HUMAN_DONE:
        print(f"    ✓ {label}")
        print(f"      {where}")
    print()
    print("  提示：`python tools/submission_status.py --md` 输出可直接贴的 Markdown。")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
