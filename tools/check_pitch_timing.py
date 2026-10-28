#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""五分钟讲述稿：**每段真的说得完吗**。

## 为什么需要

`docs/PITCH-5MIN.md` 是答辩稿，每段都标了秒数（开场 40s / 原生层 90s / …，合计 285s）。
但**标了秒数不等于说得完** —— 而练的时候才发现超时，是最贵的一种发现。

## 关键：只数**要念的**部分

这份稿子的结构是：

    **讲**：            <- 这里后面的 `>` 引用块是要念的
    > …
    **屏幕上放**：…    <- 不念
    **如果被问「…」**： <- 备用回答，**不算在秒数里**

2026-10-28 第一次用「全文去表格去代码」粗算，得到 649 秒 vs 声明的 285 秒 ——
**差了 2.3 倍**。原因就是把它当成了全都要念。**粗算会得出吓人的假结论。**

所以这个工具只数 `**讲**：` 后面、且**不属于**「如果被问 / 屏幕上放 / 备用」的那些块。

## 速率假设（可调）

- 中文 **4.5 字/秒**（正式讲述，不是聊天）
- 英文/数字 **2 字/秒**（念数字与英文名比中文慢）

判断容忍：**±25% 或 ±8 秒**，取大者。

## 它不查什么

- 不查内容对不对（那要人读）；
- 不查你实际语速 —— 只是估算，**最终还是要念一遍掐表**。

## 用法

    python tools/check_pitch_timing.py
    python tools/check_pitch_timing.py --strict
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "PITCH-5MIN.md"

CN_PER_SEC = 4.5
EN_PER_SEC = 2.0

SECTION_RE = re.compile(r"^##\s+(.+?)（(\d+)\s*秒")
#: 这些标记后面的引用块**不念**
NOT_SPOKEN = ("如果被问", "屏幕上放", "备用", "附录")


def _spoken_text(lines: list[str]) -> str:
    """从一段里抽出「要念的」文本。"""
    keep: list[str] = []
    speaking = False
    for ln in lines:
        s = ln.strip()
        if s.startswith("```"):
            speaking = False
            continue
        # 遇到标记行：决定接下来念不念
        if s.startswith("**") and s.endswith("**："):
            speaking = "讲" == s.strip("*：") or s.strip("*：").endswith("讲")
            continue
        if s.startswith("**") and "**：" in s:
            marker = s.split("**：")[0] + "**"
            speaking = not any(k in marker for k in NOT_SPOKEN) and "讲" in marker
            continue
        if s.startswith(">"):
            if speaking:
                keep.append(s.lstrip("> ").strip())
            continue
        if s:
            # 非引用、非标记的普通行：结束当前「讲」块
            speaking = False
    text = "".join(keep)
    # 去掉括注（场记提示）
    text = re.sub(r"（[^）]*）", "", text)
    text = re.sub(r"\([^)]*\)", "", text)
    return text


def main(argv: list[str]) -> int:
    if not DOC.is_file():
        print(f"  ✗ 找不到 {DOC.relative_to(ROOT)}")
        return 1
    lines = DOC.read_text(encoding="utf-8").split("\n")

    marks: list[tuple[int, str, int]] = []
    for i, ln in enumerate(lines):
        m = SECTION_RE.match(ln.strip())
        if m:
            marks.append((i, m.group(1), int(m.group(2))))
    appendix = next(
        (i for i, ln in enumerate(lines) if ln.strip().startswith("## 附录")), len(lines)
    )
    stops = [i for i, _, _ in marks] + [appendix]

    print("=" * 72)
    print("五分钟讲述稿 · 每段说得完吗")
    print("=" * 72)
    print(f"  {'段落':20} {'声明':>5} {'字数':>5} {'估算':>6}  判断")
    print("  " + "-" * 54)

    total_decl = 0
    total_est = 0.0
    over: list[str] = []

    for k, (start, name, decl) in enumerate(marks):
        end = stops[k + 1] if k + 1 < len(stops) else appendix
        text = _spoken_text(lines[start + 1:end])
        cn = len(re.findall(r"[\u4e00-\u9fff]", text))
        en = len(re.findall(r"[A-Za-z0-9]", text))
        est = cn / CN_PER_SEC + en / EN_PER_SEC
        total_decl += decl
        total_est += est
        tol = max(8.0, decl * 0.25)
        if est > decl + tol:
            judge = f"**偏长 {(est - decl):+.0f}s**"
            over.append(f"{name}（声明 {decl}s，估算 {est:.0f}s）")
        elif est < decl - tol:
            judge = f"偏短 {(est - decl):+.0f}s"
        else:
            judge = "✓"
        print(f"  {name:20} {decl:>4}s {cn:>5} {est:>5.0f}s  {judge}")

    print("  " + "-" * 54)
    diff = total_est - total_decl
    print(f"  {'合计':20} {total_decl:>4}s {'':>5} {total_est:>5.0f}s  {diff:+.0f}s")
    print()

    if over:
        print(f"  ⚠️ {len(over)} 段可能超时（按 {CN_PER_SEC} 字/秒）：")
        for o in over:
            print(f"    · {o}")
        print()
        print("  ⇒ 要么删字，要么把该段的秒数改大、从别处挪时间。")
        print("     **最终还是要念一遍掐表** —— 这里只是先筛。")
        return 2 if "--strict" in argv else 0

    print("  ✓ 每段都在声明秒数的 ±25% 内")
    print()
    print("  局限：语速假设（中文 4.5 字/秒、英数 2 字/秒）；不检查内容。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
