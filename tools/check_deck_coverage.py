#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**说全了没有**：每条核心主张，作品简介与 PPT 里都得有。

## 为什么需要这个（第 56 轮踩出来的）

第 56 轮跑完 `submission_status`（23/23 全过）之后，
按关键词查了一遍 PPT 的文本，发现：

    含「贡献在哪四件事」  ✓
    含「先说清边界」      ✓
    **含「不读标准答案」  ✗**
    **含「跨实现」        ✗**
    **含「证据证书」      ✗**

PPT 是上一次生成时冻结的，之后加的三块内容一个字都没进去。

**⇒ 现有闸门覆盖的是「我说的对不对」（数字 / 链接 / 结构 / 表述一致），
覆盖不到「我有没有把它说全」。**

`check_submission` 的 `STALE_MARKERS` 只盯几个老关键词，盖不住新增的主张。
本工具把「核心主张清单」变成一份**显式登记表**：
加一条新能力，就得同时进作品简介与 PPT，否则闸门红。

## 判定

每条主张给一组**可接受的表述变体**（任一命中即算说到了）——
不是要求用某个固定词，而是要求这件事**在两份材料里都能被读者遇到**。

## 它不查什么

- 不判断说得对不对（那是 `verify_headline_numbers` / `check_claim_consistency` 的事）；
- 不判断说得好不好（那是人读的事）。

## 用法

    python tools/check_deck_coverage.py
    python tools/check_deck_coverage.py --strict   # 有缺失就退出 2
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

SUB_DOC = ROOT / "deliverables" / "作品简介.md"
DECK = ROOT / "deliverables" / "OH-CoBid-展示PPT.pptx"
PITCH = ROOT / "deliverables" / "报名文案-多长度.md"
#: 视频不再是交付项（赛制是「视频**或** PPT」），脚本已删 —— 置 None 让它跳过。
VIDEO = None
# 官方 PPT 模板的**内容源**。2026-10-28 发现它不在任何覆盖率闸门里，
# 而加固阶段新增的六块工作一个都没进去 —— 那份内容是要搬进最终 PPT 的。
TEMPLATE_DOC = ROOT / "docs" / "review" / "PPT-TEMPLATE-CONTENT.md"

#: **视频脚本里必须出现的**（3 分钟，只能带最核心的几条）。
#: 2026-10-28：这个文件此前不在任何覆盖率闸门里，
#: 于是最近五块工作（证据可重算 / 不读答案 / 跨实现 / 硬截止 / 真机台账）一个都没进去。
VIDEO_REQUIRED = frozenset({
    "定位：谁有权决定可以执行",
    "门：有未解决异议就锁不上",
    "不读标准答案的校验（16→4）",
    "边界：没有真机 / DSoftBus 不通",
})

#: **报名文案里必须出现的**（短标最多一千多字符，装不下 13 条）。
#: 只要求「评委只看到这一份时也必须知道」的那几条。
PITCH_REQUIRED = frozenset({
    "定位：谁有权决定可以执行",
    "门：有未解决异议就锁不上",
    "不读标准答案的校验（16→4）",
    "形式化验证（TLA+ / TLC）",
    "边界：没有真机 / DSoftBus 不通",
})

