# -*- coding: utf-8 -*-
"""**检查器引用的输入文件，必须真的存在。**

## 为什么

2026-11-05 发现两类「静默失效」：

1. `check_pitch_timing.py` 的 `PITCH = ROOT / "docs" / "PITCH-5MIN.md"` ——
   那份讲稿其实早在 `e673a29` 就被挪进 `docs/process/prep/` 了，路径没跟着改。
   于是这条检查**一直走「跳过」分支，从来没真的检查过讲稿**，
   而输出里写的是「跳过（找不到 …）」，看起来像「本来就没这个文件」。

2. 另有 4 个检查器把路径写在一个列表里（`INPUTS` / `CROSS_REF_DOCS` / …），
   文件不存在时那段就**静默地不扫**，退出码还是 0。
   `verify_headline_numbers.py` 更直接：`if a.is_file() and b.is_file():`
   —— 文件没了，整条检查消失，没有任何提示。

**一道「找不到文件就不查」的闸门，和没有这道闸门是一样的。**
更糟的是它还会报绿，让人以为查过了。

## 判定

扫 `tools/` 下的检查器，抓形如 `ROOT / "docs" / "x.md"` 的路径常量，
逐条验证是否存在。缺失就红。

**「本来就可能有、也可能没有」的文件**（如 `engine/.env`）登记在 `OPTIONAL`。

退出码：0 = 全部存在；2 = 有缺失（`--strict` 下）。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 允许「不存在」的输入 —— 它们是通过环境或用户自备的，不在仓库里。
#: 加东西进来要写清理由，别把真问题塞进来。
OPTIONAL = {
    # 引擎侧测试要真实模型凭据，本仓库不带
    "engine/.env",
    # 原项目 CoBid-Desk 的源码，见 engine/README.md
    "engine/.project_memory/WORKLOG.md",
}

#: `ROOT / "a" / "b.md"` 这种链式字面量
#: **`ROOT` 前面不能紧贴字母** —— 否则 `EVIDENCE_ROOT / "citations.json"` 会被
#: 当成 `ROOT / "citations.json"`，那是另一个根，报出来的路径根本不存在。
CHAIN = re.compile(r'(?<![A-Za-z_])ROOT\s*/\s*((?:"[^"]+"\s*/\s*)*"[^"]+")\s*$', re.M)


def _checkers() -> list[Path]:
    r = subprocess.run(
        ["git", "ls-files", "-z", "tools/check_*.py", "tools/verify_*.py"],
        cwd=ROOT, capture_output=True,
    )
    return [ROOT / p.decode("utf-8") for p in r.stdout.split(b"\x00") if p]


def scan() -> tuple[list[tuple[str, int, str, str]], int]:
    """返回 (缺失清单, 检查过的路径数)。"""
    missing: list[tuple[str, int, str, str]] = []
    checked = 0
    for p in _checkers():
        rel = p.relative_to(ROOT).as_posix()
        try:
            lines = p.read_text(encoding="utf-8", errors="ignore").split("\n")
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            m = CHAIN.search(line)
            if not m:
                continue
            parts = re.findall(r'"([^"]+)"', m.group(1))
            if not parts:
                continue
            # 只关心带扩展名的具体文件；目录（如 ROOT / "docs"）跳过
            if "." not in parts[-1]:
                continue
            target = "/".join(parts)
            if target in OPTIONAL:
                continue
            checked += 1
            if not (ROOT.joinpath(*parts)).exists():
                missing.append((rel, i, target, line.strip()[:80]))
    return missing, checked


def main(argv: list[str]) -> int:
    strict = "--strict" in argv
    missing, checked = scan()
    print(f"  检查器输入路径：验证了 {checked} 条")
    if not missing:
        print("  ✓ 所有被检查器引用的文件都存在 —— 没有「找不到就不查」的静默跳过")
        return 0
    print(f"  ✗ {len(missing)} 条路径不存在（这些检查正在静默跳过）：")
    for rel, ln, target, src in missing:
        print(f"    {rel}:{ln}  →  {target}")
        print(f"        源码：{src}")
    print()
    print("  ⇒ 改路径，或确认它真的可选（是的话登记到 OPTIONAL 并写清理由）。")
    return 2 if strict else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
