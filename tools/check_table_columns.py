# -*- coding: utf-8 -*-
"""**表格列数检查** —— 同一张表里每行的列数必须和表头一致。

## 为什么需要这条

markdown 表格的一行如果比表头少一格，渲染出来末尾是空的；
多一格则多出来的内容会被**静默丢弃**。两种都不会报错，只会让读者看到残缺的表。

2026-11-04 全仓扫了一遍，发现 49 处，成因有三类：

1. **反斜杠转义写成了 `\\ |`（中间有个空格）** —— 本意是 `\\|`，
   但 markdown 把空格后的 `|` 当成了单元格分隔符，整行错位；
2. **行尾多一段碎片** —— 某次替换把内容截断后拼到了行末，比如
   `\\`rule.expected\\`` 被截成 `xpected\\``；
3. **表格头少了列名** —— 数据行有 9 个字段，表头只写了 7 个标签。

三类都是「看起来像表格、其实是坏的」，肉眼扫 273 份文档不可能全看出来。

## 判定

- 跳过代码块内的内容；
- 跳过表格分隔行（`| --- | --- |`）；
- 单元格内的 `\\|` 是转义，不算分隔符。

退出码：0 = 全部一致；2 = 有不一致（`--strict` 下）。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 反斜杠后的竖线是转义、不是分隔符
SPLIT = re.compile(r"(?<!\\)\|")


def _files() -> list[Path]:
    r = subprocess.run(["git", "ls-files", "-z", "*.md"], cwd=ROOT,
                       capture_output=True)
    return [ROOT / p.decode("utf-8") for p in r.stdout.split(b"\x00") if p]


def _ncols(row: str) -> int:
    """数一行的列数。首尾各有一个 `|`，所以减 2。"""
    return len(SPLIT.split(row)) - 2


def _is_separator(row: str) -> bool:
    stripped = row.replace("|", "").replace("-", "").replace(":", "").strip()
    return stripped == ""


def scan() -> list[tuple[str, int, int, int]]:
    """返回 [(相对路径, 行号, 表头列数, 本行列数), ...]"""
    out: list[tuple[str, int, int, int]] = []
    for p in _files():
        try:
            lines = p.read_text(encoding="utf-8", errors="ignore").split("\n")
        except OSError:
            continue
        rel = p.relative_to(ROOT).as_posix()
        in_fence = False
        header_cols: int | None = None
        for i, raw in enumerate(lines, 1):
            if raw.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            row = raw.strip()
            if not (row.startswith("|") and row.endswith("|")):
                header_cols = None      # 表格结束
                continue
            if _is_separator(row):
                continue
            n = _ncols(row)
            if header_cols is None:
                header_cols = n
            elif n != header_cols:
                out.append((rel, i, header_cols, n))
    return out


def main(argv: list[str]) -> int:
    strict = "--strict" in argv
    bad = scan()
    print(f"  markdown 表格检查：{len(_files())} 份文档")
    if not bad:
        print("  ✓ 所有表格每行列数都与表头一致")
        return 0
    print(f"  ✗ {len(bad)} 行列数与表头不一致：")
    for rel, ln, want, got in bad:
        print(f"    {rel}:{ln}  表头 {want} 列，本行 {got} 列")
    print()
    print("  ⇒ 少一格会让末尾空白，多一格会丢内容。两种都不报错，只让读者看到残缺的表。")
    return 2 if strict else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
