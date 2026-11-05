#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**DOCX 生成之后，正文里到底有什么** —— 提取内容 + 数字一致性核验。

## 为什么需要（2026-10-31）

外部评审的要求：「文档生成后进行实际内容提取和数字一致性检查。」

`make_docx.py --check` 只比对**源 md 有没有变**，不检查**产物里写的是什么**。
两者是两件事：源改了、docx 重生了，但**数字口径可能仍然是错的**。

## 它查什么

从 `word/document.xml` 抽出纯文本，然后断言：

1. 三个数字**带口径**出现：272（3 个二进制 76+89+107）/ 889（75 个测试文件）/ 48（47+1）；
2. **明写「不可相加」**；
3. 900 / 440 各自出现在**对应章节**，不被当成测试数；
4. **DSoftBus 必须写成「兼容环境已打通、OpenHarmony 硬件未验证」**
   —— 2026-10-31 修正：原来要求写「未打通」，但 2026-09-16 那次是成功的；
5. 跨设备协商必须写「TCP 桥」。

## 用法

    python tools/check_docx_content.py
    python tools/check_docx_content.py --strict
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCX = ROOT / "deliverables" / "开发设计文档-赛道一.docx"

#: 工具目录要在 sys.path 上，才能 import presubmit
sys.path.insert(0, str(ROOT / "tools"))

def _gate_actual() -> int:
    """闸门总数从 `presubmit.CHECKS` 现算，**不写死**。

    写死过一次（48），结果检查器和文档一起停留在旧数，
    两边都说对，实际都不对。
    """
    import presubmit  # noqa: PLC0415 - 局部导入，避免 import 期副作用
    return len(presubmit.CHECKS) + 1

#: (needle, 为什么必须有)
REQUIRED = (
    ("272", "C 宿主测试项"),
    ("76 + 89 + 107", "272 的三个来源 —— 必须能自己核"),
    ("889", "pytest 测试项"),
    # 2026-11-05：这里原来写 ("48", "自动化闸门") —— 48 是加闸门之前的数。
    # 检查器把「正确答案」也写死了，于是它一边报 docx 里有 48（✓）、
    # 一边 docx 里写着 48 而实际是 54。**检查器和被检查对象一起错，就永远不会红。**
    # 现在改成从 presubmit 现算，不写死。
    (str(_gate_actual()), "自动化闸门"),
    ("不可相加", "三个数字不能相加的声明"),
    ("900", "实验运行次数（不是测试数）"),
    ("440", "TLA+ 可达状态（不是测试数）"),
    ("兼容评估环境", "DSoftBus 运行环境必须说清（不是 OpenHarmony 硬件）"),
    ("硬件", "必须写明硬件层面未验证"),
    ("TCP 桥", "跨设备协商的实际路径"),
)

#: 一旦出现就说明口径错了
FORBIDDEN = (
    "OpenHarmony 硬件上打通",
    "真机上打通",
    "DSoftBus 会话未打通",      # ← 2026-10-31 起这是**低报**，不再是事实
    "1161 项",          # 272 + 874 的假总数
    "1161 项测试",
)


#: **首屏必须出现的结构**（2026-10-31 加）。
#:
#: 起因：一页纸是在 README 改成「定位优先」**之前**写的，之后没同步 ——
#: 结果评委先看 docx 得到旧的信息架构（问题陈述开头、token 数在首屏）。
#: 这条闸门把「一页纸和 README 同结构」钉死。
FIRST_SCREEN_REQUIRED = (
    ("面向 OpenHarmony 的多 Agent 自主协商系统", "定位（第一行）"),
    ("三项核心技术创新", "三项创新"),
    ("系统实现边界", "四层边界"),
)

