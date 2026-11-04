#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**把 `docs/` 顶层的文档按类分层，并自动修复所有相对链接。**

## 为什么要这一步

`docs/` 顶层平铺 149 篇 md —— 打开目录看不出该读哪一篇，只能靠 README 人工指路。
分层之后，顶层只剩 `README.md`（索引）。

## 怎么保证不破链

**不用「预测链接会怎么变」这种办法** —— 那要求知道每一处引用的写法。

做法是三步：

1. `git mv` 把文件移进子目录；
2. 扫全仓 md，**凡是解析不到的相对链接**，用「目标文件名」在 `docs/` 里反查真实位置，
   重写成正确的相对路径；
3. 再跑一次检查，**还有破链就整体退出、什么都不提交**。

**⇒ 宁可一步失败，不能带着断链往下走。**

## 用法

    python tools/tier_docs.py --dry-run      # 只打印计划
    python tools/tier_docs.py                # 真的动
    python tools/tier_docs.py --revert       # 按 .git 撤销本脚本的移动
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

#: 分类规则：**只放能明确归类的**，其余留在顶层。
#:
#: 刻意不搞「其余全进 notes/」—— 那只是把 96 个文件藏深一层，
#: 目录短了但没更清楚。**留不住的就不动。**
RULES: list[tuple[str, str]] = [
    # (子目录, 文件名正则)
    ("guide", r"^(DEMO-SCRIPT|REAL-DEVICE-RUNBOOK|B-RUNBOOK|DEVICE-RUNBOOK|LAYMAN-GUIDE"
              r"|使用手册|REPRODUCE|INSTALL|QUICKSTART)"),
    ("review", r"^(FINAL-JUDGE-REVIEW|FINAL-CLAIMS-CHECK|DEFENSE-QA|DEFENSE-30S|DEFENSE-CLAIMS"
               r"|DEFENSE-QA-15|COMPETITION-EVIDENCE-MATRIX|PROPOSITION-COMPLIANCE"
               r"|SUBMISSION-FORM|SUBMISSION-HANDOFF|SUBMISSION-INDEX|PPT-TEMPLATE-CONTENT"
               r"|LIVE-DEMO|demo_plan|DEMO-FLOW-5MIN|DEMO-SCRIPT-EVIDENCE|DEVICE-DEMO-SCRIPT"
               r"|DISTRIBUTED-DEMO-PLAN|HETERO-DEFENSE-AMMO)"),
    ("architecture", r"^(ARCHITECTURE|architecture|WHY-HARMONY|WHY-THIS-WORKS|INNOVATION-COMPARISON"
                     r"|INNOVATION-LAYER|FORMAL-VERIFICATION|HETEROGENEITY|DISTRIBUTION-BOUNDARY"
                     r"|CROSS-DEVICE-CLAIMS|CROSS-LANGUAGE-BEHAVIOR|SUSPENDED-OBJECTION"
                     r"|NATIVE-LAYER|ENGINE-OVERVIEW)"),
    # ---- 2026-11-05 扩充分类 ----------------------------------------
    # 原来只覆盖 guide/review/architecture/evidence/process 五类，
    # 剩下 66 篇留在顶层。补四类之后顶层只剩入口与机制说明。
    ("device", r"^(CROSS-DEVICE-VDR-LOOP|DELIVERABLE-HAP-SYNCED|DEVICE-GAP-LEDGER|DISCONNECT-RECONNECT-VERIFIED"
               r"|DSOFTBUS-API-USAGE|END-TO-END-TRACE|HAP-SIGNING|HARMONYOS-EVIDENCE"
               r"|HARMONYOS-ROLE|OHOS-NATIVE-DESIGN|OHOS-TASK-SET|OPENHARMONY-BASE-PLAN"
               r"|QEMU-ENVIRONMENT|SDK-AND-RUNTIME)"),
    ("results", r"^(ATTRIBUTION-SPLIT|ATTRIBUTION|CORRECTION-UNDETECTED-RATE|COST-LATENCY"
                r"|DATA-COVERAGE-AUDIT|EXPERIMENT-METADATA-SELFPROOF|EXPERIMENT-SPEC"
                r"|EXTERNAL-BENCHMARK-GSM8K|HARD20-FIVE-ARM|MAIN-EXPERIMENT-TWO-RUNS"
                r"|PER-CATEGORY-BREAKDOWN|PER-TASK-MATRIX-AND-ABLATION|PERFORMANCE-STABILITY"
                r"|PHASE2A-REGISTRATION|PHASE2A-REPORT|RESOURCE-MATRIX-BOOTSTRAP"
                r"|RESULT-SCOPES|TEST-COVERAGE|UNDETECTED-ERROR-TWO-DENOMINATORS)"),
    ("safety", r"^(ADVERSARIAL-VALIDATION|CROSS-IMPLEMENTATION-CONFORMANCE"
               r"|EVIDENCE-FIELD-EXPLAINERS|FAULT-INJECTION-LEDGER|NO-EXPECTED-VALIDATION"
               r"|SAFETY-UTILITY|SECURITY|SINGLE-AGENT-VS-MULTI-AGENT|THREAT-MODEL"
               r"|UNANSWERABLE-TASKSET|VDR-THRESHOLD-SENSITIVITY)"),
    ("engineering", r"^(ATOMGIT-REPO-SETTINGS|GLOSSARY|PRE-COMMIT-HOOK|RETROSPECTIVE"
                    r"|VIDEO-FRAME-AUDIT)"),
    ("evidence", r"^(VDR-GATE-AUDIT|SELF-PROVING-EXPERIMENT|SELF-PROVING-VALIDATOR"
                 r"|ADAPTATION-EVIDENCE|CROSS-NODE-EVIDENCE|OHOS-SCOREBOARD|DEVICE-PERFORMANCE"
                 r"|RESOURCE-BENCHMARK|THRESHOLD-SENSITIVITY|NUMBER-PROVENANCE|CLAIM-EVIDENCE-MATRIX"
                 r"|NATIVE-TIMELINE|C-BRIDGE-RECONNECT)"),
]

