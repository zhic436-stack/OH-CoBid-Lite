#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查有没有文档还在链接**已被取代**的文件。

## 为什么需要这个

2026-10-27 连续栽了三次同一形状的错：

    ① 改了 PPT，但 README 首屏还指着旧 PPT      ← 评委点进去看到旧定位
    ② 改了版本号，但两份材料写法不一致
    ③ 证据在 docs/ 里，但没搬进 deliverables/

**前两次都是「改了 A 忘了指向 A 的 B」。** 少做这一步，等于没改。

`check_links.py` 只查「链到不存在的文件」，**查不出「链到过期的文件」** ——
因为「过期」是个语义判断，代码看不出来。

**⇒ 所以给它一个标记：`docs/superseded.json` 登记被取代的文件。**
本脚本查「有没有链接还指着它们」。

## 判定规则

- 链接**指向** `superseded.json` 里登记的文件 → **报错**（除非下面两种情况）
- 例外一：**同一行**里有「旧版 / 过时 / superseded / 仅留档 / 留档 / 不要交」等字样
  —— 那是「明确标注的留档链接」，允许
- 例外二：`superseded.json` 自己提到它（它是登记表，当然要写文件名）

## 用法

    python tools/check_superseded.py            # 摘要
    python tools/check_superseded.py --verbose  # 逐条
    python tools/check_superseded.py --strict   # 有指向就退出 2

退出码：0 = 没有未标注的过期链接；1 = 环境问题；2 = --strict 下有违规。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "docs" / "superseded.json"

#: 同一行出现这些词，说明这条链接是**明确标注为留档**的，允许
ARCHIVE_MARKERS = ("旧版", "过时", "仅留档", "留档", "不要交", "superseded", "archive")

#: 扫描哪些文件里的链接
SCAN_DIRS = [ROOT, ROOT / "docs", ROOT / "deliverables"]
SKIP_DIRS = {"node_modules", ".git", "engine", "adapters", "__pycache__", ".codex-build"}

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def _iter_markdown() -> list[Path]:
    out: list[Path] = []
    for base in SCAN_DIRS:
        if not base.is_dir():
            continue
        for p in base.glob("*.md"):
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            out.append(p)
    # docs/ 下还有子目录
    for p in (ROOT / "docs").rglob("*.md"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p not in out:
            out.append(p)
    return sorted(set(out))


def main(argv: list[str]) -> int:
    # `--registry` 让「闸门的闸门」能注入一份临时登记表来验证本闸门会红。
    # 为什么需要：仓库里没有「已被取代」的文件时，登记表是空的，
    # 这条闸门就没有坏样本可注入 —— 那它就变成了「从没红过的闸门」。
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--registry", metavar="PATH",
                    help="用指定的登记表代替 docs/superseded.json（测试用）")
    args = ap.parse_args(argv)
    registry = Path(args.registry) if args.registry else REGISTRY
    if not registry.is_file():
        print(f"[失败] 找不到 {registry}")
        return 1
    try:
        data = json.loads(registry.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[失败] {REGISTRY.name} 不是合法 JSON: {exc}")
        return 1

    superseded = {item["file"]: item for item in data.get("superseded", [])}
    if not superseded:
        print("  （登记表是空的，没有要检查的）")
        return 0

    offenders: list[str] = []
    allowed: list[str] = []
    scanned = 0

    for md in _iter_markdown():
        try:
            text = md.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        scanned += 1
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in LINK_RE.finditer(line):
                target = m.group(1).split("#")[0].strip()
                if not target:
                    continue
                # 归一化成仓库相对路径
                try:
                    resolved = (md.parent / target).resolve()
                    rel = resolved.relative_to(ROOT.resolve()).as_posix()
                except (ValueError, OSError):
                    continue
                if rel not in superseded:
                    continue
                who = f"{md.relative_to(ROOT).as_posix()}:{lineno}"
                if any(k in line for k in ARCHIVE_MARKERS):
                    allowed.append(f"{who} → {rel}（已标注为留档）")
                else:
                    entry = superseded[rel]
                    offenders.append(
                        f"{who} → {rel}\n"
                        f"        应改为：{entry['superseded_by']}\n"
                        f"        原因：{entry['reason']}"
                    )

    print("=" * 74)
    print("过期文件链接检查")
    print("=" * 74)
    print(f"  登记表         {len(superseded)} 个已被取代的文件")
    print(f"  扫描 markdown  {scanned} 份")
    print(f"  **未标注的过期链接**  {len(offenders)}")
    print()

    if offenders:
        print("  发现指向过期文件的链接（未标注为留档）：")
        for o in offenders:
            print(f"    ✗ {o}")
        print()
        print("  ⇒ 两条路：① 把链接改成新文件；② 如果确实要留档，"
              "在**同一行**写上「旧版 / 仅留档」等字样。")
        print("     **改了材料不改链接 = 没改** —— 评委点进去看到的还是旧的。")
    else:
        print("  ✓ 没有未标注的过期链接")

    if allowed and "--verbose" in argv:
        print(f"\n  ---- 已标注为留档的链接（{len(allowed)} 条，允许）----")
        for a in allowed:
            print(f"    · {a}")

    if "--strict" in argv and offenders:
        return 2
    return 0


if __name__ == "__main__":
    # 传 argv[1:]，否则 argparse 会把脚本路径当成参数
    sys.exit(main(sys.argv[1:]))
