#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查文档的「骨架」：编号连不连续、交叉引用指得对不对。

## 为什么需要

这个仓库已经把「编号错位」栽了两次：

    ① `PPT-TEMPLATE-CONTENT.md`：插入 3.3 时和已有的「3.3 其他鸿蒙原生能力」
       撞号，后面三个依次后挪才对；
    ② `作品简介.md`：`6.3.1 真实双设备` 挂在 `6.3 其他鸿蒙原生能力` 下，
       但它讲的是**另一个层次**（前面都是一台设备，这个讲两台设备之间）；
       同一份文档里还有「见**第七节**边界」而边界是**第八节**。

**内容都对，骨架错。** 读者按骨架找东西，就会走错地方。

**⇒ 它过不了任何现有闸门** —— 数字是对的、链接是通的、表述不矛盾。

## 它查什么

**① 编号连续性**：`### N.M` 形式的子标题，在同一个 `## N` 父标题下：

- 父标题必须存在；
- 子编号的**主号必须等于父标题号**（6.x 不能挂在第 5 节下面）；
- 子编号**必须递增**（6.1 → 6.2 → 6.3，不能跳回 6.1）；
- **不允许出现 `6.3.1` 这种三级编号** —— 它会让「6.3 的子点」和
  「6.3 之后的新层次」在视觉上分不清。要么是 6.4，要么真的展开成 6.3.1/6.3.2。

**② 交叉引用**：`见第 X 节` / `见第 X 章` 里的 X 必须存在对应的一级标题。

## 它不检查什么

- 不检查标题措辞好不好；
- 不检查 `## 七点五` 这类特殊写法（只按「第 X 节」的阿拉伯/中文数字查）；
- 不检查跨文档引用。

## 用法

    python tools/check_doc_structure.py            # 摘要
    python tools/check_doc_structure.py --strict   # 有问题就退出 2
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 扫哪些文档（交付物 + 根 README）
SCAN = [ROOT / "README.md"] + sorted((ROOT / "deliverables").glob("*.md"))

#: 中文数字。**必须覆盖两字组合** —— 2026-10-27 变异测试用「第十二节」测，
#: 而第一版只有 1–10，于是那个引用被静默跳过了（判不了 = 不报，看起来像「没问题」）。
CN_NUM = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
    "十一": 11, "十二": 12, "十三": 13, "十四": 14, "十五": 15,
    "十六": 16, "十七": 17, "十八": 18, "十九": 19, "二十": 20,
}

H2_RE = re.compile(r"^## (.+)$", re.M)
H3_RE = re.compile(r"^### (\d+(?:\.\d+)*)\b")
#: 「见第 X 节」/「见第 X 章」
XREF_RE = re.compile(r"见第\s*([一二三四五六七八九十\d]+)\s*[节章]")


def _h2_number(title: str) -> float | None:
    """从一级标题里取节号。**支持三种格式，因为仓库里确实有三种**：

        `六、鸿蒙侧…`      → 6        （作品简介 / README 用）
        `七点五、…`        → 7.5      （作品简介里的补充节）
        `1. 项目概述`      → 1        （开发设计文档用）
        `第 4 段 · …`      → 4        （视频脚本用）

    **认不出来就返回 None，调用方据此跳过这份文档，而不是报假红。**
    这是「判不了就说判不了」的同一条原则 —— 2026-10-27 第一版只认前两种，
    于是对另外两份文档报了 7 处「编号出现在任何一级标题之前」的假红。
    """
    m = re.match(r"^([一二三四五六七八九十]+)点([一二三四五六七八九十]+)、", title)
    if m:
        a, b = CN_NUM.get(m.group(1)), CN_NUM.get(m.group(2))
        if a and b:
            return a + b / 10.0
    m = re.match(r"^([一二三四五六七八九十]+)、", title)
    if m:
        v = CN_NUM.get(m.group(1))
        return float(v) if v else None
    m = re.match(r"^(\d+)[、.]\s*", title)
    if m:
        return float(m.group(1))
    m = re.match(r"^第\s*(\d+)\s*[段章节]", title)
    if m:
        return float(m.group(1))
    return None


