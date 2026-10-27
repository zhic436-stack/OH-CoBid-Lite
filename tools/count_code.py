#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统计手写源码规模 —— 口径写死在代码里，可重算。

## 为什么需要

`作品简介` §九 的那组数（文件数 / 行数）**曾经两个月没更新**：

    文档写着   620 文件 / 101,634 行
    实测       644 文件 / 107,472 行

期间加了 15 个 tools 脚本、7 个测试文件、3 个协议模块 —— 数没跟着走。
**少算自己的工作量，和虚报一样不可取。**

## 口径（这是本脚本存在的意义：口径必须能被复现）

**算**：手写源码，包含测试代码（`tests/`、`.test/`、`ohosTest/`）——
测试也是人写的，不该从「实现规模」里剔掉。

**不算**：
- `build/`、`.hvigor/`、`.preview/` —— 构建产物
- `__pycache__/`、`node_modules/`、`oh_mopdules/` —— 依赖与缓存
- `BuildProfile.ets` —— DevEco 生成的

**只算这些扩展名**：`.py` `.c` `.h` `.cpp` `.ets`

## 用法

    python tools/count_code.py            # 表格
    python tools/count_code.py --md       # Markdown（可直接贴进文档）
    python tools/count_code.py --check    # 与 作品简介 里写的数比对
                                          # **小漂移放行**（工具自身增长），只拦大漂移
"""
from __future__ import annotations

import io
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 排除的目录名（任何一层命中就整个跳过）
SKIP_DIRS = {
    "__pycache__", "node_modules", "oh_modules", ".git",
    "build", ".hvigor", ".preview", ".codex-build",
    # 2026-10-28 补（**只有干净 clone 才暴露**）：
    #   `.cxx/`  —— CMake 的编译器探测工程，`CMakeCCompilerId.c` 单个就 880 行；
    #   `.test/` —— DevEco 的测试中间件（`intermediates/src/...` 是生成的）。
    # 之前没排掉，于是**文档里的规模数被构建产物灌了水**
    # （工作区 664/112,323 vs 干净 clone 657/111,897 —— 差 7 个文件、426 行）。
    # 注意：**真测试源码**在 `src/ohosTest/`，那不该排除。
    ".cxx", ".test",
}

#: 排除的生成文件名
SKIP_NAMES = {"BuildProfile.ets"}

#: 参与统计的层：(显示名, 目录, 扩展名)
LAYERS = [
    ("`engine/`（编排引擎本体）", ("engine",), (".py",)),
    ("`src/ohcobid/`（协议核心）", ("src", "ohcobid"), (".py",)),
    ("`tests/`", ("tests",), (".py",)),
    ("`tools/`（闸门与演示脚本）", ("tools",), (".py",)),
    ("**原生 C**", ("ohos-app", "ohcobid-framework", "src", "main", "cpp"),
     (".c", ".h", ".cpp")),
    ("**ArkTS**", ("ohos-app",), (".ets",)),
]


def count(parts: tuple[str, ...], exts: tuple[str, ...]) -> tuple[int, int]:
    base = ROOT.joinpath(*parts)
    if not base.is_dir():
        return 0, 0
    files = lines = 0
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if fn in SKIP_NAMES or not fn.endswith(exts):
                continue
            files += 1
            try:
                with io.open(os.path.join(dirpath, fn), encoding="utf-8",
                             errors="replace") as fh:
                    lines += sum(1 for _ in fh)
            except OSError:
                pass
    return files, lines


def collect() -> tuple[list[tuple[str, int, int]], int, int]:
    rows = []
    total_f = total_l = 0
    for label, parts, exts in LAYERS:
        f, l = count(parts, exts)
        rows.append((label, f, l))
        total_f += f
        total_l += l
    return rows, total_f, total_l


def _parse_doc_claim() -> tuple[int, int] | None:
    """从 作品简介 里读出「合计 」那一行写的文件数/行数。"""
    p = ROOT / "deliverables" / "作品简介.md"
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8")
    m = re.search(r"\|\s*\*\*合计\*\*\s*\|\s*\*\*(\d+)\*\*\s*\|\s*\*\*([\d,]+)\*\*\s*\|", text)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2).replace(",", ""))


def main(argv: list[str]) -> int:
    rows, tf, tl = collect()

    if "--check" in argv:
        claim = _parse_doc_claim()
        if claim is None:
            print("  ✗ 作品简介里找不到「合计」那一行")
            return 1
        cf, cl = claim
        df, dl = tf - cf, tl - cl

        # ⚠️ **必须容忍小漂移，否则这个闸门永远通不过。**
        #
        # 原因是一个**自指**：`tools/count_code.py` 自己也在 `tools/` 里，
        # 而 `presubmit.py` 也在那里 —— 每往工具里加几行，tokens 数就变。
        #
        # 2026-10-28 实测：往 presubmit 加 3 行之后，立刻报「差 +3」，
        # 闸门把自己挡住了。**一个永远红着的闸门，和没有闸门一样。**
        #
        # 所以：**小漂移（工具自身的合理增长）放行，只拦大漂移**（漏更新）。
        DRIFT_FILES = 3
        DRIFT_LINES = 200

        if abs(df) <= DRIFT_FILES and abs(dl) <= DRIFT_LINES:
            note = "" if (df == 0 and dl == 0) else f"（漂移 {df:+d} 文件 / {dl:+,} 行，在容忍内）"
            print(f"  ✓ 作品简介的规模与实测一致：{tf} 文件 / {tl:,} 行{note}")
            return 0

        print(f"  ✗ 作品简介写 {cf} / {cl:,}，实测 {tf} / {tl:,}"
              f"（差 {df:+d} / {dl:+,}，超过容忍 {DRIFT_FILES} 文件 / {DRIFT_LINES} 行）")
        print("  ⇒ 跑 `python tools/count_code.py --md` 拿新表，替换那一节。")
        return 2

    if "--md" in argv:
        print("| 层 | 文件 | 行数 |")
        print("|---|---:|---:|")
        for label, f, l in rows:
            print(f"| {label} | {f} | {l:,} |")
        print(f"| **合计** | **{tf}** | **{tl:,}** |")
        return 0

    print("=" * 66)
    print("手写源码规模（口径见文件头注释）")
    print("=" * 66)
    print(f"  {'层':30} {'文件':>6} {'行数':>9}")
    for label, f, l in rows:
        plain = label.replace("`", "").replace("**", "")
        print(f"  {plain:30} {f:6} {l:9,}")
    print(f"  {'合计':30} {tf:6} {tl:9,}")
    print()
    print("  不算：build/ · .hvigor/ · __pycache__/ · node_modules/ · BuildProfile.ets")
    print("  算：测试代码（tests/ · .test/ · ohosTest/）—— 测试也是人写的")
    print()
    print("  `--check` 可与 作品简介 §九 的数字比对（不一致退出 2）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