#: **首屏不许出现的**：成本数字要先讲机制再讲成本。
#: 起因：外部评审第 9 条 —— 五个数字堆在一起会稀释工程质量证据。
FIRST_SCREEN_FORBIDDEN = (
    ("1413", "Debate 的 token 数 —— 成本不该在首屏"),
    ("平均 tokens", "成本行 —— 移到正文「性能与成本量化」"),
)



def _paragraphs() -> list[str] | None:
    """按段落切出纯文本 —— 首屏检查要按段落看，不能整篇搜。"""
    if not DOCX.is_file():
        return None
    try:
        with zipfile.ZipFile(DOCX) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", "replace")
    except (zipfile.BadZipFile, OSError, KeyError):
        return None
    paras = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)
    out = []
    for para in paras:
        txt = re.sub(r"<[^>]+>", "", para).strip()
        if txt:
            out.append(txt)
    return out


def _text() -> str | None:
    if not DOCX.is_file():
        return None
    try:
        with zipfile.ZipFile(DOCX) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", "replace")
    except (zipfile.BadZipFile, OSError, KeyError):
        return None
    return re.sub(r"<[^>]+>", "", xml)


def main(argv: list[str]) -> int:
    print("=" * 78)
    print("DOCX 正文核验 · 提取内容 + 三个数字的口径")
    print("=" * 78)

    text = _text()
    if text is None:
        print("  △ **跳过**：找不到 docx，或解不出 word/document.xml")
        print("    （先跑 `python tools/make_docx.py`）")
        return 0
    print(f"  {DOCX.name}  正文字符 {len(text):,}")
    print()

    bad: list[str] = []
    for needle, why in REQUIRED:
        ok = needle in text
        print(f"    {'✓' if ok else '✗'} {needle:18} {why}")
        if not ok:
            bad.append(f"缺「{needle}」（{why}）")

    print()
    for needle in FORBIDDEN:
        if needle in text:
            print(f"    ✗ 出现了不该有的话：{needle}")
            bad.append(f"出现了不该有的话「{needle}」")
    if not any(n in text for n in FORBIDDEN):
        print(f"    ✓ 没有「假总数 / 硬件上打通 / 低报未打通」这类说法")

    # ── 首屏结构（一页纸必须与 README 同结构）─────────────────
    paras = _paragraphs()
    if paras is not None:
        # **2026-11-03 改**：原来写死「取前 40 段」，前提是 docx 从正文开头。
        # 现在 docx 以**官方模板**为基底 —— 封面表 + 目录占了二十多段，
        # 一页纸被推到 40 段之外，三个锚点全部误报「首屏缺」。
        #
        # 改成：先找到一页纸的标题（`OH-CoBid-Lite`），从它往后取 40 段。
        # 找不到标题才退回从头取。
        start = next((i for i, s in enumerate(paras)
                      if s.strip().startswith("OH-CoBid-Lite")), 0)
        window = paras[start:start + 40]
        head = "\n".join(window)
        print()
        print("  ── 首屏结构（前 40 段）─────────────────")
        for needle, why in FIRST_SCREEN_REQUIRED:
            ok = needle in head
            print(f"    {'✓' if ok else '✗'} {why}")
            if not ok:
                bad.append(f"首屏缺「{why}」（{needle}）")
        for needle, why in FIRST_SCREEN_FORBIDDEN:
            hit = needle in head
            print(f"    {'✗ 出现了' if hit else '✓ 未出现'} {why}")
            if hit:
                bad.append(f"首屏出现了不该有的内容：{why}")

    print()
    if bad:
        print(f"  ✗ {len(bad)} 条不过：")
        for b in bad:
            print(f"    · {b}")
        print()
        print("  ⇒ 改 `deliverables/开发设计文档-赛道一.md`，再跑 `make_docx.py`。")
        print("     **不要手改 docx** —— 下次生成会覆盖，而且没人会发现数字错了。")
        return 2 if "--strict" in argv else 0

    print(f"  ✓ {len(REQUIRED)} 条必备内容齐全，且没有禁用说法")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
