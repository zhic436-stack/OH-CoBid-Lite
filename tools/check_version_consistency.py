#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查「版本号」在同一批材料里是否一致。

## 为什么需要

2026-10-27 发现**同一份 README 里有两个 OpenHarmony 版本号**：

    README.md:23   7.0.0.107
    README.md:138  7.0.0.105
    作品简介.md:286 7.0.0.107
    项目文档.md:5   7.0.0.105

**评委读作品简介看到 107、读项目文档看到 105 —— 一定会问「到底是哪个」。**

查清后是两个不同字段（`const.hos.fullname` vs `const.product.software.version`），
两个数字都对。**但解释只在 `ADAPTATION-EVIDENCE.md` 一份文档里**，
别处的读者看不到 —— 所以要么统一写法，要么每处都说明。

## 它查什么

找出所有形如 `OpenHarmony[ -]X.Y.Z` 的提及，按版本号分组：

- **主版本**（出现最多的那个）→ 必须占绝大多数；
- **其它版本** → 每一处都必须在**同一行**里带上说明词
  （「字段」/「产品软件版本」/「不是矛盾」/「另有」等），否则报错。

**这样既允许「两个数字都对」的诚实写法，又不允许它们悄悄并存。**

## 用法

    python tools/check_version_consistency.py            # 摘要
    python tools/check_version_consistency.py --strict   # 有不一致就退出 2
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 扫哪些文件
SCAN = ["README.md"]
for _d in ("deliverables", "docs"):
    SCAN_DIRS = ROOT / _d

#: 同一行出现这些词，说明「这个不同的版本号有解释」，允许
EXPLAIN_MARKERS = ("字段", "产品软件版本", "不是矛盾", "另有", "两个不同", "两个字段")

# ⚠️ 必须抓**四段**版本号。第一版写成 `\d+\.\d+\.\d+`，
# 于是 `7.0.0.105` 被截成 `7.0.0` —— 主版本统计整个错位。
VER_RE = re.compile(r"OpenHarmony[- ]?(\d+\.\d+\.\d+(?:\.\d+)?)")

#: 只比「我们自己的运行时版本」的一致性。
#: `6.0.0.1` 是**命题要求的目标版本**，我们没在上面跑过 ——
#: 材料里提到它是**边界声明**，不是运行时版本，不该参与一致性比较。
#: 2026-10-27 第一版把两者混在一起，报了 12 处假的不一致。
RUNTIME_PREFIX = "7."


def _files() -> list[Path]:
    out = [ROOT / "README.md"]
    for d in (ROOT / "deliverables", ROOT / "docs"):
        if d.is_dir():
            out.extend(sorted(d.glob("*.md")))
    return [p for p in out if p.is_file()]


def main(argv: list[str]) -> int:
    files = _files()
    hits: list[tuple[Path, int, str, str]] = []   # (file, line, version, line_text)
    for p in files:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in VER_RE.finditer(line):
                ver = m.group(1)
                # 只统计运行时版本；目标版本（6.x）是边界声明，不参与
                if not ver.startswith(RUNTIME_PREFIX):
                    continue
                hits.append((p, lineno, ver, line))

    if not hits:
        print("  （没找到任何 OpenHarmony 版本号提及）")
        return 0

    counts = Counter(v for _f, _l, v, _t in hits)
    primary, primary_n = counts.most_common(1)[0]

    print("=" * 74)
    print("版本号一致性检查")
    print("=" * 74)
    print(f"  扫描 {len(files)} 份文件，{len(hits)} 处提及")
    for v, n in counts.most_common():
        mark = " ← 主版本" if v == primary else ""
        print(f"    {v}  {n:3} 处{mark}")
    print()

    offenders: list[str] = []
    explained: list[str] = []
    for p, lineno, ver, text in hits:
        if ver == primary:
            continue
        who = f"{p.relative_to(ROOT).as_posix()}:{lineno}"
        if any(k in text for k in EXPLAIN_MARKERS):
            explained.append(f"{who}  {ver}（同行有说明）")
        else:
            offenders.append(
                f"{who}  用的是 {ver}，主版本是 {primary}\n"
                f"        {text.strip()[:88]}\n"
                f"        要么改成 {primary}，要么在**同一行**说明这是哪个字段"
            )

    if offenders:
        print(f"  ✗ {len(offenders)} 处不一致且未说明：")
        for o in offenders:
            print(f"    · {o}")
        print()
        print("  ⇒ 「两个数字都对」是可以的，但**必须每处都说明**。")
        print("     评委不会去翻第三份文档找解释。")
    else:
        print("  ✓ 版本号一致（或不同的那几处都有同行说明）")

    if explained and "--verbose" in argv:
        print(f"\n  ---- 有说明的不同版本（{len(explained)} 处，允许）----")
        for e in explained:
            print(f"    · {e}")

    print()
    print(f"  主版本 {primary}（{primary_n} 处）。改版本就把所有提及一起改 ——")
    print(f"  只改一半，就是两份材料说两个数。")

    if "--strict" in argv and offenders:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
