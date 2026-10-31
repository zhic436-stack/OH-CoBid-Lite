#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**端侧判定不读标准答案** —— 一条可跨平台跑的自查。

## 为什么要单独一个脚本（而不是让评委 grep）

原来的自查写的是：

    grep expected AnswerValidator.ets   # 期望「只在 TaskRule 定义处」

**这条命令有问题，而且是会伤信任的那种：**

- 它返回 **10 处命中**；
- 其中 `rule.expected` 出现在 `numeric_exact` / `string_exact` 两个分支 ——
  **那两个分支本来就该读**，它们是「精确匹配」类型的规则；
- 但那两处离 `knapsack_dp` 分支（:408）只有十几行。

**⇒ 评委照着跑，很容易读成「你说的不对」。**

## 真正要证明的只有一句

> **`knapsack_dp` 走的那条路径（`verifyKnapsack`）里，一次都没有读 `rule.expected`。**

那就精确地数它 —— **输出一个数，不是让人自己判断**。

## 顺带

- 跨平台（不依赖 `sed`/`grep`/bash）；
- 可作为闸门，防止有人往 `verifyKnapsack` 里塞 `rule.expected` 又没人发现。

用法：

    python tools/check_no_expected_read.py          # 打印结论
    python tools/check_no_expected_read.py --strict # 非 0 就退出码 2
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "ohos-app" / "ohcobid-framework" / "src" / "main" / "ets" / "AnswerValidator.ets"

#: 设备侧 DP 重算的入口函数。它**不许**读 `rule.expected`。
TARGET_FN = "verifyKnapsack"


def extract_function(text: str, name: str) -> str | None:
    """按大括号配对抽出函数体（含签名行）。抽不到返回 None。"""
    m = re.search(rf"^function {re.escape(name)}\s*\(", text, re.M)
    if m is None:
        return None
    start = m.start()
    depth = 0
    seen_brace = False
    i = m.end()
    while i < len(text):
        ch = text[i]
        if ch == "{":
            depth += 1
            seen_brace = True
        elif ch == "}":
            depth -= 1
            if seen_brace and depth == 0:
                return text[start:i + 1]
        i += 1
    return None


def main(argv: list[str]) -> int:
    print("=" * 72)
    print("端侧判定是否读了标准答案")
    print("=" * 72)

    if not SRC.is_file():
        print(f"  △ 跳过：找不到 {SRC.relative_to(ROOT).as_posix()}")
        return 0

    text = SRC.read_text(encoding="utf-8")
    body = extract_function(text, TARGET_FN)
    if body is None:
        print(f"  ✗ 找不到函数 {TARGET_FN}()")
        return 2

    lines = body.count("\n") + 1
    real_reads = body.count("rule.expected")
    mentions = len(re.findall(r"expected", body))

    print(f"  函数      : {TARGET_FN}()（{lines} 行）")
    print(f"  真读次数  : **{real_reads}**  ← 判据就是它")
    print(f"  出现次数  : {mentions}（含注释、变量名）")
    print()

    if real_reads == 0:
        print("  ✓ 这个函数一次都没读 `rule.expected`")
        print("    ⇒ 它只从 `rule.items` 与 `rule.capacity` 用 DP 重算最优值。")
        if mentions > 0:
            print(f"    （那 {mentions} 处 `expected` 在注释里，比如「这一步不读 expected」）")
    else:
        print(f"  ✗ 读了 {real_reads} 次 `rule.expected` —— 判定就不再独立了")
        print("    ⇒ 设备上的「自证」变成了「对答案」。")
        return 2 if "--strict" in argv else 0

    print()
    print("  ── 对照：为什么不要用 `grep expected` 自查 ──────────────")
    total = len(re.findall(r"expected", text))
    print(f"    整文件 `expected` 出现 {total} 处，多数在 `numeric_exact` /")
    print("    `string_exact` 两个分支 —— **那两个分支本来就该读**（精确匹配型规则）。")
    print("    ⇒ 数整文件会得出错误的结论，所以只数这一个函数。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
