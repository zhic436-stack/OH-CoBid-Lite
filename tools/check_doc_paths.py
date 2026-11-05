#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档里反引号写的**仓库内路径**，真的存在吗？

## 这个闸门怎么来的（2026-10-28）

`check_links.py` 查 `[文字](链接)` 形式；`check_doc_commands.py` 查 `python tools/*.py`。
但文档里绝大多数路径是**反引号里的裸路径**：

    `src/ohcobid/llm/openai_compatible.py`
    `results/h20-13_16-s1/e2e_tasks/hard_lin_03_...json`

这两类之前**没有任何闸门查**。手扫一遍抓到 5 处真错：

| 文档写的 | 实际 |
|---|---|
| `src/ohcobid/clients/openai_compatible.py` | 在 `llm/` 不在 `clients/` |
| `results/l4-dsoftbus-formal-20261006.json/l3-report.json` | 一个路径被拼成了两段 |
| `results/h20-1_4-s1/.../hard_lin_03_...` | `hard_lin_03` 在 `13_16` 分片里 |
| `ohos-app/entry/.../common/DSoftBusGateway.ets` | 后来移进框架模块 |
| `results/family-dimension.json` | **从未产出过**（已改成明说） |

**⇒ 文档让人去核，路径就得是对的。** 指错了比不指更糟 —— 读者点开是空的。

## 豁免表（显式，不是静默忽略）

有两类路径**故意不在本仓库**：

1. **历史记录引用了别的代码树**（`converged-submission-rc2` 那次 run 产出的
   `src/cli.py` / `tests/test_cli.py` / planner 记录）；
2. **更正说明里引用「以前那个路径」**（为了说清「它现在不在这儿了」）。

这两类写进 `ALLOW`，**每条都带理由**，并在输出里列出来 —— 豁免是可见的，不是偷偷跳过。

## 用法

    python tools/check_doc_paths.py
    python tools/check_doc_paths.py --strict
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: 反引号里的仓库内路径（顶层目录白名单 + 扩展名）
PATH_RE = re.compile(
    r"`((?:results|datasets|adapters|engine|ohos-app|src|tests|docs|deliverables|tools)"
    r"/[A-Za-z0-9_\-./]+\.[A-Za-z0-9]{1,6})`"
)

#: **不在反引号里**的仓库内路径（正文、表格、代码块）。
#: 与 `PATH_RE` 的区别：那个要求整串被反引号包住，这个只看开头像不像仓库内路径。
BODY_PATH_RE = re.compile(
    r"(?<![`\w/\\])("
    r"(?:results|datasets|adapters|engine|ohos-app|src|tests|docs|deliverables|tools)"
    r"/[A-Za-z0-9_.\-/\u4e00-\u9fff]*\.[A-Za-z0-9]{1,6})"
)

#: 过期的工作区绝对路径（仓库改名/搬家后最容易烂的一种）。
#: 2026-10-28：视频脚本里写着 `cd D:\OH-CoBid`（少了 `-Lite`），
#: 照着敲第一行就失败 —— 而 `check_doc_paths` 只查仓库内相对路径，管不到它。
STALE_ABS = ("D:\\OH-CoBid",)   # 前缀匹配；`OH-CoBid-Lite` 不算

# **递归**扫（2026-10-31 起 docs 分了四层）—— 只 glob 顶层会漏掉移进子目录的文档
SCAN = [ROOT / "README.md"] + sorted((ROOT / "deliverables").glob("*.md")) + sorted(
    (ROOT / "docs").rglob("*.md")
)

#: 故意不在本仓库的路径 —— **每条都要写清为什么**。
#: 输出里会把这张表列出来，免得「豁免」变成「不查」。
ALLOW: dict[str, str] = {
    "src/cli.py":
        "历史记录：那是 converged-submission-rc2 那次 run 在另一棵树里产出的文件，"
        "docs 引用的是当时的 git 日志，不是本仓库的路径",
    "tests/test_cli.py":
        "同上 —— converged-submission-rc2 那次 run 的交付物，不是本仓库的",
    "results/phase3a-engineering-closure/planner-raw-persistence-proof.json":
        "同上 —— planner 那次的运行记录，本仓库没有这个目录",
    "results/family-dimension.json":
        "更正说明里引用「这份文件从未产出」—— 指名道姓写它不存在，才是这个更正的意思",
    "tools/run_e2e.py":
        "更正说明里引用「这条命令以前写着、但它不存在」—— 引用本身就是内容",
    "ohos-app/entry/src/main/ets/common/DSoftBusGateway.ets":
        "更正说明里引用「它以前在这儿」—— 用它来说明「现在已经不在了」，"
        "引用本身就是要点，不能删",
}


