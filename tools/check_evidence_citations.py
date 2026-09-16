#!/usr/bin/env python3
"""校验「断言 -> 证据」链：登记的期望必须在磁盘上成立，被引用的证据必须入库。

为什么要有这个脚本
------------------
本提交包的可信度建立在「判据跑前预登记、证据跑后留档」上。只要有一份报告
引用了**失败的**运行去支撑「已验证」的结论，或引用了一个仓库里根本不存在的
目录，整条证据链的可信度就没了。这两种事都真的发生过（见 citations.json 里
的 bridge-roundtrip-discover-wrong-dir-rejected 反例条目），所以把规则变成
可执行的检查，而不是靠人记性。

规则
----
R1 提交面文档（README.md / docs / deliverables / adapters / results 下的 .md）
   里出现的每一个 `qemu-runs/<目录>`，必须在 citations.json 里登记。
   WORKLOG.md 是追加式历史，不扫描。
R5 提交面文档里的相对链接必须能解析（导航索引指向一个没入库的文件，
   和引用悬空是同一类失效）。
R2 citations.json 里每一条期望都必须在磁盘上成立
   （text_contains / text_absent / json_path_eq）。
R3 被引用目录下的每一个文件都必须已被 Git 跟踪，否则别人克隆后引用悬空。
R4 提交面文档里形如 `qemu-runs/<8位日期>-<6位时间>[-后缀]` 的目录必须真的存在。

用法
----
    python tools/check_evidence_citations.py
    python tools/check_evidence_citations.py --json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

EVIDENCE_ROOT = Path("adapters/ohos/evidence")
RUNS_DIR = EVIDENCE_ROOT / "qemu-runs"
CITATIONS_FILE = EVIDENCE_ROOT / "citations.json"

SCAN_TARGETS = ("README.md", "docs", "deliverables", "adapters", "results")
SKIPPED_DOCS = {"WORKLOG.md"}

CITATION_RE = re.compile(r"qemu-runs/([0-9A-Za-z][0-9A-Za-z._-]*)")
RUN_DIR_RE = re.compile(r"^\d{8}-\d{6}(?:-[0-9A-Za-z]+)*$")


LINK_RE = re.compile(r"]\(([^)\s]+)")


def _iter_docs(root: Path) -> list[Path]:
    docs: list[Path] = []
    for target in SCAN_TARGETS:
        path = root / target
        if path.is_file() and path.suffix == ".md":
            docs.append(path)
        elif path.is_dir():
            docs.extend(path.rglob("*.md"))
    return sorted({doc for doc in docs if doc.name not in SKIPPED_DOCS})


def _collect_cited_dirs(root: Path) -> tuple[set[str], list[str]]:
    """Return (cited directory names that exist, complaints about dated names that do not)."""
    cited: set[str] = set()
    complaints: list[str] = []
    for doc in _iter_docs(root):
        text = doc.read_text(encoding="utf-8", errors="replace")
        for match in CITATION_RE.finditer(text):
            token = match.group(1)
            if (root / RUNS_DIR / token).is_dir():
                cited.add(token)
            elif RUN_DIR_RE.match(token):
                complaints.append(
                    f"{doc.relative_to(root)} 引用了不存在的证据目录 qemu-runs/{token}"
                )
    return cited, complaints


def _check_relative_links(root: Path) -> list[str]:
    """R5: a relative link in a submission-facing document must resolve."""
    problems: list[str] = []
    for doc in _iter_docs(root):
        text = doc.read_text(encoding="utf-8", errors="replace")
        for match in LINK_RE.finditer(text):
            target = match.group(1).strip()
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            if not (doc.parent / clean).exists():
                problems.append(
                    f"{doc.relative_to(root)} 的相对链接指向不存在的目标：{target}"
                )
    return problems


def _git_tracked(root: Path) -> set[str] | None:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=False
    )
    if result.returncode != 0:
        return None
    return {
        item
        for item in result.stdout.decode("utf-8", errors="replace").split("\0")
        if item
    }


def _check_expectation(path: Path, spec: dict[str, Any]) -> str | None:
    """Return a problem description, or None when the expectation holds."""
    kind = spec.get("kind")
    if not path.is_file():
        return f"缺少证据文件 {path.name}"
    raw = path.read_text(encoding="utf-8", errors="replace")

    if kind == "text_contains":
        value = str(spec.get("value", ""))
        return None if value in raw else f"{path.name} 未出现 {value!r}"

    if kind == "text_absent":
        value = str(spec.get("value", ""))
        return None if value not in raw else f"{path.name} 出现了本不该出现的 {value!r}"

    if kind == "json_path_eq":
        try:
            node: Any = json.loads(raw)
        except json.JSONDecodeError as exc:
            return f"{path.name} 不是合法 JSON：{exc}"
        dotted = str(spec.get("path", ""))
        for part in dotted.split("."):
            if not part:
                continue
            if not isinstance(node, dict) or part not in node:
                return f"{path.name} 缺少键 {dotted}"
            node = node[part]
        if node != spec.get("value"):
            return f"{path.name}:{dotted} = {node!r}，期望 {spec.get('value')!r}"
        return None

    return f"未知期望类型 {kind!r}"


def evaluate(root: Path) -> dict[str, Any]:
    problems: list[str] = []
    results: list[dict[str, Any]] = []

    citations_path = root / CITATIONS_FILE
    if not citations_path.is_file():
        return {
            "ok": False,
            "detail": f"{CITATIONS_FILE} 缺失",
            "items": [],
            "problems": [f"{CITATIONS_FILE} 缺失"],
        }

    try:
        index = json.loads(citations_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {
            "ok": False,
            "detail": f"{CITATIONS_FILE} 不是合法 JSON：{exc}",
            "items": [],
            "problems": [str(exc)],
        }

    entries = index.get("citations", [])
    tracked = _git_tracked(root)
    if tracked is None:
        problems.append("不是 Git 工作树，无法核对证据是否已入库（R3 跳过）")

    registered: set[str] = set()
    for entry in entries:
        cid = str(entry.get("id", "?"))
        run_dir = str(entry.get("dir", ""))
        token = Path(run_dir).name
        registered.add(token)
        entry_problems: list[str] = []

        dir_path = root / run_dir
        if not dir_path.is_dir():
            entry_problems.append(f"证据目录不存在：{run_dir}")

        doc = str(entry.get("doc", ""))
        if doc and not (root / doc).is_file():
            entry_problems.append(f"引用它的文档不存在：{doc}")

        for spec in entry.get("expect", []):
            problem = _check_expectation(dir_path / str(spec.get("artifact", "")), spec)
            if problem:
                entry_problems.append(problem)

        if tracked is not None and dir_path.is_dir():
            for path in sorted(dir_path.rglob("*")):
                if path.is_file():
                    rel = path.relative_to(root).as_posix()
                    if rel not in tracked:
                        entry_problems.append(f"未入库（克隆后引用悬空）：{rel}")

        results.append({"id": cid, "dir": run_dir, "problems": entry_problems})
        problems.extend(f"[{cid}] {item}" for item in entry_problems)

    problems.extend(_check_relative_links(root))

    cited, complaints = _collect_cited_dirs(root)
    problems.extend(complaints)
    for token in sorted(cited - registered):
        problems.append(
            f"提交面文档引用了未登记的证据目录 qemu-runs/{token}（请登记到 {CITATIONS_FILE}）"
        )

    detail = (
        f"{len(entries)} 条断言全部核对通过；{len(cited)} 个被引用的证据目录均已登记"
        if not problems
        else f"{len(problems)} 项问题"
    )
    return {"ok": not problems, "detail": detail, "items": results, "problems": problems}


def main() -> int:
    parser = argparse.ArgumentParser(description="Check evidence citations.")
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    report = evaluate(args.root.resolve())
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for item in report["items"]:
            marker = "OK  " if not item["problems"] else "FAIL"
            print(f"[{marker}] {item['id']}: {item['dir']}")
            for problem in item["problems"]:
                print(f"        - {problem}")
        for problem in report["problems"]:
            if not any(problem.endswith(item) for item in []):
                print(f"[FAIL] {problem}")
        print(f"evidence_citations_ok={report['ok']} ({report['detail']})")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
