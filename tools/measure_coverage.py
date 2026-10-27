#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量测试覆盖率，并核对文档里写的那个数。

## 为什么要单独一个工具

`README` 的评分表里写着「**79% 覆盖**」，而本机实测是 **81%** —— 又一个
「写了但没复算」的数字。这个仓库已经在这一类上栽过多次（版本号、实现规模、单测数）。

**但覆盖率不适合放进 `presubmit`**：它要把整套测试再跑一遍（约 160 s），
会让闸门时间翻倍。所以做成**按需跑**的一条命令，并把测法写进文档，
让它至少是**可复算的**，而不是一个手写的数。

## 用法

    python tools/measure_coverage.py            # 量一次，打印摘要
    python tools/measure_coverage.py --check    # 与 README 里的数比对，不一致退出 2

## 口径

`--source=src/ohcobid`，语句覆盖（statement），**不含** `engine/`（那部分由
`tests/test_experiment_pure_logic.py` 等从外部覆盖，口径不同，不混算）。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

#: 文档里那句话的证据位置
README = ROOT / "README.md"
#: 匹配「**81% 覆盖**」或「**79% 覆盖**」
# 数值可能单独加粗，也可能整段加粗（「27 道闸门 + … + 81% 覆盖」）——
# 所以**不要求紧贴的 `**`**，只认「N% 覆盖」。
COVERAGE_RE = re.compile(r"(\d+)\s*%\s*覆盖")


def measure() -> tuple[int, int, int] | None:
    """返回 `(percent, statements, missing)`；失败返回 None。"""
    run = subprocess.run(
        [PY, "-m", "coverage", "run", "--source=src/ohcobid", "-m", "pytest",
         "tests/", "-q", "--no-header"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")},
    )
    if run.returncode != 0:
        print("  ✗ 跑测试时失败：")
        tail = ((run.stdout or "") + (run.stderr or "")).strip().splitlines()
        for ln in tail[-8:]:
            print("     " + ln)
        return None

    rep = subprocess.run(
        [PY, "-m", "coverage", "report", "--include=src/ohcobid/*"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    m = re.search(r"TOTAL\s+(\d+)\s+(\d+)\s+(\d+)%", rep.stdout or "")
    if not m:
        print("  ✗ 解析覆盖率输出失败：")
        print("     " + (rep.stdout or rep.stderr or "").strip()[-300:])
        return None
    statements, missing, pct = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return pct, statements, missing


def main(argv: list[str]) -> int:
    result = measure()
    if result is None:
        return 1
    pct, statements, missing = result

    print("=" * 66)
    print("覆盖率（语句口径，--source=src/ohcobid）")
    print("=" * 66)
    print(f"  可执行语句 {statements}  未覆盖 {missing}  **覆盖 {pct}%**")
    print()

    if "--check" not in argv:
        print("  提示：`--check` 可与 README 里写的数比对。")
        return 0

    text = README.read_text(encoding="utf-8")
    m = COVERAGE_RE.search(text)
    if not m:
        print("  ✗ README 里找不到「**N% 覆盖**」")
        return 1
    claimed = int(m.group(1))
    if claimed == pct:
        print(f"  ✓ README 写的 {claimed}% 与实测一致")
        return 0
    print(f"  ✗ README 写 {claimed}%，实测 {pct}%")
    print("  ⇒ 改 README，或确认口径变了（`--source` 范围变更也会让数变）。")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
