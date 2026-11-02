#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把开发设计文档的 Markdown 转成提交用的 `.docx`。

## 为什么需要（2026-10-28）

`deliverables/开发设计文档-赛道一（脱敏）.docx` 是**必交交付物**，
但它比同名 `.md` **旧一天** —— 因为**仓库里没有任何脚本能生成它**，
只能手工维护。手工维护的东西必然漂移：

    开发设计文档-赛道一.md           10-28 08:26
    开发设计文档-赛道一（脱敏）.docx   10-27 05:34   <- 旧

**⇒ 交付物里躺着的是旧稿，而没人会发现**（数字闸门只查数字，不查段落）。

## 它做什么

只处理这份文档实际用到的 Markdown 子集：

- `# / ## / ###` -> 标题 1/2/3
- `| a | b |` 连续行 -> 表格（首行为表头，跳过 `|---|` 分隔行）
- `- ` / `1. ` 开头 -> 列表段落
- 其余非空行 -> 正文段落

行内标记（`**粗体**`、`` `代码` ``）会被**去掉**而不是渲染 ——
**理由**：这是提交用的正式文档，格式以 Word 模板为准；
渲染行内样式的代码量远大于收益，而去掉不会丢信息。

## 用法

    python tools/make_docx.py            # 生成 deliverables/开发设计文档-赛道一（脱敏）.docx
    python tools/make_docx.py --check    # 只比对新旧，不写文件（给闸门用）
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
#: **两份提交物都出 docx**（2026-11-01）：
#:
#: 赛事通知要求「仓库内放置参赛作品简介、项目文档、PPT」。
#: 项目文档一直有 docx，作品简介只有 md —— 补上，格式统一。
JOBS = [
    (ROOT / "deliverables" / "开发设计文档-赛道一.md",
     ROOT / "deliverables" / "开发设计文档-赛道一（脱敏）.docx"),
    (ROOT / "deliverables" / "作品简介.md",
     ROOT / "deliverables" / "作品简介.docx"),
]

SRC = JOBS[0][0]
OUT = JOBS[0][1]

INLINE = re.compile(r"\*\*(.+?)\*\*|`(.+?)`|\[(.+?)\]\([^)]*\)")


def _plain(s: str) -> str:
    """去掉行内标记，保留文字。链接只留文字。"""
    def repl(m: re.Match[str]) -> str:
        return m.group(1) or m.group(2) or m.group(3) or ""
    # 成对替换；未配对的 ** 原样留着（不假装能处理）
    s = INLINE.sub(repl, s)
    return s.replace("**", "")


#: **官方模板**（2026-11-03 起以它为基底生成 docx）
#:
#: 在它之前，`build()` 用的是 `Document()` —— 从**空白文档**创建，
#: 所以出来的 docx 没有官方封面、没有目录、标题样式也不是模板那套。
#: 赛事明确要求「基于模版完成」，空白文档即使章节名对齐也不算。
TEMPLATE = ROOT / "deliverables" / "templates" / "赛道一-开发设计文档-官方模板.docx"


def _load_template_base() -> Document:
    """读官方模板，保留封面与目录，清掉模板正文。

    模板正文是空的占位章节（简介 / 背景 / 目的 …），
    我们的 markdown 里本来就有一模一样的章节，所以整段换成我们的。
    """
    doc = Document(str(TEMPLATE))

    # 找到第一个正文标题（Heading 1 且非空），从它开始删
    start = None
    for idx, para in enumerate(doc.paragraphs):
        if para.style.name == "Heading 1" and para.text.strip():
            start = idx
            break

    if start is not None:
        for para in doc.paragraphs[start:]:
            para._element.getparent().remove(para._element)

    return doc


#: 封面要填的值。**学校与真实姓名不写进公开仓库**，写「见报名信息」占位。
COVER = {
    "学校名称": "见报名信息",
    "团队名称": "倾城似海",
    "队长": "见报名信息",
    "队员1": "见报名信息",
    "队员2": "——",
}

#: 赛题（官方赛题名，与 README 一致）
TOPIC = "面向 OpenHarmony 的多 Agent 自主协商系统"


def _enable_field_update(doc: Document) -> None:
    """让 Word 打开文档时**自动刷新域**（主要是目录 TOC）。

    模板里的目录是一个 TOC 域，缓存的是模板生成时的页码。
    我们往里灌了内容但没动域，打开就是一张错位的旧目录。

    `w:updateFields` 让 Word 在打开时提示/自动更新域。
    比「构建时调 Word 刷新」可靠：构建机不一定装 Word。
    """
    from docx.oxml.ns import qn

    settings = doc.settings.element
    if settings.find(qn("w:updateFields")) is not None:
        return
    el = settings.makeelement(qn("w:updateFields"), {})
    el.set(qn("w:val"), "true")
    settings.append(el)


def _fill_cover(doc: Document) -> None:
    """把模板封面的占位符换成本项目的信息。

    模板封面是一张 2 列表格（`***大学` / `******团队` / `***`），
    另外有一行 `赛题：______`。两处都要填，否则交上去是模板原样。
    """
    for table in doc.tables:
        for row in table.rows:
            if len(row.cells) < 2:
                continue
            label = row.cells[0].text.strip().rstrip("：:")
            if label in COVER:
                cell = row.cells[1]
                # 保留第一个 run 的字体，换掉文字
                para = cell.paragraphs[0]
                if para.runs:
                    para.runs[0].text = COVER[label]
                    for r in para.runs[1:]:
                        r._r.getparent().remove(r._r)
                else:
                    para.text = COVER[label]

    for para in doc.paragraphs:
        if para.text.strip().startswith("赛题"):
            if para.runs:
                para.runs[0].text = "赛题：" + TOPIC
                for r in para.runs[1:]:
                    r._r.getparent().remove(r._r)
            else:
                para.text = "赛题：" + TOPIC
            break


