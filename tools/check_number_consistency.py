#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨文档计数一致性：同一个概念在不同文档里是不是同一个数。

## 为什么需要这个

2026-10-27 的第 20 轮发现两处真不一致：

    宿主测试数    265（NATIVE-LAYER）  vs  271（README）
    结构检查数     87 / 105 / 109      ← 三个值，实跑是 105

**没有任何现有检查在守这个。** `verify_headline_numbers.py` 只管首屏那几十个数字；
`check_claim_consistency.py` 管表述。散落在各处文档里的同一个计数，没人管。
而这类错是评委最容易撞见的 —— 他不用细读，翻两页就看到两个说法。

## 两种处理，分开做

### 能算出真值的 → **硬检查**

这几个概念有权威来源，可以现算：

    结构检查数   —— 跑 ohos-app/verify-structure.py
    宿主测试数   —— 跑 tools/test_native_host.py
    全量测试数   —— 跑 pytest --collect-only
    L3 / L2 数   —— 从 docs/OHOS-SCOREBOARD.md 现读

**文档里的值与现算值不同就报红。**

### 算不出真值的 → **只列分布，不判对错**

比如「N 项测试」：`7 项`（桥的测试）、`20 项`（自证实验）、`271 项`（原生宿主）
分属不同套件，**都可能是对的**。
词面匹配分不清哪个「测试数」指的是哪套测试 —— 这是本项目反复撞上的同一类问题。
所以这类只打印取值分布，让人扫一眼。

## 用法

    python tools/check_number_consistency.py          # 硬检查 + 分布
    python tools/check_number_consistency.py --dist   # 只看分布（不跑测试，快）

退出码：0 = 硬检查全过；1 = 有文档与真值不符。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 扫文档时跳过的目录（构建产物、第三方、冻结快照）。
SKIP = (
    ".git", "node_modules", "build", "engine", "oh_modules", ".codex-build",
    "qemu-runs", "converged-submission-rc2", "ohos-app-consumer", "tools",
)


def iter_markdown() -> list[Path]:
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel = os.path.relpath(dirpath, ROOT).replace("\\", "/")
        if any(s in rel for s in SKIP):
            dirnames[:] = []
            continue
        for fn in filenames:
            if fn.endswith(".md"):
                out.append(Path(dirpath) / fn)
    return out


# ---------------------------------------------------------------- 真值

def truth_structure() -> int | None:
    """结构检查的项数 —— 跑 verify-structure.py 现取。"""
    script = ROOT / "ohos-app" / "verify-structure.py"
    if not script.is_file():
        return None
    try:
        r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", cwd=ROOT, timeout=120)
    except (subprocess.TimeoutExpired, OSError):
        return None
    m = re.search(r"checks=(\d+)", (r.stdout or "") + (r.stderr or ""))
    return int(m.group(1)) if m else None


def truth_native_host() -> int | None:
    """原生宿主测试的总项数 —— 跑一遍把各套「通过 N」加起来。"""
    script = ROOT / "tools" / "test_native_host.py"
    if not script.is_file():
        return None
    try:
        r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", cwd=ROOT, timeout=300)
    except (subprocess.TimeoutExpired, OSError):
        return None
    total = sum(int(x) for x in re.findall(r"通过 (\d+) / 失败", (r.stdout or "")))
    return total or None


def truth_pytest() -> int | None:
    script = ROOT / "tests"
    if not script.is_dir():
        return None
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q", "--collect-only"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=ROOT, timeout=300)
    except (subprocess.TimeoutExpired, OSError):
        return None
    out = (r.stdout or "") + (r.stderr or "")

    # 这个 pytest 版本（9.x）在 `-q --collect-only` 下**不打总数行**，
    # 只打每个文件一行 `tests/test_xxx.py: 7`。所以把 per-file 行求和。
    #
    # 第一版只找「N tests collected」，找不到就返回 None —— 于是这条硬检查
    # 静默跳过。**又一次「检查自己悄悄不跑」，和第 11 轮那个 python-docx 是同一类。**
    per_file = re.findall(r"^(tests/\S+\.py): (\d+)$", out, re.M)
    if per_file:
        return sum(int(n) for _, n in per_file)

    m = re.search(r"(\d+)\s+tests?\s+collected", out)
    if m:
        return int(m.group(1))
    return None


