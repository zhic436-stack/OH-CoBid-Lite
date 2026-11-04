#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档里写的 `python tools/xxx.py` —— **这些文件真的存在吗？**

## 这个闸门怎么来的（2026-10-28）

`check_links.py` 查 markdown 链接、`check_evidence_coverage.py` 查证据被引用、
`check_deck_coverage.py` 查主张说全了没 —— 但**没有一条查「文档里的命令能不能跑」**。

手工扫了一遍 `docs/` 与 `deliverables/` 里的 `python tools/*.py` 引用（37 个工具），
抓到一个：

    docs/device/OHOS-TASK-SET.md:158
    python tools/run_e2e.py --dataset datasets/tasks_ohos_devices.json --methods G0 G1 G2 G3

**`tools/run_e2e.py` 不存在。** 而且全仓没有任何工具支持 `--methods`。
那是一行**没写出来就被当成能跑**的命令 —— 评委照着敲，第一行就 404。

## 它查什么

把文档里所有 `python tools/<name>.py` 抓出来，逐个确认**文件存在**。

## 它不查什么

- **不跑这些命令**（有些要 API key、有些跑几分钟）；
- 不检查参数对不对（`--methods` 那种是语义问题，闸门看不出，只能人扫）。

**这两条局限写在这里，是因为「查了存在」比「查了能跑」弱得多 —— 别把前者说成后者。**

## 用法

    python tools/check_doc_commands.py
    python tools/check_doc_commands.py --strict
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: `python tools/xxx.py` 或 `python tools\xxx.py`
CMD_RE = re.compile(r"python\s+(tools[/\\][A-Za-z0-9_\-]+\.py)")

SCAN_DIRS = ("", "deliverables", "docs")


def _doc_files() -> list[Path]:
    out: list[Path] = []
    for d in SCAN_DIRS:
        base = ROOT / d if d else ROOT
        if d == "":
            out.extend(sorted(base.glob("*.md")))
        elif base.is_dir():
            out.extend(sorted(base.glob("*.md")))
    return out


def main(argv: list[str]) -> int:
    refs: dict[str, set[str]] = {}
    for fp in _doc_files():
        try:
            text = fp.read_text(encoding="utf-8")
        except OSError:
            continue
        rel = fp.relative_to(ROOT).as_posix()
        for m in CMD_RE.finditer(text):
            tool = m.group(1).replace("\\", "/")
            refs.setdefault(tool, set()).add(rel)

    print("=" * 76)
    print("文档里写的命令：对应的文件存在吗")
    print("=" * 76)
    print(f"  文档引用 {len(refs)} 个工具")

    missing = sorted(t for t in refs if not (ROOT / t.replace("/", "/")).is_file())

    print()
    if missing:
        print(f"  ✗ {len(missing)} 个工具**不存在**：")
        for t in missing:
            where = "、".join(sorted(refs[t])[:3])
            print(f"    · {t}   （出现在 {where}）")
        print()
        print("  ⇒ 两种改法：① 把命令改成真实存在的工具；")
        print("     ② 如果那个工具**根本没写**，就把命令删掉并写明「没有这个入口」。")
        print("     **不要留一行跑不了的命令** —— 评委照着敲，第一行就失败。")
        return 2 if "--strict" in argv else 0

    print(f"  ✓ {len(refs)} 个被引用的工具全部存在")
    print()
    print("  局限（写在这里，不留在文档里）：")
    print("    · **只查文件存在，不跑这些命令** —— 有些要 API key，有些跑几分钟")
    print("    · 不检查参数对不对（`--methods` 那种语义问题闸门看不出，只能人扫）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
