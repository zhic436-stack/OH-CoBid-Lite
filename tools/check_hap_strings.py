#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**产物里真的有你写的那些字** —— 防止「改了源码没重编 / 重编了没重签」。

## 这个闸门的来历

2026-10-30 我改了一行副标题：

    协商与实验运行在主机侧；本终端只做交互与展示
  → 主机侧负责生成答案；判定、异议、门控全部在设备上完成。断网时用端侧自证（不读标准答案）。

`hvigor assembleHap` **BUILD SUCCESSFUL**，装上去、截图一看 —— **还是旧文案**。
锚点没匹配上，源码里那行根本没改到。

**⇒ 编译成功 ≠ 产物变了。**

这一类错（改了没生效、重编了没重签）编译抓不到、测试抓不到，
以前只能靠人眼截图。现在靠这个闸门。

## 它查什么

从 HAP 里解出 `ets/modules.abc`，断言**这些串必须在里面**：

- 「没有标准答案」—— 离线演示的核心主张
- 「主机侧负责生成答案」—— 副标题（2026-10-30 改过的那行）
- 「lock_disputed」—— 决策值
- 「knapsack_dp」—— 端侧自证规则

少一条就红。**它不检查逻辑，只检查「产物里有没有这段字」** ——
逻辑由测试管，这里只管「我改的东西进去了没有」。

## 用法

    python tools/check_hap_strings.py
    python tools/check_hap_strings.py --strict   # 缺任何一条就退出 2
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 产物里必须在的关键文案。**改这几行要连着改源码，否则会红** —— 这正是它的用途。
REQUIRED_STRINGS: tuple[tuple[str, str], ...] = (
    ("没有标准答案", "离线演示的核心主张"),
    ("主机侧负责生成答案", "副标题（2026-10-30 改过，曾因锚点不匹配没生效）"),
    ("lock_disputed", "门控决策值"),
    ("knapsack_dp", "端侧 DP 自证规则 id"),
)

#: 按优先级找 HAP
HAP_CANDIDATES = (
    "deliverables/OH-CoBid-Lite-terminal-signed.hap",
    "deliverables/OH-CoBid-Lite-terminal-unsigned.hap",
    "ohos-app/entry/build/default/outputs/default/entry-default-unsigned.hap",
)


def _find_hap() -> Path | None:
    for rel in HAP_CANDIDATES:
        p = ROOT / rel
        if p.is_file():
            return p
    return None


def _read_abc(hap: Path) -> bytes | None:
    """从 HAP（zip）里取 `ets/modules.abc`。"""
    try:
        with zipfile.ZipFile(hap) as zf:
            for name in zf.namelist():
                if name.endswith("modules.abc"):
                    return zf.read(name)
    except (zipfile.BadZipFile, OSError, KeyError):
        return None
    return None


def main(argv: list[str]) -> int:
    print("=" * 76)
    print("产物里的关键文案 · 防「改了源码没重编」")
    print("=" * 76)

    hap = _find_hap()
    if hap is None:
        print("  △ **跳过**：找不到任何 HAP。先 `hvigor assembleHap`。")
        return 0
    print(f"  HAP: {hap.relative_to(ROOT).as_posix()}  ({hap.stat().st_size:,}B)")

    blob = _read_abc(hap)
    if blob is None:
        print("  △ **跳过**：HAP 里没有 ets/modules.abc")
        return 0
    print(f"  modules.abc: {len(blob):,}B")

    # abc 是二进制，字符串以 UTF-8 里的形式存 —— 直接按字节找
    missing: list[tuple[str, str]] = []
    for needle, why in REQUIRED_STRINGS:
        found = needle.encode("utf-8") in blob
        mark = "✓" if found else "✗"
        print(f"    {mark} {needle:24} {why}")
        if not found:
            missing.append((needle, why))

    print()
    if missing:
        print(f"  ✗ 缺 {len(missing)} 条 —— **产物里没有这些字**：")
        for needle, why in missing:
            print(f"    · {needle}（{why}）")
        print()
        print("  ⇒ 三种可能，都要自己排除：")
        print("     ① 源码里根本没改到（锚点不匹配 —— 2026-10-30 就是这么栽的）；")
        print("     ② 改了源码但没重编；")
        print("     ③ 重编了但没重新签名，验的是旧包。")
        return 2 if "--strict" in argv else 0

    print(f"  ✓ {len(REQUIRED_STRINGS)} 条关键文案都在产物里")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
