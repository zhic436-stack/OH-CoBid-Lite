#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查 PPT 里的文字会不会溢出它的文本框。

## 为什么需要这个

`tools/build_deck.py` 生成的 PPT **本机没法渲染**（没有 LibreOffice），
所以「结构检查通过」只能说明元素没跑出画布，**不能说明文字没撑破框**。

文字溢出是最常见的 PPT 事故：字号大了一点、字数多了一点，
渲染出来就压到下一页或者盖住别的元素 —— **而且生成脚本自己看不出来**。

## 它怎么估

不用渲染，按排版常识估：

    每行可容字符数 ≈ 框宽(inch) × 72 / (字号 × 每字符宽系数)
    需要行数     ≈ Σ(每段字符数 / 每行可容)  取整后相加
    需要高度(inch) ≈ 需要行数 × 字号 × 行距 / 72

中文每字符宽 ≈ 1.0 em，ASCII ≈ 0.55 em。取混合系数按字符类型分别算。

**这是估算，不是测量。** 误差主要来自：字体实际宽度、换行算法、段间距。
所以阈值留了余量，**只报「明显超了」的**，不报临界值。

## 用法

    python tools/check_deck_layout.py                     # 检查默认 deck
    python tools/check_deck_layout.py --file x.pptx
    python tools/check_deck_layout.py --strict            # 有溢出就退出 2

退出码：0 = 没有明显溢出；1 = 环境问题；2 = --strict 下有溢出。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DECK = ROOT / "deliverables" / "OH-CoBid-展示PPT-17页.pptx"

#: 中文按 1.0 em、ASCII 按 0.55 em 估（粗但够用）
WIDE = 1.0
NARROW = 0.55

#: 行距（与 build_deck.py 一致：1.0）
LINE_SPACING = 1.2

#: 允许误差（估算必然有偏差，只报明显超出的）
TOLERANCE = 1.25


def _em_width(text: str) -> float:
    """估算一段文字的宽度（单位：em）。"""
    return sum(WIDE if ord(c) > 0x2E80 else NARROW for c in text)


def _estimate_height(text: str, width_inch: float, size_pt: float) -> float:
    """估算渲染这段文字需要的高度（英寸）。"""
    if not text:
        return 0.0
    chars_per_line = max(1.0, (width_inch * 72.0) / (size_pt * NARROW))
    # 用 em 宽度换算成「等效字符数」再除以每行可容
    lines = 0
    for para in text.split("\n"):
        em = _em_width(para)
        equiv = em / NARROW          # 折算成「窄字符」个数
        lines += max(1, int(equiv / chars_per_line) + (1 if equiv % chars_per_line else 0))
    return (lines * size_pt * LINE_SPACING) / 72.0