def main(argv: list[str]) -> int:
    bad: dict[str, set[str]] = {}
    allowed_hit: set[str] = set()

    for fp in SCAN:
        if not fp.is_file():
            continue
        try:
            text = fp.read_text(encoding="utf-8")
        except OSError:
            continue
        rel = fp.relative_to(ROOT).as_posix()
        for m in PATH_RE.finditer(text):
            p = m.group(1)
            if "..." in p:
                continue                      # 占位符，不是路径
            exists = (
                bool(list(glob.glob(str(ROOT / p)))) if "*" in p
                else (ROOT / p.replace("/", os.sep)).exists()
            )
            if exists:
                continue
            if p in ALLOW:
                allowed_hit.add(p)
                continue
            bad.setdefault(p, set()).add(rel)

    # ---- 第二遍：**不在反引号里**的仓库内路径 ----
    #
    # 2026-11-05 加：`converged-submission-rc2/` 那件事就是这么漏掉的 ——
    # 12 份文档提它，写法是下标、代码块、表格，都不是 `反引号` 形式，
    # 第一遍一条都没查到。其中一条还是 `Get-Content <不存在的路径>`，照敲必报错。
    #
    # **只查「像文件」的**（带扩展名），并且跳过三类已知的非引用：
    #   1. glob 前缀（`results/h20-` 这种，以 `-` 或 `/` 结尾）
    #   2. `__pycache__` 与 `.pyc`（构建产物）
    #   3. 已知的「要创建」输出目录（见 CREATED）
    CREATED = (
        "results/repro-", "results/unans-", "deliverables/evidence/",
        # **构建产物**：hvigor 编译后才出现，仓库里没有。
        # 2026-11-07 干净 clone 验证时抓到的 —— 我本机因为构建过所以有，
        # clone 里没有，于是这个闸门**本机绿、clone 红**。
        # 这正是「验的是我的工作区，不是我要交付的东西」那个老毛病。
        "ohos-app/entry/build/",
    )
    body_bad: dict[str, set[str]] = {}
    for fp in SCAN:
        if not fp.is_file():
            continue
        try:
            raw = fp.read_text(encoding="utf-8")
        except OSError:
            continue
        rel = fp.relative_to(ROOT).as_posix()
        # 去掉行内反引号与 markdown 链接目标；**代码块保留**（命令里的路径最容易烂）
        body = re.sub(r"`[^`\n]*`", "", raw)
        body = re.sub(r"\]\([^)]*\)", "]", body)
        # **跳过目录树示意图**（`├──` / `└──` / `│` 那些行）——
        # 那里的路径是相对图上某个父目录的，不是仓库内路径。
        body = "\n".join(
            line for line in body.split("\n")
            if not any(ch in line for ch in ("├──", "└──", "│"))
        )
        for m in BODY_PATH_RE.finditer(body):
            cand = m.group(1).rstrip("。，、；：）)]\"'")
            if not cand or cand.endswith(("/", "-")):
                continue
            if "__pycache__" in cand or cand.endswith(".pyc"):
                continue
            if any(cand.startswith(x) for x in CREATED):
                continue
            if "*" in cand or "..." in cand:
                continue
            if (ROOT / cand.replace("/", os.sep)).exists():
                continue
            if cand in ALLOW:
                allowed_hit.add(cand)
                continue
            body_bad.setdefault(cand, set()).add(rel)

    print("=" * 76)
    print("文档里反引号写的仓库内路径：存在吗")
    print("=" * 76)
    print(f"  扫了 {sum(1 for f in SCAN if f.is_file())} 份文档")
    print(f"  豁免 {len(ALLOW)} 条（历史记录 / 更正引用，见下）")

    if allowed_hit:
        print()
        print("  本次用到豁免的：")
        for p in sorted(allowed_hit):
            print(f"    · {p}")
            print(f"      理由：{ALLOW[p]}")

    # ---- 存在但**没进仓库**：本机绿、评委 clone 下来红 ----
    #
    # 2026-10-28 干净 clone 验证时踩到的：`docs/evidence/ohos-build-20261025.log`
    # 在磁盘上存在，`*.log` 却把它挡在仓库外。于是**本机闸门说 ✓，clone 里说 ✗** ——
    # 这个闸门验的是我的工作区，不是我要交付的东西。
    #
    # 对照 `tests/test_code_scale_denominator.py::test_every_counted_file_is_git_tracked`
    # （那个管规模数的分母）。这里是同一类守卫，管文档引用的路径。
    untracked: dict[str, set[str]] = {}
    if shutil.which("git") and (ROOT / ".git").exists():
        proc = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        if proc.returncode == 0:
            tracked = {ln.strip() for ln in proc.stdout.splitlines() if ln.strip()}
            for fp in SCAN:
                if not fp.is_file():
                    continue
                try:
                    text = fp.read_text(encoding="utf-8")
                except OSError:
                    continue
                rel = fp.relative_to(ROOT).as_posix()
                for m in PATH_RE.finditer(text):
                    cited = m.group(1)
                    if "*" in cited or "..." in cited:
                        continue
                    if cited in ALLOW:
                        continue
                    if (ROOT / cited).exists() and cited not in tracked:
                        untracked.setdefault(cited, set()).add(rel)

    # ---- 过期的工作区绝对路径 ----
    stale_abs: dict[str, set[str]] = {}
    for fp in SCAN:
        if not fp.is_file():
            continue
        try:
            text = fp.read_text(encoding="utf-8")
        except OSError:
            continue
        rel = fp.relative_to(ROOT).as_posix()
        for line in text.splitlines():
            # **不要把循环变量叫 `bad`** —— 外层那个 `bad` 是 dict，会被遮蔽。
            # 2026-10-28 自己写出来、自己跑崩了一次（TypeError: string indices...）。
            for stale in STALE_ABS:
                # 命中前缀，但后面不能紧跟 `-`（`OH-CoBid-Lite` 是当前仓库）
                idx = line.find(stale)
                while idx >= 0:
                    nxt = line[idx + len(stale):idx + len(stale) + 1]
                    if nxt != "-":
                        stale_abs.setdefault(stale, set()).add(rel)
                        break
                    idx = line.find(stale, idx + 1)

    print()
    if untracked:
        print(f"  ✗ {len(untracked)} 条路径**存在但没进仓库**（本机绿、clone 红）：")
        for pth in sorted(untracked):
            print(f"    · {pth}")
            for w in sorted(untracked[pth])[:2]:
                print(f"        被 {w} 引用")
        print()
        print("  ⇒ 常见原因：`.gitignore` 把它挡了（比如 `*.log`）。")
        print("     证据文件被静默排除，会出现「本机看着在、评委 clone 下来没有」。")

    print()
    if body_bad:
        print(f"  ✗ {len(body_bad)} 条**不在反引号里**的路径不存在：")
        for p in sorted(body_bad):
            print(f"    · {p}")
            for w in sorted(body_bad[p])[:2]:
                print(f"        出现在 {w}")
        print()
        print("  ⇒ 这类是正文 / 表格 / 代码块里的写法，`PATH_RE` 抓不到。")
        print("     改路径，或改成「不在本仓库」的说明。")
        print()

    if bad or untracked or stale_abs or body_bad:
        if bad:
            print(f"  ✗ {len(bad)} 条路径不存在：")
            for p in sorted(bad):
                print(f"    · {p}")
                for w in sorted(bad[p])[:2]:
                    print(f"        出现在 {w}")
            print()
        print("  ⇒ 两种改法：① 改成真实路径；② 如果那个东西**根本没产出过**，")
        print("     就把话改成「从未产出」，并说明实际用什么替代。")
        return 2 if "--strict" in argv else 0

    print("  ✓ 所有反引号里写的仓库内路径都存在")
    print("  ✓ 正文 / 表格 / 代码块里的仓库内路径也都存在")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
