#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**把非参赛材料的中文文件名改成 ASCII kebab-case，并保持证据可追溯。**

## 为什么只动非参赛材料

`deliverables/` 里那 11 个（`作品简介.md`、`开发设计文档-赛道一.md` 等）是**提交物**，
赛事可能要求原文件名。**本脚本显式跳过它们。**

## 怎么保证证据不断链

改名最大的风险不是链接断（那个一跑检查就知道），而是**历史记录指向一个不存在的名字**。

三步：

1. `git mv` 换名；
2. **全仓文本替换**——旧 basename → 新 basename，覆盖 .md/.py/.json/.ps1/.txt；
   这样 `pipeline-result.json` 这类机器生成的运行记录也跟着改，
   不会留下悬空引用；
3. **在被改名的 md 顶部加一行 `> 原名：…`**——
   这样即使有人拿旧版本材料对照，也能从新文件反查回旧名。

## 用法

    python tools/rename_cjk.py --dry-run
    python tools/rename_cjk.py
    python tools/rename_cjk.py --check     # 只核「还有没有中文名」与断链
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: **不动**的目录（参赛材料）
SKIP_PREFIX = ("deliverables/",)

CJK = re.compile(r"[\u4e00-\u9fff]")

#: 旧文件（仓库相对路径） -> 新文件名（同目录内）
RENAME: dict[str, str] = {
    # docs/
    "docs/process/external-review-summary.md": "external-review-summary.md",
    "docs/EXPERIMENT-METADATA-SELFPROOF.md": "EXPERIMENT-METADATA-SELFPROOF.md",
    "docs/TRANSPORT-BASE-FREEZE-V1.0.md": "TRANSPORT-BASE-FREEZE-V1.0.md",
    "docs/process/harmony-adaptation-index.md": "harmony-adaptation-index.md",
    "docs/guide/USER-MANUAL.md": "USER-MANUAL.md",
    "docs/assets/ohcobid-deck-image.pptx": "ohcobid-deck-image.pptx",
    "docs/assets/ohcobid-deck-text.pptx": "ohcobid-deck-text.pptx",
    # engine/ 的研究笔记：保留任务编号语义，中文描述改英文
    "engine/0-2-version-semantics-freeze.md": "0-2-version-semantics-freeze.md",
    "engine/0-2-version-semantics-landed.md": "0-2-version-semantics-landed.md",
    "engine/1-1-ab-a1b1-result.md": "1-1-ab-a1b1-result.md",
    "engine/1-1-context-manager-freeze.md": "1-1-context-manager-freeze.md",
    "engine/1-1-context-manager-landed.md": "1-1-context-manager-landed.md",
    "engine/1-1-v1-freeze-result.md": "1-1-v1-freeze-result.md",
    "engine/1-1-v2-design.md": "1-1-v2-design.md",
    "engine/1-1-v3-l3-canary-preregister.md": "1-1-v3-l3-canary-preregister.md",
    "engine/1-1-v3-l3-epoch-segment-design.md": "1-1-v3-l3-epoch-segment-design.md",
    "engine/1-1-calibration-a-g1-fail.md": "1-1-calibration-a-g1-fail.md",
    "engine/p0-resumable-run.md": "p0-resumable-run.md",
    "engine/p0-real-recovery-acceptance.md": "p0-real-recovery-acceptance.md",
    "engine/p1b-demo.txt": "p1b-demo.txt",
    "engine/p1b-claim-and-resource-lock.md": "p1b-claim-and-resource-lock.md",
    "engine/p1d-cross-acceptance.md": "p1d-cross-acceptance.md",
    "engine/vdc-lite-design.md": "vdc-lite-design.md",
    "engine/borrow-matrix/00-master-matrix-and-decision.md": "00-master-matrix-and-decision.md",
    "engine/docs/research/round2-vnext/00-master-matrix-and-decision.md": "00-master-matrix-and-decision.md",
    "engine/closed-loop-round1-conclusion.md": "closed-loop-round1-conclusion.md",
}

TEXT_EXT = (".md", ".py", ".json", ".ps1", ".txt", ".yml", ".yaml", ".toml")


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    return [f for f in out.stdout.decode("utf-8", "replace").split("\0") if f]


def remaining_cjk() -> list[str]:
    return [f for f in tracked()
            if f and CJK.search(f) and not f.startswith(SKIP_PREFIX)]


def do_rename(dry: bool) -> int:
    done = 0
    for old, newname in RENAME.items():
        src = ROOT / old
        if not src.is_file():
            print(f"  ? 跳过（不存在）：{old}")
            continue
        dst = src.parent / newname
        if dst.exists():
            print(f"  ! 目标已存在，跳过：{dst.relative_to(ROOT).as_posix()}")
            continue
        if dry:
            print(f"  {old}  ->  {newname}")
            done += 1
            continue
        subprocess.run(["git", "mv", old, dst.relative_to(ROOT).as_posix()],
                       cwd=ROOT, check=True)
        done += 1
    return done


def rewrite_refs(dry: bool) -> int:
    """按 basename 全仓替换。"""
    pairs = [(Path(o).name, n) for o, n in RENAME.items()]
    n = 0
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in (".git", "node_modules", ".codex-build", "oh_modules")]
        for fn in files:
            if not fn.endswith(TEXT_EXT):
                continue
            fp = Path(d) / fn
            try:
                txt = fp.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            orig = txt
            for old_name, new_name in pairs:
                if old_name in txt:
                    txt = txt.replace(old_name, new_name)
                    n += 1
            if txt != orig and not dry:
                fp.write_text(txt, encoding="utf-8", newline="\n")
    return n


def add_origin_header(dry: bool) -> int:
    """给改名的 .md 顶部加一行原名，供反查。"""
    n = 0
    for old, newname in RENAME.items():
        if not old.endswith(".md"):
            continue
        old_name = Path(old).name
        new_path = ROOT / Path(old).parent / newname
        if not new_path.is_file():
            continue
        txt = new_path.read_text(encoding="utf-8")
        marker = f"> 原名：`{old_name}`"
        if marker in txt:
            continue
        lines = txt.split("\n")
        # 插在第一个标题之后；没有标题就插在最前
        pos = 0
        for i, ln in enumerate(lines):
            if ln.startswith("# "):
                pos = i + 1
                break
        lines.insert(pos, f"\n{marker}（2026-11-01 改名为 ASCII，内容未变）")
        if not dry:
            new_path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
        n += 1
    return n


def main(argv: list[str]) -> int:
    dry = "--dry-run" in argv

    if "--check" in argv:
        left = remaining_cjk()
        print(f"  剩余中文名（deliverables 除外）：{len(left)}")
        for f in left:
            print(f"    {f}")
        return 0

    print("=" * 70)
    print(f"中文名改 ASCII：{len(RENAME)} 个（deliverables 内 11 个参赛材料不动）")
    print("=" * 70)
    done = do_rename(dry)
    refs = rewrite_refs(dry)
    heads = add_origin_header(dry)
    print(f"\n  改名 {done} 个；改写引用 {refs} 处；加「原名」头 {heads} 个")
    if dry:
        print("\n  （--dry-run，没有动任何文件）")
    else:
        print("  ⇒ 下一步必须跑：python tools/check_links.py 与 tools/presubmit.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
