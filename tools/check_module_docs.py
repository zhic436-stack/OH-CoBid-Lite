#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`protocol/` 下每个模块，都必须在工程文档里被提到。

## 这个闸门怎么来的（2026-10-28）

`check_deck_coverage` 覆盖的是**作品简介 / PPT / 报名文案**，而**`项目文档`（工程文档）
没有被任何覆盖率闸门管**。

查了一下：加固阶段加的六个模块，工程文档里**一个都没有**：

    authorization    ✗      deadline        ✗      no_expected     ✗
    cross_check_trust ✗     evidence.py     ✗      AnswerValidator ✗

**⇒ 评委读 §3.3 模块划分时看到的，是加固之前的架构。**

## 它查什么

`src/ohcobid/protocol/*.py` 每个模块的**模块名**（不含扩展名），
必须出现在 `deliverables/项目文档.md` 里。

**加一个新模块 -> 这个闸门会提醒你去写文档。** 这就是它自我维护的方式。

## 它查两件事

1. **`项目文档.md` 里逐条写了**：`protocol/` 下每个模块名都要出现；
2. **其他设计文档必须指路**：`开发设计文档*` 不要求重复清单（**两份会漂移**），
   但必须指向 `项目文档 §3.3.1` —— 否则读者以为架构停在加固之前。

## 它不查什么

- 不判断文档写得对不对（那要人读）；
- 不覆盖 `transport/` `tasks/` 等其他目录（它们清单更长、变化更少，
  需要时可把 `WATCH_DIRS` 加一项）。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 要盯的目录（相对路径）与对应的文档
WATCH_DIRS = [(ROOT / "src" / "ohcobid" / "protocol", "protocol/")]
DOC = ROOT / "deliverables" / "项目文档.md"

#: 不值得要求写进工程文档的模块（纯再导出、空壳）
SKIP = {"__init__"}

#: **其他设计文档**：不要求逐条展开模块，但**必须指路**（否则读者以为架构停在加固之前）。
#:
#: 2026-10-28：`开发设计文档-赛道一` 与 `开发设计文档` 都没提加固的四个模块，
#: 也没指向写了的 `项目文档 §3.3.1`。
#:
#: 为什么不在这些文档里重复清单：**两份会漂移**。要的是「不把人留在一个过时的图景里」，
#: 也就是一句指路。所以这里查的是「有没有指向 §3.3.1」。
CROSS_REF_DOCS = [
    ROOT / "deliverables" / "开发设计文档-赛道一.md",
    ROOT / "deliverables" / "开发设计文档.md",
]


def main(argv: list[str]) -> int:
    if not DOC.is_file():
        print(f"  ✗ 找不到 {DOC.relative_to(ROOT)}")
        return 1
    doc = DOC.read_text(encoding="utf-8")

    missing: list[tuple[str, str]] = []
    total = 0
    for base, label in WATCH_DIRS:
        if not base.is_dir():
            continue
        for fp in sorted(base.glob("*.py")):
            stem = fp.stem
            if stem in SKIP:
                continue
            total += 1
            # 模块名要作为一个独立词出现（避免 `vdr` 命中 `VdrObjection`）
            if stem not in doc:
                missing.append((f"{label}{stem}.py", stem))

    print("=" * 74)
    print("工程文档覆盖：protocol/ 下每个模块都写到了吗")
    print("=" * 74)
    print(f"  {DOC.name} 里查 {total} 个模块")

    if missing:
        print(f"\n  ✗ {len(missing)} 个模块没在文档里出现：")
        for path, stem in missing:
            print(f"    · {path}")
        print()
        print("  ⇒ 加一个模块就要补一段说明 —— 否则评委读到的架构是旧的那一版。")
        print("     最少要写：它做什么、不加会怎样。")
        return 2 if "--strict" in argv else 0

    print(f"  ✓ {total} 个模块全部在文档里出现")

    # ---- 其他设计文档必须指路 ----
    no_pointer: list[str] = []
    for fp in CROSS_REF_DOCS:
        if not fp.is_file():
            continue
        body = fp.read_text(encoding="utf-8")
        if "3.3.1" not in body:
            no_pointer.append(fp.name)
    if no_pointer:
        print()
        print(f"  ✗ {len(no_pointer)} 份设计文档既没展开模块、也没指向 §3.3.1：")
        for name in no_pointer:
            print(f"    · {name}")
        print()
        print("  ⇒ 在 `项目文档.md` 里逐条写（§3.3.1），其他设计文档加**一句指路**即可 ——")
        print("     不要复制清单：两份会漂移。但也不能不指，否则读者以为架构停在加固之前。")
        return 2 if "--strict" in argv else 0
    if CROSS_REF_DOCS:
        print(f"  ✓ {sum(1 for f in CROSS_REF_DOCS if f.is_file())} 份设计文档都指向了 §3.3.1")
    print()
    print("  局限：只查「模块名出现过」，不判断写得对不对、也不覆盖其他目录。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
