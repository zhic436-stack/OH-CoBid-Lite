# -*- coding: utf-8 -*-
"""仓库体检：死链 / 媒体引用 / 大文件 / 占位符。

用法：
    python tools/check_links.py            # 报告 + 有问题时退出码 1
    python tools/check_links.py --json     # 机器可读

为什么需要它：之前"README 里的演示短片指向已删除文件"和"视频存了两份但只更新一份"
都是人工抽查才发现的。这个脚本把这类问题变成 CI 里的一行失败。
"""
import argparse, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = ("node_modules", ".git", "oh_modules", ".hvigor", "tools/media", "docs/assets/_audio")
LINK_RE = re.compile(r"\]\((?!https?:|mailto:|#)([^)\s]+)\)")
PLACEHOLDERS = ("TODO", "FIXME", "待补", "待定", "占位", "xxx", "TBD", "暂缺")

# 必须存在、且必须在某个 .md 里被引用的文件
REQUIRED_MEDIA = [
    "docs/assets/ohcobid-demo.mp4",
    "docs/assets/OH-CoBid-Lite-deck.pptx",
]
BIG_FILE_MB = 3.0


def md_files():
    out = []
    for base, dirs, files in os.walk(ROOT):
        rel = os.path.relpath(base, ROOT).replace("\\", "/")
        if any(s in rel for s in SKIP_DIRS):
            continue
        for f in files:
            if f.endswith(".md"):
                out.append(os.path.join(base, f))
    return out


def tracked_big():
    try:
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
                               encoding="utf-8", errors="replace").stdout.splitlines()
    except Exception:
        return []
    big = []
    for rel in files:
        p = os.path.join(ROOT, rel)
        try:
            if os.path.isfile(p):
                mb = os.path.getsize(p) / (1024 * 1024)
                if mb > BIG_FILE_MB:
                    big.append({"file": rel, "mb": round(mb, 2)})
        except OSError:
            continue
    return sorted(big, key=lambda x: -x["mb"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    mds = md_files()
    dead, refs, placeholders = [], {k: 0 for k in REQUIRED_MEDIA}, []
    all_text = {}

    for path in mds:
        try:
            text = open(path, encoding="utf-8").read()
        except Exception:
            continue
        all_text[path] = text
        rel_md = os.path.relpath(path, ROOT).replace("\\", "/")
        for m in LINK_RE.finditer(text):
            target = m.group(1).split("#")[0]
            if not target:
                continue
            if not os.path.exists(os.path.join(os.path.dirname(path), target)):
                dead.append({"in": rel_md, "target": target})
        for k in REQUIRED_MEDIA:
            if k in text:
                refs[k] += 1
        for probe in PLACEHOLDERS:
            if probe in text:
                placeholders.append({"in": rel_md, "token": probe})

    missing_media = [k for k in REQUIRED_MEDIA if not os.path.exists(os.path.join(ROOT, k))]
    unreferenced = [k for k in REQUIRED_MEDIA if os.path.exists(os.path.join(ROOT, k)) and refs[k] == 0]
    # 仓库规模（只告警）：跟踪文件数 + 体积最大的三个目录
    try:
        tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace").stdout.splitlines()
    except Exception:
        tracked = []
    tracked_file_count = len(tracked)
    dir_sizes = {}
    for rel in tracked:
        top = rel.split("/")[0] if "/" in rel else "(root)"
        try:
            dir_sizes[top] = dir_sizes.get(top, 0) + os.path.getsize(os.path.join(ROOT, rel))
        except OSError:
            continue
    top_dirs = sorted(((k, round(v / (1024 * 1024), 1)) for k, v in dir_sizes.items()),
                      key=lambda x: -x[1])[:3]
    big = tracked_big()

    report = {
        "markdown_files": len(mds),
        "dead_links": dead,
        "required_media_missing": missing_media,
        "required_media_unreferenced": unreferenced,
        "placeholders": placeholders,
        "big_files_gt_3mb": big,
        "tracked_file_count": tracked_file_count,
        "top_dirs_mb": top_dirs,
    }
    # 致命项：死链、必需媒体缺失/未被引用。告警项：占位符、大文件（不阻塞 CI）。
    failed = bool(dead or missing_media or unreferenced)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[体检] markdown 文件 {len(mds)} 个")
        print(f"[死链] {len(dead)}")
        for d in dead[:20]:
            print(f"  ✗ {d['in']} → {d['target']}")
        print(f"[必需媒体] 缺失 {len(missing_media)} · 未被引用 {len(unreferenced)}")
        for k in missing_media:
            print(f"  ✗ 缺文件 {k}")
        for k in unreferenced:
            print(f"  ✗ 没有任何 .md 引用 {k}")
        print(f"[占位符] {len(placeholders)} 处")
        for p in placeholders[:20]:
            print(f"  · {p['in']} 含 {p['token']}")
        print(f"[仓库规模] 跟踪文件 {tracked_file_count} 个 · 前三大目录 {top_dirs}")
        print(f"[大文件 > {BIG_FILE_MB}MB] {len(big)} 个")
        for b in big[:10]:
            print(f"  · {b['mb']}MB  {b['file']}")
        warn = bool(placeholders or big)
        print("[结论] " + ("✗ 有致命问题" if failed else ("△ 通过（有告警）" if warn else "✓ 通过")))

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
