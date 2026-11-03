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
    ("视频脚本", "deliverables/视频脚本.md"),
    ("复现说明", "README.md"),
    ("框架层文档", "docs/architecture/NATIVE-LAYER.md"),
    ("形式化验证", "docs/architecture/FORMAL-VERIFICATION.md"),
    ("对抗测试", "docs/ADVERSARIAL-VALIDATION.md"),
    ("安全/可用定价", "docs/SAFETY-UTILITY.md"),
    ("威胁模型", "docs/THREAT-MODEL.md"),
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

#: **只有人能做的**（脚本验不了，但必须提醒）
HUMAN_TASKS = [
    ("把官方模板套上", "模板在腾讯文档；`docs/review/PPT-TEMPLATE-CONTENT.md` 有可抄的内容"),
    ("给 PPT 配图", "图在 `docs/assets/` 与 `docs/evidence/`；放哪张是设计决定"),
    ("录演示视频", "5 张点击截图与分镜脚本都有（`deliverables/视频脚本.md`）"),
    ("练一遍 PITCH-5MIN", "`docs/process/prep/PITCH-5MIN.md`，285 秒，含 5 个预设问题"),
    ("在报名系统里逐项确认格式", "字数限制、文件格式、命名要求 —— 以它为准"),
    ("决定交哪套材料", "`deliverables/*.md` 是当前版；`converged-submission-rc2/` 是旧包"),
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
    print("  提示：`python tools/submission_status.py --md` 输出可直接贴的 Markdown。")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