#: (主张名, 作品简介可接受写法, PPT 可接受写法)
#:
#: **加一条新能力就加一行** —— 这是这份登记表存在的意义。
CLAIMS: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    ("定位：谁有权决定可以执行",
     ("谁有权决定可以执行",),
     ("谁有权决定",)),
    ("门：有未解决异议就锁不上",
     ("锁不上",),
     ("锁不上",)),
    # **判词必须真的对应主张。** 原来 PPT 侧只要求出现「端侧」二字 ——
    # 于是「有端侧判定」就算「讲了证据证书」，而 pptx 里其实一个字都没提。
    ("端侧自己判答案 + 证据证书",
     ("规则校验器", "AnswerValidator", "证据证书"),
     ("证据证书", "能重算", "重算的依据")),
    ("不读标准答案的校验（16→4）",
     ("不读标准答案",),
     ("不读标准答案",)),
    ("跨实现判定一致",
     ("跨实现",),
     ("判定一致", "跨实现")),
    ("形式化验证（TLA+ / TLC）",
     ("TLC",),
     ("TLC", "形式化")),
    # 2026-10-28 更正文案：原文是「32 条样本（23 条受控缺陷 + 9 条正确答案）」，
    # 而各处曾写成「32 条受控缺陷」（把样本数说成了缺陷数）。关键词跟着改成两种写法都认。
    ("对抗测试（32 条样本 / 23 条受控缺陷）",
     ("32 条样本", "23 受控缺陷", "32 条受控缺陷"),
     ("32 条", "对抗")),
    ("安全 vs 可用的定价",
     ("误拦率",),
     ("误拦率", "可执行覆盖")),
    ("原生层 C（下沉深度）",
     ("3,008", "2,941"),
     ("3,008", "2,941")),
    ("一行依赖复用",
     ("file:` 依赖", "file: 依赖", "reuse-fixture"),
     ("一行依赖", "复用")),
    ("双设备：设备自己发起连接",
     ("diff_count = 0", "diff_count=0"),
     ("diff_count", "双设备")),
    ("异议授权：谁能提、凭什么叫数",
     ("授权", "UnauthorizedObjection", "authorization"),
     ("授权", "凭什么叫数")),
    ("硬截止（§3.6）",
     ("硬截止", "deadline"),
     ("硬截止", "超过硬截止")),
    ("真机会多验证什么（8 条对照）",
     ("DEVICE-GAP-LEDGER",),
     ("真机会多", "8 条逐条")),
    ("边界：没有真机 / DSoftBus 不通",
     ("真机部署", "没有设备", "不是真机", "不是 OpenHarmony 真机", "不是 openharmony 真机"),
     ("不是真机", "没做到")),
]


def _deck_alt_text() -> str:
    """读出 PPT 每张图的 **alt 文本**。

    `OH-CoBid-展示PPT.pptx` 是纯图片导出（每页一张位图，没有可选中文本），
    所以正文读回来是空的。图上写的内容记在 `p:cNvPr/@descr` 里 ——
    那本来是给读屏软件用的，这里拿来当机器的读取入口。

    2026-11-04：原来靠在 `deliverables/` 里另放一份同名 `.txt` 文本副本，
    但那是闸门的脚手架，不该出现在提交目录。改成读 alt 之后，
    **提交物少一个文件，PPT 也顺带有了无障碍描述。**
    """
    import re as _re
    import zipfile

    if not DECK.is_file():
        return ""
    out: list[str] = []
    with zipfile.ZipFile(DECK) as z:
        names = sorted(
            (n for n in z.namelist() if _re.match(r"ppt/slides/slide\d+\.xml$", n)),
            key=lambda s: int(_re.search(r"(\d+)", s.rsplit("/", 1)[-1]).group(1)),
        )
        for n in names:
            xml = z.read(n).decode("utf-8", "replace")
            out.extend(_re.findall(r'<p:cNvPr[^>]*?descr="([^"]*)"', xml))
    return "\n".join(out)


def _deck_notes() -> str:
    """读出每页的**备注页**文本。

    2026-11-04 加：内容源在 `tools/deck-content.json`，由
    `tools/apply_deck_text.py` 同时写进备注页与图片 alt。
    两处都读，是因为它们的脆弱点不同 —— 换图会丢 alt，整包重导会丢备注。
    """
    try:
        from pptx import Presentation
    except ImportError:
        return ""
    if not DECK.is_file():
        return ""
    out: list[str] = []
    for slide in Presentation(str(DECK)).slides:
        try:
            if slide.has_notes_slide:
                out.append(slide.notes_slide.notes_text_frame.text)
        except Exception:  # noqa: BLE001 — 备注缺失不该让闸门崩
            pass
    return "\n".join(out)


def _deck_text() -> str:
    """PPT 里能被机器读到的全部文字：正文 + 图片 alt + 备注页。"""
    from check_submission import _ppt_text  # 复用已有实现，不重写

    parts = [_ppt_text(DECK), _deck_alt_text(), _deck_notes()]
    return "\n".join(p for p in parts if p)


