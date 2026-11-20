#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""讲述稿 / 视频脚本：**每一段真的说得完吗**。

## 为什么需要

两份稿子都标了时长（答辩稿合计 290s；视频 3 分钟，分段标着 `0:20–1:00` 这种窗口）。
但**标了时长不等于说得完** —— 而练/录的时候才发现超时，是最贵的一种发现。

## 关键：只数**要念的**部分

两份稿子的结构里都有大量**不念**的东西：

| 稿子 | 要念的 | 不念的 |
|---|---|---|
| `PITCH-5MIN` | `**讲**：` 后面的 `>` 块 | `**屏幕上放**`、`**如果被问…**`（备用回答）|
| `视频脚本` | 旁白 `>` 块 | `**画面**`、`**录制清单**`、表格 |

2026-10-28 第一次对答辩稿做「全文去表格去代码」粗算，得到 **649 秒 vs 声明 285 秒**。
**差了 2.3 倍** —— 原因就是把它当成了全都要念。
**⇒ 粗算会得出吓人的假结论；必须分清「念」与「看」。**

## 速率假设（可调）

中文 **4.5 字/秒**（正式讲述）；英文/数字 **2 字/秒**（念数字比中文慢）。
判断容忍：**±25% 或 ±8 秒**，取大者。

## 它不查什么

- 不查内容对不对（那要人读）；
- 不查实际语速 —— 只是估算，**最终还是要念一遍掐表**。

## 用法

    python tools/check_pitch_timing.py            # 两份都查
    python tools/check_pitch_timing.py --strict   # 有超时就退出 2
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CN_PER_SEC = 4.5
EN_PER_SEC = 2.0

#: 讲稿在 `docs/process/prep/`。
#:
#: 2026-11-05 修：这个常量原来写 `docs/PITCH-5MIN.md`，但那份文件在 e673a29
#: （「三份内部准备档移出 docs 顶层」）就被挪进 process/prep 了，路径没跟着改 ——
#: 于是这条检查一直走「跳过」分支，**从来没真的检查过 PITCH 稿**。
#: 一个路径写错的检查，等于没有这条检查，而且它还会在输出里说「跳过」，
#: 看起来像「本来就没这个文件」。
PITCH = ROOT / "docs" / "process" / "prep" / "PITCH-5MIN.md"
#: 2026-11-27 线下决赛用（10 分钟讲 + 4 分钟演示）。
#: **必须一起查** —— 之前 PITCH 的路径写错过一次，闸门静默跳过了一个月，
#: 那份稿子超时 76 秒都没人发现。新增一份稿子不登记进来，就是同一个坑。
FINAL = ROOT / "docs" / "process" / "prep" / "PITCH-10MIN-FINAL.md"
VIDEO = None  # 视频不再是交付项（赛制「视频或 PPT」），脚本已删


def _estimate(text: str) -> tuple[int, float]:
    """返回 (中文字数, 估算秒数)。"""
    text = re.sub(r"（[^）]*）", "", text)
    text = re.sub(r"\([^)]*\)", "", text)
    cn = len(re.findall(r"[\u4e00-\u9fff]", text))
    en = len(re.findall(r"[A-Za-z0-9]", text))
    return cn, cn / CN_PER_SEC + en / EN_PER_SEC


def _paragraphs(text: str) -> list[str]:
    """把旁白按自然段（原文里的 `>` 空行）切开。这里已经拼成一整串，
    所以退而求其次：按句号/问号切，单句太长的再按逗号切一次。"""
    parts = [s.strip() for s in re.split(r"(?<=[。！？])", text) if s.strip()]
    out: list[str] = []
    for s in parts:
        if len(s) > 80:
            out.extend(x.strip() + "，" for x in s.split("，") if x.strip())
        else:
            out.append(s)
    return out


def _detail(name: str, text: str) -> None:
    """超时段落的逐句明细 —— 让人一眼看出砍哪句。"""
    print(f"     ↳ {name} 的句子（按字数，从长到短）：")
    rows = [(len(re.findall(r"[\u4e00-\u9fff]", s)), s) for s in _paragraphs(text)]
    rows.sort(key=lambda x: -x[0])
    for cn, s in rows[:6]:
        print(f"        {cn:>3} 字（≈{cn / CN_PER_SEC:.0f}s）  {s[:46]}")


def _rows(title: str, items: list[tuple[str, int, str]], detail: bool = False) -> tuple[list[str], float, float]:
    """打印一张表，返回 (超时清单, 声明合计, 估算合计)。"""
    print("=" * 72)
    print(title)
    print("=" * 72)
    print(f"  {'段落':20} {'声明':>6} {'字数':>5} {'估算':>6}  判断")
    print("  " + "-" * 56)
    over: list[str] = []
    total_decl = 0
    total_est = 0.0
    for name, decl, text in items:
        cn, est = _estimate(text)
        total_decl += decl
        total_est += est
        tol = max(8.0, decl * 0.25)
        if est > decl + tol:
            judge = f"**超 {est - decl:+.0f}s**"
            over.append(f"{name}（声明 {decl}s，估算 {est:.0f}s）")
            if detail:
                _detail(name, text)
        elif est < decl - tol:
            judge = f"余 {est - decl:+.0f}s"
        else:
            judge = "✓"
        print(f"  {name:20} {decl:>5}s {cn:>5} {est:>5.0f}s  {judge}")
    print("  " + "-" * 56)
    print(f"  {'合计':20} {total_decl:>5}s {'':>5} {total_est:>5.0f}s  {total_est - total_decl:+.0f}s")
    print()
    return over, float(total_decl), total_est


# ---------------------------------------------------------------- 答辩稿
PITCH_SEC = re.compile(r"^##\s+(.+?)（(\d+)\s*秒")
PITCH_SKIP = ("如果被问", "屏幕上放", "备用", "附录")


