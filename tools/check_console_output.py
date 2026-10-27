#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**评委跑得出来的那几条命令，输出里不该有 markdown 标记。**

## 为什么要

2026-10-28，逐字读 `python tools/no_expected_baseline.py` 的输出时看到：

    关键约束：校验器签名是 `knapsack_feasibility(answer, metadata)` —— **没有 expected 参数**

**反引号和星号原样印在终端里。**

PPT 上写着「三件能当场核对的事」，评委真的会敲这几条命令 ——
然后看到一行没渲染的 markdown。这和 PPT 里 `**` 印在纸上**是同一个毛病**，
只是换了个出口：**写的时候是给人读的，读的时候是给终端看的。**

## 它查什么

把**评委真会跑的那几条**跑一遍，然后：

1. **退出码必须是 0**（命令本身能跑通）；
2. **输出里不许有 `**` 或反引号**（没有未渲染的 markdown）。

两条都过了才算干净。

## 它不查什么

- 不判断输出内容对不对（那是各自的断言与测试的事）；
- 不检查不在本清单里的工具（清单是显式的，加一条就多一条保护）。

## 用法

    python tools/check_console_output.py
    python tools/check_console_output.py --strict   # 有不干净的就退出 2
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 评委真会敲的命令（与 PPT「三件能当场核对」「这些现在就能当场跑」一致）
CASES: tuple[tuple[str, ...], ...] = (
    ("tools/verify_evidence.py", "--tamper"),
    ("tools/no_expected_baseline.py",),
    ("tools/check_conformance.py",),
    ("tools/demo_live.py", "--list"),
    ("tools/demo_secure.py", "--brief"),
    ("tools/adversarial_suite.py",),
)

BANNED = ("**", "`")


def main(argv: list[str]) -> int:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8"}
    rows: list[tuple[str, int, int, int]] = []
    bad = 0

    for args in CASES:
        try:
            proc = subprocess.run(
                [sys.executable, *args], cwd=ROOT, capture_output=True, text=True,
                encoding="utf-8", errors="replace", env=env, timeout=600,
            )
        except subprocess.TimeoutExpired:
            rows.append((args[0], -1, -1, -1))
            bad += 1
            continue
        out = (proc.stdout or "") + (proc.stderr or "")
        marks = [out.count(b) for b in BANNED]
        rows.append((args[0], proc.returncode, marks[0], marks[1]))
        if proc.returncode != 0 or any(marks):
            bad += 1

    print("=" * 74)
    print("评委跑得出来的命令：输出是否干净（无未渲染 markdown）")
    print("=" * 74)
    print(f"  {'命令':38} {'exit':>5} {'**':>4} {'`':>4}")
    print("  " + "-" * 56)
    for name, rc, stars, ticks in rows:
        ok = "✓" if (rc == 0 and stars == 0 and ticks == 0) else "✗"
        print(f"  {name:38} {rc:>5} {stars:>4} {ticks:>4}  {ok}")

    print()
    if bad:
        print(f"  ✗ {bad} 条不干净")
        print("  ⇒ 若退出码非 0：命令本身跑不通（比 markdown 更严重）；")
        print("     若有 `**` / 反引号：在该工具顶部加 `from _console import plain_print as print`。")
        return 2 if "--strict" in argv else 0
    print(f"  ✓ {len(CASES)} 条命令全部退出 0，且输出无未渲染 markdown")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
