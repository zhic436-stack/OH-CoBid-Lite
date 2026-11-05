#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档里写的「N 项闸门」必须等于 `presubmit` 实际会跑的项数。

## 这个闸门怎么来的（2026-10-28）

查「37 项」这个数时，发现**四个文档写了四个不同的数**：

    presubmit.CHECKS            36（不含全量测试）
    README.md:81                27
    README.md:146               29
    PROPOSITION-COMPLIANCE      37
    SUBMISSION-FORM.md          36

**而实际会跑 37 项**（`CHECKS` 36 道 + 1 次全量测试，见 `main()` 里
`if not fast:` 那一段）。

**⇒ 每加一道闸门，散在各处的数字就更容易对不上；而没有任何东西检查它。**

## 它怎么算

直接 import `presubmit`，用 `len(CHECKS) + 1`（那 1 是 `TESTS`）。
**不从文档里猜、不从运行输出里截** —— 从定义处算。

## 它查什么

文档里这些写法里的数字：

    N 道提交前闸门
    N 项全过
    N 项，共 …s
    N 道闸门

## 用法

    python tools/check_gate_count.py
    python tools/check_gate_count.py --strict
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import presubmit  # noqa: E402

#: 文档里的写法（第 1 组是数字）。
#:
#: **`N 项全过` 不能单独作为模式。** 第一版写了它，结果把
#: 「消毒器 254 项全过」「宿主测试 271 项全过」「单测 828 项全过」全报成闸门数错 ——
#: 同一个短语在描述不同指标。**必须带范围限定词（「道闸门」/「presubmit」）。**
#:
#: 这已经是第三次踩同一个坑（前两次是「N 个 API」与「覆盖率」）：
#: **不带口径的模式会把「不同问题」当成「同一问题的两个答案」。**
PATTERNS = (
    # 「48 道闸门」「48 项闸门」「48 项提交前检查」「48 项自动化闸门」都是同一件事。
    #
    # 2026-11-04 补：原来只认「N **道**闸门」，而仓库里的实际写法几乎都是
    # 「N **项**闸门」—— 于是 13 处写着旧数（48，实际 49）时，这条闸门报
    # 「所有文档都等于 49」。**检查器自己给了一个假通过。**
    # 加/删闸门之后必须能红，否则这条检查等于没有。
    # 末尾的 lookahead 排除「53 项检查加 1 次全量测试 / + 1 次」这种**子计数**：
    # 那里的 48 是「闸门数」，不是「总项数」，报它会变成误报。
    # 「闸门」单独出现就算；「检查」必须带「提交前」，
    # 否则会把「16 项检查全过」（那是 C 宿主测试）算成闸门数。
    (re.compile(r"(\d+)\s*(?:道|项)\s*(?:自动化)?\s*闸门"
               r"(?!\s*(?:\+|加)\s*1\s*次)"), "total"),
    (re.compile(r"(\d+)\s*项\s*(?:自动化\s*)?提交前\s*检查"
               r"(?!\s*(?:\+|加)\s*1\s*次)"), "total"),
    (re.compile(r"gates-(\d+)"), "total"),
    # 附带一句命令、紧跟着说「（N 项…）」的，也是同一件事。
    #
    # 2026-11-04 收紧：原来是 `presubmit.py[^\n]{0,60}?(\d+)\s*项`，
    # 于是「…`python tools/presubmit.py`、**889 项测试**」里的 889 被当成闸门数 ——
    # **我自己写的正文触发了自己的误报**。现在要求数字紧跟在括号后：
    # 只认「`presubmit.py`（49 项…）」这一种写法。
    # 2026-11-05 再放宽：原来要求数字紧跟在「（」后面，
    # 而 docs/review/PROPOSITION-COMPLIANCE.md 写的是
    # ``presubmit.py` → **49 项全过**`` —— 中间是「→ **」，一条都没被查到。
    # 现在允许 `（` / `→` / `**` 这几种过渡。
    (re.compile(r"presubmit\.py[^\n]{0,24}?(?:[（(]|→|\*\*)\s*\**\s*(\d+)\s*项"), "total"),
    # 2026-11-05 又补两种写法。它们是表格里的形态：
    #
    #   | **48** | **自动化闸门数量**，其中 **45 项 CHECKS** … |
    #
    # 前两种正则都要求「数字 + 道/项 + 闸门」连在一起，而这里是
    # 「**48** | **自动化闸门」，中间隔着 `|` 和 `**` —— **一条都没被查到**。
    # 于是那份交付文档里写着 48（实际 54）、45 项 CHECKS（实际 53），闸门一直报绿。
    (re.compile(r"\*\*(\d+)\*\*\s*\|\s*\*\*[^|]{0,8}闸门"), "total"),
    # CHECKS 是**子计数**（不含全量测试），所以它比的是 `gates` 而不是 `actual`。
    (re.compile(r"(\d+)\s*项\s*CHECKS"), "gates"),
)


def _docs() -> list[Path]:
    """所有对外文档（`docs/` 递归、排除 `docs/process/`；`deliverables/` 顶层）。"""
    out = [ROOT / "README.md"]
    for d in ("docs", "deliverables"):
        p = ROOT / d
        if not p.is_dir():
            continue
        for fp in sorted(p.rglob("*.md")):
            rel = fp.relative_to(ROOT).as_posix()
            # 过程记录与开发日志不算「对外文档」—— 那里可以留历史数
            if rel.startswith(("docs/process/", "engine/")):
                continue
            out.append(fp)
    return [p for p in out if p.is_file()]


def main(argv: list[str]) -> int:
    actual = len(presubmit.CHECKS) + 1      # +1 = TESTS（全量测试）
    gates = len(presubmit.CHECKS)

    print("=" * 74)
    print("文档里的闸门数 vs presubmit 实际项数")
    print("=" * 74)
    print(f"  presubmit.CHECKS = {gates} 道闸门，另有 1 次全量测试 -> 结论行报 {actual} 项")

    wrong: list[tuple[str, int, str]] = []
    for fp in _docs():
        try:
            text = fp.read_text(encoding="utf-8")
        except OSError:
            continue
        rel = fp.relative_to(ROOT).as_posix()
        for i, line in enumerate(text.splitlines(), 1):
            for rx, which in PATTERNS:
                for m in rx.finditer(line):
                    n = int(m.group(1))
                    want = gates if which == "gates" else actual
                    if n != want:
                        wrong.append((rel, i, f"写 {n}，实际 {want}：{line.strip()[:60]}"))

    print()
    if wrong:
        print(f"  ✗ {len(wrong)} 处写的数不对：")
        for rel, ln, msg in wrong:
            print(f"    {rel}:{ln}  {msg}")
        print()
        print("  ⇒ 统一改成：**%d 项（%d 道闸门 + 1 次全量测试）**。" % (actual, gates))
        print("     加/删闸门时这里会红 —— 这是它存在的理由。")
        return 2 if "--strict" in argv else 0

    print(f"  ✓ 所有文档里的闸门数都等于实际值 {actual}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