def build(src: Path | None = None) -> Document:
    lines = (src or SRC).read_text(encoding="utf-8").split("\n")

    if TEMPLATE.is_file():
        doc = _load_template_base()
        _fill_cover(doc)
        _enable_field_update(doc)
    else:                                  # 模板缺失时退回空白文档，不静默产出假模板件
        print(f"  ⚠ 找不到模板 {TEMPLATE.relative_to(ROOT)} —— 退回空白文档（不是官方格式）")
        doc = Document()
        style = doc.styles["Normal"]
        style.font.name = "宋体"
        style.font.size = Pt(10.5)

    i = 0
    while i < len(lines):
        raw = lines[i]
        s = raw.strip()

        if not s or s == "---":
            i += 1
            continue

        # 表格：连续以 | 开头的行
        if s.startswith("|"):
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i].strip())
                i += 1
            rows = []
            for r in block:
                cells = [c.strip() for c in r.strip("|").split("|")]
                if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    continue          # 分隔行
                rows.append([_plain(c) for c in cells])
            if rows:
                cols = max(len(r) for r in rows)
                table = doc.add_table(rows=0, cols=cols)
                table.style = "Table Grid"
                for r in rows:
                    cells = table.add_row().cells
                    for k in range(cols):
                        cells[k].text = r[k] if k < len(r) else ""
            continue

        # **分页：`<!-- pagebreak -->`**
        #
        # 2026-10-30 加。用途：**一页纸入口页必须是独立一页** ——
        # 评委翻到第一页就看完了，翻页才是「简介」。
        if s == "<!-- pagebreak -->":
            doc.add_page_break()
            i += 1
            continue

        # **引用块：`> 内容`**（连续多行合成一段）
        #
        # 2026-10-30 加。原来 `>` 被当正文原样输出，docx 里会出现一堆 `> ` 开头 ——
        # 作者意在两件事：强调 / 引用。这里用 Word 的「引用」样式，而不是把符号打印出来。
        if s.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            body = " ".join(q for q in quote if q).strip()
            if body:
                para = doc.add_paragraph(_plain(body))
                try:
                    para.style = doc.styles["Quote"]
                except KeyError:
                    para.style = doc.styles["Normal"]
                    for r in para.runs:
                        r.italic = True
            continue

        # **图片：`![说明](相对路径)`**
        #
        # 2026-10-30 加。理由：评委会**只看 docx**，不翻仓库 ——
        # 关键证据（四张实拍）必须**画在文档里**，不能只写「见 docs/xxx.jpeg」。
        m_img = re.match(r"^!\[(.*?)\]\((.+?)\)\s*$", s)
        if m_img:
            caption = _plain(m_img.group(1))
            src = m_img.group(2).strip()
            img_path = Path(src)
            if not img_path.is_absolute():
                img_path = (SRC.parent / src).resolve()
            if img_path.is_file():
                try:
                    doc.add_picture(str(img_path), width=Inches(5.6))
                except Exception as exc:      # 坏图不让整篇失败
                    doc.add_paragraph(f"[图片无法嵌入：{src}（{exc}）]")
            else:
                doc.add_paragraph(f"[图片不存在：{src}]")
            if caption:
                cap = doc.add_paragraph(caption)
                cap.style = doc.styles["Normal"]
                for r in cap.runs:
                    r.italic = True
            i += 1
            continue

        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            level = min(len(m.group(1)), 4)
            doc.add_heading(_plain(m.group(2)), level=level - 1 if level > 1 else 0)
            i += 1
            continue

        # 列表
        if re.match(r"^([-*]|\d+\.)\s+", s):
            body = re.sub(r"^([-*]|\d+\.)\s+", "", s)
            doc.add_paragraph(_plain(body), style="List Bullet")
            i += 1
            continue

        doc.add_paragraph(_plain(s))
        i += 1

    return doc


def main(argv: list[str]) -> int:
    if not SRC.is_file():
        print(f"  ✗ 找不到 {SRC.relative_to(ROOT)}")
        return 1

    if "--check" in argv:
        # **两份都查**（2026-11-01）：原来只查项目文档，作品简介的 docx 没人守。
        bad = 0
        for src, out in JOBS:
            if not src.is_file():
                continue
            if not out.is_file():
                print(f"  ✗ 交付用的 docx 不存在：{out.relative_to(ROOT)}")
                bad += 1
                continue
            md_m, dx_m = src.stat().st_mtime, out.stat().st_mtime
            if md_m > dx_m + 1:
                print(f"  ✗ {out.name} 比 md 旧（md 新 {int(md_m - dx_m)} 秒）——重新生成它")
                bad += 1
        if bad:
            print("      python tools/make_docx.py")
            return 2
        print(f"  ✓ {len(JOBS)} 份 docx 都不比 md 旧")
        return 0

    rc = 0
    for src, out in JOBS:
        if not src.is_file():
            print(f"  ? 跳过（源不存在）：{src.relative_to(ROOT)}")
            continue
        build(src).save(out)
        print(f"  ✓ 已生成 {out.relative_to(ROOT)}")
        print(f"    {out.stat().st_size:,} 字节")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
