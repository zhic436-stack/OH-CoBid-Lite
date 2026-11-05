#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查文档里**自己声明的计量值**是否与实测一致。

## 为什么需要

2026-10-27 写 `deliverables/报名文案-多长度.md` 时，标题写的是
「50 字版（**实际 53 字符**）」这种 —— **数字全是猜的**，
而正文第一行还写着「每个长度给实际字符数」。

**⇒ 声明与事实不符。** 而这个仓库已经在这同一类事上栽过多次：
- 同一份 README 两个版本号
- 讲稿指向一张不存在的截图
- 报名文案的字符数

**它们的共同点：文档在陈述一个可以被机器复核的量，却没有机器去复核。**

## 它检查什么

找形如 `实际 N 字符` / `实际 N 字` 的声明，然后**真的去数**它所在小节正文的字符数
（去空白、去 markdown 标记）。对不上就报。

## 它不检查什么

- 不检查「50 字档」这种**档位名** —— 那只是大致量级，允许和实际不符
- 不检查表格里、代码块里的数字
- 不检查自然语言里的「大约」「约」这类模糊表述

## 用法

    python tools/check_declared_counts.py            # 摘要
    python tools/check_declared_counts.py --strict   # 有对不上的就退出 2
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 扫哪些文件（只扫「会这么写」的）
SCAN = [
    ROOT / "deliverables" / "报名文案-多长度.md",
    # 2026-10-28：提交界面的「提交说明」也有一句「推荐这段（N 字）」——
    # 上一版写着 238 字，实际是 436 字。手写的数字。
    ROOT / "docs" / "process" / "prep" / "SUBMISSION-FORM.md",
]

#: 声明：实际 N 字符 / 实际 N 字
# 两种写法都认：
#   「## 500 字档（实际 603 字符）」  —— 报名文案的标题写法
#   「推荐这段（**493 字**）」       —— 提交界面那种，字数在正文里
DECL_RE = re.compile(r"实际\s*(\d+)\s*字符")

#: 小节标题（## 开头）
SEC_RE = re.compile(r"^## ", re.M)


def _count(section_body: str) -> int:
    """数这一节的正文（去引用符、去 markdown 标记、去空白）。"""
    text = re.sub(r"^>\s?", "", section_body, flags=re.M)
    text = re.sub(r"[#*`\[\]()]", "", text)
    text = text.split("\n---")[0]
    return len(re.sub(r"\s", "", text))


def main(argv: list[str]) -> int:
    files = [p for p in SCAN if p.is_file()]
    if not files:
        print("  （没有要检查的文件）")
        return 0

    offenders: list[str] = []
    checked = 0

    for p in files:
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        # 按 ## 切小节
        parts = SEC_RE.split(text)
        heads = SEC_RE.findall(text)
        # split 会把第一段（title 之前的）放在 parts[0]
        starts = [m.start() for m in SEC_RE.finditer(text)]
        starts.append(len(text))
        for i in range(len(starts) - 1):
            body = text[starts[i]:starts[i + 1]]
            title = body.split("\n")[0]
            m = DECL_RE.search(title)
            if not m:
                continue
            declared = int(m.group(1))
            # 正文 = 标题之后的部分
            content = "\n".join(body.split("\n")[1:])
            actual = _count(content)
            checked += 1
            if declared != actual:
                offenders.append(
                    f"{p.relative_to(ROOT).as_posix()}\n"
                    f"        「{title.strip()}」\n"
                    f"        声明 {declared} 字符 / 实测 {actual} 字符"
                )

    # ---- 第二种：**正文里**的声明（提交界面的「推荐这段（N 字）」）----
    #
    # 这类的结构是 `推荐这段（**N 字**）：` 后面跟一个 ``` 代码块，
    # 所以标题级的 `DECL_RE` 抓不到。2026-10-28 加。
    # 括号里可能还有别的说明（「，限 500」），所以 `**` 之后不要求立刻是 `）`。
    FENCE_DECL = re.compile(r"推荐这段（\*\*(\d+)\s*字\*\*[^）]*）")
    for p in files:
        text = p.read_text(encoding="utf-8")
        for m in FENCE_DECL.finditer(text):
            declared = int(m.group(1))
            rest = text[m.end():]
            b = rest.find("```")
            if b < 0:
                continue
            e = rest.find("```", b + 3)
            if e < 0:
                continue
            actual = _count(rest[b + 3:e])
            checked += 1
            if declared != actual:
                offenders.append(
                    f"{p.relative_to(ROOT).as_posix()}\n"
                    f"        「推荐这段」\n"
                    f"        声明 {declared} 字 / 实测 {actual} 字"
                )

    print("=" * 70)
    print("声明的计量值 vs 实测")
    print("=" * 70)
    print(f"  检查了 {checked} 处「实际 N 字符」声明")
    print()

    if offenders:
        print(f"  ✗ {len(offenders)} 处对不上：")
        for o in offenders:
            print(f"    · {o}")
        print()
        print("  ⇒ 要么改声明，要么改正文。**猜一个数字写上去比不写更糟** ——")
        print("     它看起来像精确，其实没人验过。")
        print("     （正文里还有一句「档位名只是大致量级，实际字符数看括号」——")
        print("      那是在为不准的档位名开脱，不是为不准的实测值开脱。）")
    else:
        print("  ✓ 全部对得上")

    if "--strict" in argv and offenders:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
