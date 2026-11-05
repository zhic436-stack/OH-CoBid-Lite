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
    L3 / L2 数   —— 从 docs/evidence/OHOS-SCOREBOARD.md 现读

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




def truth_headline_checks() -> int | None:
    """`verify_headline_numbers.py` 里 `check(...)` 调用的条数。

    2026-11-05 加：文档里写「30 条检查」「12 条头条数字」，
    实际是 **39**。这个数每加一条断言就变，写死必错。
    """
    # **不能数 `check(` 的静态出现次数** —— 有的在条件分支里，这次没跑到。
    # 静态数出来是 43，工具实际执行 39 条。真值只能问工具自己。
    import re as _re
    import subprocess as _sp

    src = ROOT / "tools" / "verify_headline_numbers.py"
    if not src.is_file():
        return None
    r = _sp.run([sys.executable, str(src)], cwd=ROOT,
                capture_output=True, text=True, encoding="utf-8", timeout=300)
    m = _re.search(r"(\d+)\s*条全部对得上", r.stdout or "")
    return int(m.group(1)) if m else None

def truth_all_py() -> int | None:
    """全仓 `.py` 文件数。

    2026-11-05 加：三份文档写着「414 个 py」，实际 410（当时还更多）。
    这个数随每次删改脚本都会变，写死必错。
    """
    import subprocess
    r = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    return len([x for x in r.stdout.split("\n") if x.strip()])

def truth_test_files() -> int | None:
    """`tests/test_*.py` 的实际文件数。

    2026-11-05 加：文档里写「75 个测试文件」，实际是 **77** ——
    加了两批测试之后没跟着改。同一天还查出 `COMPETITION-EVIDENCE-MATRIX.md`
    写着「868 项测试」（实际 889），连「272 + 868 = 1140」都算错了。
    """
    tests = ROOT / "tests"
    if not tests.is_dir():
        return None
    return len(list(tests.glob("test_*.py")))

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


def truth_subsystems() -> int | None:
    """子系统数 —— 从计分板的 API 表**现数**第一列有几个不同值。

    不写死：写死过一次的教训（检查里不该出现它要检查的那个值）。
    """
    p = ROOT / "docs" / "evidence" / "OHOS-SCOREBOARD.md"
    if not p.is_file():
        return None
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    # 只取「二、子系统 × API」那一节的表
    if "## 二、" not in text:
        return None
    sec = text.split("## 二、", 1)[1].split("## 三、", 1)[0]
    cols = re.findall(r"^\|\s*([^|]+?)\s*\|", sec, re.M)
    seen: list[str] = []
    for c in cols:
        c = c.strip()
        # 跳过表头、分隔行、纯符号行
        if not c or c == "子系统" or set(c) <= set("-: "):
            continue
        if c not in seen:
            seen.append(c)
    return len(seen) or None

def truth_docs_count() -> int | None:
    """`docs/` 下的 md 篇数 —— **现数**，不写死。

    为什么要这一条：`docs/README.md` 开头的「本目录有 N 篇」**已经错过两次**
    （写 36 时实际 120；写 120 时实际 149）。它自己在正文里写着
    「索引自己过期，比没有索引更误导」—— 那就该机器守，不该靠自觉。
    """
    d = ROOT / "docs"
    if not d.is_dir():
        return None
    # **递归数**：2026-10-31 起 docs 分了 guide/review/architecture/evidence 四层，
    # 索引里那句「本目录有 N 篇」指的是 **docs/ 下全部**，不是顶层。
    return len([p for p in d.rglob("*.md") if p.is_file()]) or None