def check_pitch(detail: bool = False, *,
                path: "os.PathLike[str] | None" = None,
                title: str = "五分钟讲述稿 · 每段说得完吗"
                ) -> tuple[list[str], float, float]:
    #: 2026-11-20：原来硬编码读 `PITCH`，所以把它登记进主循环也不会真去读决赛稿 ——
    #: 那次「登记了但还是只出一张表」就是这个原因。**参数化之后才真的查两份。**
    lines = (path or PITCH).read_text(encoding="utf-8").split("\n")
    marks = [(i, m.group(1), int(m.group(2)))
             for i, ln in enumerate(lines) if (m := PITCH_SEC.match(ln.strip()))]
    app = next((i for i, ln in enumerate(lines) if ln.strip().startswith("## 附录")), len(lines))
    stops = [i for i, _, _ in marks] + [app]

    items: list[tuple[str, int, str]] = []
    for k, (start, name, decl) in enumerate(marks):
        end = stops[k + 1] if k + 1 < len(stops) else app
        keep: list[str] = []
        speaking = False
        for ln in lines[start + 1:end]:
            s = ln.strip()
            if s.startswith("**") and "**：" in s:
                marker = s.split("**：")[0]
                speaking = ("讲" in marker) and not any(x in marker for x in PITCH_SKIP)
                continue
            if s.startswith(">"):
                if speaking:
                    keep.append(s.lstrip("> ").strip())
                continue
            if s:
                speaking = False
        items.append((name, decl, "".join(keep)))
    return _rows(title, items, detail)


# ---------------------------------------------------------------- 视频脚本
VID_SEC = re.compile(r"^##\s+第\s*(\d+)\s*段.*?（(\d+):(\d+)\s*[–-]\s*(\d+):(\d+)）")


def check_video(detail: bool = False) -> tuple[list[str], float, float]:
    lines = VIDEO.read_text(encoding="utf-8").split("\n")
    marks: list[tuple[int, str, int]] = []
    for i, ln in enumerate(lines):
        m = VID_SEC.match(ln.strip())
        if m:
            start = int(m.group(2)) * 60 + int(m.group(3))
            end = int(m.group(4)) * 60 + int(m.group(5))
            marks.append((i, f"第{m.group(1)}段", end - start))
    stops = [i for i, _, _ in marks] + [len(lines)]

    items: list[tuple[str, int, str]] = []
    # **`###` 小节标题里带「3 分钟版」的整块跳过** —— 那是给短版的替代方案，
    # 不是主脚本的一部分。2026-10-28 加了替代块之后，工具把原文与替代
    # 都算进总时长，于是「加了更短的版本，报的时长反而更长」——
    # 那是工具在自欺。跳过它，并在这里写明原因。
    ALT_MARK = "3 分钟版"
    for k, (start, name, window) in enumerate(marks):
        end = stops[k + 1] if k + 1 < len(stops) else len(lines)
        keep: list[str] = []
        in_alt = False
        #: **只收「`**旁白**` 之后」的 `>` 块。**
        #:
        #: 2026-11-05 修：原来是把该段范围内**所有** `>` 块都算进去，
        #: 于是段位里任何一条非旁白的引用块（状态说明、注意事项）都会被
        #: 当成要念的字 —— 实测把第 5 段从 16 秒算成了 46 秒。
        #: 一个只认「>」而不认「旁白」的统计，报出来的不是旁白时长。
        #: `0` = 还没见到旁白；`1` = 正在收旁白块；`2` = 旁白块已结束。
        #:
        #: **只看 `**旁白**` 之后那一个连续的 `>` 块。** 段里其它引用块
        #: （状态说明、注意事项）不算 —— 它们不是要念出来的字。
        phase = 0
        for ln in lines[start + 1:end]:
            s = ln.strip()
            if s.startswith("###"):
                in_alt = ALT_MARK in s
                continue
            if in_alt:
                continue
            if s.startswith("**旁白**"):
                phase = 1
                continue
            if phase == 1:
                if s.startswith(">"):
                    keep.append(s.lstrip("> ").strip())
                elif not s:
                    continue          # 块内的空行（`>` 分隔）不算结束
                else:
                    phase = 2          # 遇到非引用行 -> 旁白块结束

        items.append((name, window, "".join(keep)))
    return _rows("视频脚本 · 每段说得完吗（3 分钟）", items, detail)


def main(argv: list[str]) -> int:
    results = []
    want_detail = "--detail" in argv
    for path, fn in (
            (PITCH, lambda: check_pitch(want_detail)),
            (FINAL, lambda: check_pitch(want_detail, path=FINAL,
                                       title="决赛讲述稿 · 每段说得完吗")),
            (VIDEO, lambda: check_video(want_detail))):
        if path is None:
            continue
        if not path.is_file():
            print(f"  · 跳过（找不到 {path.relative_to(ROOT)}）")
            continue
        results.append((path.name, fn()))

    bad = 0
    for name, (over, decl, est) in results:
        if over:
            bad += len(over)
            print(f"  ⚠️ {name}：{len(over)} 段超时（按 {CN_PER_SEC} 字/秒）")
            for o in over:
                print(f"    · {o}")
            print()
    if bad:
        print("  ⇒ 要么删字，要么把该段时长改大、从别处挪时间。")
        print("     **最终还是要念一遍掐表** —— 这里只是先筛。")
        print("     （超时是「要不要删字」的判断，不是「代码坏了」——")
        print("      所以 presubmit 里这条**不加 --strict**，不挡提交。）")
        return 2 if "--strict" in argv else 0

    print("  ✓ 两份稿子每段都在声明时长的 ±25% 内")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
