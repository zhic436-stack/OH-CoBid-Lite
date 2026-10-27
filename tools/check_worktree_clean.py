#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跑闸门时，工作区里不该有**未跟踪的源文件**。

## 这条闸门是三次踩坑之后加的

同一类错误在最近几轮出现了三次：

| 轮 | 闸门验的 | 与「评委 clone 下来看到的」差在哪 |
|---|---|---|
| 58 | 实现规模 vs 工作区 | 工作区有 `.cxx`/`.test` 构建产物 |
| 61 | 规模分母 vs 工作区 | 同上（只挡了清单没挡原因） |
| 69 | 文档路径 vs 工作区 | `*.log` 把证据日志挡在仓库外 |

**三次的根因是同一个**：闸门读文件系统，而文件系统里有些东西**不在仓库里**。
逐条给每个闸门加「git 跟踪检查」是补丁；**真正的修法是让这件事被一条闸门盯着**。

## 它查什么

`git status` 里，**未跟踪的、扩展名会参与闸门判定**的文件：

    .py .ets .c .h .cpp .md .json .log .pptx .hap

`--ignored=no` 只看未跟踪（不是被忽略的）—— 被忽略的构建产物本来就不该进仓库，
`count_code` 已经在自己的 `SKIP_DIRS` 里处理了。

## 为什么要报「未跟踪」而不是只报「修改」

**已修改但已跟踪的文件没问题** —— 那是正常的开发中间态，
`git diff` 能看到，提交时会一起走。

**未跟踪的文件才是陷阱**：它让本机闸门看到评委看不到的东西。
上一轮那个 `.log` 就是这样：本机 ✓、clone ✗。

## 用法

    python tools/check_worktree_clean.py
    python tools/check_worktree_clean.py --strict
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 这些扩展名会参与闸门判定（规模数 / 路径 / 链接 / 计数 / 交付件）
WATCHED = {".py", ".ets", ".c", ".h", ".cpp", ".md", ".json", ".log", ".pptx", ".hap", ".mjs"}

#: 允许存在但不必提交的（跑测试生成的缓存）
ALLOW_NAMES = {".pytest_cache", "__pycache__"}


def main(argv: list[str]) -> int:
    print("=" * 74)
    print("工作区：有没有未跟踪的源文件（本机会看到、评委看不到）")
    print("=" * 74)

    if shutil.which("git") is None or not (ROOT / ".git").exists():
        print("  · 没有 git 或不是仓库 —— 跳过（本检查只对仓库有意义）")
        return 0

    proc = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        print(f"  ✗ git status 失败：{proc.stderr[:200]}")
        return 1

    offenders: list[str] = []
    for line in proc.stdout.splitlines():
        # 未跟踪：以 `??` 开头
        if not line.startswith("??"):
            continue
        path = line[3:].strip().strip('"')
        if any(name in path for name in ALLOW_NAMES):
            continue
        if Path(path).suffix.lower() not in WATCHED:
            continue
        offenders.append(path)

    if offenders:
        print(f"  ✗ {len(offenders)} 个未跟踪的源文件：")
        for p in offenders:
            print(f"    · {p}")
        print()
        print("  ⇒ 它们会参与闸门判定，但**不在仓库里**。后果是：")
        print("     本机跑闸门全绿，评委 clone 下来红（或者数不一样）。")
        print("     处理：提交它们，或删掉；确认是产物的加进 `.gitignore`。")
        return 2 if "--strict" in argv else 0

    print("  ✓ 没有未跟踪的源文件 —— 本机看到的和评委 clone 到的是同一份")
    print()
    print("  局限：")
    print("    · 只看**未跟踪**；已跟踪但改到一半的文件不算问题（提交时会一起走）")
    print("    · 被 `.gitignore` 忽略的构建产物不报（`count_code` 有自己的 SKIP_DIRS）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