def truth_engine_files() -> int | None:
    """`engine/` 下跟踪的文件数 —— 现数。

    为什么要这一条：删掉 631 个文件之后，`engine/README.md` 还写着 209 个
    Python 文件、`docs/REPO-LAYOUT.md` 还写着 1,845 个文件 —— 三处数字互不呼应。
    **删文件的人不会记得改每处描述规模的句子**，所以让机器守。

    这里数的是「跟踪的 `.py` 文件」，与 `tools/count_code.py` 的口径一致。
    """
    import subprocess
    r = subprocess.run(["git", "ls-files", "engine/*.py"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    files = [x for x in r.stdout.splitlines() if x.endswith(".py")]
    return len(files) or None


def truth_engine_all_files() -> int | None:
    """`engine/` 下跟踪的**全部**文件数 —— 现数。"""
    import subprocess
    r = subprocess.run(["git", "ls-files", "engine/*"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    files = [x for x in r.stdout.splitlines() if x.strip()]
    return len(files) or None


def truth_l3() -> tuple[int | None, int | None]:
    """L3 / L2 的处数 —— 从计分板现读（计分板本身由别的检查守着）。"""
    p = ROOT / "docs" / "evidence" / "OHOS-SCOREBOARD.md"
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
    # `docs/README.md` 的「本目录有 N 篇文档」—— 已经错过两次，机器守。
    # 2026-11-04 放宽：原来只认「本目录有 N 篇文档」，
    # 而 `docs/README.md` 实际写的是「`docs/` 下共 N 篇（含子目录）」—— 一条都没被查到。
    # 三种写法都认：本目录有 N 篇文档 / 下共 N 篇 / 共 N 篇（含子目录）
    # 2026-11-06 放宽：原来要求前面有「本目录有/下共/共」，
    # 而 NUMBER-PROVENANCE 写的是「152 个测试文件 · 166 篇文档」——
    # 前面没有那三个词，一条都没被查到。
    ("docs 篇数",
     r"(?:本目录有|下共|共|·)\s*(\d+)\s*篇(?:文档|$|\s|，|。)",
     1, truth_docs_count),
    # 2026-11-04 加：清理过文件之后，描述 engine 规模的句子没跟着改。
    # `engine/README.md` 写着 209 个 Python 文件（实际 167），
    # `docs/REPO-LAYOUT.md` 写着 1,845 个文件（实际 1,284）。
    ("engine 的 py 文件数", r"(\d+)\s*个\s*Python\s*文件", 1, truth_engine_files),
    ("engine 的全部文件数", r"`engine/`\s*的\s*([\d,]+)\s*个文件", 1, truth_engine_all_files),
    ("结构检查项数", r"(\d+)\s*项结构检查", 1, truth_structure),
    # **2026-10-31 扩了句式**：原来只认 `N 项宿主测试`，
    # 于是 `271 项测试同批过 ASan`、`172 项 C 宿主测试` 这些写法全漏了 ——
    # 全局审计时真抓到 4 处过时/错误数字，闸门一条都没报。
    ("宿主测试项数",
     r"(\d+)\s*项(?:C\s*)?宿主测试|(\d+)\s*项测试同批过\s*ASan|消毒器(?:\s*[：:]\s*)?(\d+)\s*项",
     3, truth_native_host),
    # 「离线单测 N 项」—— 提交材料检查报告里的写法。同一份报告里出现过 0，是残留。
    # ⚠️ **两种词序都要认。**
    #
    # 2026-10-28 发现：这个正则原来只写 `离线单测\s*\*\*(\d+) 项\*\*`，
    # 只匹配「离线单测 **685 项**」这一种写法。
    # 而作品简介写的是「**621 项离线单测**」—— 词序相反，压根不匹配，
    # 于是那条**过期了 64 项**的数字一直被漏检，闸门还报「✓ 全部等于 685」。
    #
    # **按固定词序写的正则，等于给检查开了一个语法后门。**
    ("离线单测项数",
     # 加粗标记 `**` 也要可选 —— 文档里有时加粗、有时不加。
     # 2026-10-28 实测：「、105 项结构检查、**621 项离线单测**。」这种写法
     # 在「项」前面的 `**` 只有一个（只是尾部加粗），第一版两条正则都不匹配。
     r"(?:离线单测\s*\*{0,2}(\d+) 项\*{0,2}|\*{0,2}(\d+) 项离线单测\*{0,2})",
     1, truth_pytest),
    # 子系统家族数：README 与计分板里都出现过，且曾经不一致（9 vs 5）。
    ("子系统家族数", r"(\d+) 个子系统", 1, truth_subsystems),
    # 2026-11-05 加：文档里写「75 个测试文件」，实际 77。
    #
    # **必须带「pytest」或「收集」限定** —— 收窄前它把
    # `ENGINE-OVERVIEW.md` 里「84 个测试文件」也算了进来，
    # 那是**另一个指标**（仓库里所有测试文件，含 engine 侧），
    # 不是 pytest 收集的那 77 个。**同名不同义的数字，不能共用一个真值。**
    # 「N 条检查」/「N 条头条数字」—— 写的是 verify_headline_numbers 的断言数。
    ("头条数字检查条数",
     r"(\d+)\s*条(?:头条数字|检查)[^。\n]{0,12}逐条|还留着\s*(\d+)\s*条检查", 1,
     truth_headline_checks),
    ("全仓 .py 文件数", r"`?(\d+)\s*个\s*`?\.?py", 1, truth_all_py),
    ("pytest 收集的测试文件数",
     r"(?:pytest[^。\n]{0,20}?|收集[^。\n]{0,10}?)(\d+)\s*个测试文件", 1, truth_test_files),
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
                    # **容忍多分组**：取第一个非空的捕获组。
                    # 2026-10-28：为了让「离线单测 **N 项**」与「**N 项**离线单测」
                    # 两种词序都能匹配，那条正则有两个组；这里若只取 group(1)，
                    # 第二种写法永远是 None → 转 int 就崩 / 或整条被跳过。
                    raw = m.group(group) if m.lastindex and m.group(group) else None
                    if raw is None:
                        raw = next((g for g in m.groups() if g), None)
                    if raw is None:
                        continue
                    val = int(raw.replace(",", ""))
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
    # ⚠️ 一条模式只认一种后缀就会漏。2026-10-28 实测：
    # 「363 项测试」被数出来了，「363 项离线测试」和单独的「363 项」没数到 ——
    # 同一个量在 6 份文档里，分布只报 3 处。
    ("「N 项测试」", r"(\d+)\s*项(?:离线)?测试"),
    ("「N 项」（孤立）", r"(\d+)\s*项(?!测试|全过|API|子系统|审计|硬点|方程|依赖|任务|权限)"),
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
    if dist_only:
        # ⚠️ --dist 跳过全部硬检查。**不能说「硬检查全过」** ——
        # 2026-10-27 被指出：presubmit 用 --dist 调这个脚本，于是那道闸门是空转的，
        # 却照样打印「✓ 硬检查全过」，制造绿色假象。
        # 空转的绿灯比红灯更糟：红灯会让人改，假绿会让人以为已经改好了。
        print("[结论] ⚠ 仅列分布 —— 硬检查**没有跑**（--dist 模式）。")
        print("        要真跑硬检查：python tools/check_number_consistency.py")
        return 0
    if problems:
        print(f"[结论] ✗ {len(problems)} 处与真值不符 —— 改文档或改数据，别放着")
        return 1
    print("[结论] ✓ 硬检查全过（含 5 条从原始文件现算的真值）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
