#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据索引覆盖检查：`deliverables/` 有没有把 `docs/` 里的证据用上。

## 为什么需要这个

2026-10-27 连续发现**三处「做到了但没写」**：

    版本号不一致        → 材料之间自相矛盾
    QEMU DSoftBus 实证  → 跑通了但主文档没提
    双设备 diff_count=0 → 跑通了但主文档没提

**共同点：证据都在 `docs/` 里，只是没进 `deliverables/`。**

这说明「写新东西」和「把已有证据搬进要交的文档」是两件事，
**而后者不会被任何现有闸门发现** —— 数字一致性检查只查数字，
死链检查只查链接有没有断。

## 它查什么

1. `docs/` 里的**证据类文档**（按文件名后缀识别）有多少份；
2. 其中有多少份**在 `deliverables/*.md` 里被提到过**（按文件名匹配）；
3. 列出没被提到的那几份。

## 它不查什么（说明在代码里，不留在文档里）

- **不查「提到了」是否等于「用对了」**。文件名出现不等于内容被正确引用；
- **不查非证据类文档**（操作手册、内部代号文档本来就不该进交付物）；
- **不查外部链接**（那是 `check_links.py` 的事）。

**⇒ 它是个「漏了什么」的提醒，不是「对不对」的判据。**

## 白名单

有些证据文档**本来就不该出现在交付物里**（`RUNBOOK` 是操作手册，
评委不需要按它跑）。白名单里的不报。

## 用法

    python tools/check_evidence_coverage.py            # 摘要
    python tools/check_evidence_coverage.py --verbose  # 逐条
    python tools/check_evidence_coverage.py --strict   # 有未引用就退出 2

退出码：0 = 全部被引用（或白名单）；1 = 环境问题；2 = --strict 下有未引用。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DELIVERABLES = ROOT / "deliverables"

#: 证据类文档的识别规则（文件名含这些词）
PATTERNS = ("EVIDENCE", "RESULT", "VERIFIED", "TRACE", "PROOF", "AUDIT")

#: **本来就不该进交付物**的（操作手册：评委不按它跑）
WHITELIST = {
    "B-RUNBOOK.md",
    "DEVICE-RUNBOOK.md",
    # 2026-10-28：抽帧检查是**给团队看的缺陷清单**，不是交给评委的证据。
    # 把它放进交付物反而会让评委看到「你们的视频有 3 处缺陷」—— 那是内部整改材料。
    "VIDEO-FRAME-AUDIT.md",
# 2026-11-05：这份文档自己第一行就写着「已被后续构建取代」，
# 是历史记录，不是当前证据 —— 要求它进交付物等于让评委看旧数据。
"EMULATOR-NEW-BUILD-EVIDENCE.md",
}


def evidence_docs() -> list[Path]:
    return sorted(
        p for p in DOCS.rglob("*.md")
        if any(k in p.name.upper() for k in PATTERNS)
    )


def deliverable_text() -> str:
    if not DELIVERABLES.is_dir():
        return ""
    return "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for p in DELIVERABLES.glob("*.md")
    )


def main(argv: list[str]) -> int:
    docs = evidence_docs()
    if not docs:
        print("[失败] docs/ 里没有证据类文档 —— 路径对不对？")
        return 1
    text = deliverable_text()
    if not text:
        print("[失败] deliverables/ 里没有 .md —— 路径对不对？")
        return 1

    missing = [p for p in docs if p.name not in text and p.name not in WHITELIST]
    whitelisted = [p for p in docs if p.name in WHITELIST]

    print("=" * 70)
    print("证据索引覆盖检查")
    print("=" * 70)
    print(f"  docs/ 证据类文档   {len(docs)}")
    print(f"  白名单（不该进）   {len(whitelisted)}"
          + (f"  {[p.name for p in whitelisted]}" if whitelisted else ""))
    print(f"  已在交付物中出现   {len(docs) - len(missing) - len(whitelisted)}")
    print(f"  **未出现**         {len(missing)}")
    print()

    if missing:
        print("  未在 deliverables/ 里出现的证据文档：")
        for p in missing:
            print(f"    ✗ {p.name}")
        print()
        print("  ⇒ 两条路：① 把它写进交付物；② 确认它不该进，加进 WHITELIST。")
        print("     **「跑通了但没写」比「没跑通」更亏** —— 评委不会假设你做了。")
    else:
        print("  ✓ 全部被引用（或有明确理由不引用）")

    if "--verbose" in argv:
        print("\n  ---- 逐条 ----")
        for p in docs:
            if p.name in WHITELIST:
                mark = "白名单"
            elif p.name in text:
                mark = "已引用"
            else:
                mark = "**未引用**"
            print(f"    [{mark:8}] {p.name}")

    if "--strict" in argv and missing:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