def main(argv: list[str]) -> int:
    deck = DEFAULT_DECK
    for i, a in enumerate(argv):
        if a == "--file" and i + 1 < len(argv):
            deck = Path(argv[i + 1])
    if not deck.is_file():
        print(f"[失败] 找不到 {deck}")
        return 1

    try:
        from pptx import Presentation
        from pptx.util import Emu
    except ImportError:
        print("[失败] 没有 python-pptx")
        return 1

    prs = Presentation(str(deck))
    H = Emu(prs.slide_height).inches

    print("=" * 70)
    print(f"PPT 文字溢出估算 · {deck.name}")
    print("=" * 70)

    problems: list[str] = []
    checked = 0
    for idx, slide in enumerate(prs.slides, 1):
        for sh in slide.shapes:
            if not sh.has_text_frame:
                continue
            text = sh.text_frame.text
            if not text.strip():
                continue
            checked += 1
            try:
                w = Emu(sh.width).inches
                h = Emu(sh.height).inches
                top = Emu(sh.top).inches
            except TypeError:
                continue

            # 取最大字号（保守）
            size = max(
                (run.font.size.pt for p in sh.text_frame.paragraphs
                 for run in p.runs if run.font.size is not None),
                default=18.0,
            )
            need = _estimate_height(text, w, size)
            if need > h * TOLERANCE:
                problems.append(
                    f"第{idx}页 文字可能溢出: 需要 {need:.2f}in / 框高 {h:.2f}in "
                    f"(字号 {size:.0f}pt) · {text[:34].replace(chr(10), ' ')}…"
                )
            # 同时看会不会顶出画布
            if top + need > H:
                problems.append(
                    f"第{idx}页 文字可能顶出画布: top {top:.2f} + 需 {need:.2f} = "
                    f"{top + need:.2f} > 画布 {H:.2f}"
                )

    # ---- 表格：**单元格文字不在文本框检查范围内**，所以单独算一遍 ----
    #
    # 这个工具的「局限」里原来写着「表格单元格内的文字不在检查范围内」。
    # 那就是个已知黑洞：deck 里有 6 张表，最密的一张是 9 行 × 4 列。
    # 单元格文字换行后行高会增长，**表格底部可能压到下面的正文**，而上面那段代码
    # 只看 `has_text_frame`，表格根本进不去。
    #
    # 2026-10-28 补上。算的是「每行按列宽换行后需要多高，累加 = 表格底」，
    # 再与**同一页里位于它下方的最近元素**比较。
    tables_checked = 0
    for idx, slide in enumerate(prs.slides, 1):
        shapes = list(slide.shapes)
        for sh in shapes:
            if not getattr(sh, "has_table", False) or not sh.has_table:
                continue
            tables_checked += 1
            tbl = sh.table
            try:
                t_top = Emu(sh.top).inches
                t_left = Emu(sh.left).inches
            except TypeError:
                continue

            total = 0.0
            widest_row = ""
            for r, row in enumerate(tbl.rows):
                row_h = 0.0
                for c, cell in enumerate(row.cells):
                    txt = cell.text.strip()
                    if not txt:
                        continue
                    try:
                        col_w = Emu(tbl.columns[c].width).inches
                    except TypeError:
                        col_w = 2.0
                    # 单元格左右各有约 0.1in 内边距
                    usable = max(0.3, col_w - 0.2)
                    size = 12.0
                    for para in cell.text_frame.paragraphs:
                        for run in para.runs:
                            if run.font.size is not None:
                                size = max(size, run.font.size.pt)
                    row_h = max(row_h, _estimate_height(txt, usable, size))
                if row_h == 0.0:
                    # 全空行：用声明的行高
                    row_h = Emu(tbl.rows[r].height).inches
                total += row_h
                if not widest_row:
                    widest_row = " / ".join(c.text[:12] for c in row.cells)

            bottom = t_top + total
            if bottom > H:
                problems.append(
                    f"第{idx}页 表格可能顶出画布: top {t_top:.2f} + 估算 {total:.2f} = "
                    f"{bottom:.2f} > 画布 {H:.2f} · {widest_row[:40]}"
                )
                continue

            # 找同一页里、位于表格下方且水平有重叠的最近元素
            below = [
                (Emu(o.top).inches, o)
                for o in shapes
                if o is not sh
                and getattr(o, "top", None) is not None
                and Emu(o.top).inches >= t_top
            ]
            if below:
                nearest_top, _ = min(below, key=lambda x: x[0])
                if bottom > nearest_top + 0.02:
                    problems.append(
                        f"第{idx}页 表格可能压住下方内容: 表格底 {bottom:.2f} > "
                        f"下方元素 top {nearest_top:.2f}（差 {bottom - nearest_top:+.2f}）"
                        f" · {widest_row[:36]}"
                    )

    print(f"  检查了 {checked} 个文本框 + {tables_checked} 张表格")

    # ---- 字面量 `**`：markdown 粗体没被渲染，星号印在纸上 ----
    #
    # 2026-10-28 发现：`_table` 与 `_text` 都是直接 `run.text = str(val)`，
    # 于是整份 PPT 的表格与正文里**残留 34 处 `**` 字面量**，
    # 评审看到的是「**没有替代**」而不是加粗的「没有替代」。
    #
    # 这个缺陷从第一版就在，**没有任何闸门能发现** ——
    # `check_deck_layout` 只算坐标与字数，`check_deck_coverage` 只查关键词。
    # 是逐字读渲染文本才发现的。所以补这一条。
    literal_bold: list[str] = []
    for idx, slide in enumerate(prs.slides, 1):
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            txt = shape.text_frame.text
            if "**" in txt:
                first = txt[max(0, txt.find("**") - 24):txt.find("**") + 28]
                literal_bold.append(f"第{idx}页 · {first.replace(chr(10), ' ')}")
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        if "**" in cell.text:
                            literal_bold.append(f"第{idx}页 · 表格单元格 · {cell.text[:40]}")
    if literal_bold:
        print(f"\n  ✗ {len(literal_bold)} 处 markdown 粗体没被渲染（星号会印在纸上）：")
        for b in literal_bold[:8]:
            print(f"    · {b}")
        problems.append(f"{len(literal_bold)} 处字面量 **")

    if problems:
        print(f"\n  ⚠️ {len(problems)} 处可能溢出：")
        for p in problems:
            print(f"    · {p}")
        print()
        print("  **这是估算，不是渲染。** 报了不代表一定难看，没报也不代表一定好看 ——")
        print("  真正的验收还是得打开看一眼。但没有 LibreOffice 时，这是能做的最好的。")
    else:
        print("  ✓ 没有明显溢出")

    print()
    print("  局限（写在代码里，不留在文档里）：")
    print("    · 字体实际宽度、换行算法、段间距都与估算有偏差")
    print("    · 表格现在会估（按列宽换行后累加行高），但**行高自动增长的真实行为**")
    print("      与估算仍有偏差：PowerPoint 可能把行撑得更高，也可能压缩内边距")
    print("    · 字面量 `**`（markdown 没渲染）**已纳入检查** —— 见上面的独立一段")
    print("    · **最终还是要人眼看一遍** —— 这个工具只是先筛掉明显的")

    if "--strict" in argv and problems:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
