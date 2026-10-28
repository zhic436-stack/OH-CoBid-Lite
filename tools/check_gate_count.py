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
    re.compile(r"(\d+)\s*道提交前闸门"),
    re.compile(r"(\d+)\s*道闸门"),
    re.compile(r"presubmit\.py[^\n]{0,40}?→\s*\**\s*(\d+)\s*项"),
)


def _docs() -> list[Path]:
    out = [ROOT / "README.md"]
    for d in ("docs", "deliverables"):
        p = ROOT / d
        if p.is_dir():
            out.extend(sorted(p.glob("*.md")))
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
            for rx in PATTERNS:
                for m in rx.finditer(line):
                    n = int(m.group(1))
                    if n != actual:
                        wrong.append((rel, i, f"写 {n}，实际 {actual}：{line.strip()[:60]}"))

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
