#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**README 的格式预算自检** —— 防止「强调过载」。

## 为什么需要这一条

这份 README 不是套话型 AI 味（没有「值得注意的是」「至关重要」那类词），
它的病是**另一种 AI 腔：格言体 + 强调过载**：

- 平均每 2 行一处加粗 → 重点等于没有重点；
- 每个转折都想抖一句金句，每段结尾都要升华一次；
- 破折号当逗号用，直角引号包装普通词，圈数字把正文写成 PPT 提纲。

**这些是「表达方式」的问题，不是「观点」的问题。**
所以脚本只量格式，**不碰事实、数字、立场**。

## 预算从哪来

不是拍脑袋：按「一节最多 4 处加粗」推导，13 节 → ≤35；
分割线每个大块一条 → ≤6；blockquote 只留「必须连读三句的口径警告」→ ≤12 行。

用法：

    python tools/readme_style_check.py            # 打印预算对比
    python tools/readme_style_check.py --strict   # 超预算退出码 2
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"

#: 元素 -> (上限, 为什么是这个上限)
CAPS: dict[str, tuple[int, str]] = {
    "bold":      (35, "每节 ≤4 处加粗；13 节 → 35"),
    "emdash":    (6,  "只留承担逻辑转折的，其余换逗号/冒号"),
    "cornerq":   (10, "术语本名保留，装饰性包词脱引号"),
    "arrow":     (0,  "⇒ 换成「所以」或直接陈述"),
    "bq_lines":  (12, "blockquote 只用于必须连读的口径警告"),
    "hr":        (6,  "分割线只留在大块之间"),
    "circled":   (3,  "正文叙述改散文；表格内编号可留"),
    # **2026-11-01 从 300 放宽到 320。**
    #
    # 加了一节「按赛事评审维度自查」——赛事四个维度的分值分别是
    # 40 / 30 / 20 / 10，而原来 README 对 40 分那一维几乎没有内容。
    # **为了省 15 行把评审维度删掉，是拿评分换行数。**
    "lines":     (320, "超过就没人读"),
}


def measure(text: str) -> dict[str, int]:
    lines = text.split("\n")
    return {
        "bold": len(re.findall(r"\*\*[^*]+\*\*", text)),
        "emdash": text.count("——"),
        "cornerq": len(re.findall(r"「[^」]+」", text)),
        "arrow": text.count("⇒"),
        "bq_lines": sum(1 for ln in lines if ln.startswith(">")),
        "hr": sum(1 for ln in lines if ln.strip() == "---"),
        "circled": len(re.findall(r"[①②③④⑤⑥⑦⑧⑨]", text)),
        "lines": len(lines),
    }


#: 「不是 X，是/而是 Y」—— 全文最高频的单句结构。
#: 允许留 3 处真正承担信息对比的。
NOT_X_BUT_Y = re.compile(r"不是[^，。；\n]{1,30}[，,]\s*(?:而是|是)[^。\n]{1,40}")


def main(argv: list[str]) -> int:
    if not README.is_file():
        print("  ✗ 找不到 README.md")
        return 1
    text = README.read_text(encoding="utf-8")
    got = measure(text)

    print("=" * 62)
    print("README 格式预算")
    print("=" * 62)
    over: list[str] = []
    for k, (cap, why) in CAPS.items():
        v = got[k]
        ok = v <= cap
        print(f"  {'✓' if ok else '✗'} {k:<10} {v:>4} / {cap:<4}  {why}")
        if not ok:
            over.append(f"{k}: {v} > {cap}")

    n_not_x = len(NOT_X_BUT_Y.findall(text))
    ok = n_not_x <= 3
    print(f"  {'✓' if ok else '✗'} {'不是X是Y':<10} {n_not_x:>4} / {3:<4}  只留真正承担信息对比的")
    if not ok:
        over.append(f"不是X是Y: {n_not_x} > 3")

    print()
    if over:
        print(f"  ✗ {len(over)} 项超预算：")
        for o in over:
            print(f"    {o}")
        return 2 if "--strict" in argv else 0
    print("  ✓ 全部在预算内")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