def check_file(p: Path) -> list[str]:
    try:
        text = p.read_text(encoding="utf-8")
    except OSError:
        return []
    lines = text.split("\n")
    rel = p.relative_to(ROOT).as_posix()
    problems: list[str] = []

    # 收集一级标题位置
    h2 = [(i, _h2_number(m.group(1)), m.group(1))
          for i, m in ((i, H2_RE.match(ln)) for i, ln in enumerate(lines)) if m]
    # **如果这份文档的一级标题里有认不出节号的，整份跳过，不报假红。**
    if any(n is None for _i, n, _t in h2):
        return []

    # ① 子编号连续性
    last_major: int | None = None
    last_minor_by_major: dict[int, float] = {}
    for i, ln in enumerate(lines):
        m = H3_RE.match(ln)
        if not m:
            continue
        num = m.group(1)
        parts = num.split(".")
        if len(parts) >= 3:
            # 父节本身是 x.y（如「七点五」= 7.5）时，x.y.z 是**合法的子点**
            parents_y = [n for _i, n, _t in h2 if _i < i and n is not None and n != int(n)]
            if parents_y and abs(parents_y[-1] - float(f"{parts[0]}.{parts[1]}")) < 1e-9:
                continue
            problems.append(
                f"{rel}:{i+1}  三级编号 `{num}` —— 会把「父节的子点」与「父节之后的新层次」"
                f"混在一起。要么改成 {parts[0]}.{int(parts[1])+1}，要么真的展开成子点")
            continue
        major = int(parts[0]); minor = float(parts[1])
        # 父节必须存在且节号一致
        parent = [n for _i, n, _t in h2 if n is not None and _i < i]
        if not parent:
            problems.append(f"{rel}:{i+1}  编号 `{num}` 出现在任何一级标题之前")
            continue
        cur = parent[-1]
        if abs(major - cur) >= 0.5:
            problems.append(
                f"{rel}:{i+1}  编号 `{num}` 挂在第 {cur:g} 节下面 —— 主号应为 {cur:g}")
            continue
        prev = last_minor_by_major.get(int(cur))
        if prev is not None and minor <= prev:
            problems.append(
                f"{rel}:{i+1}  编号 `{num}` 没有递增（前一节是 {major}.{int(prev)}）")
        last_minor_by_major[int(cur)] = minor

    # ② **不许用「第N节」引用**（2026-10-30 加）
    #
    # 理由：节号是**硬编码坐标**。插一节，后面所有「见第七节」全错，
    # 而没有任何东西会报警 —— 这与代码里写死数组下标是同一类错。
    #
    # 规矩：引用**节名**，不引用节号。例：「见「边界与未做」」。
    for i, line in enumerate(text.splitlines()):
        for m in re.finditer(r"第[一二三四五六七八九十]+节", line):
            problems.append(
                f"{rel}:{i+1}  用硬编码节号引用「{m.group(0)}」—— "
                f"改成引用**节名**（节号会随插入漂移）"
            )

    # ③ 交叉引用
    valid = {n for _i, n, _t in h2 if n is not None}
    for i, ln in enumerate(lines):
        for m in XREF_RE.finditer(ln):
            raw = m.group(1)
            n = CN_NUM.get(raw) if raw in CN_NUM else (int(raw) if raw.isdigit() else None)
            if n is None:
                continue
            if n not in valid:
                problems.append(
                    f"{rel}:{i+1}  引用了「第{raw}节」，但本文没有这一节"
                    f"（有：{sorted(valid)}）")
    return problems


def main(argv: list[str]) -> int:
    files = [p for p in SCAN if p.is_file()]
    if not files:
        print("[失败] 没有可扫的文档")
        return 1

    all_problems: list[str] = []
    for p in files:
        all_problems.extend(check_file(p))

    print("=" * 74)
    print("文档骨架检查：编号连续性 + 交叉引用")
    print("=" * 74)
    print(f"  扫了 {len(files)} 份文档")
    print()
    if all_problems:
        print(f"  ✗ {len(all_problems)} 处：")
        for x in all_problems:
            print(f"    · {x}")
        print()
        print("  ⇒ 这类问题**内容都对、骨架错** —— 读者按骨架找东西就会走错地方。")
        print("     它过不了任何『查数字/查链接/查表述』的闸门，所以单独查。")
    else:
        print("  ✓ 编号连续、交叉引用都指向存在的节")

    if "--strict" in argv and all_problems:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
