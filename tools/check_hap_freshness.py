#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交付的 HAP 是不是**当前源码**编出来的？

## 这个闸门怎么来的（2026-10-28）

一直没人检查过 `deliverables/*.hap` 里**装的是什么** —— 只看「文件在不在」。

逐层查下来，发现两件事：

1. **交付的 HAP 是 10-26 编的**，而 ArkTS 源在 10-28 改过（端侧判定那一条）。
   于是评委装上的应用**没有端侧规则校验器** —— 而那是第 13 条评审的修复。
2. 更早一层：那个 HAP **连原生库都没有**（14 个条目，无 `lib*.so`），
   而「原生 C 在设备上跑」是核心主张之一。评委装的是一个纯 ArkTS 应用。

**⇒ 「源码已修」与「交付件已改」是两件事。** 这条闸门盯后者。

## 查四件事

1. **原生库在**：`libs/<abi>/libohcobid_native.so` 存在；
2. **最新代码在**：`ets/modules.abc` 里能找到当前端侧判定的符号；
3. **大小与哈希对得上**：`deliverables/HAP-INSTALL.md` 里写的 sha256 / 字节数 == 实测；
4. 以上任一条不成立就报。

## 它不查什么

- 不验证 HAP 能在真机装上（没有真机）；
- 不判断 UI 好不好看。

## 用法

    python tools/check_hap_freshness.py
    python tools/check_hap_freshness.py --strict
"""

from __future__ import annotations

import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAP = ROOT / "deliverables" / "OH-CoBid-Lite-terminal-unsigned.hap"
# 安装说明在 deliverables/ 下（不在 docs/）。2026-10-28 第一版猜错了路径，
# 于是「文档声明」那一项静默跳过 —— **闸门自己漏检，还报通过**。
INSTALL_DOC = ROOT / "deliverables" / "HAP-INSTALL.md"

#: 端侧判定的符号。**加了新的端侧能力就往这里加一条** ——
#: 否则「HAP 里有最新代码」这句话会随着时间自动变成假的。
FRESH_MARKERS = ("AnswerValidator", "answerTagOf", "verifyAnswer", "numeric_exact")

#: 原生层必须带的库（两个 ABI 都要）
NATIVE_LIBS = ("libs/x86_64/libohcobid_native.so", "libs/arm64-v8a/libohcobid_native.so")


def main(argv: list[str]) -> int:
    problems: list[str] = []

    print("=" * 74)
    print("交付 HAP 是不是当前源码编出来的")
    print("=" * 74)

    if not HAP.is_file():
        print(f"  ✗ 找不到 {HAP.relative_to(ROOT)}")
        return 2

    raw = HAP.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    size = len(raw)
    print(f"  {HAP.name}  {size:,} 字节  sha256 {digest[:12]}…{digest[-6:]}")

    with zipfile.ZipFile(HAP) as z:
        names = set(z.namelist())
        abc = z.read("ets/modules.abc") if "ets/modules.abc" in names else b""

    # ---- 1) 原生库 ----
    missing_libs = [n for n in NATIVE_LIBS if n not in names]
    if missing_libs:
        problems.append(f"缺原生库：{missing_libs} —— 评委装到的是**没有原生层**的应用")
        print("  ✗ 原生库缺失")
    else:
        print(f"  ✓ 原生库齐全（{len(NATIVE_LIBS)} 个 ABI）")

    # ---- 2) 最新代码 ----
    missing_marks = [m for m in FRESH_MARKERS if m.encode() not in abc]
    if missing_marks:
        problems.append(f"modules.abc 里找不到：{missing_marks} —— HAP 是旧代码编的")
        print("  ✗ 最新代码不在 HAP 里")
    else:
        print(f"  ✓ 端侧判定符号齐全（{len(FRESH_MARKERS)} 个）")

    # ---- 3) 文档声明 ----
    if INSTALL_DOC.is_file():
        doc = INSTALL_DOC.read_text(encoding="utf-8")
        stated_hash = re.search(r"\b[0-9a-f]{64}\b", doc)
        if stated_hash and stated_hash.group(0) != digest:
            problems.append(
                f"{INSTALL_DOC.name} 写的 sha256 是 {stated_hash.group(0)[:12]}…，"
                f"实测 {digest[:12]}… —— **评委按文档验会不匹配**"
            )
            print("  ✗ 文档里的 sha256 与实测不符")
        elif stated_hash:
            print("  ✓ 文档里的 sha256 与实测一致")
        else:
            print("  · 文档里没写完整 sha256，跳过该项")

        # 构建日期：HAP 的 zip 时间戳是**编进去的**，不随 checkout 变 —— 所以可查。
        with zipfile.ZipFile(HAP) as z:
            stamp = max(i.date_time for i in z.infolist())
        built = f"{stamp[0]:04d}-{stamp[1]:02d}-{stamp[2]:02d}"
        stated_build = re.search(r"构建 \|\s*\*\*(\d{4}-\d{2}-\d{2})\*\*", doc)
        if stated_build and stated_build.group(1) != built:
            problems.append(
                f"{INSTALL_DOC.name} 说构建于 {stated_build.group(1)}，"
                f"而 HAP 里条目的时间戳是 {built} —— **这份安装说明在描述另一个包**"
            )
            print(f"  ✗ 文档里的构建日期 {stated_build.group(1)} != 实测 {built}")
        elif stated_build:
            print(f"  ✓ 文档里的构建日期与 HAP 时间戳一致（{built}）")

        stated_size = re.search(r"([\d,]+)\s*字节", doc)
        if stated_size and stated_size.group(1).replace(",", "") != str(size):
            problems.append(
                f"{INSTALL_DOC.name} 写的字节数是 {stated_size.group(1)}，实测 {size:,}"
            )
            print("  ✗ 文档里的字节数与实测不符")
        elif stated_size:
            print("  ✓ 文档里的字节数与实测一致")

    print()
    if problems:
        print(f"  ✗ {len(problems)} 条不对：")
        for p in problems:
            print(f"    · {p}")
        print()
        print("  ⇒ 重新编：`cd ohos-app && hvigorw assembleHap --mode module -p product=default`，")
        print("     把 `entry/build/default/outputs/default/entry-default-unsigned.hap`")
        print("     复制到 `deliverables/`，再更新文档里的字节数与 sha256。")
        return 2 if "--strict" in argv else 0
    print("  ✓ HAP 与当前源码、文档声明三者一致")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
