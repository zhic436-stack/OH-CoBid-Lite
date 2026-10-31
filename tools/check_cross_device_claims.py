#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把「跨设备两类证据拼成一句话」拦下来。

## 为什么需要这个闸门

评审第 14 条：

> openEuler/QEMU 兼容栈的软总线证据、OpenHarmony 原生 App 的双模拟器 TCP 桥证据，
> 它们都有价值，但**不能拼起来视作「原生鸿蒙应用之间的 DSoftBus 端到端协商已完成」**。

这不是措辞洁癖。两条证据的**端点不同、链路不同**：

    A 原生双模拟器 → 端点=原生 App ✓   链路=TCP 桥   ✗ DSoftBus
    B QEMU 兼容栈  → 端点=兼容栈节点 ✗ 链路=真 DSoftBus ✓

**没有任何一条同时满足两个条件。** 把两行的内容并进一句「跨节点传输层已验证」，
读起来就成了「原生 App 的 DSoftBus 闭环」—— 那是把「各有一半」说成了「合起来有一个」。

本仓库真的这么写过（`README` 的一张表里，一格并排列了桥与 DSoftBus run）。
所以需要一个能反复跑的检查，而不是靠下次记得。

## 判据（启发式，但足够具体）

一行里同时出现 **DSoftBus** 与 **桥/TCP**，且**没有**任何区分词时，
判为「可能拼在一起」。

区分词包括：「不是」「不能」「两条」「各自」「区分」「两个环境」「不是同一」
「缺的」「拼不成」「拆」等 —— 这些词出现，说明作者在**划清**而不是在**合并**。

## 它不检查什么

- 不判断那句话对不对（那要人读）；
- 不覆盖「跨句、跨段」的拼接（只能查一行内的）。

## 用法

    python tools/check_cross_device_claims.py
    python tools/check_cross_device_claims.py --strict   # 有命中就退出 2
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 扫哪些文档
SCAN = [ROOT / "README.md"]
for d in ("deliverables", "docs"):
    p = ROOT / d
    if p.is_dir():
        SCAN.extend(sorted(p.glob("*.md")))

#: 链路名（两类证据各自的链路）
LINK_SOFTBUS = "DSoftBus"
LINK_OTHER = ("TCP 桥", "TCP桥", "桥接", "冻结的桥", "bridge")

#: **只有「完成式断言」才值得拦。**
#:
#: 第一版只看「同句含 DSoftBus 与 TCP 桥」，扫出 19 处，绝大多数是误报 ——
#: 描述代码调用点、架构图、自测清单里的两行并列，都不是「主张已打通」。
#: 真正要拦的形状是：**一句话声称跨设备已验证/已打通，而把两类证据并在一起**。
CLAIM_WORDS = (
    # **2026-10-31**：`打通` 从「主张词」里去掉 —— DSoftBus 确实打通了
    # （`run-20260916-092052/l3-report.json` 全部 ok:true），
    # 现在要区分的是「哪一层打通」，不是「通没通」。
    "已验证", "已完成", "完成了", "已完成", "端到端", "跑通",
    "兼容", "评估环境", "硬件",
    "闭环", "实发", "已实现",
)

#: 出现这些词，说明作者在**划清**两类证据，放行
SEPARATORS = (
    "不是", "不能", "两条", "各自", "区分", "两个环境", "不是同一",
    "缺的", "拼不成", "拆", "分别", "不代表", "并未", "没有同时",
    # 2026-10-28 补：下面这些在第一轮造成了误报 ——
    # 文档明明在划清（「走 TCP 桥而非 DSoftBus」「DSoftBus 会话仍未跑通」），
    # 却因为词表里没有对应词被当成「拼在一起」。
    "而非", "不通", "未跑通", "仍不", "仍未", "尚未", "未实现", "改走", "已知边界",
)

#: 这些文件本身就是「划清边界」的地方，跳过
SKIP_FILES = {"CROSS-DEVICE-CLAIMS.md"}


def main(argv: list[str]) -> int:
    hits: list[str] = []
    scanned = 0

    for p in SCAN:
        if p.name in SKIP_FILES or not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        scanned += 1
        rel = p.relative_to(ROOT).as_posix()
        for lineno, line in enumerate(text.splitlines(), 1):
            if LINK_SOFTBUS not in line:
                continue
            if not any(k in line for k in LINK_OTHER):
                continue
            if any(s in line for s in SEPARATORS):
                continue
            # 不是「完成式断言」就不拦 —— 只描述代码路径/架构的不算。
            if not any(w in line for w in CLAIM_WORDS):
                continue
            hits.append(f"{rel}:{lineno}  {line.strip()[:96]}")

    print("=" * 74)
    print("跨设备证据：有没有把两条拼成一句")
    print("=" * 74)
    print(f"  扫了 {scanned} 份文档")
    print()
    if hits:
        print(f"  ✗ {len(hits)} 行同时提到 DSoftBus 与 TCP 桥，且没有区分词：")
        for h in hits:
            print(f"    · {h}")
        print()
        print("  ⇒ 两条证据的端点和链路都不同，拼起来会读成「原生 App 的 DSoftBus 闭环」。")
        print("     要么拆成两行，要么在这一行里写明它们**不是**一回事。")
        print("     权威口径见 docs/architecture/CROSS-DEVICE-CLAIMS.md。")
    else:
        print("  ✓ 没有发现「把两条拼成一句」的写法")
        print("     （两类证据要么分行写，要么同处一句时明确标注了区别）")
    if "--strict" in argv and hits:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
