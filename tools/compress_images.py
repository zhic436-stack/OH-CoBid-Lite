#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**压缩仓库里的截图与配图** —— 不改文件名，不改尺寸，不损可读性。

## 为什么做这个

被 git 跟踪的 PNG/JPEG 合计约 17 MB，是仓库里最大的一类体积。
这些图是**给人看的截图**，不是要再处理的素材 —— 无损压缩或高质量重编码即可。

## 三条硬约束（改坏任何一条就整体回滚）

1. **文件名不变** —— 全仓 380 份文档的相对链接不能断；
2. **像素尺寸不变** —— README 的表格排版依赖原尺寸；
3. **回滚容易** —— 全部在 git 工作区改，`git checkout -- <path>` 即可还原。

## 只压这两类

- `.png`：用调色板量化（`quantize`）到 256 色，再开 `optimize`。
  截图是 UI 界面，256 色差别肉眼不可见。
- `.jpeg`：按质量 82 重编码。

## 安全网

压之前先量「原大小 / 新大小」，**新文件更大就不替换**（有些 PNG 已经压得很好，
再量化反而变大）。压完把总账打出来。

用法：

    python tools/compress_images.py --dry-run    # 只报告能省多少
    python tools/compress_images.py              # 真的压
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 只动这两个目录：截图与配图。**不动 deliverables/ 里的参赛材料**。
TARGET_DIRS = ("docs/assets", "docs/evidence")

#: 小于这个的不折腾
MIN_BYTES = 200 * 1024

JPEG_QUALITY = 82


def tracked_images() -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    files = out.stdout.decode("utf-8", "replace").split("\0")
    keep: list[Path] = []
    for f in files:
        if not f or not f.lower().endswith((".png", ".jpeg", ".jpg")):
            continue
        if not any(f.startswith(d + "/") for d in TARGET_DIRS):
            continue
        p = ROOT / f
        if p.is_file() and p.stat().st_size >= MIN_BYTES:
            keep.append(p)
    return keep


def compress_one(p: Path) -> tuple[int, int]:
    """返回 (原大小, 新大小)。新文件不更小就还原。"""
    from PIL import Image

    before = p.stat().st_size
    raw = p.read_bytes()
    im = Image.open(io.BytesIO(raw))
    size = im.size

    buf = io.BytesIO()
    if p.suffix.lower() == ".png":
        # **RGBA 不能走 MEDIANCUT**（Pillow 只允许 FASTOCTREE / libimagequant）。
        # 带 alpha 的截图用 FASTOCTREE，不带的先用 MEDIANCUT（画质更好）。
        if im.mode in ("RGBA", "LA", "P"):
            work = im.convert("RGBA")
            q = work.quantize(colors=256, method=Image.Quantize.FASTOCTREE)
        else:
            work = im.convert("RGB")
            q = work.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
        q.save(buf, format="PNG", optimize=True)
    else:
        im.convert("RGB").save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True,
                               progressive=True)

    if buf.tell() >= before:
        return before, before          # 不更小就不动

    # 尺寸不变是硬约束
    im2 = Image.open(io.BytesIO(buf.getvalue()))
    if im2.size != size:
        return before, before

    p.write_bytes(buf.getvalue())
    return before, buf.tell()


def main(argv: list[str]) -> int:
    imgs = tracked_images()
    if not imgs:
        print("  没有需要压的图片")
        return 0

    total_before = sum(p.stat().st_size for p in imgs)
    print("=" * 66)
    print(f"图片压缩：{len(imgs)} 个文件，当前 {total_before / 1024 / 1024:.1f} MB")
    print("=" * 66)

    if "--dry-run" in argv:
        print("  （--dry-run：只统计，不动文件）")
        for p in imgs:
            print(f"    {p.stat().st_size / 1024:8.0f} KB  {p.relative_to(ROOT).as_posix()}")
        return 0

    saved = 0
    for p in imgs:
        before, after = compress_one(p)
        if after < before:
            saved += before - after
            print(f"  {before / 1024:7.0f} → {after / 1024:7.0f} KB  "
                  f"({(1 - after / before) * 100:4.0f}%)  {p.relative_to(ROOT).as_posix()}")

    total_after = sum(p.stat().st_size for p in imgs)
    print()
    print(f"  合计 {total_before / 1024 / 1024:.1f} MB → {total_after / 1024 / 1024:.1f} MB"
          f"，省 {(total_before - total_after) / 1024 / 1024:.1f} MB")
    print("  ⇒ 文件名与像素尺寸都没变。回滚：`git checkout -- docs/`")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
