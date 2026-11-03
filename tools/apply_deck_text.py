# -*- coding: utf-8 -*-
"""把 `tools/deck-content.json` 里的文字写回展示 PPT。

## 为什么需要这个脚本

`deliverables/OH-CoBid-展示PPT.pptx` 是**纯图片导出**：每页一张位图，
PPT 里没有可选中、可搜索、可被读屏软件读到的文字。
任何一次图片重导都会把文字内容清空 —— 那时闸门读不到内容，
评审也无从搜索，和「没写」没有区别。

内容源在 `tools/deck-content.json`（跟着 git 走，不会丢）。
这个脚本把它写进 PPT 的**两个地方**，互为备份：

1. **备注页**（speaker notes）—— 真文本，presenter view 能看、Ctrl+F 能搜；
2. **图片的 alt 属性**（`p:cNvPr/@descr`）—— 读屏软件与内容闸门读这个。

两处都写，是因为它们的脆弱点不同：换图会丢 alt，整个 PPTX 重导会两样都丢。
只要 `deck-content.json` 在，一条命令就能补回来。

## 用法

    python tools/apply_deck_text.py             # 写回（alt 用 zip 直改，备注用 PowerPoint COM）
    python tools/apply_deck_text.py --check     # 只检查，不写（给闸门用）
    python tools/apply_deck_text.py --alt-only  # 只写 alt（没有 PowerPoint 的环境用）

## 两条实现路径，各有原因

- **alt 用 zip 直改**：`python-pptx` 保存这套图片版 PPT 会报
  `Duplicate name: 'ppt/slides/slide1.xml'` 并写出损坏文件，不能用。
  只改一个 XML 属性，zip 直改是最小侵入。

- **备注页用 PowerPoint COM**：备注要连 `notesMaster`、`[Content_Types].xml`、
  幻灯片关系三条管道一起建。手搓这套 OOXML 极易产出 PowerPoint 打不开的文件 ——
  试过一版，缺 notesMaster 与 Content_Types 声明，文件直接不可用。
  交给 PowerPoint 自己建，它负责把这套结构补齐。
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DECK = os.path.join(ROOT, "deliverables", "OH-CoBid-展示PPT.pptx")
CONTENT = os.path.join(ROOT, "tools", "deck-content.json")


def load_content() -> dict[str, str]:
    with open(CONTENT, encoding="utf-8") as fh:
        return json.load(fh)["slides"]


# -- 读 ----------------------------------------------------------------
def read_alt() -> dict[str, str]:
    """读出每页图片的 alt 文本。"""
    out: dict[str, str] = {}
    if not os.path.isfile(DECK):
        return out
    with zipfile.ZipFile(DECK) as z:
        for name in z.namelist():
            m = re.match(r"ppt/slides/slide(\d+)\.xml$", name)
            if not m:
                continue
            xml = z.read(name).decode("utf-8", "replace")
            got = re.findall(r'<p:cNvPr[^>]*?descr="([^"]*)"', xml)
            if got:
                out[m.group(1)] = max(got, key=len)
    return out


def read_notes() -> dict[str, str]:
    """读出每页的备注文本。用 python-pptx 读（只读，不保存，安全）。"""
    out: dict[str, str] = {}
    try:
        from pptx import Presentation
    except ImportError:
        return out
    if not os.path.isfile(DECK):
        return out
    prs = Presentation(DECK)
    for i, slide in enumerate(prs.slides, 1):
        try:
            if slide.has_notes_slide:
                out[str(i)] = slide.notes_slide.notes_text_frame.text.strip()
        except Exception:
            pass
    return out


# -- 写 ----------------------------------------------------------------
def write_alt(slides: dict[str, str]) -> int:
    """zip 直改写 alt。返回改动页数。"""
    tmp = DECK + ".tmp"
    changed = 0
    with zipfile.ZipFile(DECK, "r") as zin, \
            zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            buf = zin.read(item.filename)
            m = re.match(r"ppt/slides/slide(\d+)\.xml$", item.filename)
            if m and m.group(1) in slides:
                n = m.group(1)
                alt = html.escape(slides[n], quote=True)
                xml = buf.decode("utf-8")

                def _fix(mm, _alt=alt) -> str:
                    tag = re.sub(r'\s+descr="[^"]*"', "", mm.group(0))
                    return tag.replace("<p:cNvPr", '<p:cNvPr descr="%s"' % _alt, 1)

                xml, cnt = re.subn(r"<p:cNvPr[^>]*>", _fix, xml)
                if cnt:
                    buf = xml.encode("utf-8")
                    changed += 1
            zout.writestr(item, buf)
    shutil.move(tmp, DECK)
    return changed


def write_notes(slides: dict[str, str]):
    """用 PowerPoint COM 写备注页。返回 (成功, 说明)。"""
    if os.name != "nt":
        return False, "非 Windows，跳过备注（alt 已写）"
    lines = [
        "$ErrorActionPreference='Stop'",
        "$pp = New-Object -ComObject PowerPoint.Application",
        "$pres = $pp.Presentations.Open('%s', $false, $false, $false)" % DECK,
    ]
    for n in sorted(slides, key=int):
        txt = slides[n].replace("'", "''")
        lines.append(
            "$pres.Slides.Item(%s).NotesPage.Shapes.Placeholders.Item(2)"
            ".TextFrame.TextRange.Text = '%s'" % (n, txt)
        )
    lines += ["$pres.Save()", "$pres.Close()", "$pp.Quit()", "Write-Output 'DONE'"]

    fd, ps1 = tempfile.mkstemp(suffix=".ps1")
    os.close(fd)
    try:
        with open(ps1, "w", encoding="utf-8-sig") as fh:
            fh.write("\n".join(lines))
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if "DONE" in (r.stdout or ""):
            return True, "备注已写入"
        return False, (r.stderr or r.stdout or "未知错误").strip()[:200]
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)
    finally:
        try:
            os.remove(ps1)
        except OSError:
            pass


# -- 主流程 ------------------------------------------------------------
def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只检查，不写")
    ap.add_argument("--alt-only", action="store_true", help="只写 alt，不碰备注")
    args = ap.parse_args(argv)

    if not os.path.isfile(DECK):
        print("  x 找不到 " + DECK)
        return 1
    if not os.path.isfile(CONTENT):
        print("  x 找不到 " + CONTENT)
        return 1

    slides = load_content()

    if args.check:
        alt, notes = read_alt(), read_notes()
        bad_alt = [n for n in sorted(slides, key=int)
                   if alt.get(n, "").strip() != slides[n].strip()]
        bad_notes = [n for n in sorted(slides, key=int)
                     if notes.get(n, "").strip() != slides[n].strip()]
        if not bad_alt and not bad_notes:
            print("  OK %d 页的 alt 与备注都与 deck-content.json 一致" % len(slides))
            return 0
        if bad_alt:
            print("  x alt 与源不一致：第 %s 页" % ", ".join(bad_alt))
        if bad_notes:
            print("  x 备注与源不一致：第 %s 页" % ", ".join(bad_notes))
        print("    跑 `python tools/apply_deck_text.py` 写回去。")
        return 2

    n_alt = write_alt(slides)
    print("  OK alt 已写入 %d 页（%d 页有变化）" % (len(slides), n_alt))
    if not args.alt_only:
        ok, msg = write_notes(slides)
        print("  %s %s" % ("OK" if ok else "·", msg))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
