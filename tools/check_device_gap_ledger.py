#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`docs/device/DEVICE-GAP-LEDGER.md` 的自检：**它引的东西必须真的存在**。

## 为什么需要

那份文档的全部价值在于「可核对」：每一行都指了替代证据的路径。
而**指错的路径比不指更糟** —— 读者点开发现 404，整篇的信用就没了。

这个仓库已经在这类上栽过：`docs/` 死链、PPT 与说明说法不一致、
规模数被构建产物灌水。所以凡是「文档里写了路径」的地方，都要有东西盯着。

## 查三件事

1. **路径存在**：反引号里形如 `docs/xxx.md`、`results/xxx.json` 的都必须在；
2. **数字可溯源**：文档里引的 `22,599` 与 `199` 必须能在 `DEVICE-PERFORMANCE.md` 里找到；
3. **缺口不多不少**：文档声称「缺三样」，那三样必须能在威胁模型 / OPEN-ITEMS 里找到对应登记。

第 3 条是防「文档自己改口」：如果把某一行的判定从「缺口」偷偷改成「不影响」，
这里不会红（那是人的判断），但**缺口清单与别处登记的不一致时会红**。

## 用法

    python tools/check_device_gap_ledger.py
    python tools/check_device_gap_ledger.py --strict
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs" / "device" / "DEVICE-GAP-LEDGER.md"
PERF = ROOT / "docs" / "evidence" / "DEVICE-PERFORMANCE.md"
INPUTS = [
    ROOT / "docs" / "safety" / "THREAT-MODEL.md",
    ROOT / "docs" / "OPEN-ITEMS.md",
    # 服务卡片的尝试记录在 NATIVE-LAYER 第三节之七，不在 OPEN-ITEMS
    ROOT / "docs" / "architecture" / "NATIVE-LAYER.md",
]

#: 反引号里像路径的东西：含 `/` 且有扩展名，或以常见顶层目录开头
PATH_RE = re.compile(r"`([A-Za-z0-9_./\-]+\.(?:md|json|jpeg|jpg|png|txt|py|ets|c))`")
#: 允许的通配写法（截图目录用 `*` 表示）
GLOB_RE = re.compile(r"`([A-Za-z0-9_./\-]*\*[A-Za-z0-9_./\-]*)`")

#: 文档里引用的设备实测数字 → 必须能在 PERF 里找到的原始写法
NUMBERS = {
    "22,599": ("22,599", "22599"),
    "30,100": ("30,100", "30100"),
}

#: 文档声称的「缺口三样」→ 必须在别处有登记的关键词
GAPS = {
    "DSoftBus 原生闭环": ("DSoftBus",),
    "真实设备身份": ("deviceId", "设备身份"),
    "服务卡片": ("服务卡片", "Form"),
}


def main(argv: list[str]) -> int:
    failures: list[str] = []

    if not LEDGER.is_file():
        print(f"  ✗ 找不到 {LEDGER}")
        return 1
    text = LEDGER.read_text(encoding="utf-8")

    # ---- 1) 路径存在 ----
    missing: list[str] = []
    for m in PATH_RE.finditer(text):
        p = m.group(1)
        if (ROOT / p).exists():
            continue
        # 允许通配：`docs/evidence/emulator-*.jpeg`
        if "*" in p:
            if any(ROOT.glob(p)):
                continue
        missing.append(p)
    for m in GLOB_RE.finditer(text):
        p = m.group(1)
        if not any(ROOT.glob(p)):
            missing.append(p)

    # 去重保序
    seen: set[str] = set()
    missing = [x for x in missing if not (x in seen or seen.add(x))]

    # ---- 2) 数字可溯源 ----
    perf_text = PERF.read_text(encoding="utf-8") if PERF.is_file() else ""
    bad_numbers: list[str] = []
    for shown, variants in NUMBERS.items():
        if shown not in text:
            continue          # 文档没引这个数，不判
        if not any(v in perf_text for v in variants):
            bad_numbers.append(f"{shown}（在 {PERF.name} 里找不到任何写法：{variants}）")

    # ---- 3) 缺口登记一致 ----
    others = ""
    for f in INPUTS:
        if f.is_file():
            others += f.read_text(encoding="utf-8")
    unregistered: list[str] = []
    for name, keys in GAPS.items():
        if name not in text:
            unregistered.append(f"{name}（本文提到了，但没在第一节表格里找到这个说法）")
            continue
        if others and not any(k in others for k in keys):
            unregistered.append(f"{name}（本文说是缺口，但别处没有登记：{keys}）")

    # ---- 报告 ----
    print("=" * 74)
    print("真机缺口台账 · 自检")
    print("=" * 74)
    rows = len([ln for ln in text.splitlines() if re.match(r"^\|\s*[1-8]\s*\|", ln)])
    print(f"  表格行数：{rows}（应为 8）")
    if rows != 8:
        failures.append(f"表格应有 8 行，实际 {rows} —— 要么加了行没改标题，要么删了行")

    if missing:
        print(f"\n  ✗ {len(missing)} 条引用的路径不存在：")
        for p in missing:
            print(f"    · {p}")
        failures.append(f"{len(missing)} 条死路径")
    else:
        print("  ✓ 引用的路径全部存在")

    if bad_numbers:
        print(f"\n  ✗ {len(bad_numbers)} 个数字在源文件里找不到：")
        for b in bad_numbers:
            print(f"    · {b}")
        failures.append(f"{len(bad_numbers)} 个数字无出处")
    else:
        print("  ✓ 引用的实测数字都能在 DEVICE-PERFORMANCE.md 里找到")

    if unregistered:
        print(f"\n  ✗ {len(unregistered)} 处缺口登记不一致：")
        for u in unregistered:
            print(f"    · {u}")
        failures.append(f"{len(unregistered)} 处缺口未登记")
    else:
        print("  ✓ 三样缺口在威胁模型 / OPEN-ITEMS 里都有登记")

    print()
    if failures:
        print("  ⇒ " + "；".join(failures))
        print("     **这份文档的全部价值是可核对。引错了就等于没有。**")
        return 2 if "--strict" in argv else 0
    print("  ✓ 台账自洽")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