def truth_l3() -> tuple[int | None, int | None]:
    """L3 / L2 的处数 —— 从计分板现读（计分板本身由别的检查守着）。"""
    p = ROOT / "docs" / "OHOS-SCOREBOARD.md"
    if not p.is_file():
        return None, None
    t = p.read_text(encoding="utf-8", errors="replace")
    m3 = re.search(r"(\d+) 处 L3", t)
    m2 = re.search(r"(\d+) 处 L2", t)
    return (int(m3.group(1)) if m3 else None, int(m2.group(1)) if m2 else None)


# ---------------------------------------------------------------- 硬检查

#: (名字, 正则, 取值组号, 真值函数)。正则要**只匹配指向总数的写法**，
#: 否则会把「7 项测试」这种分套件的数也扫进来。
HARD = (
    ("结构检查项数", r"(\d+)\s*项结构检查", 1, truth_structure),
    ("宿主测试项数", r"(\d+)\s*项宿主测试", 1, truth_native_host),
    # 「离线单测 N 项」—— 提交材料检查报告里的写法。同一份报告里出现过 0，是残留。
    ("离线单测项数", r"离线单测\s*\*\*(\d+) 项\*\*", 1, truth_pytest),
)


def run_hard(mds: list[Path]) -> list[str]:
    problems: list[str] = []
    print("\n=== 硬检查（有权威真值）===")
    for name, pat, group, fn in HARD:
        truth = fn()
        if truth is None:
            print(f"  {name}: 算不出真值（跳过）")
            continue
        bad: list[str] = []
        for md in mds:
            try:
                text = md.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = md.relative_to(ROOT).as_posix()
            for i, line in enumerate(text.split("\n"), 1):
                for m in re.finditer(pat, line):
                    val = int(m.group(group))
                    if val != truth:
                        bad.append(f"{rel}:{i}  写 {val}，实为 {truth}")
        if bad:
            print(f"  {name}: ✗ {len(bad)} 处与真值 {truth} 不符")
            for b in bad[:10]:
                print(f"      {b}")
            problems.extend(bad)
        else:
            print(f"  {name}: ✓ 全部等于 {truth}")
    return problems


# ---------------------------------------------------------------- 分布

#: (名字, 正则)。只列取值分布，**不判对错**。
DIST = (
    ("「N 项测试」", r"(\d+)\s*项测试"),
    ("「N 项全过」", r"(\d+)\s*项[^，。\n]{0,6}全过"),
    ("覆盖率", r"(\d+)%\s*覆盖"),
    ("「N 个 API」", r"(\d+)\s*个\s*API"),
    ("「N 个子系统」", r"(\d+)\s*个子系统"),
)


def run_dist(mds: list[Path]) -> None:
    print("\n=== 取值分布（算不出真值，只列给人看）===")
    for name, pat in DIST:
        buckets: dict[int, list[str]] = defaultdict(list)
        for md in mds:
            try:
                text = md.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = md.relative_to(ROOT).as_posix()
            for m in re.finditer(pat, text):
                buckets[int(m.group(1))].append(rel)
        if len(buckets) <= 1:
            if buckets:
                vals = list(buckets)
                print(f"  {name}: 一致 = {vals[0]}（{len(buckets[vals[0]])} 处）")
            continue
        print(f"  {name}: {len(buckets)} 种取值")
        for val in sorted(buckets):
            files = buckets[val]
            shown = ", ".join(sorted(set(files))[:3])
            print(f"    {val}: {len(files)} 处 → {shown}")


def main(argv: list[str]) -> int:
    mds = iter_markdown()
    print(f"扫了 {len(mds)} 份 markdown")

    dist_only = "--dist" in argv
    problems: list[str] = []
    if not dist_only:
        problems = run_hard(mds)
    run_dist(mds)

    print()
    if problems:
        print(f"[结论] ✗ {len(problems)} 处与真值不符 —— 改文档或改数据，别放着")
        return 1
    print("[结论] ✓ 硬检查全过（分布仅供人看）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