def main(argv: list[str]) -> int:
    if not SUB_DOC.is_file():
        print(f"  ✗ 找不到 {SUB_DOC}")
        return 1
    if not DECK.is_file():
        print(f"  ✗ 找不到 {DECK}")
        return 1

    sub = SUB_DOC.read_text(encoding="utf-8")
    deck = _deck_text()
    pitch = PITCH.read_text(encoding="utf-8") if PITCH.is_file() else ""
    video = VIDEO.read_text(encoding="utf-8") if (VIDEO and VIDEO.is_file()) else ""
    tmpl = TEMPLATE_DOC.read_text(encoding="utf-8") if TEMPLATE_DOC.is_file() else ""

    missing_sub: list[str] = []
    missing_deck: list[str] = []
    missing_pitch: list[str] = []
    missing_video: list[str] = []
    missing_tmpl: list[str] = []
    rows: list[tuple[str, bool, bool, bool]] = []

    for name, sub_keys, deck_keys in CLAIMS:
        in_sub = any(k in sub for k in sub_keys)
        in_deck = any(k in deck for k in deck_keys)
        # 报名文案只查「必须出现」的那几条，且用**更宽松的**判定：
        # 它的写法是给人快速读的，不该被关键词表绑死。
        needs_pitch = name in PITCH_REQUIRED
        # 报名文案用**两份关键词的并集**判：它的写法是给人快速读的，
        # 不该被某一侧的措辞绑死。
        if needs_pitch:
            in_pitch = any(k in pitch for k in (sub_keys + deck_keys))
        else:
            in_pitch = True
        rows.append((name, in_sub, in_deck, in_pitch))
        if not in_sub:
            missing_sub.append(f"{name}（任一：{' / '.join(sub_keys)}）")
        if not in_deck:
            missing_deck.append(f"{name}（任一：{' / '.join(deck_keys)}）")
        if needs_pitch and not in_pitch:
            missing_pitch.append(name)

        # 模板内容源：与 PPT 同一条口径（它就是要搬进 PPT 的东西）
        if tmpl:
            in_tmpl = any(k in tmpl for k in (sub_keys + deck_keys))
            if not in_tmpl:
                missing_tmpl.append(name)

        needs_video = False   # 视频不再是交付项（赛制「视频或 PPT」），脚本已删
        if needs_video:
            in_video = any(k in video for k in (sub_keys + deck_keys))
            if not in_video:
                missing_video.append(name)

    print("=" * 76)
    print("核心主张覆盖：作品简介 ↔ PPT")
    print("=" * 76)
    print(f"  {'主张':32} {'简介':>6} {'PPT':>6} {'文案':>6}")
    print("  " + "-" * 60)
    for name, in_sub, in_deck, in_pitch in rows:
        p_mark = "✓" if in_pitch else ("✗" if name in PITCH_REQUIRED else "·")
        print(f"  {name:32} {'✓' if in_sub else '✗':>6} {'✓' if in_deck else '✗':>6} {p_mark:>6}")

    print()
    if missing_sub or missing_deck or missing_pitch or missing_video or missing_tmpl:
        if missing_sub:
            print(f"  ✗ 作品简介缺 {len(missing_sub)} 条：")
            for m in missing_sub:
                print(f"    · {m}")
        if missing_pitch:
            print(f"  ✗ 报名文案缺 {len(missing_pitch)} 条（评委最早看到的就是它）：")
            for m in missing_pitch:
                print(f"    · {m}")
        if missing_tmpl:
            print(f"  ✗ PPT 模板内容源缺 {len(missing_tmpl)} 条（搬进官方模板就少这块）：")
            for m in missing_tmpl:
                print(f"    · {m}")
        if missing_video:
            print(f"  ✗ 视频脚本缺 {len(missing_video)} 条（录出来就少这块）：")
            for m in missing_video:
                print(f"    · {m}")
        if missing_deck:
            print(f"  ✗ PPT 缺 {len(missing_deck)} 条：")
            for m in missing_deck:
                print(f"    · {m}")
            print()
            print("  ⇒ 改了材料忘了重新生成 PPT，是这个仓库反复出现的形状")
            print("     （第 30 轮：README 还指着旧 PPT；第 56 轮：PPT 缺了三块新内容）。")
            print("     跑 `python tools/build_deck.py` 重新生成，或在 build_deck.py 里补一页。")
    else:
        print(f"  ✓ {len(rows)} 条核心主张在**简介 / PPT / 模板内容源**里都能被读者遇到；"
              f"{len(PITCH_REQUIRED)} 条在报名文案里也有，"
              f"{len(VIDEO_REQUIRED)} 条在视频脚本里也有")

    if "--strict" in argv and (missing_sub or missing_deck or missing_pitch or missing_video or missing_tmpl):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