#: 子目录里要有索引，否则读者进去还是懵
INDEX_TITLES = {
    "guide": "上手：安装 / 演示 / 复现",
    "review": "评审与答辩材料",
    "architecture": "设计与机制",
    "evidence": "证据报告（每个结论的出处）",
}

LINK_RE = re.compile(r"\]\(([^)\s]+?)(#[^)]*)?\)")


def classify(name: str) -> str | None:
    for sub, pat in RULES:
        if re.search(pat, name):
            return sub
    return None


def plan() -> dict[str, str]:
    """文件名 -> 子目录。只收能归类的。"""
    out: dict[str, str] = {}
    for p in sorted(DOCS.glob("*.md")):
        if p.name == "README.md":
            continue
        sub = classify(p.name)
        if sub:
            out[p.name] = sub
    return out


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=check)


def do_move(mapping: dict[str, str]) -> None:
    for name, sub in mapping.items():
        (DOCS / sub).mkdir(exist_ok=True)
        src = DOCS / name
        dst = DOCS / sub / name
        if not src.is_file():
            print(f"  ? 跳过（不存在）：{name}")
            continue
        run(["git", "mv", str(src.relative_to(ROOT)), str(dst.relative_to(ROOT))])
    print(f"  移动 {len(mapping)} 个文件")


#: 需要跟着改引用的一类文本文件（文件名不变，只换目录 —— 所以是纯字符串替换）
TEXT_EXT = (".md", ".py", ".json", ".yml", ".yaml", ".toml", ".txt", ".ps1")


def rewrite_text_refs(mapping: dict[str, str]) -> int:
    """把全仓文本里的 `docs/<name>` 改成 `docs/<sub>/<name>`。

    **为什么这个替换是安全的**：移动**不改文件名**，只换目录。
    所以每条引用形如 `docs/NAME` / `docs\\NAME`，替换成 `docs/SUB/NAME` 即可，
    不需要理解上下文。

    只替换「路径分隔符紧跟文件名」的形状，避免把 `DEMO-SCRIPT.md` 误当成
    `DEMO-SCRIPT-EVIDENCE.md` 的前缀（按名字全等匹配）。
    """
    n = 0
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in (".git", "node_modules", ".codex-build", "oh_modules")]
        for f in files:
            if not f.endswith(TEXT_EXT):
                continue
            fp = Path(d) / f
            try:
                txt = fp.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            orig = txt
            for name, sub in mapping.items():
                # 正斜杠与反斜杠两种写法都覆盖
                for sep in ("/", "\\"):
                    old = f"docs{sep}{name}"
                    new = f"docs{sep}{sub}{sep}{name}"
                    if old in txt:
                        # 已经改过的（形如 docs/sub/name）不再动
                        if new not in txt:
                            txt = txt.replace(old, new)
                            n += 1
            if txt != orig:
                fp.write_text(txt, encoding="utf-8", newline="\n")
    return n


def all_md() -> list[Path]:
    out = []
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in (".git", "node_modules", ".codex-build", "oh_modules")]
        for f in files:
            if f.endswith(".md"):
                out.append(Path(d) / f)
    return out


def _resolve(src: Path, target: str) -> Path:
    base = src.parent
    return (base / target).resolve()


def fix_links() -> tuple[int, list[str]]:
    """把解析不到的相对链接，按「文件名反查」重写。返回 (修了几条, 修不了的)。"""
    # 建「文件名 -> 真实路径」索引 —— **收全部文件，不只 .md**
    #
    # 2026-10-31 踩过：只收 .md 时，指向 `.tla` / `.jpeg` / `.json` / `.py`
    # 的链接一条都修不了（12 条）。
    by_name: dict[str, Path] = {}
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in (".git", "node_modules", ".codex-build", "oh_modules")]
        for f in files:
            by_name.setdefault(f, Path(d) / f)

    fixed = 0
    unfixable: list[str] = []
    for md in all_md():
        txt = md.read_text(encoding="utf-8")
        orig = txt

        def repl(m: re.Match) -> str:
            nonlocal fixed
            raw = m.group(1)
            anchor = m.group(2) or ""
            if raw.startswith(("http://", "https://", "mailto:", "#", "/")):
                return m.group(0)
            if _resolve(md, raw).exists():
                return m.group(0)
            # 断链：按文件名反查
            cand = by_name.get(Path(raw).name)
            if cand is None:
                return m.group(0)
            new = os.path.relpath(cand, md.parent).replace("\\", "/")
            fixed += 1
            return f"]({new}{anchor})"

        txt = LINK_RE.sub(repl, txt)
        if txt != orig:
            md.write_text(txt, encoding="utf-8", newline="\n")

    # 再扫一遍，剩下的就是修不了的
    for md in all_md():
        for m in LINK_RE.finditer(md.read_text(encoding="utf-8")):
            raw = m.group(1)
            if raw.startswith(("http://", "https://", "mailto:", "#", "/")):
                continue
            if not _resolve(md, raw).exists():
                unfixable.append(f"{md.relative_to(ROOT).as_posix()} -> {raw}")
    return fixed, unfixable


def write_index(sub: str, names: list[str]) -> None:
    """给每个子目录写一个索引，否则进去还是懵。"""
    p = DOCS / sub / "README.md"
    if p.exists():
        return
    lines = [f"# {INDEX_TITLES.get(sub, sub)}", "",
             f"> 本目录 {len(names)} 篇。返回总索引 → [`../README.md`](../README.md)", ""]
    for n in sorted(names):
        lines.append(f"- [`{n}`]({n})")
    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main(argv: list[str]) -> int:
    if "--revert" in argv:
        out = run(["git", "status", "--porcelain"], check=False).stdout
        moved = [ln.split(" -> ") for ln in out.splitlines() if " -> " in ln]
        for a, b in [(x[0].split()[-1], x[1].strip()) for x in moved]:
            run(["git", "mv", b, a], check=False)
        print(f"  撤销 {len(moved)} 个移动（引用改写需 git checkout 单独还原）")
        return 0

    mapping = plan()
    by_sub: dict[str, list[str]] = {}
    for name, sub in mapping.items():
        by_sub.setdefault(sub, []).append(name)

    print("=" * 70)
    print("docs/ 分层计划")
    print("=" * 70)
    for sub, names in sorted(by_sub.items()):
        print(f"\n  [{sub}] {len(names)} 篇")
        for n in sorted(names):
            print(f"    {n}")
    print(f"\n  合计移动 {len(mapping)} 篇；留在顶层 "
          f"{len(list(DOCS.glob('*.md'))) - len(mapping)} 篇")

    if "--fix-only" in argv:
        nref = rewrite_text_refs(mapping)
        fixed, unfixable = fix_links()
        print(f"  改写引用 {nref} 处；修复断链 {fixed} 条")
        if unfixable:
            print(f"  ✗ 还有 {len(unfixable)} 条：")
            for u in unfixable:
                print(f"    {u}")
            return 2
        print("  ✓ 没有断链")
        return 0

    if "--dry-run" in argv:
        print("\n  （--dry-run，没有动任何文件）")
        return 0

    do_move(mapping)
    for sub, names in by_sub.items():
        write_index(sub, names)

    # 先把所有 `docs/NAME` 形状的引用改掉（含 Python 里的硬编码）
    nref = rewrite_text_refs(mapping)
    print(f"  改写 `docs/NAME` 形状的引用：{nref} 处")

    # 再修 md 里的相对链接（相对路径会因源文件下移而变）
    fixed, unfixable = fix_links()
    print(f"\n  自动修复断链：{fixed} 条")
    if unfixable:
        print(f"  ✗ 还有 {len(unfixable)} 条修不了：")
        for u in unfixable[:10]:
            print(f"    {u}")
        print("\n  ⇒ **停下**。先 `git checkout -- .` 与 `git reset` 回滚，再补规则。")
        return 2
    print("  ✓ 没有断链")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
